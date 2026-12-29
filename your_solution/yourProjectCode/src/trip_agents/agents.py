from __future__ import annotations

import json
from typing import Any

from .llm import complete_json
from .prompts import ACCESSIBILITY, BUDGET, ITINERARY, TRANSPORT, TRAVEL_AGENT


def invoke(agent: str, system: str, payload: dict[str, Any]) -> dict[str, Any]:
    user = json.dumps(payload, ensure_ascii=False)
    return complete_json(system, user, agent=agent, metadata={"agent": agent})


def travel_choose_destination(scenario: dict[str, Any], brief: list[dict[str, Any]]) -> dict[str, Any]:
    return invoke(
        "travel_agent",
        TRAVEL_AGENT,
        {
            "task": "choose_destination",
            "scenario": _scenario_view(scenario),
            "destination_brief": brief,
        },
    )


def travel_decide(scenario: dict[str, Any], candidate: dict[str, Any], checks: dict[str, Any], round_no: int) -> dict[str, Any]:
    return invoke(
        "travel_agent",
        TRAVEL_AGENT,
        {
            "task": "review_candidate",
            "round": round_no,
            "scenario_id": scenario["scenario_id"],
            "candidate_summary": candidate,
            "independent_check": {"ok": checks.get("ok"), "fails": checks.get("fails"), "warns": checks.get("warns")},
        },
    )


def transport_propose(scenario: dict[str, Any], options: dict[str, Any], feedback: list[str] | None = None) -> dict[str, Any]:
    return invoke(
        "transport",
        TRANSPORT,
        {"scenario": _scenario_view(scenario), "options": options, "feedback": feedback or []},
    )


def budget_propose(scenario: dict[str, Any], options: list[dict[str, Any]], feedback: list[str] | None = None) -> dict[str, Any]:
    slim = [
        {
            "lodging_option_id": row["lodging_option_id"],
            "lodging": row["lodging"],
            "hotel_ids": row.get("hotel_ids"),
            "quiet": row.get("quiet"),
            "preview_total_with_budget_slate": row["preview_total_with_budget_slate"],
            "preview_per_traveler": row["preview_per_traveler"],
            "hard_ok_ignoring_budget": row["hard_ok_ignoring_budget"],
            "fits_budget_and_caps": row.get("fits_budget_and_caps"),
            "budget_fails": row.get("budget_fails") or [],
        }
        for row in options
    ]
    return invoke(
        "budget",
        BUDGET,
        {
            "scenario": _scenario_view(scenario),
            "group_budget_ils": scenario["group_budget_ils"],
            "options": slim,
            "feedback": feedback or [],
        },
    )


def itinerary_propose(scenario: dict[str, Any], options: dict[str, Any], feedback: list[str] | None = None) -> dict[str, Any]:
    slim_catalog = {
        date: [
            {
                "id": row["id"],
                "category": row["category"],
                "price_pp": row["price_pp"],
                "open": row["open"],
                "close": row["close"],
                "steps": row["steps"],
                "eligible_travelers": row["eligible_travelers"],
            }
            for row in rows
        ]
        for date, rows in options["legal_activities_by_date"].items()
    }
    return invoke(
        "itinerary",
        ITINERARY,
        {
            "scenario": _scenario_view(scenario),
            "named_slates": options["named_slates"],
            "legal_activities_by_date": slim_catalog,
            "feedback": feedback or [],
        },
    )


def accessibility_payload(scenario: dict[str, Any], plan: dict[str, Any], checks: dict[str, Any]) -> dict[str, Any]:
    return {
        "scenario": _scenario_view(scenario),
        "plan": plan,
        "independent_check": {"ok": checks.get("ok"), "fails": checks.get("fails"), "warns": checks.get("warns")},
    }


def accessibility_review(scenario: dict[str, Any], plan: dict[str, Any], checks: dict[str, Any]) -> dict[str, Any]:
    return invoke(
        "accessibility",
        ACCESSIBILITY,
        accessibility_payload(scenario, plan, checks),
    )


def _scenario_view(scenario: dict[str, Any]) -> dict[str, Any]:
    return {
        "scenario_id": scenario["scenario_id"],
        "trip": scenario["trip"],
        "group_budget_ils": scenario["group_budget_ils"],
        "abroad_only": scenario["abroad_only"],
        "destinations_allowed": scenario["destinations_allowed"],
        "travelers": scenario["travelers"],
    }
