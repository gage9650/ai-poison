import shutil
from pathlib import Path
from tools.notifier import notify_escalation


def run_pd_review(root: Path, state: dict, limits: dict, store) -> dict:
    qa = state["qa_report"]
    rev = state["revision_count"]

    if qa["passed"]:
        draft_path = root / state["stage_draft_path"]
        final_path = root / f"data/stages/final_{state['week_key']}.json"
        shutil.copyfile(draft_path, final_path)
        state["final_stage_path"] = str(final_path.relative_to(root))
        state["pd_decision"] = {"decision": "APPROVED", "reason": "Passed QA win-rate bounds."}
        state["status"] = "APPROVED"
        store.append_log("PD", f"APPROVED -> {final_path.name}")
    elif rev < limits["max_retries"]:
        state["revision_count"] = rev + 1
        state["pd_decision"] = {"decision": "REJECTED", "reason": "; ".join(qa["issues"])}
        state["status"] = "RETRY_REQUESTED"
        store.append_log("PD", f"REJECTED (retry {state['revision_count']}/{limits['max_retries']})")
    else:
        reason = "Max retries exceeded."
        state["pd_decision"] = {"decision": "NEEDS_HUMAN_REVIEW", "reason": reason}
        state["status"] = "NEEDS_HUMAN_REVIEW"
        store.append_log("PD", f"Escalated to NEEDS_HUMAN_REVIEW ({reason})")
        notify_escalation(root, state, reason=reason, context={"issues": qa.get("issues", [])})

    return state["pd_decision"]
