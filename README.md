# The Trip Quest — multi-agent submission

We built a four-specialist travel team (transport, budget/lodging, itinerary, accessibility) coordinated by a Travel Agent. Facts, prices, and hard constraints are checked in Python against `instructions_and_data/`; the local model is Ollama `qwen2.5:7b` (OpenAI-compatible models optional via `.env`).

## How to run

```bash
pip install -r your_solution/yourProjectCode/requirements.txt
# copy your_solution/yourProjectCode/.env.example to .env
# start Ollama with qwen2.5:7b, or set OPENAI_API_KEY and LLM_PROVIDER=openai

# PowerShell
$env:PYTHONPATH = "your_solution/yourProjectCode/src"
python -m trip_agents baseline --scenario s2
python -m trip_agents specialist --role budget --scenario s2 --destination ETH
python -m trip_agents run --all
python -m trip_agents check
python instructions_and_data/selfValidationTool/validate.py
pytest your_solution/yourProjectCode/tests
```

Stage write-ups: `your_solution/stage1-single-agent/`, `stage2-team-design/`, `stage3-agents/`, `stage4-travel-agent/`. Scenario outputs: `your_solution/outputs/`. Code, demo outline, and evaluation: `your_solution/yourProjectCode/` and `your_solution/yourProjectCode/evidence/evaluation.md`.

The saved scenario outputs are historical hybrid-system runs. Baseline improvements in the evaluation come from that complete system, including deterministic tools and the independent checker, not solely from the number of agents. After the later offline engineering pass, regenerating those artifacts requires live `python -m trip_agents run --all` plus a new isolated accessibility specialist call. Official Hebrew remains in fixture text and in required infeasible-output fields (`violated_constraints`, `question_for_human`).
