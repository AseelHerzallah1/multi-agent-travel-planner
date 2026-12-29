from __future__ import annotations

import copy

from trip_agents.certificate import destination_lower_bound, infeasibility_certificate, search_outcome
from trip_agents.fixtures import World, load_scenario
from trip_agents.options import lodging_options, transport_options
from trip_agents.search import (
    budget_slate,
    preference_slate,
    search_plans,
    select_itinerary,
)

WORLD = World()


def test_s4_london_lower_bound_is_fixture_derived():
    scenario = load_scenario("s4")
    bound = destination_lower_bound(WORLD, scenario, "LON")
    assert bound["complete"]
    assert bound["lower_bound_before_activities"] == 21305
    assert bound["group_budget_ils"] == 17000
    assert bound["exceeds_budget_by"] == 4305
    assert bound["budget_proven_infeasible"]
    assert bound["components"]["activities"] == 0.0
    recomputed = (
        bound["components"]["transport"]
        + bound["components"]["lodging"]
        + bound["components"]["local_transport"]
        + bound["components"]["documents"]
    )
    assert round(recomputed) == 21305


def test_s4_certificate_uses_catalog_blockers_and_london_bound():
    scenario = load_scenario("s4")
    cert = infeasibility_certificate(WORLD, scenario)
    by_dest = {row["destination"]: row for row in cert["destinations"]}
    assert "abroad_only" in by_dest["ETH"]["blockers"]
    assert "passport" in by_dest["ATH"]["blockers"]
    assert by_dest["LON"]["lower_bound_before_activities"] == 21305
    assert cert["proven_infeasible"]
    outcome = search_outcome(cert, feasible_found=0)
    assert outcome["classification"] == "proven_infeasible"
    search = search_plans(WORLD, scenario, relax=[], limit=1)
    assert search["feasible_found"] == 0


def test_unsuccessful_search_is_not_labelled_proven():
    scenario = load_scenario("s1")
    cert = infeasibility_certificate(WORLD, scenario)
    assert not cert["proven_infeasible"]
    outcome = search_outcome(cert, feasible_found=0)
    assert outcome["classification"] == "unsuccessful_bounded_search"
    assert outcome["unsuccessful_bounded_search"]


def _lodging_for(scenario, dest="ETH"):
    t_opts = transport_options(WORLD, scenario, dest)
    outbound = t_opts["outbound"][0]["id"]
    inbound = t_opts["return"][0]["id"]
    rows = lodging_options(WORLD, scenario, dest, outbound, inbound)
    quiet = next(row for row in rows if row.get("quiet") and row.get("fits_budget_and_caps"))
    return outbound, inbound, quiet


def test_ranking_prefers_richer_legal_itinerary_on_generous_budget():
    scenario = load_scenario("s1")
    ids = [t["id"] for t in scenario["travelers"]]
    outbound, inbound, lodging = _lodging_for(scenario)
    chosen = select_itinerary(
        WORLD,
        scenario,
        dest="ETH",
        traveler_ids=ids,
        outbound_id=outbound,
        return_id=inbound,
        lodging=lodging["lodging"],
        specialist_selections=budget_slate(WORLD, scenario, "ETH", ids),
        specialist_slate_id="budget",
    )
    pref_count = len(preference_slate(WORLD, scenario, "ETH", ids))
    chosen_acts = sum(len(day.get("items") or []) for day in chosen["plan"]["days"])
    budget_acts = 3
    assert chosen["check"]["ok"]
    assert chosen_acts > budget_acts
    assert pref_count >= 12
    assert chosen["name"] != "budget"


def test_ranking_adapts_when_budget_cannot_support_full_preference_slate():
    scenario = copy.deepcopy(load_scenario("s1"))
    scenario["group_budget_ils"] = 17000
    ids = [t["id"] for t in scenario["travelers"]]
    outbound, inbound, lodging = _lodging_for(scenario)
    generous = select_itinerary(
        WORLD,
        load_scenario("s1"),
        dest="ETH",
        traveler_ids=ids,
        outbound_id=outbound,
        return_id=inbound,
        lodging=lodging["lodging"],
        specialist_slate_id="preference",
    )
    tight = select_itinerary(
        WORLD,
        scenario,
        dest="ETH",
        traveler_ids=ids,
        outbound_id=outbound,
        return_id=inbound,
        lodging=lodging["lodging"],
        specialist_slate_id="preference",
    )
    generous_acts = sum(len(day.get("items") or []) for day in generous["plan"]["days"])
    tight_acts = sum(len(day.get("items") or []) for day in tight["plan"]["days"])
    assert generous["check"]["ok"]
    assert tight["check"]["ok"]
    assert tight["plan"]["budget"]["total"] <= 17000
    assert tight_acts < generous_acts
    assert tight["plan"]["budget"]["total"] < generous["plan"]["budget"]["total"]
