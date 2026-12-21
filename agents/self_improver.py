"""Read-only repository self-assessment and bounded improvement planning."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any


def _proposal(key: str, title: str, reason: str, priority: str, files: list[str]) -> dict[str, Any]:
    return {"id": key, "title": title, "reason": reason, "priority": priority,
            "suggested_files": files, "status": "PROPOSED"}


def assess_repository(root: Path, policy: dict[str, Any]) -> list[dict[str, Any]]:
    signals = policy.get("signals", {})
    proposals: list[dict[str, Any]] = []
    readme = root / "README.md"
    min_chars = int(signals.get("readme_min_chars", 300))
    if not readme.exists() or len(readme.read_text(encoding="utf-8")) < min_chars:
        proposals.append(_proposal("DOC-001", "Document setup and the current pipeline",
            f"README is missing or shorter than {min_chars} characters.", "HIGH", ["README.md"]))
    if signals.get("require_tests", True) and not (root / "tests").is_dir():
        proposals.append(_proposal("QA-001", "Add automated regression tests",
            "No tests/ directory exists, so changes cannot be checked consistently.", "HIGH", ["tests/"]))
    if signals.get("flag_tracked_bytecode", True):
        bytecode = sorted(str(p.relative_to(root)) for p in root.rglob("*.pyc") if "__pycache__" in p.parts)
        if bytecode:
            proposals.append(_proposal("CLEAN-001", "Remove tracked Python bytecode and add ignore rules",
                f"Found {len(bytecode)} bytecode file(s); generated files should not be versioned.",
                "MEDIUM", [".gitignore", *bytecode[:10]]))
    pipeline = root / "run_pipeline.py"
    if signals.get("flag_unbounded_pipeline_loop", True) and pipeline.exists():
        source = pipeline.read_text(encoding="utf-8")
        if "while True:" in source and "max_retries" not in source:
            proposals.append(_proposal("SAFE-001", "Bound the pipeline retry loop",
                "The pipeline contains an unbounded loop without a local retry guard.",
                "HIGH", ["run_pipeline.py", "config/limits.json"]))
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    proposals.sort(key=lambda item: (order[item["priority"]], item["id"]))
    return proposals[:max(1, int(policy.get("max_proposals_per_run", 5)))]


def build_report(root: Path) -> dict[str, Any]:
    policy = json.loads((root / "config/self_improvement.json").read_text(encoding="utf-8"))
    proposals = assess_repository(root, policy)
    return {"system": "AI POISON Self-Improvement Planner", "mode": "read_only_planning",
            "source_writes_enabled": bool(policy.get("allow_source_writes", False)),
            "max_iterations_per_run": int(policy.get("max_iterations_per_run", 1)),
            "proposal_count": len(proposals), "proposals": proposals}


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    report = build_report(root)
    output = root / "reports" / "self_improvement"
    output.mkdir(parents=True, exist_ok=True)
    (output / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
