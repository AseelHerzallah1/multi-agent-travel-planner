from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .baseline import BASELINE_SYSTEM, run_baseline
from .checker import check_output, check_trace
from .config import EVIDENCE_DIR, OUTPUTS_DIR, STAGE1_DIR, STAGE3_DIR, llm_model, llm_provider
from .fixtures import World, list_scenario_ids, load_scenario
from .io_util import write_json
from .orchestrator import run_scenario
from .agents import (
    accessibility_payload,
    accessibility_review,
    budget_propose,
    itinerary_propose,
    transport_propose,
)
from .options import (
    isolated_accessibility_candidate,
    itinerary_options,
    lodging_options,
    transport_options,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Quest 2 multi-agent trip planner")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_base = sub.add_parser("baseline", help="Run the single-agent baseline")
    p_base.add_argument("--scenario", required=True, choices=["s1", "s2", "s3", "s4"])

    p_spec = sub.add_parser("specialist", help="Invoke one specialist in isolation")
    p_spec.add_argument("--role", required=True, choices=["transport", "budget", "itinerary", "accessibility"])
    p_spec.add_argument("--scenario", required=True, choices=["s1", "s2", "s3", "s4"])
    p_spec.add_argument("--destination", default="ETH")

    p_run = sub.add_parser("run", help="Run the multi-agent coordinator")
    p_run.add_argument("--scenario", choices=["s1", "s2", "s3", "s4"])
    p_run.add_argument("--all", action="store_true")

    sub.add_parser("check", help="Independently check saved outputs")
    sub.add_parser("validate-official", help="Run the official validator")

    args = parser.parse_args(argv)
    if args.cmd == "baseline":
        return cmd_baseline(args.scenario)
    if args.cmd == "specialist":
        return cmd_specialist(args.role, args.scenario, args.destination)
    if args.cmd == "run":
        ids = list_scenario_ids() if args.all or not args.scenario else [args.scenario]
        return cmd_run(ids)
    if args.cmd == "check":
        return cmd_check()
    if args.cmd == "validate-official":
        return cmd_validate_official()
    return 1


def cmd_baseline(scenario_id: str) -> int:
    print(f"Running single-agent baseline on {scenario_id} with {llm_provider()}/{llm_model()}")
    result = run_baseline(scenario_id)
    print(json.dumps({k: result.get(k) for k in ("ok", "scenario_id", "archive_dir", "latency_sec", "model", "error")}, ensure_ascii=False, indent=2))
    if result.get("evaluation"):
        print("fails:", result["evaluation"].get("fails"))
    return 0 if result.get("parsed") is not None or result.get("ok") is False else 1


def cmd_specialist(role: str, scenario_id: str, destination: str) -> int:
    world = World()
    scenario = load_scenario(scenario_id)
    if role == "transport":
        payload = transport_options(world, scenario, destination)
        call = transport_propose(scenario, payload)
    elif role == "budget":
        t_opts = transport_options(world, scenario, destination)
        outbound = t_opts["outbound"][0]["id"]
        inbound = t_opts["return"][0]["id"]
        payload = {"transport": {"outbound_id": outbound, "return_id": inbound}, "lodging_options": lodging_options(world, scenario, destination, outbound, inbound)}
        call = budget_propose(scenario, payload["lodging_options"])
    elif role == "itinerary":
        payload = itinerary_options(world, scenario, destination, [t["id"] for t in scenario["travelers"]])
        call = itinerary_propose(scenario, payload)
    else:
        candidate = isolated_accessibility_candidate(world, scenario, destination)
        payload = accessibility_payload(scenario, candidate["plan"], candidate["check"])
        call = accessibility_review(scenario, candidate["plan"], candidate["check"])
    out = {
        "role": role,
        "scenario_id": scenario_id,
        "destination": destination,
        "input": payload,
        "output": call["parsed"],
        "raw": call["raw"],
        "usage": call["usage"],
        "model": call["model"],
        "provider": call["provider"],
    }
    path = EVIDENCE_DIR / "specialists" / f"{role}_{scenario_id}.json"
    write_json(path, out)
    stage_dir = STAGE3_DIR / role
    write_json(stage_dir / "test_input.json", payload)
    write_json(
        stage_dir / "test_output.json",
        {
            "role": role,
            "scenario_id": scenario_id,
            "destination": destination,
            "model": call["model"],
            "provider": call["provider"],
            "usage": call["usage"],
            "output": call["parsed"],
            "raw": call["raw"],
        },
    )
    print(json.dumps({"wrote": str(path), "output": call["parsed"]}, ensure_ascii=False, indent=2))
    return 0


def cmd_run(scenario_ids: list[str]) -> int:
    world = World()
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    rc = 0
    for sid in scenario_ids:
        print(f"=== running {sid} ===")
        result = run_scenario(sid, world)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        write_json(EVIDENCE_DIR / "runs" / f"{sid}_{stamp}.json", _serializable(result))
        if output_pair_ready(result):
            write_json(OUTPUTS_DIR / f"trip_plan_{sid}.json", result["plan"])
            write_json(OUTPUTS_DIR / f"trace_{sid}.json", result["trace"])
            print(sid, result["status"], "check_ok", True, "trace_ok", True)
        else:
            print(
                sid,
                "NOT WRITTEN",
                result.get("status"),
                result.get("agent_error"),
                "plan_ok",
                (result.get("check") or {}).get("ok"),
                "trace_ok",
                (result.get("trace_check") or {}).get("ok"),
                "fails",
                (result.get("check") or {}).get("fails"),
            )
            rc = 1
    return rc


def cmd_check() -> int:
    world = World()
    bad = 0
    for sid in list_scenario_ids():
        plan_path = OUTPUTS_DIR / f"trip_plan_{sid}.json"
        trace_path = OUTPUTS_DIR / f"trace_{sid}.json"
        if not plan_path.exists():
            print(sid, "missing plan")
            bad += 1
            continue
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        scenario = load_scenario(sid)
        result = check_output(world, scenario, plan)
        trace_result = {"ok": False, "fails": ["missing trace"]}
        if trace_path.exists():
            trace_result = check_trace(json.loads(trace_path.read_text(encoding="utf-8")), plan.get("status"))
        print(sid, "plan", result["ok"], result["fails"], "trace", trace_result["ok"], trace_result["fails"])
        if not result["ok"] or not trace_result["ok"]:
            bad += 1
    return 1 if bad else 0


def cmd_validate_official() -> int:
    import subprocess
    from .config import REPO_ROOT

    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "instructions_and_data" / "selfValidationTool" / "validate.py")],
        cwd=str(REPO_ROOT),
        check=False,
    )
    return proc.returncode


def output_pair_ready(result: dict) -> bool:
    """Write a plan/trace pair only when both independent checks pass."""
    return bool(
        result.get("plan")
        and result.get("status") in {"feasible", "infeasible"}
        and (result.get("check") or {}).get("ok")
        and (result.get("trace_check") or {}).get("ok")
    )


def _serializable(result: dict) -> dict:
    skip = set()
    out = {}
    for k, v in result.items():
        if k in skip:
            continue
        out[k] = v
    return out


if __name__ == "__main__":
    raise SystemExit(main())
