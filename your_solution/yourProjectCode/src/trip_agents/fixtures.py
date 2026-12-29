from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import DATA_DIR, SCENARIOS_DIR


def load_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


class World:
    def __init__(self, data_dir: Path | None = None) -> None:
        data_dir = data_dir or DATA_DIR
        self.data_dir = data_dir
        self.rules: dict[str, Any] = load_json(data_dir / "rules.json")
        self.transport_list: list[dict[str, Any]] = load_json(data_dir / "transport.json")
        self.hotels_list: list[dict[str, Any]] = load_json(data_dir / "hotels.json")
        self.activities_list: list[dict[str, Any]] = load_json(data_dir / "activities.json")
        self.transport = {row["id"]: row for row in self.transport_list}
        self.hotels = {row["id"]: row for row in self.hotels_list}
        self.activities = {row["id"]: row for row in self.activities_list}

    def destination(self, dest: str) -> dict[str, Any]:
        return self.rules["destinations"][dest]

    def hours_for(self, activity: dict[str, Any], day: str) -> tuple[str, str]:
        override = (activity.get("hours_override") or {}).get(day)
        if override:
            return override[0], override[1]
        return activity["open"], activity["close"]


@lru_cache(maxsize=1)
def default_world() -> World:
    return World()


def load_scenario(scenario_id: str, scenarios_dir: Path | None = None) -> dict[str, Any]:
    scenarios_dir = scenarios_dir or SCENARIOS_DIR
    path = scenarios_dir / f"{scenario_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Unknown scenario: {scenario_id}")
    return load_json(path)


def list_scenario_ids(scenarios_dir: Path | None = None) -> list[str]:
    scenarios_dir = scenarios_dir or SCENARIOS_DIR
    ids = []
    for path in sorted(scenarios_dir.glob("s*.json")):
        ids.append(load_json(path)["scenario_id"])
    return ids


def traveler_map(scenario: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in scenario["travelers"]}


def all_traveler_ids(scenario: dict[str, Any]) -> list[str]:
    return [row["id"] for row in scenario["travelers"]]
