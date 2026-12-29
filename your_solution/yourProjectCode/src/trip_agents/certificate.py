from __future__ import annotations

from typing import Any

from .catalog import destination_report, legal_hotels, legal_transport
from .fixtures import World, all_traveler_ids, traveler_map
from .timeutil import nights_between


def min_room_packing_cost(hotel: dict[str, Any], traveler_count: int, room_capacity: dict[str, int]) -> float | None:
    """Cheapest capacity-feasible room packing for one hotel, per night."""
    if traveler_count <= 0:
        return 0.0
    prices = hotel.get("room_price_per_night") or {}
    single_cap = int(room_capacity.get("single") or 1)
    double_cap = int(room_capacity.get("double") or 2)
    best: float | None = None
    max_doubles = traveler_count // max(double_cap, 1)
    for doubles in range(0, max_doubles + 1):
        remaining = traveler_count - doubles * double_cap
        if remaining < 0:
            continue
        singles = remaining if single_cap == 1 else (remaining + single_cap - 1) // single_cap
        if "double" not in prices and doubles:
            continue
        if "single" not in prices and singles:
            continue
        cost = doubles * float(prices.get("double") or 0) + singles * float(prices.get("single") or 0)
        if best is None or cost < best:
            best = cost
    return best


def destination_lower_bound(
    world: World,
    scenario: dict[str, Any],
    dest: str,
    traveler_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Generic destination-level cost floor from fixtures. Activities are excluded."""
    ids = list(traveler_ids or all_traveler_ids(scenario))
    tmap = traveler_map(scenario)
    travelers = [tmap[i] for i in ids if i in tmap]
    n = len(travelers)
    start = scenario["trip"]["start_date"]
    end = scenario["trip"]["end_date"]
    nights = nights_between(start, end)
    ndays = nights + 1
    dinfo = world.destination(dest)
    report = destination_report(world, scenario, dest, ids, relax=[])

    outbound = legal_transport(world, dest, "outbound", start)
    inbound = legal_transport(world, dest, "return", end)
    min_out = min((row["price_pp"] for row in outbound), default=None)
    min_ret = min((row["price_pp"] for row in inbound), default=None)
    transport = None if min_out is None or min_ret is None else (min_out + min_ret) * n

    hotels = [h for h in legal_hotels(world, dest, travelers) if h["usable_for_all"]]
    lodging_night = None
    lodging_hotel = None
    for hotel in hotels:
        packed = min_room_packing_cost(hotel, n, world.rules["room_types"])
        if packed is None:
            continue
        if lodging_night is None or packed < lodging_night:
            lodging_night = packed
            lodging_hotel = hotel["id"]
    lodging = None if lodging_night is None else lodging_night * nights

    local = float(dinfo["local_transport_pp_per_day"]) * ndays * n
    documents = 0.0
    for doc_id in dinfo.get("documents") or []:
        documents += float(world.rules["documents"][doc_id]["fee_pp_ils"]) * n

    components = {
        "transport": transport,
        "lodging": lodging,
        "local_transport": local,
        "documents": documents,
        "activities": 0.0,
    }
    complete = transport is not None and lodging is not None
    total = None if not complete else transport + lodging + local + documents
    budget = scenario["group_budget_ils"]
    exceeds = None if total is None else total - budget
    return {
        "destination": dest,
        "traveler_ids": ids,
        "nights": nights,
        "days": ndays,
        "components": components,
        "lodging_hotel_id": lodging_hotel,
        "lower_bound_before_activities": None if total is None else round(total),
        "group_budget_ils": budget,
        "exceeds_budget_by": None if exceeds is None else round(max(0, exceeds)),
        "budget_proven_infeasible": bool(total is not None and total > budget),
        "blockers": report["blockers"],
        "passport_issues": report["passport_issues"],
        "complete": complete,
    }


def infeasibility_certificate(world: World, scenario: dict[str, Any]) -> dict[str, Any]:
    """Prove destination-level infeasibility from fixtures, without scenario-id branching."""
    destinations = []
    proven_reasons: list[str] = []
    open_within_bound = []
    for dest in scenario["destinations_allowed"]:
        bound = destination_lower_bound(world, scenario, dest)
        destinations.append(bound)
        hard_blockers = [
            b
            for b in bound["blockers"]
            if b in {"passport", "abroad_only", "no_transport_on_trip_dates", "no_legal_hotel", "destination not allowed"}
        ]
        if hard_blockers:
            proven_reasons.append(f"{dest} blocked by {', '.join(hard_blockers)}")
            continue
        if not bound["complete"]:
            proven_reasons.append(f"{dest} has no complete transport or lodging lower bound")
            continue
        if bound["budget_proven_infeasible"]:
            proven_reasons.append(
                f"{dest} lower bound {bound['lower_bound_before_activities']} exceeds budget "
                f"{bound['group_budget_ils']} by {bound['exceeds_budget_by']}"
            )
            continue
        open_within_bound.append(dest)

    proven = not open_within_bound
    return {
        "proven_infeasible": proven,
        "status": "proven_infeasible" if proven else "not_proven",
        "open_destinations_within_lower_bound": open_within_bound,
        "reasons": proven_reasons,
        "destinations": destinations,
        "note": (
            "A proven certificate uses catalog blockers and fixture-derived lower bounds. "
            "A bounded search that finds no plan is not itself a proof of infeasibility."
        ),
    }


def search_outcome(
    certificate: dict[str, Any],
    feasible_found: int,
) -> dict[str, Any]:
    if feasible_found:
        return {
            "classification": "feasible_plan_found",
            "proven_infeasible": False,
            "unsuccessful_bounded_search": False,
        }
    if certificate.get("proven_infeasible"):
        return {
            "classification": "proven_infeasible",
            "proven_infeasible": True,
            "unsuccessful_bounded_search": False,
        }
    return {
        "classification": "unsuccessful_bounded_search",
        "proven_infeasible": False,
        "unsuccessful_bounded_search": True,
    }
