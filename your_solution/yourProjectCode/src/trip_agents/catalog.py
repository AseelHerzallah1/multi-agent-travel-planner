from __future__ import annotations

from typing import Any

from .fixtures import World, all_traveler_ids, traveler_map
from .timeutil import add_months, dow, parse_date


def passport_ok(world: World, dest: str, traveler: dict[str, Any], end_date: str) -> tuple[bool, str | None]:
    rule = world.destination(dest).get("passport")
    if not rule:
        return True, None
    exp = parse_date(traveler["passport_expires"])
    end = parse_date(end_date)
    if rule["type"] == "schengen":
        need = add_months(end, rule["min_validity_months_after_departure"])
        if exp < need:
            return False, f"{traveler['id']} passport expires {exp}, needs {need}"
    elif rule["type"] == "valid_through_stay" and exp < end:
        return False, f"{traveler['id']} passport expires before stay ends"
    return True, None


def destination_report(
    world: World,
    scenario: dict[str, Any],
    dest: str,
    traveler_ids: list[str] | None = None,
    relax: list[str] | None = None,
) -> dict[str, Any]:
    relax_set = set(relax or [])
    ids = traveler_ids or all_traveler_ids(scenario)
    tmap = traveler_map(scenario)
    info = world.destination(dest)
    blockers: list[str] = []
    if dest not in scenario["destinations_allowed"]:
        blockers.append("destination not allowed")
    if scenario.get("abroad_only") and not info["abroad"] and "abroad_only" not in relax_set:
        blockers.append("abroad_only")
    passport_issues = []
    if "passport" not in relax_set:
        for tid in ids:
            ok, reason = passport_ok(world, dest, tmap[tid], scenario["trip"]["end_date"])
            if not ok:
                passport_issues.append(reason)
                blockers.append("passport")
    start, end = scenario["trip"]["start_date"], scenario["trip"]["end_date"]
    outbound = legal_transport(world, dest, "outbound", start)
    inbound = legal_transport(world, dest, "return", end)
    if not outbound or not inbound:
        blockers.append("no_transport_on_trip_dates")
    hotels = legal_hotels(world, dest, [tmap[i] for i in ids])
    dana_hotels = [h for h in hotels if all(_hotel_ok_for(h, tmap[i]) for i in ids if tmap[i].get("max_steps") is not None)]
    if not hotels:
        blockers.append("no_legal_hotel")
    return {
        "destination": dest,
        "abroad": info["abroad"],
        "blockers": sorted(set(blockers)),
        "passport_issues": passport_issues,
        "outbound": outbound,
        "return": inbound,
        "hotels": hotels,
        "step_safe_hotels": dana_hotels,
        "feasible_hard": not blockers,
    }


def _hotel_ok_for(hotel: dict[str, Any], traveler: dict[str, Any]) -> bool:
    limit = traveler.get("max_steps")
    return limit is None or hotel["steps"] <= limit


def legal_transport(world: World, dest: str, direction: str, date: str) -> list[dict[str, Any]]:
    day = dow(date)
    rows = []
    for service in world.transport_list:
        if service["city"] == dest and service["direction"] == direction and day in service["days"]:
            rows.append(
                {
                    "id": service["id"],
                    "mode": service["mode"],
                    "depart": service["depart"],
                    "arrive": service["arrive"],
                    "price_pp": service["price_pp"],
                    "days": service["days"],
                    "name": service["name"],
                }
            )
    return rows


def legal_hotels(world: World, dest: str, travelers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for hotel in world.hotels_list:
        if hotel["city"] != dest:
            continue
        blocked = [t["id"] for t in travelers if not _hotel_ok_for(hotel, t)]
        rows.append(
            {
                "id": hotel["id"],
                "name": hotel["name"],
                "steps": hotel["steps"],
                "quiet": hotel["quiet"],
                "elevator": hotel["elevator"],
                "room_price_per_night": hotel["room_price_per_night"],
                "blocked_travelers": blocked,
                "usable_for_all": not blocked,
            }
        )
    return rows


def activity_legal_for(
    world: World,
    activity: dict[str, Any],
    traveler: dict[str, Any],
    date: str,
) -> bool:
    if dow(date) not in activity["days"]:
        return False
    if traveler.get("max_steps") is not None and activity["steps"] > traveler["max_steps"]:
        return False
    if (
        traveler.get("dietary") == "vegetarian"
        and activity["category"] == "food"
        and not activity.get("vegetarian_ok")
    ):
        return False
    return True


def legal_activities(
    world: World,
    dest: str,
    date: str,
    travelers: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows = []
    for activity in world.activities_list:
        if activity["city"] != dest:
            continue
        eligible = [t["id"] for t in travelers if activity_legal_for(world, activity, t, date)]
        if not eligible:
            continue
        open_h, close_h = world.hours_for(activity, dow(date))
        rows.append(
            {
                "id": activity["id"],
                "name": activity["name"],
                "category": activity["category"],
                "price_pp": activity["price_pp"],
                "duration_min": activity["duration_min"],
                "open": open_h,
                "close": close_h,
                "steps": activity["steps"],
                "quiet": activity.get("quiet"),
                "vegetarian_ok": activity.get("vegetarian_ok"),
                "eligible_travelers": eligible,
            }
        )
    return rows


def destination_catalog(
    world: World,
    scenario: dict[str, Any],
    traveler_ids: list[str] | None = None,
    relax: list[str] | None = None,
) -> list[dict[str, Any]]:
    return [
        destination_report(world, scenario, dest, traveler_ids, relax)
        for dest in scenario["destinations_allowed"]
    ]
