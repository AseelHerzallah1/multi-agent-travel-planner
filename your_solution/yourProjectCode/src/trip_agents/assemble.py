from __future__ import annotations

from typing import Any

from .costs import compute_costs, round_costs
from .fixtures import World, all_traveler_ids


def lodging_block(
    hotel_id: str,
    start: str,
    end: str,
    rooms: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "hotel_id": hotel_id,
        "check_in": start,
        "check_out": end,
        "rooms": rooms,
    }


def documents_for(world: World, dest: str, traveler_ids: list[str]) -> list[dict[str, Any]]:
    needed = world.destination(dest).get("documents") or []
    return [{"doc_id": doc_id, "traveler_ids": list(traveler_ids)} for doc_id in needed]


def assemble_plan(
    world: World,
    scenario: dict[str, Any],
    *,
    destination: str,
    traveler_ids: list[str] | None,
    outbound_id: str,
    return_id: str,
    lodging: list[dict[str, Any]],
    days: list[dict[str, Any]],
    tradeoffs: list[dict[str, Any]],
    status: str = "feasible",
) -> dict[str, Any]:
    ids = list(traveler_ids or all_traveler_ids(scenario))
    start = scenario["trip"]["start_date"]
    end = scenario["trip"]["end_date"]
    plan = {
        "scenario_id": scenario["scenario_id"],
        "status": status,
        "destination": destination,
        "traveler_ids": ids,
        "transport": [
            {"transport_id": outbound_id, "date": start, "traveler_ids": ids},
            {"transport_id": return_id, "date": end, "traveler_ids": ids},
        ],
        "lodging": lodging,
        "days": days,
        "documents": documents_for(world, destination, ids),
        "tradeoffs": tradeoffs,
        "budget": {"total": 0, "by_category": {}},
    }
    costs = round_costs(compute_costs(world, scenario, plan))
    plan["budget"] = {"total": costs["total"], "by_category": costs["by_category"]}
    plan["_per_traveler"] = costs["per_traveler"]
    return plan


def public_plan(plan: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in plan.items() if not k.startswith("_")}
