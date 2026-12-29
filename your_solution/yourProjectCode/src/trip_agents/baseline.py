from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .checker import check_output
from .config import DATA_DIR, STAGE1_DIR, llm_model, llm_provider
from .fixtures import World, load_json, load_scenario
from .io_util import write_json
from .llm import LLMError, complete_json

BASELINE_SYSTEM = """You are a single travel-planning agent. You receive one scenario and the full synthetic travel world.
Use ONLY facts and IDs from the supplied JSON. Do not invent hotels, flights, activities, prices, accessibility, or documents.
Return one JSON object that matches the trip_plan format.
Hard rules you must obey:
- 5-day trip, outbound on start_date, return on end_date, services must operate that weekday.
- No Israeli flights/buses on Saturday.
- Every traveler needs exactly one outbound ticket, one return ticket, and one bed every night.
- Room prices are per room per night, not per person. Activity prices are per participant.
- Breakfast is included in the hotel. Other meals count only if scheduled as food activities.
- Add local_transport_pp_per_day * 5 days * travelers, and required document fees.
- Respect max_steps, vegetarian diet, passport rules, ETA for London, group budget, and personal budget caps.
- wishes are soft: if unmet, record tradeoffs.
- If no legal plan exists, return status infeasible with Hebrew violated_constraints, question_for_human, and at least two complete alternatives with relaxes.
Do not wrap the JSON in markdown."""


def fixture_bundle() -> dict[str, Any]:
    return {
        "rules": load_json(DATA_DIR / "rules.json"),
        "transport": load_json(DATA_DIR / "transport.json"),
        "hotels": load_json(DATA_DIR / "hotels.json"),
        "activities": load_json(DATA_DIR / "activities.json"),
            "required_trip_plan_keys": [
                "scenario_id",
                "status",
                "destination",
                "traveler_ids",
                "transport",
                "lodging",
                "days",
                "documents",
                "budget",
                "tradeoffs",
            ],
            "output_example_note": "Use fixture IDs only. Dates and budgets come from the scenario, not the example.",
    }


def run_baseline(scenario_id: str, archive_dir: Path | None = None) -> dict[str, Any]:
    scenario = load_scenario(scenario_id)
    world = World()
    archive_dir = archive_dir or (STAGE1_DIR / "runs" / scenario_id)
    archive_dir.mkdir(parents=True, exist_ok=True)
    user = json.dumps(
        {
            "task": "Produce trip_plan JSON for this scenario.",
            "scenario": scenario,
            "world": fixture_bundle(),
        },
        ensure_ascii=False,
    )
    meta = {
        "scenario_id": scenario_id,
        "provider": llm_provider(),
        "model": llm_model(),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "tools": "none",
        "role": "single-agent-baseline",
    }
    write_json(archive_dir / "input.json", {"scenario": scenario, "world_files": ["rules.json", "transport.json", "hotels.json", "activities.json"]})
    write_json(archive_dir / "meta.json", meta)
    try:
        result = complete_json(BASELINE_SYSTEM, user, agent="single_agent", metadata=meta)
    except LLMError as exc:
        failure = {"ok": False, "error": str(exc), "parseable": False}
        write_json(archive_dir / "error.json", failure)
        return failure
    (archive_dir / "raw_response.txt").write_text(result["raw"], encoding="utf-8")
    write_json(archive_dir / "parsed.json", result["parsed"])
    write_json(archive_dir / "usage.json", {"usage": result["usage"], "latency_sec": result["latency_sec"], "attempt": result["attempt"]})
    parsed = result["parsed"]
    evaluation: dict[str, Any]
    if not isinstance(parsed, dict):
        evaluation = {"parseable": True, "structured_plan": False, "error": "response is not a JSON object"}
    else:
        try:
            evaluation = check_output(world, scenario, parsed)
        except Exception as exc:  # malformed baseline output must be recorded, not crash
            evaluation = {"ok": False, "fails": [f"checker_crash: {exc}"], "warns": []}
        evaluation["parseable"] = True
        evaluation["structured_plan"] = True
    write_json(archive_dir / "evaluation.json", evaluation)
    return {
        "ok": bool(evaluation.get("ok")),
        "scenario_id": scenario_id,
        "archive_dir": str(archive_dir),
        "evaluation": evaluation,
        "parsed": parsed,
        "raw": result["raw"],
        "usage": result["usage"],
        "latency_sec": result["latency_sec"],
        "model": result["model"],
        "provider": result["provider"],
    }
