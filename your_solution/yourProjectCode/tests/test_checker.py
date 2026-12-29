from __future__ import annotations

import copy
import json
from pathlib import Path

from trip_agents.checker import check_output, check_plan, check_trace
from trip_agents.config import INSTRUCTIONS_DIR
from trip_agents.costs import compute_costs, round_costs
from trip_agents.fixtures import World, load_json, load_scenario
from trip_agents.search import search_plans
from trip_agents.tradeoffs import ground_tradeoffs

WORLD = World()


def example_plan():
    return load_json(INSTRUCTIONS_DIR / "output-format" / "example_trip_plan.json")


def example_scenario():
    return load_json(INSTRUCTIONS_DIR / "output-format" / "example_scenario.json")


def test_example_plan_passes_independent_checker():
    plan = example_plan()
    # Official example omits some stronger completeness expectations; still must pass hard constraints.
    result = check_plan(WORLD, example_scenario(), plan, require_complete_itinerary_days=False)
    assert result["ok"], result["fails"]
    assert result["costs"]["total"] == 17475


def test_fabricated_activity_id_fails():
    plan = example_plan()
    plan["days"][0]["items"][0]["activity_id"] = "A-ETH-77"
    result = check_plan(WORLD, example_scenario(), plan, require_complete_itinerary_days=False)
    assert not result["ok"]
    assert any("unknown activity" in f or "A-ETH-77" in f for f in result["fails"])


def test_dana_steps_hotel_fails():
    plan = example_plan()
    plan["lodging"][0]["hotel_id"] = "H-ETH-3"
    result = check_plan(WORLD, example_scenario(), plan, require_complete_itinerary_days=False)
    assert not result["ok"]
    assert any("steps" in f for f in result["fails"])


def test_vegetarian_violation_fails():
    plan = example_plan()
    plan["days"][0]["items"][1]["activity_id"] = "A-ETH-05"
    plan["days"][0]["items"][1]["traveler_ids"] = ["itai"]
    result = check_plan(WORLD, example_scenario(), plan, require_complete_itinerary_days=False)
    assert not result["ok"]
    assert any("dietary" in f for f in result["fails"])


def test_wrong_budget_total_fails():
    plan = example_plan()
    plan["budget"]["total"] = 1
    result = check_plan(WORLD, example_scenario(), plan, require_complete_itinerary_days=False)
    assert not result["ok"]
    assert any("budget.total" in f for f in result["fails"])


def test_s2_search_finds_feasible_eilat():
    scenario = load_scenario("s2")
    result = search_plans(WORLD, scenario, relax=[], limit=3)
    assert result["feasible_found"] >= 1
    assert result["best"][0]["plan"]["destination"] == "ETH"


def test_s4_has_no_unrelaxed_feasible_plan():
    scenario = load_scenario("s4")
    result = search_plans(WORLD, scenario, relax=[], limit=3)
    assert result["feasible_found"] == 0
    budget_alt = search_plans(WORLD, scenario, relax=["budget"], limit=3)
    passport_alt = search_plans(WORLD, scenario, relax=["passport"], limit=3)
    abroad_alt = search_plans(WORLD, scenario, relax=["abroad_only"], limit=3)
    drop_alt = search_plans(WORLD, scenario, relax=["everyone_travels"], limit=3)
    assert budget_alt["feasible_found"] >= 1
    assert passport_alt["feasible_found"] >= 1
    assert abroad_alt["feasible_found"] >= 1
    assert drop_alt["feasible_found"] >= 1


def test_trace_requires_two_agents_and_bounded_rounds():
    bad = [{"step": 1, "agent": "solo", "action": "approve", "summary": "x", "round": 4}]
    result = check_trace(bad, "feasible")
    assert not result["ok"]


def test_empty_relax_list_does_not_inherit_plan_labels():
    scenario = load_scenario("s4")
    result = search_plans(WORLD, scenario, relax=["passport"], limit=1)
    assert result["feasible_found"] >= 1
    plan = dict(result["best"][0]["plan"])
    plan["relaxes"] = ["passport"]
    without = check_plan(WORLD, scenario, plan, relax=[])
    assert not without["ok"]
    with_relax = check_plan(WORLD, scenario, plan, relax=["passport"])
    assert with_relax["ok"], with_relax["fails"]


def test_ground_tradeoffs_records_quiet_gap_only_when_true():
    scenario = load_scenario("s2")
    result = search_plans(WORLD, scenario, relax=[], limit=40)
    noisy = next(
        row["plan"]
        for row in result["best"]
        if any(
            stay["hotel_id"] == "H-ETH-2" and "noa" in [tid for room in stay["rooms"] for tid in room["traveler_ids"]]
            for stay in row["plan"]["lodging"]
        )
    )
    tradeoffs = ground_tradeoffs(WORLD, scenario, noisy)
    assert any(t["traveler_id"] == "noa" and "quiet" in t["issue"] for t in tradeoffs)
    quiet = next(
        (
            row["plan"]
            for row in result["best"]
            if any(stay["hotel_id"] == "H-ETH-1" for stay in row["plan"]["lodging"])
        ),
        None,
    )
    if quiet:
        quiet_tradeoffs = ground_tradeoffs(WORLD, scenario, quiet)
        assert not any(t["traveler_id"] == "noa" and "quiet" in t["issue"] for t in quiet_tradeoffs)


def test_infeasible_requires_two_alternatives():
    scenario = load_scenario("s4")
    plan = {
        "scenario_id": "s4",
        "status": "infeasible",
        "violated_constraints": ["אין תוכנית"],
        "question_for_human": "נועה?",
        "alternatives": [],
    }
    result = check_output(WORLD, scenario, plan)
    assert not result["ok"]


def test_feasible_output_rejects_relaxations():
    plan = example_plan()
    plan["status"] = "feasible"
    plan["scenario_id"] = example_scenario()["scenario_id"]
    plan["relaxes"] = ["budget"]
    result = check_output(WORLD, example_scenario(), plan)
    assert not result["ok"]
    assert any("must not declare relaxations" in f for f in result["fails"])


def test_check_plan_does_not_inherit_relaxes_on_ordinary_plans():
    scenario = load_scenario("s4")
    result = search_plans(WORLD, scenario, relax=["budget"], limit=1)
    assert result["feasible_found"] >= 1
    plan = dict(result["best"][0]["plan"])
    plan["relaxes"] = ["budget"]
    inherited = check_plan(WORLD, scenario, plan)
    assert not inherited["ok"]
    assert any("budget" in f for f in inherited["fails"])


def test_by_category_mismatch_fails():
    plan = example_plan()
    plan["budget"]["by_category"]["lodging"] = 1
    result = check_plan(WORLD, example_scenario(), plan, require_complete_itinerary_days=False)
    assert not result["ok"]
    assert any("budget.by_category.lodging" in f for f in result["fails"])


def test_duplicate_traveler_ids_fail():
    plan = example_plan()
    plan["traveler_ids"] = list(plan["traveler_ids"]) + ["noa"]
    result = check_plan(WORLD, example_scenario(), plan, require_complete_itinerary_days=False)
    assert not result["ok"]
    assert any("duplicate traveler IDs" in f for f in result["fails"])


def test_duplicate_itinerary_dates_fail():
    plan = example_plan()
    plan["days"].append(copy.deepcopy(plan["days"][0]))
    result = check_plan(WORLD, example_scenario(), plan, require_complete_itinerary_days=False)
    assert not result["ok"]
    assert any("duplicate itinerary date" in f for f in result["fails"])


def test_missing_required_tradeoff_fails():
    scenario = load_scenario("s1")
    result = search_plans(WORLD, scenario, relax=[], limit=8)
    plan = copy.deepcopy(result["best"][0]["plan"])
    for day in plan["days"]:
        day["items"] = [
            item
            for item in day.get("items") or []
            if WORLD.activities.get(item.get("activity_id"), {}).get("category") != "nature"
        ]
    plan["tradeoffs"] = []
    costs = round_costs(compute_costs(WORLD, scenario, plan))
    plan["budget"] = {"total": costs["total"], "by_category": costs["by_category"]}
    checked = check_plan(WORLD, scenario, plan, relax=[])
    assert not checked["ok"]
    assert any("no tradeoff records it" in f for f in checked["fails"])


def test_trace_rounds_must_be_monotonic():
    trace = [
        {"step": 1, "agent": "travel_agent", "action": "propose", "summary": "start", "round": 2},
        {"step": 2, "agent": "transport", "action": "propose", "summary": "pair", "round": 1},
        {"step": 3, "agent": "travel_agent", "action": "approve", "summary": "done", "round": 1},
    ]
    result = check_trace(trace, "feasible")
    assert not result["ok"]
    assert any("monotonic" in f for f in result["fails"])


def test_trace_final_decision_must_belong_to_travel_agent():
    trace = [
        {"step": 1, "agent": "travel_agent", "action": "propose", "summary": "start", "round": 1},
        {"step": 2, "agent": "accessibility", "action": "approve", "summary": "ok", "round": 1},
    ]
    result = check_trace(trace, "feasible")
    assert not result["ok"]
    assert any("Travel Agent" in f for f in result["fails"])
