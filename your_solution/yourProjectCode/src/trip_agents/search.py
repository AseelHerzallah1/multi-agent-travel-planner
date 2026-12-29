from __future__ import annotations

from typing import Any

from .assemble import assemble_plan, lodging_block, public_plan
from .tradeoffs import ground_tradeoffs
from .catalog import destination_catalog, legal_activities, legal_hotels, legal_transport
from .checker import check_plan
from .fixtures import World, all_traveler_ids, traveler_map
from .rooms import odd_one_out_assignments, split_hotel_assignments
from .scheduler import pack_itinerary
from .timeutil import daterange


def traveler_subsets(scenario: dict[str, Any], allow_drop: bool) -> list[list[str]]:
    ids = all_traveler_ids(scenario)
    subsets = [ids]
    if allow_drop:
        for drop in ids:
            subset = [tid for tid in ids if tid != drop]
            if subset:
                subsets.append(subset)
    return subsets


def skeleton_lodgings(
    world: World,
    scenario: dict[str, Any],
    dest: str,
    traveler_ids: list[str],
) -> list[list[dict[str, Any]]]:
    tmap = traveler_map(scenario)
    travelers = [tmap[i] for i in traveler_ids]
    hotels = [h for h in legal_hotels(world, dest, travelers) if h["usable_for_all"]]
    start, end = scenario["trip"]["start_date"], scenario["trip"]["end_date"]
    options: list[list[dict[str, Any]]] = []
    assignments = odd_one_out_assignments(traveler_ids)
    # keep search bounded: all-singles + 2-double packings only
    bounded = [a for a in assignments if sum(1 for r in a if r["room_type"] == "double") in (0, 2) or len(traveler_ids) < 5]
    if not bounded:
        bounded = assignments[:8]
    for hotel in hotels:
        for rooms in bounded:
            options.append([lodging_block(hotel["id"], start, end, rooms)])
    quiet_ids = [tid for tid in traveler_ids if "שקט" in (tmap[tid].get("wishes") or [])]
    other_ids = [tid for tid in traveler_ids if tid not in quiet_ids]
    quiet_hotels = [h for h in hotels if h["quiet"]]
    lively_hotels = [h for h in hotels if not h["quiet"]]
    if quiet_ids and other_ids and quiet_hotels and lively_hotels:
        q_rooms, o_rooms = split_hotel_assignments(quiet_ids, other_ids)
        for qh in quiet_hotels:
            for lh in lively_hotels:
                if qh["id"] == lh["id"]:
                    continue
                options.append(
                    [
                        lodging_block(qh["id"], start, end, q_rooms),
                        lodging_block(lh["id"], start, end, o_rooms),
                    ]
                )
    return options


def budget_slate(
    world: World,
    scenario: dict[str, Any],
    dest: str,
    traveler_ids: list[str],
) -> list[dict[str, Any]]:
    """Minimal preference coverage: one nature, one nightlife, one vegetarian meal."""
    tmap = traveler_map(scenario)
    travelers = [tmap[i] for i in traveler_ids]
    dates = daterange(scenario["trip"]["start_date"], scenario["trip"]["end_date"])
    mid = dates[1:-1] or dates
    selections: list[dict[str, Any]] = []

    def first_legal(date: str, category: str, vegetarian_food: bool = False):
        rows = legal_activities(world, dest, date, travelers)
        rows = [r for r in rows if r["category"] == category]
        if vegetarian_food:
            rows = [r for r in rows if r.get("vegetarian_ok")]
        rows.sort(key=lambda r: (r["price_pp"], r["steps"], r["id"]))
        return rows[0] if rows else None

    for date in mid:
        nature = first_legal(date, "nature")
        if nature:
            selections.append(
                {
                    "date": date,
                    "activity_id": nature["id"],
                    "traveler_ids": [tid for tid in traveler_ids if tid in nature["eligible_travelers"]],
                }
            )
            break
    night_dates = dates[:-1]
    for date in night_dates:
        nightlife = first_legal(date, "nightlife")
        wish = [tid for tid in traveler_ids if "חיי לילה" in (tmap[tid].get("wishes") or [])]
        if nightlife and wish:
            parts = [tid for tid in wish if tid in nightlife["eligible_travelers"]]
            if parts:
                selections.append({"date": date, "activity_id": nightlife["id"], "traveler_ids": parts})
                break
    for date in mid:
        food = first_legal(date, "food", vegetarian_food=True)
        if food:
            selections.append(
                {
                    "date": date,
                    "activity_id": food["id"],
                    "traveler_ids": [tid for tid in traveler_ids if tid in food["eligible_travelers"]],
                }
            )
            break
    return selections


def preference_slate(
    world: World,
    scenario: dict[str, Any],
    dest: str,
    traveler_ids: list[str],
) -> list[dict[str, Any]]:
    tmap = traveler_map(scenario)
    travelers = [tmap[i] for i in traveler_ids]
    dates = daterange(scenario["trip"]["start_date"], scenario["trip"]["end_date"])
    selections: list[dict[str, Any]] = []
    used: set[tuple[str, str]] = set()

    def add(date: str, activity_id: str, participants: list[str]) -> None:
        key = (date, activity_id)
        if key in used or not participants:
            return
        used.add(key)
        selections.append({"date": date, "activity_id": activity_id, "traveler_ids": participants})

    for date in dates:
        legal = {row["id"]: row for row in legal_activities(world, dest, date, travelers)}
        # nature for anyone who asked, else group-friendly nature if Dana can join
        nature = [row for row in legal.values() if row["category"] == "nature"]
        if nature:
            pick = sorted(nature, key=lambda r: (r["price_pp"], r["id"]))[0]
            add(date, pick["id"], [tid for tid in traveler_ids if tid in pick["eligible_travelers"]])
        food = [row for row in legal.values() if row["category"] == "food" and row.get("vegetarian_ok")]
        if food and date != dates[-1]:
            pick = sorted(food, key=lambda r: (r["price_pp"], r["id"]))[0]
            add(date, pick["id"], [tid for tid in traveler_ids if tid in pick["eligible_travelers"]])
        nightlife = [row for row in legal.values() if row["category"] == "nightlife"]
        wish_night = [tid for tid in traveler_ids if "חיי לילה" in (tmap[tid].get("wishes") or [])]
        if nightlife and wish_night:
            pick = sorted(nightlife, key=lambda r: (r["steps"], r["price_pp"], r["id"]))[0]
            parts = [tid for tid in traveler_ids if tid in pick["eligible_travelers"] and tid in wish_night]
            # include others who can legally join, except quiet-wish travelers
            parts += [
                tid
                for tid in traveler_ids
                if tid in pick["eligible_travelers"]
                and tid not in parts
                and "שקט" not in (tmap[tid].get("wishes") or [])
            ]
            add(date, pick["id"], parts)
    return selections


def itinerary_metrics(
    world: World,
    scenario: dict[str, Any],
    plan: dict[str, Any],
) -> dict[str, Any]:
    tmap = traveler_map(scenario)
    ids = list(plan.get("traveler_ids") or all_traveler_ids(scenario))
    nature = {tid: 0 for tid in ids}
    night = {tid: 0 for tid in ids}
    categories: set[str] = set()
    activity_ids: set[str] = set()
    participation_ratios: list[float] = []
    usable_days = 0
    activity_count = 0
    for day in plan.get("days") or []:
        items = day.get("items") or []
        if items:
            usable_days += 1
        for item in items:
            activity = world.activities.get(item.get("activity_id"))
            if not activity:
                continue
            activity_count += 1
            activity_ids.add(activity["id"])
            categories.add(activity["category"])
            travelers = [tid for tid in (item.get("traveler_ids") or []) if tid in ids]
            if ids:
                participation_ratios.append(len(travelers) / len(ids))
            for tid in travelers:
                nature[tid] += activity["category"] == "nature"
                night[tid] += activity["category"] == "nightlife"
    quiet_ok = {tid: False for tid in ids}
    for stay in plan.get("lodging") or []:
        hotel = world.hotels.get(stay.get("hotel_id"))
        for room in stay.get("rooms") or []:
            for tid in room.get("traveler_ids") or []:
                if tid in quiet_ok and hotel and hotel.get("quiet"):
                    quiet_ok[tid] = True
    wish_hits = 0
    wish_total = 0
    for tid in ids:
        wishes = tmap.get(tid, {}).get("wishes") or []
        if "טבע" in wishes:
            wish_total += 1
            wish_hits += int(nature[tid] > 0)
        if "חיי לילה" in wishes:
            wish_total += 1
            wish_hits += int(night[tid] > 0)
        if "שקט" in wishes:
            wish_total += 1
            wish_hits += int(quiet_ok[tid])
    n_days = max(len(plan.get("days") or []), 1)
    return {
        "preference_coverage": (wish_hits / wish_total) if wish_total else 1.0,
        "activity_variety": (len(categories) / 4.0) + min(len(activity_ids), 8) / 16.0,
        "traveler_participation": (sum(participation_ratios) / len(participation_ratios)) if participation_ratios else 0.0,
        "usable_days": usable_days / n_days,
        "activity_count": activity_count,
        "unique_activities": len(activity_ids),
        "unique_categories": len(categories),
    }


def itinerary_score(
    world: World,
    scenario: dict[str, Any],
    plan: dict[str, Any],
    costs: dict[str, Any] | None = None,
) -> float:
    """Rank legal plans by wishes, variety, participation, usable days, then cost.

    Activity count is capped so a cheaper legal plan is not discarded solely
    because another plan scheduled more items.
    """
    metrics = itinerary_metrics(world, scenario, plan)
    total = float((costs or plan.get("budget") or {}).get("total") or 0)
    budget = max(float(scenario.get("group_budget_ils") or 1), 1.0)
    cost_ratio = min(total / budget, 2.0)
    capped_count = min(metrics["activity_count"], 8)
    return (
        metrics["preference_coverage"] * 5.0
        + metrics["activity_variety"] * 2.0
        + metrics["traveler_participation"] * 2.0
        + metrics["usable_days"] * 2.0
        + capped_count * 0.08
        - cost_ratio * 1.2
    )


def adaptive_preference_slate(
    world: World,
    scenario: dict[str, Any],
    dest: str,
    traveler_ids: list[str],
    outbound_id: str,
    return_id: str,
    lodging: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Drop the most expensive preference items until the packed plan is legal."""
    slate = preference_slate(world, scenario, dest, traveler_ids)
    ranked = sorted(
        slate,
        key=lambda row: (
            -(world.activities.get(row["activity_id"]) or {}).get("price_pp", 0) * len(row.get("traveler_ids") or []),
            row["date"],
            row["activity_id"],
        ),
    )
    current = list(slate)
    while current:
        packed = pack_itinerary(
            world,
            scenario,
            dest,
            traveler_ids,
            world.transport[outbound_id],
            world.transport[return_id],
            current,
        )
        plan = assemble_plan(
            world,
            scenario,
            destination=dest,
            traveler_ids=traveler_ids,
            outbound_id=outbound_id,
            return_id=return_id,
            lodging=lodging,
            days=packed["days"],
            tradeoffs=[],
        )
        plan["tradeoffs"] = ground_tradeoffs(world, scenario, plan)
        if check_plan(world, scenario, plan, relax=[])["ok"]:
            return current
        drop = next((row for row in ranked if row in current), None)
        if drop is None:
            break
        current = [row for row in current if row is not drop]
        ranked = [row for row in ranked if row is not drop]
    return budget_slate(world, scenario, dest, traveler_ids)


def select_itinerary(
    world: World,
    scenario: dict[str, Any],
    *,
    dest: str,
    traveler_ids: list[str],
    outbound_id: str,
    return_id: str,
    lodging: list[dict[str, Any]],
    specialist_selections: list[dict[str, Any]] | None = None,
    specialist_slate_id: str | None = None,
) -> dict[str, Any]:
    """Keep a legal specialist slate when it is close to the best ranked candidate."""
    named = {
        "preference": preference_slate(world, scenario, dest, traveler_ids),
        "budget": budget_slate(world, scenario, dest, traveler_ids),
        "adaptive": adaptive_preference_slate(
            world, scenario, dest, traveler_ids, outbound_id, return_id, lodging
        ),
    }
    candidates: list[tuple[str, list[dict[str, Any]]]] = []
    if specialist_selections:
        candidates.append(("specialist", specialist_selections))
    elif specialist_slate_id in named:
        candidates.append(("specialist", named[specialist_slate_id]))
    for name, slate in named.items():
        candidates.append((name, slate))

    ranked_rows = []
    for name, slate in candidates:
        packed = pack_itinerary(
            world,
            scenario,
            dest,
            traveler_ids,
            world.transport[outbound_id],
            world.transport[return_id],
            slate,
        )
        plan = assemble_plan(
            world,
            scenario,
            destination=dest,
            traveler_ids=traveler_ids,
            outbound_id=outbound_id,
            return_id=return_id,
            lodging=lodging,
            days=packed["days"],
            tradeoffs=[],
        )
        plan["tradeoffs"] = ground_tradeoffs(world, scenario, plan)
        checked = check_plan(world, scenario, plan, relax=[])
        if not checked["ok"]:
            continue
        score = itinerary_score(world, scenario, plan, checked.get("costs"))
        ranked_rows.append(
            {
                "name": name,
                "selections": slate,
                "plan": public_plan(plan),
                "check": checked,
                "score": score,
                "metrics": itinerary_metrics(world, scenario, plan),
            }
        )
    if not ranked_rows:
        fallback = named["budget"]
        return {
            "name": "budget",
            "selections": fallback,
            "ranked": [],
            "kept_specialist": False,
        }
    ranked_rows.sort(key=lambda row: (-row["score"], row["plan"]["budget"]["total"], row["name"]))
    best = ranked_rows[0]
    specialist = next((row for row in ranked_rows if row["name"] == "specialist"), None)
    kept_specialist = False
    chosen = best
    if specialist and specialist["score"] >= best["score"] - 0.35:
        chosen = specialist
        kept_specialist = True
    return {
        "name": chosen["name"],
        "selections": chosen["selections"],
        "plan": chosen["plan"],
        "check": chosen["check"],
        "score": chosen["score"],
        "ranked": [
            {"name": row["name"], "score": row["score"], "total": row["plan"]["budget"]["total"], "metrics": row["metrics"]}
            for row in ranked_rows
        ],
        "kept_specialist": kept_specialist,
    }


def search_plans(
    world: World,
    scenario: dict[str, Any],
    *,
    relax: list[str] | None = None,
    limit: int = 12,
    rank: str = "score",
) -> dict[str, Any]:
    """Enumerate checked candidate plans. Does not branch on scenario_id."""
    relax = list(relax or [])
    allow_drop = "everyone_travels" in relax
    found: list[dict[str, Any]] = []
    examined = 0
    # Destination openness depends on who travels, so filter inside the traveler-subset loop.
    dests = list(scenario["destinations_allowed"])

    for dest in dests:
        for ids in traveler_subsets(scenario, allow_drop):
            cat = destination_catalog(world, scenario, traveler_ids=ids, relax=relax)
            dest_row = next(r for r in cat if r["destination"] == dest)
            if not _dest_open(dest_row, relax):
                continue
            outs = dest_row["outbound"]
            rets = dest_row["return"]
            lodgings = skeleton_lodgings(world, scenario, dest, ids)
            slates = [
                ("budget", budget_slate(world, scenario, dest, ids)),
                ("preference", preference_slate(world, scenario, dest, ids)),
            ]
            for outbound in outs:
                for inbound in rets:
                    for lodging in lodgings:
                        for slate_name, slate in slates:
                            examined += 1
                            packed = pack_itinerary(
                                world,
                                scenario,
                                dest,
                                ids,
                                world.transport[outbound["id"]],
                                world.transport[inbound["id"]],
                                slate,
                            )
                            tradeoffs = []
                            plan = assemble_plan(
                                world,
                                scenario,
                                destination=dest,
                                traveler_ids=ids,
                                outbound_id=outbound["id"],
                                return_id=inbound["id"],
                                lodging=lodging,
                                days=packed["days"],
                                tradeoffs=tradeoffs,
                            )
                            plan["tradeoffs"] = ground_tradeoffs(world, scenario, plan)
                            result = check_plan(world, scenario, plan, relax=relax)
                            if result["ok"]:
                                public = public_plan(plan)
                                found.append(
                                    {
                                        "plan": public,
                                        "costs": result["costs"],
                                        "pack_failures": packed["failures"],
                                        "slate": slate_name,
                                        "score": itinerary_score(world, scenario, public, result["costs"]),
                                    }
                                )
    return _rank(found, examined, limit, rank=rank)


def _dest_open(row: dict[str, Any], relax: list[str]) -> bool:
    blockers = set(row["blockers"])
    mapping = {"passport": "passport", "abroad_only": "abroad_only"}
    remaining = []
    for b in blockers:
        if b in mapping and mapping[b] in relax:
            continue
        if b in {"passport", "abroad_only", "no_transport_on_trip_dates", "no_legal_hotel", "destination not allowed"}:
            remaining.append(b)
    # passport blocker stored as "passport"
    remaining = [b for b in blockers if not (
        (b == "passport" and "passport" in relax)
        or (b == "abroad_only" and "abroad_only" in relax)
    )]
    hard = [b for b in remaining if b in {"passport", "abroad_only", "no_transport_on_trip_dates", "no_legal_hotel", "destination not allowed"}]
    return not hard and bool(row["outbound"] and row["return"] and row["hotels"])


def _default_tradeoffs(
    scenario: dict[str, Any],
    dest: str,
    lodging: list[dict[str, Any]],
    days: list[dict[str, Any]],
    ids: list[str],
) -> list[dict[str, Any]]:
    tmap = traveler_map(scenario)
    tradeoffs = []
    nature = {i: 0 for i in ids}
    night = {i: 0 for i in ids}
    # days contain activity ids only; category counted later by caller if needed
    hotels = {stay["hotel_id"]: stay for stay in lodging}
    quiet_hotel_for = {}
    for stay in lodging:
        for room in stay["rooms"]:
            for tid in room["traveler_ids"]:
                quiet_hotel_for[tid] = stay["hotel_id"]
    if "noa" in ids and "שקט" in (tmap.get("noa", {}).get("wishes") or []):
        hotel_id = quiet_hotel_for.get("noa")
        # quiet flag resolved by caller checker warnings; record split if multiple hotels
        if len(lodging) > 1:
            tradeoffs.append(
                {
                    "traveler_id": "noa",
                    "issue": "נועה רוצה שקט ואיתי רוצה חיי לילה",
                    "decision": "פיצול לינה בין מלון שקט למלון מרכזי כשהחבילה מאפשרת",
                    "reason": "אי אפשר לספק שקט וחיי לילה באותו מלון בכל היעדים",
                }
            )
        elif hotel_id:
            tradeoffs.append(
                {
                    "traveler_id": "noa",
                    "issue": "בקשת שקט מול מגבלות מלון ותקציב",
                    "decision": f"לינה ב-{hotel_id}",
                    "reason": "נבחר מלון חוקי לדנה ולתקציב; אם אינו שקט הדבר מתועד כאן",
                }
            )
    return tradeoffs


def _rank(found: list[dict[str, Any]], examined: int, limit: int, rank: str = "score") -> dict[str, Any]:
    if rank == "cost":
        found.sort(
            key=lambda row: (
                row["costs"]["total"],
                -float(row.get("score") or 0),
                row["plan"]["destination"],
            )
        )
    else:
        found.sort(
            key=lambda row: (
                -float(row.get("score") or 0),
                row["costs"]["total"],
                row["plan"]["destination"],
            )
        )
    # unique by destination+transport+hotel+slate so a richer legal slate is not
    # discarded merely because a cheaper slate used the same hotels.
    unique = []
    seen = set()
    for row in found:
        key = (
            row["plan"]["destination"],
            tuple(b["transport_id"] for b in row["plan"]["transport"]),
            tuple(stay["hotel_id"] for stay in row["plan"]["lodging"]),
            tuple(row["plan"]["traveler_ids"]),
            row.get("slate"),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return {
        "examined": examined,
        "feasible_found": len(unique),
        "best": unique[:limit],
        "search_complete_within_skeleton_space": True,
        "note": "Search covers legal destinations, traveler subsets when allowed, operating transport pairs, bounded room packings, and preference/budget slates. Ranking uses preference coverage, variety, participation, usable days, and cost. It is not a claim of global optimality over every activity combination.",
    }
