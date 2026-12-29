from __future__ import annotations

from typing import Any

from .agents import (
    accessibility_review,
    budget_propose,
    itinerary_propose,
    transport_propose,
    travel_choose_destination,
    travel_decide,
)
from .alternatives import (
    build_infeasible_output,
    find_alternatives,
    hebrew_violations,
    public_alternatives,
)
from .assemble import public_plan
from .checker import check_output, check_plan, check_trace
from .fixtures import World, load_scenario
from .llm import LLMError
from .options import (
    destination_brief,
    itinerary_options,
    lodging_options,
    materialize_candidate,
    transport_options,
)
from .search import budget_slate, preference_slate, search_plans
from .trace import TraceLog
from .tradeoffs import ground_tradeoffs, preference_gaps


MAX_ROUNDS = 3


def run_scenario(scenario_id: str, world: World | None = None) -> dict[str, Any]:
    world = world or World()
    scenario = load_scenario(scenario_id)
    trace = TraceLog()
    evidence: dict[str, Any] = {"llm_calls": [], "rounds": []}
    trace.add("travel_agent", "propose", "Loaded scenario and fixture world; requesting specialist proposals.", 1)

    brief = destination_brief(world, scenario)
    open_dests = [row["destination"] for row in brief if not row["blockers"]]
    feasible_search = search_plans(world, scenario, relax=[], limit=8)
    evidence["destination_brief"] = brief
    evidence["feasibility_search"] = {
        "examined": feasible_search["examined"],
        "feasible_found": feasible_search["feasible_found"],
        "note": feasible_search["note"],
    }

    if not open_dests or feasible_search["feasible_found"] == 0:
        try:
            review = accessibility_review(
                scenario,
                {"destination_brief": brief, "note": "pre-planning compliance screen"},
                {"ok": False, "fails": [b for row in brief for b in row["blockers"]], "warns": []},
            )
            evidence["llm_calls"].append(_call_meta(review))
            parsed = review["parsed"] if isinstance(review.get("parsed"), dict) else {}
            blockers = [f"{row['destination']}: {', '.join(row['blockers'])}" for row in brief if row["blockers"]]
            extra = []
            if feasible_search["feasible_found"] == 0:
                extra.append("checked skeleton search found 0 feasible plans under the original constraints")
            trace.add(
                "accessibility",
                "veto",
                "No destination satisfies every hard constraint. " + "; ".join(blockers + extra),
                1,
            )
            evidence["accessibility_screen"] = parsed
        except LLMError as exc:
            evidence["accessibility_screen_error"] = str(exc)
        return _escalate(world, scenario, trace, evidence, brief, feasible_search)

    try:
        dest_call = travel_choose_destination(scenario, brief)
        evidence["llm_calls"].append(_call_meta(dest_call))
        dest_parsed = dest_call["parsed"] if isinstance(dest_call.get("parsed"), dict) else {}
        dest = dest_parsed.get("destination")
        reason = dest_parsed.get("reason") or "destination selected"
    except LLMError as exc:
        return _agent_error(scenario, trace, evidence, str(exc))

    if dest not in open_dests:
        dest = open_dests[0]
        reason = f"Travel agent choice was illegal or blocked; coordinator kept a hard-feasible destination {dest}."
    evidence["destination_choice"] = {"destination": dest, "llm_reason": reason, "open_destinations": open_dests}
    trace.add(
        "travel_agent",
        "propose",
        f"Selected destination {dest} from hard-feasible destinations {', '.join(open_dests)}.",
        1,
    )

    feedback = {"transport": [], "budget": [], "itinerary": [], "accessibility": []}
    last_plan = None
    last_check = None

    for round_no in range(1, MAX_ROUNDS + 1):
        try:
            t_opts = transport_options(world, scenario, dest)
            t_call = transport_propose(scenario, t_opts, feedback["transport"])
            evidence["llm_calls"].append(_call_meta(t_call))
            t_parsed = t_call["parsed"] if isinstance(t_call.get("parsed"), dict) else {}
            outbound_id = t_parsed.get("outbound_id")
            return_id = t_parsed.get("return_id")
            legal_out = {x["id"] for x in t_opts["outbound"]}
            legal_ret = {x["id"] for x in t_opts["return"]}
            if outbound_id not in legal_out or return_id not in legal_ret:
                outbound_id = t_opts["outbound"][0]["id"]
                return_id = t_opts["return"][0]["id"]
                trace.add("transport", "revise", f"Illegal transport IDs replaced with legal defaults {outbound_id}/{return_id}.", round_no)
            else:
                action = "propose" if round_no == 1 else "revise"
                trace.add(
                    "transport",
                    action,
                    f"Proposed {outbound_id} outbound and {return_id} return. {_english_reason(t_parsed.get('reason'))}",
                    round_no,
                )

            l_opts = lodging_options(world, scenario, dest, outbound_id, return_id)
            b_call = budget_propose(scenario, l_opts, feedback["budget"])
            evidence["llm_calls"].append(_call_meta(b_call))
            b_parsed = b_call["parsed"] if isinstance(b_call.get("parsed"), dict) else {}
            choice = b_parsed.get("lodging_option_id")
            lodging_row = next((row for row in l_opts if row["lodging_option_id"] == choice), None)
            if lodging_row is None:
                lodging_row = next((row for row in l_opts if row.get("quiet") and row.get("fits_budget_and_caps")), None)
                if lodging_row is None:
                    lodging_row = next((row for row in l_opts if row.get("fits_budget_and_caps")), None)
                if lodging_row is None:
                    lodging_row = next((row for row in l_opts if row["hard_ok_ignoring_budget"]), l_opts[0])
                trace.add("budget", "revise", f"Lodging choice missing; using {lodging_row['lodging_option_id']}.", round_no)
            else:
                action = "propose" if round_no == 1 else "revise"
                hotels = ",".join(stay["hotel_id"] for stay in lodging_row["lodging"])
                trace.add(
                    "budget",
                    action,
                    f"Proposed {choice} lodging {hotels}. {_english_reason(b_parsed.get('reason'))}",
                    round_no,
                )

            i_opts = itinerary_options(world, scenario, dest, [t["id"] for t in scenario["travelers"]])
            i_call = itinerary_propose(scenario, i_opts, feedback["itinerary"])
            evidence["llm_calls"].append(_call_meta(i_call))
            i_parsed = i_call["parsed"] if isinstance(i_call.get("parsed"), dict) else {}
            slate_id = i_parsed.get("slate_id") or "preference"
            selections = i_parsed.get("selections") or []
            if not isinstance(selections, list):
                selections = []
            if slate_id == "budget" or not selections:
                selections = budget_slate(world, scenario, dest, [t["id"] for t in scenario["travelers"]]) if slate_id == "budget" else (
                    selections or preference_slate(world, scenario, dest, [t["id"] for t in scenario["travelers"]])
                )
            action = "propose" if round_no == 1 else "revise"
            trace.add(
                "itinerary",
                action,
                f"Proposed slate {slate_id} with {len(selections)} activity selections. {_english_reason(i_parsed.get('reason'))}",
                round_no,
            )

            built = materialize_candidate(
                world,
                scenario,
                dest=dest,
                outbound_id=outbound_id,
                return_id=return_id,
                lodging=lodging_row["lodging"],
                selections=selections,
                tradeoffs=[],
            )
            plan = public_plan(built["plan"])
            plan["tradeoffs"] = ground_tradeoffs(world, scenario, plan)
            checked = check_plan(world, scenario, plan)
            last_plan, last_check = plan, checked

            a_call = accessibility_review(scenario, plan, checked)
            evidence["llm_calls"].append(_call_meta(a_call))
            parsed_access = a_call["parsed"] if isinstance(a_call.get("parsed"), dict) else {}
            a_action = parsed_access.get("action")
            hard_fail = not checked["ok"]
            # Independent checker wins: an LLM approve cannot override a hard violation,
            # and an LLM veto cannot block a checker-clean plan unless it cites a hard constraint.
            if hard_fail:
                veto_reason = "; ".join(checked["fails"][:4]) or parsed_access.get("reason") or "hard constraint veto"
                trace.add("accessibility", "veto", veto_reason, round_no)
                if round_no < MAX_ROUNDS:
                    trace.add("travel_agent", "revise", "Independent checker or accessibility veto requires a revision.", round_no + 1)
                    feedback = _feedback_from_fails(checked["fails"], a_call["parsed"])
                    evidence["rounds"].append({"round": round_no, "ok": False, "fails": checked["fails"]})
                    continue
            else:
                if a_action == "veto":
                    evidence.setdefault("discarded_llm_vetoes", []).append(
                        {"round": round_no, "reason": parsed_access.get("reason"), "vetoes": parsed_access.get("vetoes")}
                    )
                trace.add(
                    "accessibility",
                    "approve",
                    "Independent checker found no hard accessibility, diet, document, or budget violation.",
                    round_no,
                )
                gaps = preference_gaps(world, scenario, plan)
                quiet_fit = [
                    row["lodging_option_id"]
                    for row in l_opts
                    if row.get("quiet") and row.get("fits_budget_and_caps")
                ]
                if "quiet_lodging" in gaps and quiet_fit and round_no < MAX_ROUNDS:
                    trace.add(
                        "travel_agent",
                        "revise",
                        "Checker passed, but Noa's quiet-lodging wish is unmet and a quiet legal option still fits the caps: "
                        + ", ".join(quiet_fit[:4]),
                        round_no + 1,
                    )
                    feedback = {
                        "transport": [],
                        "budget": [
                            "Noa asked for quiet lodging. Prefer a quiet option with fits_budget_and_caps true: "
                            + ", ".join(quiet_fit[:6])
                        ],
                        "itinerary": [
                            "If a quiet hotel raises cost, switch to slate_id budget so personal caps still hold."
                        ],
                        "accessibility": [],
                    }
                    evidence["rounds"].append({"round": round_no, "ok": True, "soft_revision": "quiet_lodging"})
                    continue

            d_call = travel_decide(
                scenario,
                {"destination": dest, "budget": plan.get("budget"), "hotels": [s["hotel_id"] for s in plan.get("lodging", [])]},
                checked,
                round_no,
            )
            evidence["llm_calls"].append(_call_meta(d_call))
            d_parsed = d_call["parsed"] if isinstance(d_call.get("parsed"), dict) else {}
            decision = d_parsed.get("decision")
            if checked["ok"] and decision != "escalate":
                # LLM cannot override a passing independent check into a silent hard-constraint relaxation.
                trace.add(
                    "travel_agent",
                    "approve",
                    "Independent checker passed. " + _english_reason(d_parsed.get("reason") or "Candidate accepted."),
                    round_no,
                )
                output = check_output(world, scenario, plan)
                tr = check_trace(trace.as_list(), "feasible")
                return {
                    "status": "feasible",
                    "plan": plan,
                    "trace": trace.as_list(),
                    "check": output,
                    "trace_check": tr,
                    "evidence": evidence,
                    "agent_error": None,
                }
            if round_no < MAX_ROUNDS:
                trace.add("travel_agent", "revise", d_parsed.get("reason") or "Candidate not accepted.", round_no + 1)
                feedback = _feedback_from_fails(checked["fails"], a_call["parsed"])
        except LLMError as exc:
            return _agent_error(scenario, trace, evidence, str(exc))

    # Rounds exhausted. If a checked feasible plan exists in search, this is an agent failure, not proven infeasibility.
    if feasible_search["feasible_found"] and last_plan and last_check and last_check["ok"]:
        trace.add("travel_agent", "approve", "Final candidate passed the independent checker.", MAX_ROUNDS)
        return {
            "status": "feasible",
            "plan": last_plan,
            "trace": trace.as_list(),
            "check": check_output(world, scenario, last_plan),
            "trace_check": check_trace(trace.as_list(), "feasible"),
            "evidence": evidence,
            "agent_error": None,
        }
    if feasible_search["feasible_found"]:
        trace.add(
            "travel_agent",
            "escalate",
            "Revision rounds ended without a checker-approved agent plan. Search still found feasible skeletons, so this is not treated as proven infeasibility.",
            MAX_ROUNDS,
        )
        return {
            "status": "agent_incomplete",
            "plan": last_plan,
            "trace": trace.as_list(),
            "check": last_check,
            "evidence": evidence,
            "agent_error": "rounds_exhausted_but_feasible_skeletons_exist",
            "feasible_search_best": feasible_search["best"][:3],
        }
    return _escalate(world, scenario, trace, evidence, brief, feasible_search)


def _escalate(world, scenario, trace, evidence, brief, feasible_search) -> dict[str, Any]:
    violated = hebrew_violations(world, scenario)
    alts = find_alternatives(world, scenario)
    public_alts = public_alternatives(alts)
    question = _question_for_noa(scenario, public_alts)
    plan = build_infeasible_output(world, scenario, violated, question)
    plan["alternatives"] = public_alts
    # keep impacts in evidence
    evidence["alternative_impacts"] = [a.get("_impact") for a in alts]
    trace.add(
        "accessibility",
        "veto",
        "Checked search found no plan that satisfies every original hard constraint together.",
        MAX_ROUNDS,
    )
    trace.add("travel_agent", "escalate", "Escalating to Noa with checked counterfactual alternatives.", MAX_ROUNDS)
    output_check = check_output(world, scenario, plan)
    return {
        "status": "infeasible",
        "plan": plan,
        "trace": trace.as_list(),
        "check": output_check,
        "trace_check": check_trace(trace.as_list(), "infeasible"),
        "evidence": evidence,
        "agent_error": None,
        "search": feasible_search,
        "brief": brief,
    }


def _agent_error(scenario, trace, evidence, message: str) -> dict[str, Any]:
    trace.add("travel_agent", "escalate", f"Agent/API/parse error, not trip infeasibility: {message}", 1)
    return {
        "status": "agent_error",
        "plan": None,
        "trace": trace.as_list(),
        "evidence": evidence,
        "agent_error": message,
        "scenario_id": scenario["scenario_id"],
    }


def _call_meta(call: dict[str, Any]) -> dict[str, Any]:
    return {
        "agent": call.get("agent"),
        "model": call.get("model"),
        "provider": call.get("provider"),
        "latency_sec": call.get("latency_sec"),
        "usage": call.get("usage"),
        "attempt": call.get("attempt"),
        "parsed": call.get("parsed"),
        "raw": call.get("raw"),
    }


def _feedback_from_fails(fails: list[str], accessibility: dict[str, Any]) -> dict[str, list[str]]:
    transport, budget, itinerary, access = [], [], [], []
    for fail in fails:
        if fail.startswith("transport") or fail.startswith("timing"):
            transport.append(fail)
        elif fail.startswith("lodging") or "budget" in fail or fail.startswith("steps"):
            budget.append(fail)
        elif fail.startswith("activity") or fail.startswith("overlap") or fail.startswith("dietary") or fail.startswith("wish"):
            itinerary.append(fail)
        else:
            access.append(fail)
    for veto in accessibility.get("vetoes") or []:
        access.append(str(veto))
    return {"transport": transport, "budget": budget, "itinerary": itinerary, "accessibility": access}


def _english_reason(text: Any) -> str:
    value = str(text or "").strip()
    if not value:
        return ""
    letters = [ch for ch in value if ch.isalpha()]
    if not letters:
        return value
    latin = sum(1 for ch in letters if "A" <= ch <= "Z" or "a" <= ch <= "z")
    if latin / len(letters) < 0.7:
        return ""
    return value


def _question_for_noa(scenario: dict[str, Any], alternatives: list[dict[str, Any]]) -> str:
    parts = []
    for alt in alternatives:
        relax = alt.get("relaxes") or []
        dest = alt.get("destination")
        total = (alt.get("budget") or {}).get("total")
        if "passport" in relax:
            parts.append(f"חידוש דרכון כדי לאפשר {dest} בעלות {total}")
        elif "budget" in relax:
            extra = max(0, (total or 0) - scenario["group_budget_ils"])
            parts.append(f"חריגת תקציב של כ-{extra} ש\"ח עבור {dest} בעלות {total}")
        elif "abroad_only" in relax:
            parts.append(f"יעד בארץ {dest} בעלות {total}")
        elif "everyone_travels" in relax:
            missing = [tid for tid in [t["id"] for t in scenario["travelers"]] if tid not in (alt.get("traveler_ids") or [])]
            parts.append(f"יציאה בלי {', '.join(missing) or 'חלק מהמטיילים'} ליעד {dest} בעלות {total}")
    joined = "; ".join(parts) if parts else "בחירה בין החלופות המצורפות"
    return "נועה, לא נמצאה תוכנית שמקיימת את כל האילוצים יחד. איזו חלופה לאשר: " + joined + "?"
