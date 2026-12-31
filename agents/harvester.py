"""GenRank-backed Harvester with deterministic offline fallback."""
import json
import os
from pathlib import Path
from urllib.parse import quote

from tools.genrank_adapter import matrix_to_snapshot
from tools.genrank_client import GenRankClient
from tools.genrank_quota_manager import GenRankQuotaManager
from tools.validator import validate_against_schema


def _read_json(path: Path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, value: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temp_path, path)


def run_harvester(root: Path, state: dict, store) -> dict:
    week_key = state["week_key"]
    raw_dir = root / "data/raw"
    snap_path = raw_dir / f"snapshot_{week_key}.json"
    mock_path = raw_dir / "mock_kr_sunscreen.json"
    existing_snapshot = _read_json(snap_path)
    mock_snapshot = _read_json(mock_path)
    seed = mock_snapshot or existing_snapshot
    if seed is None:
        raise FileNotFoundError(
            f"No existing or mock snapshot available for {week_key}"
        )

    snapshot = None
    api_key = os.environ.get("GENRANK_API_KEY", "").strip()
    category_key = os.environ.get("GENRANK_CATEGORY_KEY", "").strip()
    if api_key and category_key:
        try:
            quota = GenRankQuotaManager(root / "shared_state/genrank_usage.json")
            client = GenRankClient(
                api_key,
                quota,
                root / "data/cache/genrank",
            )
            route = "/categories/" + quote(category_key, safe="") + "/matrix"
            matrix = client.get_json(route, params={"language": "ko"})
            candidate = matrix_to_snapshot(
                matrix,
                question=seed["question"],
                source_catalog=seed["sources"],
                region=seed.get("region", "KR"),
                week_key=week_key,
            )
            errors = validate_against_schema(
                candidate, root / "schemas/snapshot.schema.json"
            )
            if errors:
                raise ValueError(f"GenRank snapshot schema invalid: {errors}")
            snapshot = candidate
            _write_json_atomic(snap_path, snapshot)
            store.append_log(
                "Harvester",
                f"GenRank matrix fetched and validated -> {snap_path.name}",
            )
        except Exception as exc:
            # Never include request headers or credential values in logs.
            store.append_log(
                "Harvester",
                f"GenRank live fetch unavailable ({type(exc).__name__}); using offline snapshot.",
            )
    elif api_key or category_key:
        store.append_log(
            "Harvester",
            "GenRank live mode requires both GENRANK_API_KEY and GENRANK_CATEGORY_KEY; using offline snapshot.",
        )

    if snapshot is None:
        snapshot = existing_snapshot or mock_snapshot
        if not snap_path.exists() and mock_snapshot is not None:
            _write_json_atomic(snap_path, mock_snapshot)
        store.append_log(
            "Harvester",
            f"Offline snapshot fallback used -> {snap_path.name}",
        )

    errors = validate_against_schema(
        snapshot, root / "schemas/snapshot.schema.json"
    )
    if errors:
        raise ValueError(f"Snapshot schema invalid: {errors}")

    state["raw_snapshot_path"] = str(snap_path.relative_to(root))
    state["status"] = "HARVESTED"
    store.append_log(
        "Harvester",
        f"Validated snapshot {snapshot['week_key']} ({len(snapshot['sources'])} sources)",
    )
    return snapshot
