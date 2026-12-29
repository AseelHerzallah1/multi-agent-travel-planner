from __future__ import annotations

from typing import Any

from .catalog import destination_report, legal_hotels, legal_transport
from .fixtures import World, all_traveler_ids, traveler_map
from .timeutil import nights_between


def min_room_packing_cost(hotel: dict[str, Any], traveler_count: int, room_capacity: dict[str, int]) -> float | None:
    """Cheapest room packing for one hotel, allowing partial occupancy."""
    if traveler_count <= 0:
        return 0.0
    prices = hotel.get("room_price_per_night") or {}
    single_cap = int(room_capacity.get("single") or 1)
    double_cap = int(room_capacity.get("double") or 2)
    best: float | None = None
    max_doubles = traveler_count if "double" in prices else 0
    max_singles = traveler_count if "single" in prices else 0
    for doubles in range(0, max_doubles + 1):
        for singles in range(0, max_singles + 1):
            if doubles == 0 and singles == 0:
                continue
            if doubles * double_cap + singles * single_cap < traveler_count:
                continue
            cost = doubles * float(prices.get("double") or 0) + singles * float(prices.get("single") or 0)
            if best is None or cost < best:
                best = cost
    return best


def min_lodging_night_cost(
    world: World,
    dest: str,
    travelers: list[dict[str, Any]],
) -> tuple[float | None, str | None]:
    """Minimum nightly lodging, allowing hotel splits and partial room occupancy."""
    from itertools import product

    hotels = legal_hotels(world, dest, travelers)
    eligible: list[list[dict[str, Any]]] = []
    for traveler in travelers:
        options = [hotel for hotel in hotels if traveler["id"] not in hotel["blocked_travelers"]]
        if not options:
            return None, None
        eligible.append(options)
    best: float | None = None
    best_label: str | None = None
    for assignment in product(*eligible):
        groups: dict[str, dict[str, Any]] = {}
        for traveler, hotel in zip(travelers, assignment):
            row = groups.setdefault(hotel["id"], {"hotel": hotel, "count": 0})
            row["count"] += 1
        cost = 0.0
        feasible = True
        for row in groups.values():
            packed = min_room_packing_cost(row["hotel"], row["count"], world.rules["room_types"])
            if packed is None:
                feasible = False
                break
            cost += packed
        if not feasible:
            continue
        if best is None or cost < best:
            best = cost
            best_label = "+".join(sorted(groups))
    return best, best_label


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

    lodging_night, lodging_hotel = min_lodging_night_cost(world, dest, travelers)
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
    unproven = []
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
            # A missing transport/lodging bound is not proof of infeasibility.
            unproven.append(dest)
            continue
        if bound["budget_proven_infeasible"]:
            proven_reasons.append(
                f"{dest} lower bound {bound['lower_bound_before_activities']} exceeds budget "
                f"{bound['group_budget_ils']} by {bound['exceeds_budget_by']}"
            )
            continue
        open_within_bound.append(dest)

    proven = not open_within_bound and not unproven
    return {
        "proven_infeasible": proven,
        "status": "proven_infeasible" if proven else "not_proven",
        "open_destinations_within_lower_bound": open_within_bound,
        "unproven_destinations": unproven,
        "reasons": proven_reasons,
        "destinations": destinations,
        "note": (
            "A proven certificate uses catalog blockers and fixture-derived lower bounds. "
            "A bounded search that finds no plan is not itself a proof of infeasibility. "
            "A missing lower bound is also not proof."
        ),
    }


def proven_impossible_destinations(certificate: dict[str, Any]) -> list[str]:
    impossible = []
    for bound in certificate.get("destinations") or []:
        hard_blockers = [
            b
            for b in bound.get("blockers") or []
            if b in {"passport", "abroad_only", "no_transport_on_trip_dates", "no_legal_hotel", "destination not allowed"}
        ]
        if hard_blockers or bound.get("budget_proven_infeasible"):
            impossible.append(bound["destination"])
    return impossible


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
