from __future__ import annotations

from typing import Any

from .fixtures import World, all_traveler_ids, traveler_map
from .timeutil import nights_between, parse_date


def empty_categories() -> dict[str, float]:
    return {
        "transport": 0.0,
        "lodging": 0.0,
        "activities": 0.0,
        "documents": 0.0,
        "local_transport": 0.0,
    }


def compute_costs(
    world: World,
    scenario: dict[str, Any],
    plan: dict[str, Any],
) -> dict[str, Any]:
    """Recompute group and per-traveler costs from raw fixtures. Never trust claimed totals."""
    dest = plan.get("destination")
    ids = list(plan.get("traveler_ids") or all_traveler_ids(scenario))
    tmap = traveler_map(scenario)
    ids = [i for i in ids if i in tmap]
    per = {i: 0.0 for i in ids}
    cat = empty_categories()
    lodging_shares: list[dict[str, Any]] = []

    if dest not in world.rules["destinations"]:
        return {
            "total": 0.0,
            "by_category": cat,
            "per_traveler": per,
            "lodging_shares": lodging_shares,
        }

    dinfo = world.destination(dest)
    start = scenario["trip"]["start_date"]
    end = scenario["trip"]["end_date"]
    nights = nights_between(start, end)
    ndays = nights + 1

    for booking in plan.get("transport") or []:
        if not isinstance(booking, dict):
            continue
        service = world.transport.get(booking.get("transport_id"))
        if not service:
            continue
        for tid in booking.get("traveler_ids") or []:
            if tid in per:
                per[tid] += service["price_pp"]
                cat["transport"] += service["price_pp"]

    for stay in plan.get("lodging") or []:
        if not isinstance(stay, dict):
            continue
        hotel = world.hotels.get(stay.get("hotel_id"))
        if not hotel:
            continue
        try:
            n = (parse_date(stay["check_out"]) - parse_date(stay["check_in"])).days
        except Exception:
            continue
        if n <= 0:
            continue
        for room in stay.get("rooms") or []:
            if not isinstance(room, dict):
                continue
            rt = room.get("room_type")
            if rt not in hotel["room_price_per_night"]:
                continue
            occ = [i for i in (room.get("traveler_ids") or []) if i in per]
            price = hotel["room_price_per_night"][rt] * n
            cat["lodging"] += price
            share = price / max(len(occ), 1)
            for tid in occ:
                per[tid] += share
            lodging_shares.append(
                {
                    "hotel_id": hotel["id"],
                    "room_type": rt,
                    "traveler_ids": occ,
                    "room_total": price,
                    "share_each": share,
                }
            )

    for day in plan.get("days") or []:
        if not isinstance(day, dict):
            continue
        for item in day.get("items") or []:
            if not isinstance(item, dict):
                continue
            activity = world.activities.get(item.get("activity_id"))
            if not activity:
                continue
            for tid in item.get("traveler_ids") or []:
                if tid in per:
                    per[tid] += activity["price_pp"]
                    cat["activities"] += activity["price_pp"]

    docs_needed = set(dinfo.get("documents") or [])
    charged_docs: set[tuple[str, str]] = set()
    for doc in plan.get("documents") or []:
        doc_id = doc.get("doc_id")
        if doc_id not in world.rules["documents"]:
            continue
        fee = world.rules["documents"][doc_id]["fee_pp_ils"]
        for tid in doc.get("traveler_ids") or []:
            if tid in per and (doc_id, tid) not in charged_docs:
                per[tid] += fee
                cat["documents"] += fee
                charged_docs.add((doc_id, tid))
    # If a required document is missing from the plan, still do not invent a charge here;
    # the checker flags the missing document separately.

    for tid in ids:
        local = dinfo["local_transport_pp_per_day"] * ndays
        per[tid] += local
        cat["local_transport"] += local

    total = sum(cat.values())
    return {
        "total": total,
        "by_category": cat,
        "per_traveler": per,
        "lodging_shares": lodging_shares,
        "nights": nights,
        "required_documents": sorted(docs_needed),
    }


def round_costs(costs: dict[str, Any]) -> dict[str, Any]:
    return {
        "total": round(costs["total"]),
        "by_category": {k: round(v) for k, v in costs["by_category"].items()},
        "per_traveler": {k: round(v) for k, v in costs["per_traveler"].items()},
        "lodging_shares": costs.get("lodging_shares", []),
    }
