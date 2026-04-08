import json
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional


class MemoryStore:
    """Persists conversation snapshots and session state to a JSON file on disk."""

    def __init__(self, base_dir: str, logger):
        self.base_dir = base_dir
        self.logger = logger
        self.memory_dir = os.path.join(base_dir, "memory")
        self.snapshot_path = os.path.join(self.memory_dir, "snapshot.json")

        self._ensure_storage()
        self.snapshot = self._read_json(self.snapshot_path, self._default_snapshot())

    def _ensure_storage(self):
        os.makedirs(self.memory_dir, exist_ok=True)
        if not os.path.exists(self.snapshot_path):
            self._write_json(self.snapshot_path, self._default_snapshot())

    def _default_snapshot(self) -> Dict:
        return {
            "current_persona": "standard",
            "session_turn_count": 0,
            "updated_at": None,
            "recent_messages": [],
        }

    def _read_json(self, path: str, default: Dict) -> Dict:
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    def _write_json(self, path: str, payload: Dict):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def _timestamp(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    def load_startup_context(self) -> Dict:
        """Read the persisted snapshot. recent_messages are not restored across restarts
        — cross-session memory is managed externally by Claude via memory.md."""
        self.snapshot = self._read_json(self.snapshot_path, self._default_snapshot())
        return {
            "current_persona": self.snapshot.get("current_persona", "standard"),
            "recent_messages": [],
            "session_turn_count": 0,
        }

    def record_user_turn(self, user_message: str) -> None:
        """Increment the in-memory session turn counter."""
        self.snapshot["session_turn_count"] = int(self.snapshot.get("session_turn_count", 0)) + 1

    def update_snapshot(
        self,
        current_persona: str,
        history: List[Dict[str, str]],
    ) -> List[Dict[str, str]]:
        """Update in-session state. recent_messages are NOT persisted to disk
        — cross-session memory is managed externally by Claude via memory.md."""
        self.snapshot["current_persona"] = current_persona
        self.snapshot["updated_at"] = self._timestamp()
        self.snapshot["recent_messages"] = []

        should_rotate = int(self.snapshot.get("session_turn_count", 0)) >= 20
        if should_rotate:
            self.snapshot["session_turn_count"] = 0

        self._write_json(self.snapshot_path, self.snapshot)
        return history

    def _compress_history(self, history: List[Dict[str, str]]) -> List[Dict[str, str]]:
        recent_messages = [m for m in history if m.get("role") != "system"][-8:]
        compressed = []
        seen = set()
        for message in recent_messages:
            marker = (message.get("role", ""), message.get("content", ""))
            if marker in seen:
                continue
            seen.add(marker)
            compressed.append(message)
        return compressed
