from pathlib import Path
from tools.genrank_adapter import load_snapshot_with_fallback
from tools.validator import validate_against_schema


def run_harvester(
    root: Path,
    state: dict,
    store,
    limits: dict | None = None,
    opener=None,
) -> dict:
    week_key = state["week_key"]
    category = state.get("category", "선크림")
    region = state.get("region", "KR")
    allow_mock = True if limits is None else bool(limits.get("allow_mock_fallback", True))

    kwargs = {
        "root": root,
        "week_key": week_key,
        "category": category,
        "state": state,
        "store": store,
        "allow_mock_fallback": allow_mock,
        "region": region,
    }
    if opener is not None:
        kwargs["opener"] = opener

    snapshot, snap_path = load_snapshot_with_fallback(**kwargs)
    errors = validate_against_schema(snapshot, root / "schemas/snapshot.schema.json")
    if errors:
        raise ValueError(f"Snapshot schema invalid: {errors}")

    state["raw_snapshot_path"] = str(snap_path.relative_to(root))
    state["measured_week"] = snapshot["measured_week"]
    state["source_url"] = snapshot["source_url"]
    state["data_mode"] = snapshot["data_mode"]
    state["status"] = "HARVESTED"
    store.append_log(
        "Harvester",
        f"Validated snapshot {snapshot['week_key']} ({len(snapshot['sources'])} sources, mode={snapshot['data_mode']})",
    )
    return snapshot
