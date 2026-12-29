from __future__ import annotations

from typing import Any

from .assemble import assemble_plan, public_plan
from .checker import check_plan
from .fixtures import World, traveler_map
from .scheduler import pack_itinerary
from .search import preference_slate, search_plans
from .tradeoffs import ground_tradeoffs

RELAX_SETS = [
    ["budget"],
    ["passport"],
    ["abroad_only"],
    ["everyone_travels"],
    ["budget", "passport"],
    ["budget", "abroad_only"],
    ["passport", "everyone_travels"],
    ["abroad_only", "budget"],
]


def build_infeasible_output(
    world: World,
    scenario: dict[str, Any],
    violated: list[str],
    question: str,
) -> dict[str, Any]:
    alternatives = find_alternatives(world, scenario)
    return {
        "scenario_id": scenario["scenario_id"],
        "status": "infeasible",
        "violated_constraints": violated,
        "question_for_human": question,
        "alternatives": alternatives,
    }


def find_alternatives(world: World, scenario: dict[str, Any], limit: int = 4) -> list[dict[str, Any]]:
    ranked: list[dict[str, Any]] = []
    for relax in RELAX_SETS:
        rank = "cost" if "budget" in relax else "score"
        result = search_plans(world, scenario, relax=relax, limit=24, rank=rank)
        for row in result["best"]:
            plan = dict(row["plan"])
            without = check_plan(world, scenario, plan, relax=[])
            if without["ok"]:
                continue
            needed = _needed_relaxations(without["fails"])
            if not needed:
                continue
            with_needed = check_plan(world, scenario, plan, relax=needed)
            if not with_needed["ok"]:
                continue
            plan["relaxes"] = needed
            plan["status"] = "feasible"
            if "budget" not in needed:
                plan = _enrich_itinerary(world, scenario, plan, needed)
            with_needed = check_plan(world, scenario, plan, relax=needed)
            if not with_needed["ok"]:
                continue
            impact = describe_impact(world, scenario, plan, needed, with_needed)
            ranked.append(
                {
                    "plan": plan,
                    "relaxes": needed,
                    "impact": impact,
                    "score": burden_score(needed, impact),
                }
            )
    # unique by relax tuple + destination + travelers
    unique = []
    seen = set()
    ranked.sort(key=lambda row: (row["score"], row["plan"]["budget"]["total"]))
    for row in ranked:
        key = (tuple(row["relaxes"]), row["plan"]["destination"], tuple(row["plan"]["traveler_ids"]))
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    chosen = unique[: max(limit, 2)]
    return [row["plan"] | {"_impact": row["impact"]} for row in chosen]


def _enrich_itinerary(
    world: World,
    scenario: dict[str, Any],
    plan: dict[str, Any],
    relax: list[str],
) -> dict[str, Any]:
    ids = list(plan.get("traveler_ids") or [])
    dest = plan["destination"]
    outbound_id = plan["transport"][0]["transport_id"]
    return_id = plan["transport"][1]["transport_id"]
    slate = preference_slate(world, scenario, dest, ids)
    packed = pack_itinerary(
        world,
        scenario,
        dest,
        ids,
        world.transport[outbound_id],
        world.transport[return_id],
        slate,
    )
    candidate = assemble_plan(
        world,
        scenario,
        destination=dest,
        traveler_ids=ids,
        outbound_id=outbound_id,
        return_id=return_id,
        lodging=plan["lodging"],
        days=packed["days"],
        tradeoffs=[],
    )
    candidate["tradeoffs"] = ground_tradeoffs(world, scenario, candidate)
    candidate["status"] = "feasible"
    candidate["relaxes"] = list(relax)
    checked = check_plan(world, scenario, candidate, relax=relax)
    original_total = (plan.get("budget") or {}).get("total") or 0
    new_total = (checked.get("costs") or {}).get("total") or 0
    # Keep the cheaper checked skeleton when enrichment would inflate a human-facing alternative.
    if checked["ok"] and new_total <= original_total + 1500:
        enriched = public_plan(candidate)
        enriched["relaxes"] = list(relax)
        return enriched
    return plan


def public_alternatives(alternatives: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned = []
    for alt in alternatives:
        item = {k: v for k, v in alt.items() if not k.startswith("_")}
        cleaned.append(item)
    return cleaned


def _needed_relaxations(failures: list[str]) -> list[str]:
    needed = []
    text = " | ".join(failures)
    if "budget" in text or "personal budget" in text or "group budget" in text:
        needed.append("budget")
    if "passport" in text:
        needed.append("passport")
    if "abroad_only" in text:
        needed.append("abroad_only")
    if "everyone_travels" in text:
        needed.append("everyone_travels")
    return needed


def describe_impact(
    world: World,
    scenario: dict[str, Any],
    plan: dict[str, Any],
    relax: list[str],
    checked: dict[str, Any],
) -> dict[str, Any]:
    tmap = traveler_map(scenario)
    costs = checked["costs"]
    extra_group = max(0, costs["total"] - scenario["group_budget_ils"])
    personal_over = {}
    for tid, cost in costs["per_traveler"].items():
        cap = tmap[tid]["personal_budget_ils"]
        if cap is not None and cost > cap:
            personal_over[tid] = {"cost": cost, "cap": cap, "over": cost - cap}
    missing = [tid for tid in tmap if tid not in plan["traveler_ids"]]
    extra_personal = sum(row["over"] for row in personal_over.values())
    return {
        "destination": plan["destination"],
        "traveler_ids": plan["traveler_ids"],
        "group_total": costs["total"],
        "group_budget": scenario["group_budget_ils"],
        "extra_group_budget_needed": extra_group,
        "personal_over_cap": personal_over,
        "extra_personal_budget_needed": extra_personal,
        "additional_budget_required": extra_group + extra_personal,
        "travelers_left_behind": missing,
        "passport_condition": "renew_or_fulfill_document_requirement" if "passport" in relax else None,
        "search_note": "Best-found checked alternative in the bounded skeleton search; global optimality is not claimed.",
    }


def burden_score(relax: list[str], impact: dict[str, Any]) -> tuple:
    # Lower is better: fewer concessions, then the actual extra group and personal budget required.
    extra_group = impact.get("extra_group_budget_needed") or 0
    extra_personal = impact.get("extra_personal_budget_needed") or 0
    return (
        len(relax),
        len(impact.get("travelers_left_behind") or []),
        extra_group + extra_personal,
        extra_group,
        extra_personal,
        0 if "abroad_only" not in relax else 1,
    )


def hebrew_violations(world: World, scenario: dict[str, Any]) -> list[str]:
    from .catalog import destination_catalog
    from .certificate import infeasibility_certificate, search_outcome

    lines = []
    reports = destination_catalog(world, scenario)
    feasible = search_plans(world, scenario, relax=[], limit=1)
    if feasible["feasible_found"]:
        return []
    certificate = infeasibility_certificate(world, scenario)
    outcome = search_outcome(certificate, feasible["feasible_found"])
    for row in reports:
        dest = row["destination"]
        name = world.destination(dest)["name"]
        if "abroad_only" in row["blockers"]:
            lines.append(f"{name} ({dest}) נפסל כי התרחיש דורש יעד בחו\"ל.")
        if row["passport_issues"]:
            issues = "; ".join(row["passport_issues"])
            lines.append(f"{name}: בעיית דרכון לפי כללי החבילה ({issues}).")
    for bound in certificate["destinations"]:
        dest = bound["destination"]
        name = world.destination(dest)["name"]
        hard_blockers = [
            b
            for b in bound["blockers"]
            if b in {"passport", "abroad_only", "no_transport_on_trip_dates", "no_legal_hotel", "destination not allowed"}
        ]
        if hard_blockers:
            continue
        if bound.get("budget_proven_infeasible"):
            lines.append(
                f"{name} ({dest}) חסום בתקציב: רף תחתון {bound['lower_bound_before_activities']} "
                f"לפני פעילויות מול תקציב {bound['group_budget_ils']}, "
                f"חריגה של {bound['exceeds_budget_by']}."
            )
    if outcome["unsuccessful_bounded_search"]:
        lines.append("החיפוש המוגבל לא מצא תוכנית, אך תעודת הרף התחתון לא הוכיחה אי-היתכנות.")
    elif not lines:
        lines.append("לא נמצאה תוכנית שמקיימת את כל האילוצים הקשיחים.")
    out = []
    for line in lines:
        if line not in out:
            out.append(line)
    return out
