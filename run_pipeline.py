import json
from pathlib import Path

from tools.state_store import StateStore
from agents.harvester import run_harvester
from agents.architect import run_architect
from agents.judge import run_judge
from agents.pd import run_pd_review


def main():
    root = Path(__file__).resolve().parent
    limits = json.loads((root / "config/limits.json").read_text(encoding="utf-8"))
    max_retries = limits.get("max_retries", 0)
    if not isinstance(max_retries, int) or isinstance(max_retries, bool) or max_retries < 0:
        raise ValueError("config/limits.json: max_retries must be a non-negative integer")

    store = StateStore(root)
    state = store.load()

    snapshot = run_harvester(root, state, store)
    store.save(state)

    # One initial attempt plus at most max_retries revisions. A finite loop
    # protects scheduled runs from unexpected PD decisions or agent regressions.
    for attempt in range(max_retries + 1):
        stage = run_architect(root, state, snapshot, store)
        store.save(state)

        run_judge(root, state, stage, limits, store)
        store.save(state)

        decision = run_pd_review(root, state, limits, store)
        store.save(state)

        decision_name = decision.get("decision")
        if decision_name in ("APPROVED", "NEEDS_HUMAN_REVIEW"):
            break
        if decision_name != "REJECTED":
            state["status"] = "NEEDS_HUMAN_REVIEW"
            state["pd_decision"] = {
                "decision": "NEEDS_HUMAN_REVIEW",
                "reason": f"Unexpected PD decision: {decision_name!r}",
            }
            store.save(state)
            store.append_log("Pipeline", "Escalated because PD returned an unknown decision.")
            break
    else:
        # Defensive fallback: normally PD escalates on the final allowed attempt.
        state["status"] = "NEEDS_HUMAN_REVIEW"
        state["pd_decision"] = {
            "decision": "NEEDS_HUMAN_REVIEW",
            "reason": f"Retry budget exhausted after {max_retries} retries.",
        }
        store.save(state)
        store.append_log("Pipeline", "Escalated after exhausting the retry budget.")

    print("Final status:", state["status"])
    print("QA report:", state["qa_report"])
    print("Final stage:", state["final_stage_path"])


if __name__ == "__main__":
    main()
