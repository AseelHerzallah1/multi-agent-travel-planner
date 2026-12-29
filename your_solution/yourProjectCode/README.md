# Trip Agents — Quest 2 project code

Python package for the multi-agent trip planner. Official fixtures stay in `instructions_and_data/` and are never modified.

## How to run

From the repository root, after `pip install -r your_solution/yourProjectCode/requirements.txt` and copying `.env.example` to `.env`:

```bash
# Windows PowerShell
$env:PYTHONPATH = "your_solution/yourProjectCode/src"
python -m trip_agents baseline --scenario s2
python -m trip_agents specialist --role budget --scenario s2 --destination ETH
python -m trip_agents run --scenario s1
python -m trip_agents run --all
python -m trip_agents check
python instructions_and_data/selfValidationTool/validate.py
pytest your_solution/yourProjectCode/tests
```

Default local model: Ollama `qwen2.5:7b`. Set `OPENAI_API_KEY` and `LLM_PROVIDER=openai` to use a cloud model. Deterministic tests and the official validator do not need an LLM.

Evidence: `evidence/evaluation.md`, `evidence/official_validator_20261228.txt`, `DEMO.md`.
