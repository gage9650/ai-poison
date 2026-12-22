import json
from pathlib import Path
from tools.notifier import notify_escalation
from tools.state_store import StateStore
from agents.harvester import run_harvester
from agents.architect import run_architect
from agents.judge import run_judge
from agents.pd import run_pd_review


class LlmCallLimitExceeded(RuntimeError):
    """Raised when max_llm_calls_per_run would be exceeded."""


def _consume_llm_call(root: Path, state: dict, limits: dict, store: StateStore, step_name: str) -> None:
    max_calls = int(limits.get("max_llm_calls_per_run", 12))
    used = int(state.get("llm_calls_used", 0))
    if used >= max_calls:
        reason = f"max_llm_calls_per_run exceeded at {step_name} ({used}/{max_calls})"
        state["status"] = "NEEDS_HUMAN_REVIEW"
        state["pd_decision"] = {"decision": "NEEDS_HUMAN_REVIEW", "reason": reason}
        store.append_log("Guardrail", f"HALT -> NEEDS_HUMAN_REVIEW ({reason})")
        store.save(state)
        notify_escalation(root, state, reason=reason, context={"step": step_name, "limit": max_calls})
        raise LlmCallLimitExceeded(reason)
    state["llm_calls_used"] = used + 1


def run_pipeline(
    root: Path,
    limits_override: dict | None = None,
    opener=None,
) -> dict:
    limits = (
        dict(limits_override)
        if limits_override is not None
        else json.loads((root / "config/limits.json").read_text(encoding="utf-8"))
    )
    store = StateStore(root)
    state = store.load()
    state["llm_calls_used"] = 0
    state["revision_count"] = 0
    state["qa_report"] = {"passed": False, "win_rate_sim": 0.0, "avg_turns": 0.0, "spam_rate": 0.0, "issues": []}
    store.save(state)

    try:
        _consume_llm_call(root, state, limits, store, "Harvester")
        snapshot = run_harvester(root, state, store, limits=limits, opener=opener)
        store.save(state)

        while True:
            _consume_llm_call(root, state, limits, store, f"Architect_rev{state.get('revision_count', 0)}")
            stage = run_architect(root, state, snapshot, store)
            store.save(state)

            _consume_llm_call(root, state, limits, store, f"Judge_rev{state.get('revision_count', 0)}")
            run_judge(root, state, stage, limits, store)
            store.save(state)

            _consume_llm_call(root, state, limits, store, f"PD_rev{state.get('revision_count', 0)}")
            decision = run_pd_review(root, state, limits, store)
            store.save(state)

            if decision["decision"] in ("APPROVED", "NEEDS_HUMAN_REVIEW"):
                break
    except LlmCallLimitExceeded:
        return state

    return state


def main():
    root = Path(__file__).resolve().parent
    state = run_pipeline(root)
    print("Final status:", state["status"])
    print("LLM calls used:", state.get("llm_calls_used", 0))
    print("Data mode:", state.get("data_mode"))
    print("QA report:", state["qa_report"])
    print("Final stage:", state["final_stage_path"])


if __name__ == "__main__":
    main()
