from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class MacroEvent:
    kind: str
    name: str
    timestamp: float
    payload: dict[str, Any]


class MacroRecorder:
    def __init__(self, output_dir: str = "data/macros") -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.events: list[MacroEvent] = []
        self.recording = False
        self._started_at = 0.0

    def start(self) -> None:
        self.events.clear()
        self.recording = True
        self._started_at = time.perf_counter()

    def stop(self, name: str = "macro") -> Path:
        self.recording = False
        path = self.output_dir / f"{self._safe_name(name)}.json"
        path.write_text(
            json.dumps([asdict(event) for event in self.events], indent=2),
            encoding="utf-8",
        )
        return path

    def add_event(self, kind: str, name: str, **payload: Any) -> None:
        if not self.recording:
            return
        self.events.append(
            MacroEvent(
                kind=kind,
                name=name,
                timestamp=time.perf_counter() - self._started_at,
                payload=payload,
            )
        )

    def load(self, path: str | Path) -> list[MacroEvent]:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return [MacroEvent(**item) for item in data]

    def _safe_name(self, value: str) -> str:
        return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in value).strip("_") or "macro"
