# Multi-Agent Travel Planner

**Constraint-aware planning, verified decisions, and explainable alternatives.**

A hybrid AI planning system that coordinates four specialized agents through a central Travel Agent, turning conflicting traveler requirements into independently validated itineraries — or explaining why the trip is impossible and what would make it feasible.

Developed by Aseel Herzallah for **Place-IL Academy — Quest #2: The Trip Quest**. Built with Python and Ollama (`qwen2.5:7b`), with optional OpenAI-compatible model support.

[Live demo](https://aseelherzallah1.github.io/multi-agent-travel-planner/demo/) · [Architecture](#architecture) · [Results](#evaluation) · [Infeasibility case study](#case-study-proving-infeasibility) · [Quickstart](#quickstart) · [Visual Demo](#visual-demo) · [Submission artifacts](#submission-artifacts)

## The problem

Planning a group trip is not just an itinerary-generation task. Transport schedules, accommodation, accessibility, dietary requirements, passport validity, group budgets, and individual spending limits must all agree. A language model can produce a convincing itinerary that violates several of these constraints at once.

This project separates **agent judgment** from **fact verification**. Agents propose and revise decisions; deterministic Python tools recompute costs, construct schedules, validate hard constraints, and prevent unsupported plans from being accepted. When the original constraints cannot be satisfied, the system presents checked alternatives for a human decision rather than silently relaxing the rules.

All travel facts come exclusively from the challenge's supplied synthetic dataset.

## Architecture

```mermaid
flowchart TD
    S["Scenario + official fixtures"] --> C["Travel Agent / Coordinator"]
    C <-->|"Service selection"| T["Transport Agent"]
    C <-->|"Hotel and room selection"| B["Budget & Lodging Agent"]
    C <-->|"Activities and preferences"| I["Itinerary Agent"]
    C <-->|"Compliance review"| A["Accessibility Agent"]
    C <-->|"Candidate checks"| V["Deterministic validation"]
    C <-->|"Destination cost bounds"| P["Infeasibility certificate"]
    C --> D{"Coordinator decision"}
    D -->|"Revise — up to 3 rounds"| C
    D -->|"Verified feasible"| F["Trip plan + trace"]
    D -->|"Proven infeasible"| H["Checked alternatives + human decision"]
```

The Travel Agent is the only communication hub. Specialists do not communicate directly with one another or invent facts outside the supplied catalog.

| Agent | Responsibility |
|---|---|
| **Transport** | Selects valid outbound and return services, respecting dates, operating days, and travel timing. |
| **Budget & Lodging** | Proposes hotels and room assignments using recomputed group and per-traveler costs. |
| **Itinerary** | Proposes activity slates and participation based on interests, opening hours, accessibility, and diet. |
| **Accessibility** | Reviews hard constraints and raises evidence-backed objections or approvals. |
| **Travel Agent** | Coordinates proposals, applies validation, manages revisions, and approves or escalates. |

### How decisions are verified

- **Grounding:** Every transport, hotel, activity, and document ID is resolved against the supplied fixtures.
- **Hard constraints:** The independent checker validates travel dates, room capacity, timing, accessibility, dietary requirements, documents, and both group and personal budgets.
- **Soft preferences:** Candidate itineraries are ranked by preference coverage, activity variety, participation, usable days, and cost. Unmet wishes are recorded as tradeoffs.
- **Bounded negotiation:** Up to three correction rounds; the trace distinguishes actual agent decisions from deterministic checks.
- **Safe failure:** A failed bounded search is not proof of infeasibility. A separate certificate can establish destination-level impossibility.
- **Verified alternatives:** Each alternative is evaluated against every non-relaxed constraint; actual budget increases and other concessions are recorded.

## Evaluation

The final submission was generated through real local model runs on December 29, 2026. The original single-agent baseline is preserved separately.

| Scenario | Outcome | Destination | Group total | Independent / official check |
|---|---|---|---:|---|
| [S1](your_solution/outputs/trip_plan_s1.json) | Feasible | Eilat | ₪13,910 | Pass / Pass |
| [S2](your_solution/outputs/trip_plan_s2.json) | Feasible | Eilat | ₪13,910 | Pass / Pass |
| [S3](your_solution/outputs/trip_plan_s3.json) | Feasible | Eilat | ₪13,910 | Pass / Pass |
| [S4](your_solution/outputs/trip_plan_s4.json) | Proven infeasible | — | — | Pass / Pass |

**37 automated tests passed** in the final test suite, covering fixture grounding, constraint violations, budget arithmetic, certificate correctness, ranking, trace integrity, and mocked orchestration.

### Single agent vs. verified multi-agent system

| Scenario | Single-agent baseline | Final hybrid system |
|---|---|---|
| S2 | Proposed Athens despite a passport constraint; incomplete room assignments and invalid output structure | Valid Eilat plan; group total ₪13,910 and Ran's cost ₪2,680 against a ₪3,200 personal cap |
| S3 | Returned multiple destinations, incorrect service days, and lodging that violated a step limit | One grounded destination, accessible lodging, and recomputed costs |

The comparison uses the same local model, but different tool access and compute budgets. The gains reflect the complete hybrid system — not an isolated causal measurement of the effect of using more agents.

| Scenario | Baseline LLM time | Hybrid summed LLM-call time |
|---|---:|---:|
| S2 | 158.42 s | 599.66 s |
| S3 | 261.51 s | 756.27 s |

The additional calls introduce a latency tradeoff, especially on local hardware. Detailed token counts, observed failures, limitations, and run references are available in the [evaluation report](your_solution/yourProjectCode/evidence/evaluation.md).

## Case study: proving infeasibility

Scenario S4 requires all five travelers to go abroad within a ₪17,000 group budget.

| Destination | Constraint that blocks it |
|---|---|
| Eilat (ETH) | Domestic destination; violates the abroad-only requirement |
| Athens (ATH) | Yael's passport fails the fixture's post-departure validity rule |
| London (LON) | Minimum required costs already exceed the group budget |

For London, the certificate derives a conservative lower bound directly from the fixtures:

| Required cost | Lower bound |
|---|---:|
| Round-trip transport | ₪13,500 |
| Four nights of lodging | ₪5,680 |
| Local transport | ₪1,750 |
| Required documents | ₪375 |
| **Total before any activities** | **₪21,305** |

Even a trip with no paid activities exceeds the budget by **₪4,305**. This proves that the original scenario cannot be satisfied; it does not depend on trusting a model's arithmetic or on the planner merely failing to find a solution.

The Travel Agent escalates with four independently checked counterfactual options:

| Proposed concession | Destination | Checked total | Impact |
|---|---|---:|---|
| Passport requirement | Athens | ₪14,485 | Conditional on renewing or fulfilling Yael's document requirement |
| Abroad-only requirement | Eilat | ₪9,815 | Accept a domestic destination |
| Group budget | London | ₪22,185 | Increase group budget by ₪5,185; Ran remains within his personal cap |
| Everyone travels | Athens | ₪11,160 | Travel without Yael |

These are checked, best-found alternatives from a bounded search, not claims of global optimality. The system makes no relaxation automatically.

See the [S4 plan](your_solution/outputs/trip_plan_s4.json), [decision trace](your_solution/outputs/trace_s4.json), and [complete run evidence](your_solution/yourProjectCode/evidence/runs/s4_20261229T124254Z.json).

## Quickstart

### 1. Set up the project

Python 3.11+ is recommended. From the repository root:

```bash
python -m pip install -r your_solution/yourProjectCode/requirements.txt
```

Make the source package available to Python.

**Windows PowerShell**

```powershell
$env:PYTHONPATH = "your_solution/yourProjectCode/src"
```

**macOS / Linux**

```bash
export PYTHONPATH="your_solution/yourProjectCode/src"
```

### 2. Inspect and verify the saved results — no LLM required

```bash
python -m trip_agents check
python instructions_and_data/selfValidationTool/validate.py
python -m pytest your_solution/yourProjectCode/tests
```

### 3. Generate a live plan

Install and start Ollama, then pull the model used for the recorded runs:

```bash
ollama pull qwen2.5:7b
```

Copy [the example configuration](your_solution/yourProjectCode/env.example) to `.env` if custom settings are needed. The default provider is local Ollama. Optional OpenAI-compatible configuration uses an API key stored outside Git.

Recommended values used for the recorded runs: `LLM_PROVIDER=ollama`, `LLM_MODEL=qwen2.5:7b`, `LLM_NUM_CTX=16384`, `LLM_TEMPERATURE=0.1`, and `LLM_TIMEOUT_SEC=420`.

```bash
# Run one scenario, e.g. the infeasibility case
python -m trip_agents run --scenario s4

# Run all four official scenarios (slower on local hardware)
python -m trip_agents run --all
```

Successful live runs write validated plan/trace pairs and timestamped evidence. Preserve the submitted outputs before regenerating them if you want to retain the exact published version. See the [project code guide](your_solution/yourProjectCode/README.md) for baseline and individual specialist commands.

## Visual Demo

A read-only dashboard for the recorded plans, traces, and run evidence is in [`demo/index.html`](demo/index.html). The published page is [https://aseelherzallah1.github.io/multi-agent-travel-planner/demo/](https://aseelherzallah1.github.io/multi-agent-travel-planner/demo/).

To run it locally from the repository root:

```bash
python -m http.server 8000 --bind 127.0.0.1
```

Open [http://127.0.0.1:8000/demo/](http://127.0.0.1:8000/demo/). The page loads the saved scenario outputs only; it does not call a model.

## Submission artifacts

| Stage | Contents |
|---|---|
| [1 — Single-agent baseline](your_solution/stage1-single-agent/) | Prompt, actual baseline responses, and failure analysis |
| [2 — Team design](your_solution/stage2-team-design/) | Roles, responsibilities, and communication topology |
| [3 — Specialist agents](your_solution/stage3-agents/) | Agent specifications, isolated inputs, and actual model outputs |
| [4 — Travel Agent](your_solution/stage4-travel-agent/) | Orchestration flow, revision rules, and escalation policies |
| [Scenario outputs](your_solution/outputs/) | Four final trip plans and corresponding execution traces |
| [Implementation](your_solution/yourProjectCode/) | Python source, tests, configuration, and demo outline |
| [Evaluation evidence](your_solution/yourProjectCode/evidence/evaluation.md) | Measured baseline comparison and final run results |

## Known limitations

The search space is bounded, so the planner does not claim globally optimal itineraries. In the final S1–S3 runs, the coordinator retained the specialist's legal four-activity slate because its score was close to richer candidates. The official validator passes all four cases but reports a non-failing warning for the absence of vetoes in S1–S3; no artificial vetoes were inserted. S4 contains a genuine live veto and a fixture-derived infeasibility certificate. Natural-language agent explanations can still be imprecise, which is why structured fixture data and deterministic checks remain authoritative.

The official challenge fixtures and validation tool are retained unchanged. The system is a closed-world planning prototype, not a live booking service or a source of real-world travel requirements.
