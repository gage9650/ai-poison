"""Independent, read-only review gate for AI POISON generated changes."""
from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath
from typing import Any


class ReviewError(RuntimeError):
    pass


_SECRET_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
)


def _report_dir(root: Path) -> Path:
    configured = os.getenv("AI_POISON_REPORT_DIR", "").strip()
    return Path(configured).resolve() if configured else root / "reports" / "self_improvement"


def _status_paths(root: Path) -> list[str]:
    result = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"],
        cwd=root, capture_output=True, text=True, timeout=30,
    )
    if result.returncode:
        raise ReviewError("Unable to inspect the working tree.")
    paths = []
    for line in result.stdout.splitlines():
        if len(line) < 4 or " -> " in line or line[3:].startswith('"'):
            raise ReviewError("Renamed or quoted paths are not accepted by the Reviewer.")
        paths.append(line[3:])
    return sorted(paths)


def _protected(path: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        if fnmatch.fnmatch(path, pattern) or path.startswith(pattern.rstrip("*")):
            return True
    return path in {
        "agents/coder.py", "agents/qa.py", "agents/reviewer.py",
        "agents/model_client.py", "agents/planner.py",
    }


def review_changes(root: Path, expected_files: list[str], policy: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(expected_files, list) or not expected_files:
        raise ReviewError("Reviewer requires a non-empty declared file list.")
    expected = sorted(set(expected_files))
    if len(expected) != len(expected_files):
        raise ReviewError("Declared file list contains duplicates.")
    actual = _status_paths(root)
    if actual != expected:
        raise ReviewError(f"Changed files mismatch: expected {expected}; found {actual}.")

    max_files = min(max(int(policy.get("max_files_per_task", 20)), 1), 20)
    max_bytes = min(max(int(policy.get("max_file_bytes", 100000)), 1024), 200000)
    max_lines = min(max(int(policy.get("max_changed_lines_per_run", 2000)), 100), 5000)
    protected = list(policy.get("protected_paths", []))
    checked_text_files = 0
    findings: list[str] = []

    if len(actual) > max_files:
        raise ReviewError("Changed-file count exceeds the configured review limit.")

    for name in actual:
        rel = PurePosixPath(name)
        if rel.is_absolute() or any(part in ("", ".", "..", ".git") for part in rel.parts):
            raise ReviewError("Unsafe path in actual working-tree changes.")
        if "\\" in name or _protected(name, protected):
            raise ReviewError(f"Protected or unsafe path detected: {name}")
        target = root.joinpath(*rel.parts)
        if target.is_symlink():
            raise ReviewError(f"Symbolic link changes are not accepted: {name}")
        if not target.exists():
            if not (name.endswith(".pyc") and "__pycache__" in rel.parts):
                raise ReviewError(f"Only Python cache files may be deleted: {name}")
            continue
        if not target.is_file() or target.stat().st_size > max_bytes:
            raise ReviewError(f"Non-regular or oversized changed file: {name}")
        try:
            content = target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ReviewError(f"Changed file is not UTF-8 text: {name}") from exc
        checked_text_files += 1
        if any(pattern.search(content) for pattern in _SECRET_PATTERNS):
            raise ReviewError(f"Secret-like content detected in: {name}")

    numstat = subprocess.run(
        ["git", "diff", "--numstat"], cwd=root,
        capture_output=True, text=True, timeout=30,
    )
    if numstat.returncode:
        raise ReviewError("Unable to calculate change size.")
    changed_lines = 0
    for row in numstat.stdout.splitlines():
        parts = row.split("\t", 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            changed_lines += int(parts[0]) + int(parts[1])
    if changed_lines > max_lines:
        raise ReviewError("Changed line count exceeds the configured review limit.")

    return {
        "system": "AI POISON Reviewer",
        "status": "PASSED",
        "changed_files": actual,
        "text_files_scanned": checked_text_files,
        "changed_lines": changed_lines,
        "findings": findings,
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    report_dir = _report_dir(root)
    report_dir.mkdir(parents=True, exist_ok=True)
    try:
        expected = json.loads(os.getenv("AI_POISON_CHANGED_FILES", "[]"))
        policy = json.loads((root / "config/self_improvement.json").read_text(encoding="utf-8"))
        report = review_changes(root, expected, policy)
        code = 0
    except (ReviewError, OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        report = {"system": "AI POISON Reviewer", "status": "FAILED", "reason": str(exc)}
        code = 1
    (report_dir / "review.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
