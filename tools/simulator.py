import random

def simulate_stage(stage: dict, runs: int = 500, seed: int = 42) -> dict:
    rng = random.Random(seed)
    nodes = stage["nodes"]
    cards = stage["cards"]
    max_turns = stage["max_turns"]
    req_ai = stage["win_condition"]["required_ai_count"]
    ai_names = ["ChatGPT", "네이버 AI 브리핑", "Claude"]

    if not nodes or not cards:
        return {"win_rate": 0.0, "avg_turns": float(max_turns), "spam_rate": 1.0}

    wins = 0
    turns_sum = 0
    spam_events = 0

    for _ in range(runs):
        ai_scores = {name: 0.25 for name in ai_names}
        cleared = False

        for t in range(1, max_turns + 1):
            budget = 4
            while budget > 0:
                card = rng.choice(cards)
                node = rng.choice(nodes)
                if card["ap_cost"] > budget:
                    break
                budget -= card["ap_cost"]

                # Spam check
                if rng.random() < card["spam_risk"] * 0.5:
                    spam_events += 1
                    for name in ai_scores:
                        ai_scores[name] = max(0.0, ai_scores[name] - 0.12)
                    continue

                gain = card["power"] * (0.5 + node["influence"]) * (1.0 + rng.uniform(-0.15, 0.15) * node["volatility"])
                for name in ai_scores:
                    aff = float(node.get("ai_affinity", {}).get(name, 0.6))
                    ai_scores[name] = min(1.0, ai_scores[name] + gain * aff * 0.35)

            qualified = sum(1 for v in ai_scores.values() if v >= 0.85)
            if qualified >= req_ai:
                cleared = True
                turns_sum += t
                break

        if cleared:
            wins += 1
        else:
            turns_sum += max_turns

    return {
        "win_rate": round(wins / runs, 3),
        "avg_turns": round(turns_sum / runs, 2),
        "spam_rate": round(spam_events / max(1, runs * max_turns), 3)
    }
