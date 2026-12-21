"""Read-only repository self-assessment and bounded improvement planning."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any


def _proposal(key: str, title: str, reason: str, priority: str, files: list[str]) -> dict[str, Any]:
    return {"id": key, "title": title, "reason": reason, "priority": priority,
            "suggested_files": files, "status": "PROPOSED"}


def _tracked_bytecode(root: Path) -> list[str]:
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z", "--", "*.pyc"],
            cwd=root, capture_output=True, timeout=10, check=False,
        )
        if result.returncode == 0:
            return sorted(
                item.decode("utf-8")
                for item in result.stdout.split(b"\0")
                if item and "__pycache__/" in item.decode("utf-8")
            )
    except (OSError, subprocess.TimeoutExpired):
        pass
    # Temporary non-Git test roots use a filesystem fallback.
    return sorted(
        p.relative_to(root).as_posix()
        for p in root.rglob("*.pyc")
        if "__pycache__" in p.parts and p.is_file() and not p.is_symlink()
    )


def _has_bounded_pipeline_retry(root: Path, source: str) -> bool:
    """Recognize the existing PD retry guard instead of flagging every while-loop."""
    if "run_pd_review(" not in source or 'decision["decision"]' not in source:
        return False
    try:
        limits = json.loads((root / "config/limits.json").read_text(encoding="utf-8"))
        pd_source = (root / "agents/pd.py").read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError):
        return False
    return (
        isinstance(limits.get("max_retries"), int)
        and 0 <= limits["max_retries"] <= 10
        and 'rev < limits["max_retries"]' in pd_source
        and '"NEEDS_HUMAN_REVIEW"' in pd_source
        and '("APPROVED", "NEEDS_HUMAN_REVIEW")' in source
    )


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
            "No tests/ directory exists, so changes cannot be checked consistently.", "HIGH", ["tests/test_smoke.py"]))
    if signals.get("flag_tracked_bytecode", True):
        bytecode = _tracked_bytecode(root)
        if bytecode:
            proposals.append(_proposal("CLEAN-001", "Remove tracked Python bytecode and add ignore rules",
                f"Found {len(bytecode)} tracked Python bytecode file(s); generated files should not be versioned.",
                "MEDIUM", [".gitignore", *bytecode[:20]]))
    pipeline = root / "run_pipeline.py"
    if signals.get("flag_unbounded_pipeline_loop", True) and pipeline.exists():
        source = pipeline.read_text(encoding="utf-8")
        if "while True:" in source and not _has_bounded_pipeline_retry(root, source):
            proposals.append(_proposal("SAFE-001", "Bound the pipeline retry loop",
                "The pipeline contains a loop without a verified retry guard.",
                "HIGH", ["run_pipeline.py"]))
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    proposals.sort(key=lambda item: (order[item["priority"]], item["id"]))
    return proposals[:max(1, int(policy.get("max_proposals_per_run", 5)))]


def _report_dir(root: Path) -> Path:
    configured = os.getenv("AI_POISON_REPORT_DIR", "").strip()
    return Path(configured).resolve() if configured else root / "reports" / "self_improvement"


def build_report(root: Path) -> dict[str, Any]:
    policy = json.loads((root / "config/self_improvement.json").read_text(encoding="utf-8"))
    proposals = assess_repository(root, policy)
    return {"system": "AI POISON Self-Improvement Planner", "mode": "read_only_planning",
            "source_writes_enabled": bool(policy.get("allow_source_writes", False)),
            "isolated_task_writes_enabled": bool(policy.get("allow_isolated_task_writes", False)),
            "max_iterations_per_run": int(policy.get("max_iterations_per_run", 1)),
            "proposal_count": len(proposals), "proposals": proposals}


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    report = build_report(root)
    output = _report_dir(root)
    output.mkdir(parents=True, exist_ok=True)
    (output / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
