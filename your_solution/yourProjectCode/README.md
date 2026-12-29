# Trip Agents — Implementation Guide

Python implementation of the constraint-aware multi-agent travel planner. For the project overview, architecture, final results, and case study, see the [root README](../../README.md).

## Setup

Run from the repository root.

```bash
python -m pip install -r your_solution/yourProjectCode/requirements.txt
```

Set the package path for the current shell:

```powershell
# Windows PowerShell
$env:PYTHONPATH = "your_solution/yourProjectCode/src"
```

```bash
# macOS / Linux
export PYTHONPATH="your_solution/yourProjectCode/src"
```

The default model is local Ollama `qwen2.5:7b`. For live calls, start Ollama and pull the model. Configuration options are documented in [.env.example](.env.example); copy it to `.env` if required. Never commit real credentials.

## Commands

| Command | Purpose |
|---|---|
| `python -m trip_agents check` | Independently validate saved plans and traces |
| `python instructions_and_data/selfValidationTool/validate.py` | Run the official submission validator |
| `python -m pytest your_solution/yourProjectCode/tests` | Run the deterministic and mocked regression suite |
| `python -m trip_agents run --scenario s4` | Execute a single live scenario |
| `python -m trip_agents run --all` | Execute all four live scenarios |
| `python -m trip_agents baseline --scenario s2` | Run a single-agent baseline |
| `python -m trip_agents specialist --role accessibility --scenario s2 --destination ETH` | Run the accessibility specialist independently |

The first three commands do not require an LLM. Live runs can take several minutes on local hardware. Successful coordinator executions save validated scenario plans and traces, as well as timestamped run evidence.

**The submitted outputs were regenerated in real live runs on December 29, 2026.** No further generation is required to inspect or validate the saved submission. Archive existing output and specialist/baseline evidence before rerunning commands that may replace those files.

## Implementation map

| Module | Responsibility |
|---|---|
| `agents.py`, `prompts.py`, `llm.py` | Specialist calls, prompt contracts, provider integration |
| `orchestrator.py`, `trace.py` | Central coordination, bounded revisions, execution traces |
| `catalog.py`, `fixtures.py`, `options.py` | Fixture access and grounded candidate options |
| `rooms.py`, `scheduler.py`, `costs.py`, `assemble.py` | Room packing, itinerary scheduling, cost accounting, plan assembly |
| `checker.py` | Independent plan and trace validation |
| `search.py`, `tradeoffs.py` | Bounded candidate search, preference scoring, tradeoff recording |
| `certificate.py`, `alternatives.py` | Infeasibility certificates and checked counterfactual alternatives |
| `cli.py` | Reproducible command-line entry points |

## Evidence and demonstration

- [Final evaluation and measured results](evidence/evaluation.md)
- [Live execution records](evidence/runs/)
- [Independent specialist evidence](evidence/specialists/)
- [Demo outline](DEMO.md)

The final run passes the official and independent validators for all four scenarios. The final offline regression suite contains 37 passing tests. Historical runs and prior outputs are retained for comparison; they are not presented as outputs of the final implementation.
