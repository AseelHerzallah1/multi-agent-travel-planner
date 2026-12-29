from __future__ import annotations

from trip_agents.alternatives import describe_impact, find_alternatives
from trip_agents.checker import check_plan
from trip_agents.cli import output_pair_ready
from trip_agents.fixtures import World, load_scenario
from trip_agents.search import search_plans

WORLD = World()


def test_budget_alternatives_rank_by_additional_group_and_personal_budget():
    scenario = load_scenario("s4")
    alts = find_alternatives(WORLD, scenario)
    budget_alts = [alt for alt in alts if alt.get("relaxes") == ["budget"]]
    assert budget_alts
    chosen = budget_alts[0]
    checked = check_plan(WORLD, scenario, chosen, relax=["budget"])
    assert checked["ok"], checked["fails"]
    impact = chosen.get("_impact") or describe_impact(WORLD, scenario, chosen, ["budget"], checked)
    assert "extra_group_budget_needed" in impact
    assert "extra_personal_budget_needed" in impact
    assert impact["additional_budget_required"] == (
        impact["extra_group_budget_needed"] + impact["extra_personal_budget_needed"]
    )

    cheaper_pool = search_plans(WORLD, scenario, relax=["budget"], limit=24, rank="cost")
    candidate_impacts = []
    for row in cheaper_pool["best"]:
        plan = dict(row["plan"])
        without = check_plan(WORLD, scenario, plan, relax=[])
        if without["ok"]:
            continue
        with_budget = check_plan(WORLD, scenario, plan, relax=["budget"])
        if not with_budget["ok"]:
            continue
        candidate_impacts.append(describe_impact(WORLD, scenario, plan, ["budget"], with_budget))
    assert candidate_impacts
    best_required = min(item["additional_budget_required"] for item in candidate_impacts)
    assert impact["additional_budget_required"] == best_required
    expensive = max(candidate_impacts, key=lambda item: item["group_total"])
    assert impact["group_total"] <= expensive["group_total"]
    ran_cap = next(t["personal_budget_ils"] for t in scenario["travelers"] if t["id"] == "ran")
    ran_cost = checked["costs"]["per_traveler"]["ran"]
    if ran_cost > ran_cap:
        assert impact["personal_over_cap"]["ran"]["over"] == ran_cost - ran_cap
    else:
        assert "ran" not in impact["personal_over_cap"]


def test_output_pair_is_not_ready_unless_both_checks_pass():
    assert not output_pair_ready(
        {
            "plan": {"status": "feasible"},
            "status": "feasible",
            "check": {"ok": True},
            "trace_check": {"ok": False},
        }
    )
    assert not output_pair_ready(
        {
            "plan": {"status": "feasible"},
            "status": "feasible",
            "check": {"ok": False},
            "trace_check": {"ok": True},
        }
    )
    assert output_pair_ready(
        {
            "plan": {"status": "feasible"},
            "status": "feasible",
            "check": {"ok": True},
            "trace_check": {"ok": True},
        }
    )
