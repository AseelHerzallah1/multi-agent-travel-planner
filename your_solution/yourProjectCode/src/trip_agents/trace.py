from __future__ import annotations

from typing import Any


class TraceLog:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self._step = 0

    def add(self, agent: str, action: str, summary: str, round_no: int) -> dict[str, Any]:
        self._step += 1
        event = {
            "step": self._step,
            "agent": agent,
            "action": action,
            "summary": summary,
            "round": round_no,
        }
        self.events.append(event)
        return event

    def as_list(self) -> list[dict[str, Any]]:
        return list(self.events)
