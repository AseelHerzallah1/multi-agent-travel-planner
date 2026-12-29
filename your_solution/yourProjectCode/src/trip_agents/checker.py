from __future__ import annotations

import datetime as dt
from typing import Any

from .costs import compute_costs, round_costs
from .fixtures import World, all_traveler_ids, traveler_map
from .timeutil import add_months, dow, daterange, nights_between, parse_date, tmin

RELAX_KEYS = {"budget", "passport", "abroad_only", "everyone_travels"}


def _fail(fails: list[str], message: str) -> None:
    fails.append(message)


def check_plan(
    world: World,
    scenario: dict[str, Any],
    plan: dict[str, Any],
    relax: list[str] | None = None,
    *,
    require_complete_itinerary_days: bool = True,
) -> dict[str, Any]:
    """Independent hard-constraint checker. Recomputes facts from raw fixtures."""
    fails: list[str] = []
    warns: list[str] = []
    # Ordinary checks do not inherit plan.relaxes. Callers that evaluate an
    # alternative must pass the declared relaxation list explicitly.
    relax_set = set(relax or [])
    unknown_relax = relax_set - RELAX_KEYS
    if unknown_relax:
        _fail(fails, f"unknown relax keys: {sorted(unknown_relax)}")

    rules = world.rules
    start_s = scenario["trip"]["start_date"]
    end_s = scenario["trip"]["end_date"]
    start, end = parse_date(start_s), parse_date(end_s)
    nights = nights_between(start_s, end_s)
    trip_dates = daterange(start_s, end_s)
    tmap = traveler_map(scenario)
    roster = all_traveler_ids(scenario)

    dest = plan.get("destination")
    if not isinstance(dest, str) or dest not in rules["destinations"] or dest not in scenario["destinations_allowed"]:
        _fail(fails, f"destination '{dest}' is not an allowed fixture destination")
        return _result(fails, warns, None)
    if not isinstance(plan.get("transport"), list):
        _fail(fails, "transport must be a list")
    if not isinstance(plan.get("lodging"), list):
        _fail(fails, "lodging must be a list")
    if not isinstance(plan.get("days"), list):
        _fail(fails, "days must be a list")

    dinfo = world.destination(dest)
    if scenario.get("abroad_only") and not dinfo["abroad"] and "abroad_only" not in relax_set:
        _fail(fails, "abroad_only: destination must be abroad")

    ids = list(plan.get("traveler_ids") or roster)
    if len(ids) != len(set(ids)):
        dupes = sorted({tid for tid in ids if ids.count(tid) > 1})
        _fail(fails, "duplicate traveler IDs: " + ", ".join(str(tid) for tid in dupes))
    for tid in ids:
        if tid not in tmap:
            _fail(fails, f"unknown traveler '{tid}'")
    ids = [i for i in ids if i in tmap]
    missing = [i for i in roster if i not in ids]
    if missing and "everyone_travels" not in relax_set:
        _fail(fails, "everyone_travels: missing " + ", ".join(missing))
    if not ids:
        _fail(fails, "plan has no travelers")

    # Passports
    for tid in ids:
        exp = parse_date(tmap[tid]["passport_expires"])
        passport_rule = dinfo.get("passport")
        if passport_rule and "passport" not in relax_set:
            if passport_rule["type"] == "schengen":
                need = add_months(end, passport_rule["min_validity_months_after_departure"])
                if exp < need:
                    _fail(
                        fails,
                        f"passport: {tid} expires {exp}, {dest} requires validity through {need}",
                    )
            elif passport_rule["type"] == "valid_through_stay" and exp < end:
                _fail(fails, f"passport: {tid} expires before end of stay")

    # Documents
    docs: dict[str, set[str]] = {}
    for doc in plan.get("documents") or []:
        doc_id = doc.get("doc_id")
        if doc_id not in rules["documents"]:
            _fail(fails, f"unknown document '{doc_id}'")
            continue
        for tid in doc.get("traveler_ids") or []:
            docs.setdefault(doc_id, set()).add(tid)
            if tid not in ids:
                _fail(fails, f"document {doc_id} lists traveler {tid} who is not on the trip")
    for need in dinfo.get("documents") or []:
        lack = [tid for tid in ids if tid not in docs.get(need, set())]
        if lack:
            _fail(fails, f"documents: missing {need} for {', '.join(lack)}")

    # Transport
    arrive: dict[str, int] = {}
    depart: dict[str, int] = {}
    seen: dict[tuple[str, str], list[str]] = {}
    for booking in plan.get("transport") or []:
        if not isinstance(booking, dict):
            _fail(fails, "transport booking is not an object")
            continue
        service = world.transport.get(booking.get("transport_id"))
        if not service:
            _fail(fails, f"unknown transport '{booking.get('transport_id')}'")
            continue
        if service["city"] != dest:
            _fail(fails, f"transport {service['id']} belongs to another destination")
            continue
        try:
            date = parse_date(booking["date"])
        except Exception:
            _fail(fails, f"invalid transport date on {service['id']}")
            continue
        if dow(date) not in service["days"]:
            _fail(fails, f"transport {service['id']} does not operate on {date} ({dow(date)})")
        want = start if service["direction"] == "outbound" else end
        if date != want:
            _fail(fails, f"transport {service['id']} must be on {want}, not {date}")
        for tid in booking.get("traveler_ids") or []:
            if tid not in ids:
                _fail(fails, f"transport {service['id']} lists traveler {tid} who is not on the trip")
                continue
            seen.setdefault((tid, service["direction"]), []).append(service["id"])
            if service["direction"] == "outbound":
                arrive[tid] = tmin(service["arrive"]) + dinfo["transfer_min"]
            else:
                buf = (
                    rules["timing"]["flight_checkin_buffer_min"]
                    if service["mode"] == "flight"
                    else rules["timing"]["bus_buffer_min"]
                )
                depart[tid] = tmin(service["depart"]) - buf - dinfo["transfer_min"]
    for tid in ids:
        for direction in ("outbound", "return"):
            n = len(seen.get((tid, direction), []))
            if n != 1:
                _fail(fails, f"traveler {tid} has {n} {direction} tickets, expected 1")

    # Lodging
    bed: dict[tuple[str, dt.date], list[str]] = {}
    for stay in plan.get("lodging") or []:
        if not isinstance(stay, dict):
            _fail(fails, "lodging stay is not an object")
            continue
        hotel = world.hotels.get(stay.get("hotel_id"))
        if not hotel:
            _fail(fails, f"unknown hotel '{stay.get('hotel_id')}'")
            continue
        if hotel["city"] != dest:
            _fail(fails, f"hotel {hotel['id']} is in another destination")
            continue
        try:
            check_in, check_out = parse_date(stay["check_in"]), parse_date(stay["check_out"])
        except Exception:
            _fail(fails, f"invalid lodging dates for {hotel['id']}")
            continue
        n = (check_out - check_in).days
        if n <= 0:
            _fail(fails, f"check_out must be after check_in for {hotel['id']}")
            continue
        if check_in != start or check_out != end:
            _fail(
                fails,
                f"lodging {hotel['id']} must cover the trip nights {start} to {end}",
            )
        occupied_in_hotel: set[str] = set()
        for room in stay.get("rooms") or []:
            rt = room.get("room_type")
            if rt not in hotel["room_price_per_night"]:
                _fail(fails, f"unknown room type '{rt}' at {hotel['id']}")
                continue
            occ = room.get("traveler_ids") or []
            if len(occ) > rules["room_types"][rt]:
                _fail(fails, f"{rt} room at {hotel['id']} has {len(occ)} occupants")
            if len(occ) == 0:
                _fail(fails, f"empty room at {hotel['id']}")
            for tid in occ:
                if tid not in ids:
                    _fail(fails, f"lodging lists traveler {tid} who is not on the trip")
                    continue
                if tid in occupied_in_hotel:
                    _fail(fails, f"{tid} assigned twice at {hotel['id']}")
                occupied_in_hotel.add(tid)
                if tmap[tid]["max_steps"] is not None and hotel["steps"] > tmap[tid]["max_steps"]:
                    _fail(
                        fails,
                        f"steps: {tid} cannot use {hotel['id']} ({hotel['steps']} > {tmap[tid]['max_steps']})",
                    )
                for k in range(n):
                    bed.setdefault((tid, check_in + dt.timedelta(days=k)), []).append(hotel["id"])
    for tid in ids:
        for k in range(nights):
            day = start + dt.timedelta(days=k)
            count = len(bed.get((tid, day), []))
            if count != 1:
                _fail(fails, f"traveler {tid} has {count} beds on night of {day}, expected 1")

    # Activities
    busy: dict[tuple[str, dt.date], list[tuple[int, int, str]]] = {}
    days_seen: set[str] = set()
    for day in plan.get("days") or []:
        if not isinstance(day, dict):
            _fail(fails, "itinerary day is not an object")
            continue
        try:
            date = parse_date(day["date"])
        except Exception:
            _fail(fails, "invalid itinerary date")
            continue
        iso = date.isoformat()
        if iso in days_seen:
            _fail(fails, f"duplicate itinerary date {iso}")
        days_seen.add(iso)
        if not (start <= date <= end):
            _fail(fails, f"itinerary date {date} is outside the trip")
        if "items" not in day:
            _fail(fails, f"itinerary day {date} missing items")
        for item in day.get("items") or []:
            if not isinstance(item, dict):
                _fail(fails, "itinerary item is not an object")
                continue
            activity = world.activities.get(item.get("activity_id"))
            if not activity:
                _fail(fails, f"unknown activity '{item.get('activity_id')}'")
                continue
            if activity["city"] != dest:
                _fail(fails, f"activity {activity['id']} is in another destination")
                continue
            if dow(date) not in activity["days"]:
                _fail(fails, f"activity {activity['id']} closed on {date}")
                continue
            open_h, close_h = world.hours_for(activity, dow(date))
            try:
                s, e = tmin(item["start"]), tmin(item["end"])
            except Exception:
                _fail(fails, f"invalid hours on {activity['id']}")
                continue
            if s < tmin(open_h) or e > tmin(close_h):
                _fail(
                    fails,
                    f"activity {activity['id']} open {open_h}-{close_h} on {dow(date)}, planned {item['start']}-{item['end']}",
                )
            if e - s < activity["duration_min"]:
                _fail(fails, f"activity {activity['id']} needs at least {activity['duration_min']} minutes")
            travelers = item.get("traveler_ids") or []
            if not travelers:
                _fail(fails, f"activity {activity['id']} has no travelers")
            for tid in travelers:
                if tid not in ids:
                    _fail(fails, f"activity {activity['id']} lists traveler {tid} who is not on the trip")
                    continue
                traveler = tmap[tid]
                if traveler["max_steps"] is not None and activity["steps"] > traveler["max_steps"]:
                    _fail(
                        fails,
                        f"steps: {tid} cannot do {activity['id']} ({activity['steps']} > {traveler['max_steps']})",
                    )
                if (
                    traveler.get("dietary") == "vegetarian"
                    and activity["category"] == "food"
                    and not activity.get("vegetarian_ok")
                ):
                    _fail(fails, f"dietary: {tid} cannot eat at {activity['id']}")
                if date == start and tid in arrive and s < arrive[tid]:
                    _fail(fails, f"timing: {tid} arrives too late for {activity['id']} on {date}")
                if date == end and tid in depart and e > depart[tid]:
                    _fail(fails, f"timing: {tid} must leave before {activity['id']} ends on {date}")
                for bs, be, bid in busy.get((tid, date), []):
                    if s < be and bs < e:
                        _fail(fails, f"overlap: {tid} in {bid} and {activity['id']} on {date}")
                busy.setdefault((tid, date), []).append((s, e, activity["id"]))

    if require_complete_itinerary_days:
        missing_days = [d for d in trip_dates if d not in days_seen]
        if missing_days:
            _fail(fails, "itinerary missing dates: " + ", ".join(missing_days))

    costs = compute_costs(world, scenario, {**plan, "traveler_ids": ids, "destination": dest})
    budget = plan.get("budget")
    if not isinstance(budget, dict):
        _fail(fails, "budget must be an object with total")
        claimed = None
    else:
        claimed = budget.get("total")
    if claimed is None:
        _fail(fails, "budget.total missing")
    else:
        try:
            if abs(float(claimed) - costs["total"]) > 1:
                _fail(fails, f"budget.total {claimed} != recomputed {round(costs['total'])}")
        except (TypeError, ValueError):
            _fail(fails, f"budget.total is not numeric: {claimed}")
        by_category = budget.get("by_category")
        if by_category is not None:
            if not isinstance(by_category, dict):
                _fail(fails, "budget.by_category must be an object when provided")
            else:
                for key, claimed_cat in by_category.items():
                    if key not in costs["by_category"]:
                        _fail(fails, f"budget.by_category has unknown category '{key}'")
                        continue
                    try:
                        if abs(float(claimed_cat) - costs["by_category"][key]) > 1:
                            _fail(
                                fails,
                                f"budget.by_category.{key} {claimed_cat} != recomputed {round(costs['by_category'][key])}",
                            )
                    except (TypeError, ValueError):
                        _fail(fails, f"budget.by_category.{key} is not numeric: {claimed_cat}")

    if costs["total"] > scenario["group_budget_ils"] and "budget" not in relax_set:
        _fail(fails, f"group budget exceeded: {round(costs['total'])} > {scenario['group_budget_ils']}")
    for tid in ids:
        cap = tmap[tid]["personal_budget_ils"]
        if cap is not None and costs["per_traveler"][tid] > cap and "budget" not in relax_set:
            _fail(
                fails,
                f"personal budget: {tid} cost {round(costs['per_traveler'][tid])} > cap {cap}",
            )

    pref_warns, missing_tradeoffs = preference_warnings(world, scenario, plan, ids)
    warns.extend(pref_warns)
    for msg in missing_tradeoffs:
        _fail(fails, msg)
    return _result(fails, warns, costs)


def preference_warnings(
    world: World,
    scenario: dict[str, Any],
    plan: dict[str, Any],
    ids: list[str] | None = None,
) -> tuple[list[str], list[str]]:
    warns: list[str] = []
    missing_tradeoffs: list[str] = []
    tmap = traveler_map(scenario)
    ids = ids or list(plan.get("traveler_ids") or all_traveler_ids(scenario))
    nature = {i: 0 for i in ids}
    night = {i: 0 for i in ids}
    quiet_acts = {i: 0 for i in ids}
    for day in plan.get("days") or []:
        for item in day.get("items") or []:
            activity = world.activities.get(item.get("activity_id"))
            if not activity:
                continue
            for tid in item.get("traveler_ids") or []:
                if tid not in nature:
                    continue
                nature[tid] += activity["category"] == "nature"
                night[tid] += activity["category"] == "nightlife"
                quiet_acts[tid] += bool(activity.get("quiet"))
    raw_tradeoffs = plan.get("tradeoffs") or []
    if not isinstance(raw_tradeoffs, list):
        raw_tradeoffs = []
        missing_tradeoffs.append("tradeoffs is not a list")
    tradeoff_ids = {row.get("traveler_id") for row in raw_tradeoffs if isinstance(row, dict) and row.get("traveler_id")}
    tradeoff_text = " ".join(
        f"{row.get('issue','')} {row.get('decision','')} {row.get('reason','')}"
        for row in raw_tradeoffs
        if isinstance(row, dict)
    )
    for tid in ids:
        wishes = tmap.get(tid, {}).get("wishes") or []
        if "טבע" in wishes and nature[tid] == 0:
            msg = f"wish: {tid} asked for nature and has no nature activity"
            warns.append(msg)
            if tid not in tradeoff_ids and "טבע" not in tradeoff_text and "nature" not in tradeoff_text.lower():
                missing_tradeoffs.append(msg + " and no tradeoff records it")
        if "חיי לילה" in wishes and night[tid] == 0:
            msg = f"wish: {tid} asked for nightlife and has no nightlife activity"
            warns.append(msg)
            if tid not in tradeoff_ids and "חיי לילה" not in tradeoff_text and "nightlife" not in tradeoff_text.lower():
                missing_tradeoffs.append(msg + " and no tradeoff records it")
        if "שקט" in wishes:
            quiet_hotel = False
            for stay in plan.get("lodging") or []:
                hotel = world.hotels.get(stay.get("hotel_id"))
                for room in stay.get("rooms") or []:
                    if hotel and tid in (room.get("traveler_ids") or []) and hotel.get("quiet"):
                        quiet_hotel = True
            if not quiet_hotel:
                msg = f"wish: {tid} asked for quiet lodging"
                warns.append(msg)
                if tid not in tradeoff_ids and "שקט" not in tradeoff_text and "quiet" not in tradeoff_text.lower():
                    missing_tradeoffs.append(msg + " and no tradeoff records it")
    return warns, missing_tradeoffs


def check_output(
    world: World,
    scenario: dict[str, Any],
    plan: dict[str, Any],
) -> dict[str, Any]:
    fails: list[str] = []
    warns: list[str] = []
    if plan.get("scenario_id") != scenario["scenario_id"]:
        fails.append("scenario_id mismatch")
    status = plan.get("status")
    details: dict[str, Any] = {}
    if status == "feasible":
        declared_relax = plan.get("relaxes") or []
        if declared_relax:
            fails.append("feasible plan must not declare relaxations: " + ", ".join(str(x) for x in declared_relax))
        result = check_plan(world, scenario, plan, relax=[])
        fails.extend(result["fails"])
        warns.extend(result["warns"])
        details["feasible"] = result
        if result["fails"]:
            fails.append("declared feasible but independent checker found hard violations")
    elif status == "infeasible":
        if not plan.get("violated_constraints"):
            fails.append("infeasible output missing violated_constraints")
        if not str(plan.get("question_for_human") or "").strip():
            fails.append("infeasible output missing question_for_human")
        alts = plan.get("alternatives") or []
        if len(alts) < 2:
            fails.append(f"need at least 2 alternatives, got {len(alts)}")
        alt_reports = []
        for n, alt in enumerate(alts, 1):
            relax = alt.get("relaxes") or []
            if not relax or not set(relax) <= RELAX_KEYS:
                fails.append(f"alternative {n}: invalid relaxes {relax}")
                continue
            with_relax = check_plan(world, scenario, alt, relax=relax)
            without = check_plan(world, scenario, alt, relax=[])
            alt_reports.append(
                {
                    "index": n,
                    "relaxes": relax,
                    "passes_with_declared_relaxation": not with_relax["fails"],
                    "fails_without_relaxation": bool(without["fails"]),
                    "with_relax": with_relax,
                    "without_relax_fails": without["fails"],
                }
            )
            if with_relax["fails"]:
                fails.extend([f"alternative {n}: {msg}" for msg in with_relax["fails"]])
            if not without["fails"]:
                fails.append(
                    f"alternative {n}: plan is feasible without relaxing {relax}; relaxation label is not justified"
                )
            extra = set(without["fails"])
            # Alternative must not silently relax undeclared hard constraints:
            # every remaining failure without relaxation should correspond to a declared key.
            undeclared = _undeclared_failures(without["fails"], relax)
            if undeclared:
                fails.extend([f"alternative {n}: undeclared remaining violation: {msg}" for msg in undeclared])
        details["alternatives"] = alt_reports
    else:
        fails.append("status must be feasible or infeasible")
    return {"ok": not fails, "fails": fails, "warns": warns, "details": details}


def _undeclared_failures(failures: list[str], relax: list[str]) -> list[str]:
    mapping = {
        "budget": ("budget", "personal budget", "group budget"),
        "passport": ("passport",),
        "abroad_only": ("abroad_only",),
        "everyone_travels": ("everyone_travels",),
    }
    allowed_prefixes = []
    for key in relax:
        allowed_prefixes.extend(mapping.get(key, ()))
    undeclared = []
    for msg in failures:
        if any(msg.startswith(prefix) or prefix in msg for prefix in allowed_prefixes):
            continue
        undeclared.append(msg)
    return undeclared


def check_trace(trace: Any, status: str | None) -> dict[str, Any]:
    fails: list[str] = []
    warns: list[str] = []
    if not isinstance(trace, list) or not trace:
        return {"ok": False, "fails": ["trace empty or not a list"], "warns": warns}
    actions = {"propose", "veto", "revise", "approve", "escalate"}
    agents = set()
    last_step = 0
    last_round = 0
    for n, event in enumerate(trace, 1):
        for key in ("step", "agent", "action", "summary", "round"):
            if key not in event:
                fails.append(f"trace row {n} missing {key}")
        if event.get("action") not in actions:
            fails.append(f"trace row {n} invalid action {event.get('action')}")
        rnd = event.get("round")
        if not isinstance(rnd, int) or rnd < 1 or rnd > 3:
            fails.append(f"trace row {n} round {rnd} outside 1..3")
        elif rnd < last_round:
            fails.append(f"trace row {n} round {rnd} is not monotonic after round {last_round}")
        else:
            last_round = rnd
        step = event.get("step")
        if not isinstance(step, int) or step <= last_step:
            fails.append(f"trace row {n} step {step} is not strictly increasing")
        else:
            last_step = step
        agents.add(event.get("agent"))
        if not str(event.get("summary") or "").strip():
            fails.append(f"trace row {n} empty summary")
    if len(agents) < 2:
        fails.append("trace shows fewer than 2 agents")
    acts = [e.get("action") for e in trace]
    if status == "infeasible" and "escalate" not in acts:
        fails.append("infeasible plan missing escalate")
    if status == "feasible" and "approve" not in acts:
        fails.append("feasible plan missing approve")
    if status == "feasible" and "escalate" in acts:
        warns.append("feasible plan contains escalate")
    last = trace[-1] if isinstance(trace[-1], dict) else {}
    if last.get("agent") != "travel_agent":
        fails.append("final trace decision must belong to the Travel Agent")
    if status == "feasible" and last.get("action") != "approve":
        fails.append("feasible trace must end with a Travel Agent approve")
    if status == "infeasible" and last.get("action") != "escalate":
        fails.append("infeasible trace must end with a Travel Agent escalate")
    return {"ok": not fails, "fails": fails, "warns": warns}


def _result(fails: list[str], warns: list[str], costs: dict[str, Any] | None) -> dict[str, Any]:
    payload = {"ok": not fails, "fails": fails, "warns": warns}
    if costs is not None:
        payload["costs"] = round_costs(costs)
        payload["costs_raw"] = costs
    return payload
