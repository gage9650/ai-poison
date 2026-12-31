import json
import os
from pathlib import Path


def _write_json_atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temp_path, path)


def run_pd_review(root: Path, state: dict, limits: dict, store) -> dict:
    qa = state["qa_report"]
    rev = state["revision_count"]

    if qa["passed"]:
        draft_path = root / state["stage_draft_path"]
        stage = json.loads(draft_path.read_text(encoding="utf-8"))
        stage_id = stage.get("stage_id")
        if not isinstance(stage_id, str) or not stage_id:
            raise ValueError("Approved stage must contain a non-empty stage_id")

        final_path = root / f"data/stages/final_{state['week_key']}.json"
        manifest_path = root / "web/manifest.json"
        manifest = {}
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("web/manifest.json must contain a JSON object")

        # The manifest is served from /web, so its stage path is relative to it.
        manifest.update({
            "latest_stage": f"../data/stages/{final_path.name}",
            "stage_id": stage_id,
            "week_key": state["week_key"],
        })

        _write_json_atomic(final_path, stage)
        _write_json_atomic(manifest_path, manifest)
        state["final_stage_path"] = str(final_path.relative_to(root))
        state["pd_decision"] = {
            "decision": "APPROVED",
            "reason": "Passed QA win-rate bounds.",
        }
        state["status"] = "APPROVED"
        store.append_log(
            "PD",
            f"APPROVED -> {final_path.name}; manifest synchronized",
        )
    elif rev < limits["max_retries"]:
        state["revision_count"] = rev + 1
        state["pd_decision"] = {
            "decision": "REJECTED",
            "reason": "; ".join(qa["issues"]),
        }
        state["status"] = "RETRY_REQUESTED"
        store.append_log(
            "PD",
            f"REJECTED (retry {state['revision_count']}/{limits['max_retries']})",
        )
    else:
        state["pd_decision"] = {
            "decision": "NEEDS_HUMAN_REVIEW",
            "reason": "Max retries exceeded.",
        }
        state["status"] = "NEEDS_HUMAN_REVIEW"
        store.append_log("PD", "Escalated to NEEDS_HUMAN_REVIEW")

    return state["pd_decision"]
