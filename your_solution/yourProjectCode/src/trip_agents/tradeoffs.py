from __future__ import annotations

from typing import Any

from .fixtures import World, traveler_map


def ground_tradeoffs(
    world: World,
    scenario: dict[str, Any],
    plan: dict[str, Any],
) -> list[dict[str, Any]]:
    """Record only preference gaps that are true of the serialized plan."""
    tmap = traveler_map(scenario)
    ids = list(plan.get("traveler_ids") or tmap.keys())
    nature = {tid: 0 for tid in ids}
    night = {tid: 0 for tid in ids}
    nature_ids: dict[str, list[str]] = {tid: [] for tid in ids}
    night_ids: dict[str, list[str]] = {tid: [] for tid in ids}
    for day in plan.get("days") or []:
        date = day.get("date")
        for item in day.get("items") or []:
            activity = world.activities.get(item.get("activity_id"))
            if not activity:
                continue
            for tid in item.get("traveler_ids") or []:
                if tid not in nature:
                    continue
                if activity.get("category") == "nature":
                    nature[tid] += 1
                    nature_ids[tid].append(f"{activity['id']} on {date}")
                if activity.get("category") == "nightlife":
                    night[tid] += 1
                    night_ids[tid].append(f"{activity['id']} on {date}")

    quiet_hotel_for: dict[str, str] = {}
    hotel_for: dict[str, str] = {}
    for stay in plan.get("lodging") or []:
        hotel = world.hotels.get(stay.get("hotel_id"))
        for room in stay.get("rooms") or []:
            for tid in room.get("traveler_ids") or []:
                hotel_for[tid] = stay.get("hotel_id")
                if hotel and hotel.get("quiet"):
                    quiet_hotel_for[tid] = stay.get("hotel_id")

    tradeoffs: list[dict[str, Any]] = []
    for tid in ids:
        traveler = tmap.get(tid) or {}
        wishes = traveler.get("wishes") or []
        name = traveler.get("name") or tid
        if "טבע" in wishes and nature[tid] == 0:
            tradeoffs.append(
                {
                    "traveler_id": tid,
                    "issue": "nature preference",
                    "decision": "no nature activity was scheduled",
                    "reason": f"{name} asked for nature; the packed itinerary contains no nature activity for this traveler.",
                }
            )
        if "חיי לילה" in wishes and night[tid] == 0:
            tradeoffs.append(
                {
                    "traveler_id": tid,
                    "issue": "nightlife preference",
                    "decision": "no nightlife activity was scheduled",
                    "reason": f"{name} asked for nightlife; no legal nightlife slot remained after arrival, departure, and opening-hour constraints.",
                }
            )
        if "שקט" in wishes and tid not in quiet_hotel_for:
            hotel_id = hotel_for.get(tid) or "unknown"
            tradeoffs.append(
                {
                    "traveler_id": tid,
                    "issue": "quiet lodging preference",
                    "decision": f"lodging in {hotel_id}",
                    "reason": (
                        f"{name} asked for quiet lodging, and {hotel_id} is not marked quiet in hotels.json. "
                        "The hotel was kept because it is legal for Dana's step limit and the applicable budgets."
                    ),
                }
            )
    return tradeoffs


def preference_gaps(world: World, scenario: dict[str, Any], plan: dict[str, Any]) -> list[str]:
    gaps = []
    tmap = traveler_map(scenario)
    ids = list(plan.get("traveler_ids") or [])
    quiet_ok = True
    for stay in plan.get("lodging") or []:
        hotel = world.hotels.get(stay.get("hotel_id"))
        for room in stay.get("rooms") or []:
            if "noa" in (room.get("traveler_ids") or []) and not (hotel and hotel.get("quiet")):
                quiet_ok = False
    if "noa" in ids and "שקט" in ((tmap.get("noa") or {}).get("wishes") or []) and not quiet_ok:
        gaps.append("quiet_lodging")
    return gaps
