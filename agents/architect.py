import json
from pathlib import Path
from tools.validator import validate_against_schema

def run_architect(root: Path, state: dict, snapshot: dict, store) -> dict:
    revision = state.get("revision_count", 0)
    issues = state.get("qa_report", {}).get("issues", [])

    # Adjust difficulty on revision
    power_scale = 1.0
    spam_scale = 1.0
    if any("too easy" in i.lower() or "win_rate" in i.lower() and "high" in i.lower() for i in issues):
        power_scale = 0.8
    elif any("too hard" in i.lower() or "low" in i.lower() for i in issues):
        power_scale = 1.25

    nodes = []
    for src in snapshot["sources"]:
        trust = float(src["base_trust"])
        nodes.append({
            "id": src["id"],
            "influence": round(trust * 0.8, 2),
            "volatility": round(max(0.1, 1.0 - trust), 2),
            "ai_affinity": {
                "ChatGPT": round(min(1.0, trust + 0.05), 2),
                "네이버 AI 브리핑": round(min(1.0, 1.0 - trust * 0.3), 2),
                "Claude": round(trust * 0.9, 2)
            }
        })

    cards = [
        {"id": "card_review_seed", "ap_cost": 1, "power": round(0.22 * power_scale, 2), "spam_risk": round(0.15 * spam_scale, 2)},
        {"id": "card_pr_article", "ap_cost": 2, "power": round(0.38 * power_scale, 2), "spam_risk": round(0.30 * spam_scale, 2)},
        {"id": "card_viral_burst", "ap_cost": 2, "power": round(0.52 * power_scale, 2), "spam_risk": round(0.65 * spam_scale, 2)}
    ]

    stage = {
        "stage_id": f"stage_{snapshot['week_key']}_rev{revision}",
        "target_brand": "챌린저브랜드",
        "max_turns": 5,
        "win_condition": {"required_ai_count": 2, "target_rank": 1},
        "nodes": nodes,
        "cards": cards
    }

    errors = validate_against_schema(stage, root / "schemas/stage.schema.json")
    if errors:
        raise ValueError(f"Stage schema invalid: {errors}")

    draft_path = root / f"data/stages/draft_{snapshot['week_key']}_rev{revision}.json"
    draft_path.write_text(json.dumps(stage, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    state["stage_draft_path"] = str(draft_path.relative_to(root))
    state["status"] = "DRAFTED"
    store.append_log("Architect", f"Generated {draft_path.name} (power_scale={power_scale})")
    return stage
