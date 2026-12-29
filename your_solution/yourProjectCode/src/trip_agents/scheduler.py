from __future__ import annotations

from typing import Any

from .fixtures import World
from .timeutil import dow, daterange, fmt_min, tmin


def arrival_ready(world: World, dest: str, service: dict[str, Any]) -> int:
    return tmin(service["arrive"]) + world.destination(dest)["transfer_min"]


def departure_latest(world: World, dest: str, service: dict[str, Any]) -> int:
    buf = (
        world.rules["timing"]["flight_checkin_buffer_min"]
        if service["mode"] == "flight"
        else world.rules["timing"]["bus_buffer_min"]
    )
    return tmin(service["depart"]) - buf - world.destination(dest)["transfer_min"]


def pack_itinerary(
    world: World,
    scenario: dict[str, Any],
    dest: str,
    traveler_ids: list[str],
    outbound: dict[str, Any],
    inbound: dict[str, Any],
    selections: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assign clock times to a chosen activity slate. Does not invent activities."""
    start = scenario["trip"]["start_date"]
    end = scenario["trip"]["end_date"]
    dates = daterange(start, end)
    days = {date: [] for date in dates}
    busy: dict[tuple[str, str], list[tuple[int, int]]] = {(tid, date): [] for tid in traveler_ids for date in dates}
    arrive = arrival_ready(world, dest, outbound)
    leave = departure_latest(world, dest, inbound)
    failures: list[str] = []
    skipped: list[dict[str, Any]] = []

    ordered = sorted(
        selections,
        key=lambda row: (
            dates.index(row["date"]) if row.get("date") in dates else 99,
            _category_rank(world.activities.get(row.get("activity_id"), {}).get("category")),
            row.get("activity_id") or "",
        ),
    )

    for sel in ordered:
        activity_id = sel.get("activity_id")
        date = sel.get("date")
        participants = [tid for tid in (sel.get("traveler_ids") or []) if tid in traveler_ids]
        activity = world.activities.get(activity_id)
        if not activity or activity["city"] != dest:
            failures.append(f"ungrounded activity {activity_id}")
            continue
        if date not in days:
            failures.append(f"{activity_id} date {date} outside trip")
            continue
        if not participants:
            failures.append(f"{activity_id} has no eligible participants")
            continue
        if dow(date) not in activity["days"]:
            failures.append(f"{activity_id} closed on {date}")
            continue
        open_h, close_h = world.hours_for(activity, dow(date))
        window_start = tmin(open_h)
        window_end = tmin(close_h)
        if date == start:
            window_start = max(window_start, arrive)
        if date == end:
            window_end = min(window_end, leave)
        duration = int(activity["duration_min"])
        slot = _first_slot(window_start, window_end, duration, participants, date, busy)
        if slot is None:
            failures.append(f"no feasible slot for {activity_id} on {date}")
            skipped.append({"activity_id": activity_id, "date": date, "reason": "no feasible slot"})
            continue
        s, e = slot
        item = {
            "activity_id": activity_id,
            "start": fmt_min(s),
            "end": fmt_min(e),
            "traveler_ids": participants,
        }
        days[date].append(item)
        for tid in participants:
            busy[(tid, date)].append((s, e))

    packed_days = []
    for date in dates:
        items = sorted(days[date], key=lambda row: (row["start"], row["activity_id"]))
        packed_days.append({"date": date, "items": items})
    return {"ok": True, "days": packed_days, "failures": failures, "skipped": skipped}


def _category_rank(category: str | None) -> int:
    order = {"nature": 0, "culture": 1, "relax": 2, "food": 3, "nightlife": 4}
    return order.get(category or "", 5)


def _first_slot(
    window_start: int,
    window_end: int,
    duration: int,
    participants: list[str],
    date: str,
    busy: dict[tuple[str, str], list[tuple[int, int]]],
) -> tuple[int, int] | None:
    cursor = window_start
    latest_start = window_end - duration
    while cursor <= latest_start:
        end = cursor + duration
        conflict_until = None
        for tid in participants:
            for bs, be in busy.get((tid, date), []):
                if cursor < be and bs < end:
                    conflict_until = max(conflict_until or 0, be)
        if conflict_until is None:
            return cursor, end
        cursor = max(cursor + 15, conflict_until)
    return None
