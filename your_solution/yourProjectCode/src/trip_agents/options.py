from __future__ import annotations

from typing import Any

from .assemble import assemble_plan, public_plan
from .catalog import destination_catalog, legal_activities
from .checker import check_plan
from .fixtures import World, all_traveler_ids, traveler_map
from .scheduler import pack_itinerary
from .search import budget_slate, preference_slate, select_itinerary, skeleton_lodgings
from .timeutil import daterange
from .tradeoffs import ground_tradeoffs


def destination_brief(world: World, scenario: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for report in destination_catalog(world, scenario):
        rows.append(
            {
                "destination": report["destination"],
                "name": world.destination(report["destination"])["name"],
                "abroad": report["abroad"],
                "blockers": report["blockers"],
                "passport_issues": report["passport_issues"],
                "outbound_ids": [x["id"] for x in report["outbound"]],
                "return_ids": [x["id"] for x in report["return"]],
                "legal_hotels": [h["id"] for h in report["hotels"] if h["usable_for_all"]],
            }
        )
    return rows


def transport_options(world: World, scenario: dict[str, Any], dest: str) -> dict[str, Any]:
    report = next(r for r in destination_catalog(world, scenario) if r["destination"] == dest)
    return {"destination": dest, "outbound": report["outbound"], "return": report["return"]}


def lodging_options(
    world: World,
    scenario: dict[str, Any],
    dest: str,
    outbound_id: str,
    return_id: str,
    traveler_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    ids = traveler_ids or all_traveler_ids(scenario)
    lodgings = skeleton_lodgings(world, scenario, dest, ids)
    slate = budget_slate(world, scenario, dest, ids)
    packed = pack_itinerary(
        world,
        scenario,
        dest,
        ids,
        world.transport[outbound_id],
        world.transport[return_id],
        slate,
    )
    options = []
    for idx, lodging in enumerate(lodgings, 1):
        plan = assemble_plan(
            world,
            scenario,
            destination=dest,
            traveler_ids=ids,
            outbound_id=outbound_id,
            return_id=return_id,
            lodging=lodging,
            days=packed["days"],
            tradeoffs=[],
        )
        checked = check_plan(world, scenario, plan, relax=["budget"])
        full = check_plan(world, scenario, plan, relax=[])
        costs = checked.get("costs") or {}
        hotel_ids = [stay["hotel_id"] for stay in lodging]
        quiet = all((world.hotels.get(hid) or {}).get("quiet") for hid in hotel_ids) if hotel_ids else False
        options.append(
            {
                "lodging_option_id": f"L{idx}",
                "lodging": lodging,
                "hotel_ids": hotel_ids,
                "quiet": quiet,
                "preview_total_with_budget_slate": (costs or {}).get("total"),
                "preview_per_traveler": (costs or {}).get("per_traveler"),
                "hard_ok_ignoring_budget": checked["ok"],
                "fits_budget_and_caps": full["ok"],
                "preview_fails": [f for f in checked["fails"] if "budget" not in f],
                "budget_fails": [f for f in full["fails"] if "budget" in f],
            }
        )
    return options


def itinerary_options(world: World, scenario: dict[str, Any], dest: str, traveler_ids: list[str]) -> dict[str, Any]:
    tmap = traveler_map(scenario)
    travelers = [tmap[i] for i in traveler_ids]
    catalog = {}
    for date in daterange(scenario["trip"]["start_date"], scenario["trip"]["end_date"]):
        catalog[date] = legal_activities(world, dest, date, travelers)
    return {
        "named_slates": {
            "budget": budget_slate(world, scenario, dest, traveler_ids),
            "preference": preference_slate(world, scenario, dest, traveler_ids),
        },
        "legal_activities_by_date": catalog,
    }


def materialize_candidate(
    world: World,
    scenario: dict[str, Any],
    *,
    dest: str,
    outbound_id: str,
    return_id: str,
    lodging: list[dict[str, Any]],
    selections: list[dict[str, Any]],
    tradeoffs: list[dict[str, Any]],
    traveler_ids: list[str] | None = None,
) -> dict[str, Any]:
    ids = traveler_ids or all_traveler_ids(scenario)
    packed = pack_itinerary(
        world,
        scenario,
        dest,
        ids,
        world.transport[outbound_id],
        world.transport[return_id],
        selections,
    )
    plan = assemble_plan(
        world,
        scenario,
        destination=dest,
        traveler_ids=ids,
        outbound_id=outbound_id,
        return_id=return_id,
        lodging=lodging,
        days=packed["days"],
        tradeoffs=tradeoffs,
    )
    checked = check_plan(world, scenario, public_plan(plan), relax=[])
    return {"plan": plan, "packed": packed, "check": checked}


def isolated_accessibility_candidate(
    world: World,
    scenario: dict[str, Any],
    dest: str,
) -> dict[str, Any]:
    """Build a real candidate plan and run the independent checker for isolated review."""
    ids = all_traveler_ids(scenario)
    t_opts = transport_options(world, scenario, dest)
    if not t_opts["outbound"] or not t_opts["return"]:
        plan = {
            "scenario_id": scenario["scenario_id"],
            "status": "feasible",
            "destination": dest,
            "traveler_ids": ids,
            "transport": [],
            "lodging": [],
            "days": [],
            "documents": [],
            "tradeoffs": [],
            "budget": {"total": 0, "by_category": {}},
        }
        checked = check_plan(world, scenario, plan, relax=[])
        return {"plan": plan, "check": checked, "destination": dest}
    outbound_id = t_opts["outbound"][0]["id"]
    return_id = t_opts["return"][0]["id"]
    lodgings = lodging_options(world, scenario, dest, outbound_id, return_id)
    lodging_row = next((row for row in lodgings if row.get("quiet") and row.get("fits_budget_and_caps")), None)
    if lodging_row is None:
        lodging_row = next((row for row in lodgings if row.get("fits_budget_and_caps")), None)
    if lodging_row is None:
        lodging_row = next((row for row in lodgings if row.get("hard_ok_ignoring_budget")), lodgings[0] if lodgings else None)
    if lodging_row is None:
        plan = {
            "scenario_id": scenario["scenario_id"],
            "status": "feasible",
            "destination": dest,
            "traveler_ids": ids,
            "transport": [
                {"transport_id": outbound_id, "date": scenario["trip"]["start_date"], "traveler_ids": ids},
                {"transport_id": return_id, "date": scenario["trip"]["end_date"], "traveler_ids": ids},
            ],
            "lodging": [],
            "days": [],
            "documents": [],
            "tradeoffs": [],
            "budget": {"total": 0, "by_category": {}},
        }
        checked = check_plan(world, scenario, plan, relax=[])
        return {"plan": plan, "check": checked, "destination": dest}
    chosen = select_itinerary(
        world,
        scenario,
        dest=dest,
        traveler_ids=ids,
        outbound_id=outbound_id,
        return_id=return_id,
        lodging=lodging_row["lodging"],
        specialist_slate_id="preference",
    )
    selections = chosen["selections"]
    built = materialize_candidate(
        world,
        scenario,
        dest=dest,
        outbound_id=outbound_id,
        return_id=return_id,
        lodging=lodging_row["lodging"],
        selections=selections,
        tradeoffs=[],
        traveler_ids=ids,
    )
    plan = public_plan(built["plan"])
    plan["tradeoffs"] = ground_tradeoffs(world, scenario, plan)
    checked = check_plan(world, scenario, plan, relax=[])
    return {
        "plan": plan,
        "check": checked,
        "destination": dest,
        "outbound_id": outbound_id,
        "return_id": return_id,
        "lodging_option_id": lodging_row["lodging_option_id"],
        "itinerary_selection": chosen["name"],
    }
