import json
from datetime import datetime, timezone
from pathlib import Path

class StateStore:
    def __init__(self, root: Path):
        self.root = root
        self.state_path = root / "shared_state/state.json"
        self.log_path = root / "shared_state/knowledge_log.md"

    def load(self) -> dict:
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def save(self, state: dict) -> None:
        self.state_path.write_text(
            json.dumps(state, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8"
        )

    def append_log(self, agent: str, message: str) -> None:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        line = f"- [{ts}] **{agent}**: {message}\n"
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(line)
