# Trip Agents — Implementation Guide

Python implementation of the constraint-aware multi-agent travel planner. For the project overview, architecture, final results, and case study, see [PROJECT_OVERVIEW.md](../../PROJECT_OVERVIEW.md).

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

The default model is local Ollama `qwen2.5:7b`. For live calls, start Ollama and pull the model. Copy [env.example](env.example) to `.env` if custom settings are needed. Never commit real credentials.

Recommended values used for the recorded runs: `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://127.0.0.1:11434`, `LLM_MODEL=qwen2.5:7b`, `LLM_NUM_CTX=16384`, `LLM_TEMPERATURE=0.1`, `LLM_TIMEOUT_SEC=420`, `LLM_MAX_RETRIES=2`, and `LLM_NUM_PREDICT=3500`. Optional OpenAI-compatible keys stay empty unless a cloud provider is configured.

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
