from __future__ import annotations

from trip_agents.agents import accessibility_payload
from trip_agents.fixtures import World, load_scenario
from trip_agents.options import isolated_accessibility_candidate
from trip_agents import orchestrator


WORLD = World()


def _call(agent: str, parsed: dict) -> dict:
    return {
        "ok": True,
        "agent": agent,
        "attempt": 1,
        "raw": "{}",
        "parsed": parsed,
        "usage": {"measured": False},
        "latency_sec": 0,
        "provider": "mock",
        "model": "mock",
    }


def test_revise_is_not_treated_as_acceptance(monkeypatch):
    decisions = iter(
        [
            {"decision": "revise", "reason": "Need a quieter hotel.", "revise_targets": ["budget"]},
            {"decision": "accept", "reason": "Candidate is legal.", "revise_targets": []},
        ]
    )
    seen_budget_feedback = []

    monkeypatch.setattr(orchestrator, "travel_choose_destination", lambda scenario, brief: _call("travel_agent", {"destination": "ETH", "reason": "ETH is open."}))
    monkeypatch.setattr(
        orchestrator,
        "transport_propose",
        lambda scenario, options, feedback=None: _call("transport", {"outbound_id": options["outbound"][0]["id"], "return_id": options["return"][0]["id"], "reason": "legal pair"}),
    )

    def budget(scenario, options, feedback=None):
        seen_budget_feedback.append(list(feedback or []))
        quiet = next(row for row in options if row.get("quiet") and row.get("fits_budget_and_caps"))
        return _call("budget", {"lodging_option_id": quiet["lodging_option_id"], "reason": "quiet legal hotel"})

    monkeypatch.setattr(orchestrator, "budget_propose", budget)
    monkeypatch.setattr(
        orchestrator,
        "itinerary_propose",
        lambda scenario, options, feedback=None: _call("itinerary", {"slate_id": "preference", "selections": [], "reason": "named preference slate"}),
    )
    monkeypatch.setattr(
        orchestrator,
        "accessibility_review",
        lambda scenario, plan, checks: _call("accessibility", {"action": "approve", "reason": "checker passed", "vetoes": []}),
    )
    monkeypatch.setattr(orchestrator, "travel_decide", lambda scenario, candidate, checks, round_no: _call("travel_agent", next(decisions)))

    result = orchestrator.run_scenario("s1", WORLD)
    assert result["status"] == "feasible"
    rounds = [event["round"] for event in result["trace"]]
    assert rounds == sorted(rounds)
    assert any(event["action"] == "revise" and "targeting budget" in event["summary"] for event in result["trace"])
    assert result["trace"][-1]["agent"] == "travel_agent"
    assert result["trace"][-1]["action"] == "approve"
    assert seen_budget_feedback[0] == []
    assert any("revise_targets" in item or "budget" in item.lower() or "quiet" in item.lower() or "Travel Agent" in item for item in seen_budget_feedback[1])


def test_checker_veto_is_not_attributed_to_accessibility(monkeypatch):
    monkeypatch.setattr(orchestrator, "travel_choose_destination", lambda scenario, brief: _call("travel_agent", {"destination": "ETH", "reason": "ETH is open."}))
    monkeypatch.setattr(
        orchestrator,
        "transport_propose",
        lambda scenario, options, feedback=None: _call("transport", {"outbound_id": options["outbound"][0]["id"], "return_id": options["return"][0]["id"], "reason": "legal pair"}),
    )

    def budget(scenario, options, feedback=None):
        row = next(item for item in options if item.get("quiet") and item.get("fits_budget_and_caps"))
        return _call("budget", {"lodging_option_id": row["lodging_option_id"], "reason": "mock lodging"})

    monkeypatch.setattr(orchestrator, "budget_propose", budget)
    monkeypatch.setattr(
        orchestrator,
        "itinerary_propose",
        lambda scenario, options, feedback=None: _call("itinerary", {"slate_id": "budget", "selections": [], "reason": "budget slate"}),
    )
    real_check = orchestrator.check_plan
    checks = {"n": 0}

    def flaky_check(world, scenario, plan, relax=None, **kwargs):
        result = real_check(world, scenario, plan, relax=relax, **kwargs)
        checks["n"] += 1
        if checks["n"] == 1:
            failed = dict(result)
            failed["ok"] = False
            failed["fails"] = ["steps: dana cannot use H-ETH-3 (24 > 10)"]
            return failed
        return result

    monkeypatch.setattr(orchestrator, "check_plan", flaky_check)
    monkeypatch.setattr(
        orchestrator,
        "accessibility_review",
        lambda scenario, plan, checks: _call("accessibility", {"action": "approve", "reason": "LLM approved anyway", "vetoes": []}),
    )
    monkeypatch.setattr(
        orchestrator,
        "travel_decide",
        lambda scenario, candidate, checks, round_no: _call("travel_agent", {"decision": "accept", "reason": "accept", "revise_targets": []}),
    )

    result = orchestrator.run_scenario("s1", WORLD)
    checker_events = [event for event in result["trace"] if "Deterministic checker rejected" in event["summary"]]
    assert checker_events
    assert all(event["agent"] == "travel_agent" for event in checker_events)
    accessibility_vetoes = [event for event in result["trace"] if event["agent"] == "accessibility" and event["action"] == "veto"]
    assert accessibility_vetoes == []
    assert any(event["agent"] == "accessibility" and event["action"] == "approve" for event in result["trace"])


def test_isolated_accessibility_input_uses_real_plan_and_checker():
    scenario = load_scenario("s2")
    candidate = isolated_accessibility_candidate(WORLD, scenario, "ETH")
    payload = accessibility_payload(scenario, candidate["plan"], candidate["check"])
    assert payload["plan"]["destination"] == "ETH"
    assert payload["plan"]["transport"]
    assert payload["plan"]["lodging"]
    assert "independent_check" in payload
    assert payload["independent_check"]["ok"] is True
    assert payload["independent_check"]["fails"] == []
    assert candidate["check"]["ok"] is True
    assert candidate["plan"]["budget"]["total"] > 0
