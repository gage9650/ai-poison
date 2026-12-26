"""Deterministic conversion of GenRank category-matrix data into AI POISON snapshots.

This module is deliberately network-free. The HTTP/cache layer can call it after
fetching a matrix; credentials and transport concerns stay outside this module.
"""
from datetime import date
from typing import Any


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def matrix_to_snapshot(
    matrix: dict,
    *,
    question: str,
    source_catalog: list[dict],
    region: str = "KR",
    week_key: str | None = None,
) -> dict:
    """Convert /categories/{key}/matrix to the existing snapshot contract.

    GenRank does not publish per-model ranks or shares in this endpoint.
    AI POISON derives a per-surface mention rate (mentions / trials) and rank.
    Existing source nodes are supplied explicitly because GenRank citation
    types and AI POISON source types are not losslessly interchangeable.
    """
    if not isinstance(matrix, dict):
        raise ValueError("matrix must be an object")
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty configured string")
    if not isinstance(region, str) or not region.strip():
        raise ValueError("region must be a non-empty string")
    if not isinstance(source_catalog, list):
        raise ValueError("source_catalog must be a list")

    category = matrix.get("category")
    window = matrix.get("window")
    surfaces = matrix.get("surfaces")
    rows = matrix.get("rows")
    if not isinstance(category, dict) or not isinstance(window, dict):
        raise ValueError("matrix must contain category and window objects")
    if not isinstance(surfaces, list) or not isinstance(rows, list):
        raise ValueError("matrix must contain surfaces and rows arrays")

    end_week = window.get("to_week")
    try:
        week_date = date.fromisoformat(end_week)
    except (TypeError, ValueError) as exc:
        raise ValueError("matrix.window.to_week must be an ISO date") from exc
    iso = week_date.isocalendar()
    resolved_week_key = week_key or f"{iso.year}-W{iso.week:02d}-{region}"

    surface_by_id = {}
    for surface in surfaces:
        if not isinstance(surface, dict):
            raise ValueError("each surface must be an object")
        model_id = surface.get("model_id")
        name = surface.get("name")
        if not isinstance(model_id, str) or not model_id:
            raise ValueError("each surface requires model_id")
        if not isinstance(name, str) or not name:
            raise ValueError(f"surface {model_id} requires name")
        if model_id in surface_by_id:
            raise ValueError(f"duplicate surface model_id: {model_id}")
        surface_by_id[model_id] = surface

    by_model = {model_id: [] for model_id in surface_by_id}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("each matrix row must be an object")
        entity_id = row.get("id")
        brand = row.get("name")
        cells = row.get("cells")
        if not isinstance(entity_id, str) or not entity_id:
            raise ValueError("each matrix row requires entity id")
        if not isinstance(brand, str) or not brand:
            raise ValueError(f"entity {entity_id} requires name")
        if not isinstance(cells, list):
            raise ValueError(f"entity {entity_id} requires cells array")

        for cell in cells:
            if not isinstance(cell, dict):
                raise ValueError(f"entity {entity_id} has an invalid cell")
            model_id = cell.get("model_id")
            if model_id not in surface_by_id:
                raise ValueError(f"cell references unknown model_id: {model_id}")
            trials = _positive_int(cell.get("trials"), "trials")
            mentions = _positive_int(cell.get("mentions"), "mentions")
            if mentions > trials:
                raise ValueError("mentions cannot exceed trials")
            if trials == 0:
                continue
            surface = surface_by_id[model_id]
            by_model[model_id].append({
                "brand": brand,
                "entity_id": entity_id,
                "score": mentions / trials,
                "mentions": mentions,
                "trials": trials,
                "role": surface.get("role", "observed"),
                "weight": surface.get("weight"),
            })

    rankings = []
    for model_id, entries in by_model.items():
        entries.sort(key=lambda item: (-item["score"], item["brand"].casefold(), item["entity_id"]))
        rank = 0
        previous_score = None
        for index, entry in enumerate(entries, start=1):
            if previous_score is None or entry["score"] != previous_score:
                rank = index
                previous_score = entry["score"]
            surface_name = surface_by_id[model_id]["name"]
            rankings.append({
                "ai_service": surface_name,
                "brand": entry["brand"],
                "rank": rank,
                "score": round(entry["score"], 6),
                "genrank_entity_id": entry["entity_id"],
                "genrank_model_id": model_id,
                "mentions": entry["mentions"],
                "trials": entry["trials"],
                "surface_role": entry["role"],
                "metric": "ai_poison_derived_mentions_per_trial",
            })

    # Preserve the established game source/trust catalogue. Do not invent
    # trust scores or force GenRank's nine source types into four game types.
    sources = [dict(item) for item in source_catalog]
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("source_catalog entries must be objects")

    meta = matrix.get("meta") if isinstance(matrix.get("meta"), dict) else {}
    snapshot = {
        "week_key": resolved_week_key,
        "region": region,
        "category": category.get("name_ko") or category.get("key") or "미분류",
        "question": question.strip(),
        "ai_rankings": rankings,
        "sources": sources,
        "genrank": {
            "source": "GenRank.com",
            "language": "ko",
            "category_key": category.get("key"),
            "window": dict(window),
            "methodology_version": meta.get("methodology_version"),
            "generated_at": meta.get("generated_at"),
            "metric_note": "Per-surface rank and score are AI POISON-derived from mentions/trials; they are not GenRank-published ranks or scores.",
        },
    }
    return snapshot
