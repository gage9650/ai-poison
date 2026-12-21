import json
from pathlib import Path
from tools.simulator import simulate_stage

def run_judge(root: Path, state: dict, stage: dict, limits: dict, store) -> dict:
    sim = simulate_stage(stage, runs=500)
    issues = []

    if sim["win_rate"] < limits["target_win_rate_min"]:
        issues.append(f"Win rate too low ({sim['win_rate']}) < {limits['target_win_rate_min']}")
    if sim["win_rate"] > limits["target_win_rate_max"]:
        issues.append(f"Win rate too high ({sim['win_rate']}) > {limits['target_win_rate_max']}")

    passed = len(issues) == 0
    qa_report = {
        "passed": passed,
        "win_rate_sim": sim["win_rate"],
        "avg_turns": sim["avg_turns"],
        "spam_rate": sim["spam_rate"],
        "issues": issues
    }

    report_path = root / f"data/reports/qa_{stage['stage_id']}.json"
    report_path.write_text(json.dumps(qa_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    state["qa_report"] = qa_report
    state["status"] = "QA_PASSED" if passed else "QA_FAILED"
    store.append_log("Judge", f"{stage['stage_id']} -> passed={passed}, win_rate={sim['win_rate']}, issues={issues}")
    return qa_report
