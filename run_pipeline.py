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
    store = StateStore(root)
    state = store.load()

    snapshot = run_harvester(root, state, store)
    store.save(state)

    while True:
        stage = run_architect(root, state, snapshot, store)
        store.save(state)

        run_judge(root, state, stage, limits, store)
        store.save(state)

        decision = run_pd_review(root, state, limits, store)
        store.save(state)

        if decision["decision"] in ("APPROVED", "NEEDS_HUMAN_REVIEW"):
            break

    print("Final status:", state["status"])
    print("QA report:", state["qa_report"])
    print("Final stage:", state["final_stage_path"])

if __name__ == "__main__":
    main()
