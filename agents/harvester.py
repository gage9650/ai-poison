import json
import shutil
from pathlib import Path
from tools.validator import validate_against_schema

def run_harvester(root: Path, state: dict, store) -> dict:
    week_key = state["week_key"]
    raw_dir = root / "data/raw"
    snap_path = raw_dir / f"snapshot_{week_key}.json"
    mock_path = raw_dir / "mock_kr_sunscreen.json"

    # Adapter placeholder: fallback to mock snapshot for offline/Phase 2 runs
    if not snap_path.exists() and mock_path.exists():
        shutil.copyfile(mock_path, snap_path)
        store.append_log("Harvester", f"Mock fallback used -> {snap_path.name}")

    snapshot = json.loads(snap_path.read_text(encoding="utf-8"))
    errors = validate_against_schema(snapshot, root / "schemas/snapshot.schema.json")
    if errors:
        raise ValueError(f"Snapshot schema invalid: {errors}")

    state["raw_snapshot_path"] = str(snap_path.relative_to(root))
    state["status"] = "HARVESTED"
    store.append_log("Harvester", f"Validated snapshot {snapshot['week_key']} ({len(snapshot['sources'])} sources)")
    return snapshot
