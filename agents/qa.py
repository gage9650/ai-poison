"""Fixed, fail-closed QA stage for generated AI POISON changes."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


class QAError(RuntimeError):
    pass


def _report_dir(root: Path) -> Path:
    configured = os.getenv("AI_POISON_REPORT_DIR", "").strip()
    return Path(configured).resolve() if configured else root / "reports" / "self_improvement"


def _changed_paths(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    if result.returncode:
        raise QAError("Unable to inspect the working tree.")
    paths: list[str] = []
    for line in result.stdout.splitlines():
        if len(line) < 4:
            continue
        status, path = line[:2], line[3:]
        if " -> " in path or path.startswith('"'):
            raise QAError("Renamed or quoted paths are not supported by the QA allowlist.")
        paths.append(path)
    return sorted(paths)


def _run_check(root: Path, command: list[str], label: str) -> dict[str, Any]:
    try:
        result = subprocess.run(
            command, cwd=root, capture_output=True, text=True, timeout=240,
        )
    except subprocess.TimeoutExpired as exc:
        raise QAError(f"{label} exceeded the 240-second time limit.") from exc
    output = (result.stdout + "\n" + result.stderr).strip()
    print(f"--- {label} (exit {result.returncode}) ---")
    print(output[-12000:])
    if result.returncode:
        raise QAError(f"{label} failed with exit code {result.returncode}.")
    return {"name": label, "passed": True, "exit_code": result.returncode}


def run_qa(root: Path, expected_files: list[str]) -> dict[str, Any]:
    if not isinstance(expected_files, list) or not expected_files:
        raise QAError("QA requires a non-empty declared file list.")
    expected = sorted(set(expected_files))
    if len(expected) != len(expected_files):
        raise QAError("Declared file list contains duplicates.")
    actual = _changed_paths(root)
    if actual != expected:
        raise QAError(
            "Working-tree changes do not match the Coder allowlist. "
            f"Expected {expected}; found {actual}."
        )
    checks = [
        _run_check(root, [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                   "unit tests"),
        _run_check(root, [sys.executable, "-m", "compileall", "-q", "agents", "tools"],
                   "Python compile check"),
        _run_check(root, ["git", "diff", "--check"], "git diff whitespace check"),
    ]
    return {
        "system": "AI POISON QA",
        "status": "PASSED",
        "changed_files": actual,
        "checks": checks,
        "checks_passed": len(checks),
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    report_dir = _report_dir(root)
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "qa.json"
    try:
        expected = json.loads(os.getenv("AI_POISON_CHANGED_FILES", "[]"))
        report = run_qa(root, expected)
        code = 0
    except (QAError, OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        report = {"system": "AI POISON QA", "status": "FAILED", "reason": str(exc)}
        code = 1
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
