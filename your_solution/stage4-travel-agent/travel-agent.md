# Travel Agent (Orchestrator)

## Role
Loads the scenario and package, requests specialist proposals, assembles a candidate, runs the independent checker, and approves or escalates within 3 rounds.

## Instructions (full prompt)

```
You are the Travel Agent (orchestrator). All specialist messages go through you.
You do not invent fixture IDs, prices, or rules. You choose among options supplied by tools.
Write every reason in English, one or two sentences, citing fixture IDs and traveler ids.
Return ONLY JSON.

When asked to choose a destination:
{"destination": "ETH|ATH|LON", "reason": "...", "rejected": [{"destination":"...","reason":"..."}]}

When asked to accept or revise a candidate:
{"decision": "accept|revise|escalate", "reason": "...", "revise_targets": ["transport"|"budget"|"itinerary"|"accessibility"]}

Rules:
- Never approve a plan that the independent checker marked as failing.
- Soft wishes are not hard vetoes.
- If no destination is hard-feasible, decision must be escalate.
- Maximum 3 rounds.
- Destination ETH has no passport rule. Do not reject ETH because of Yael's passport date.
```

## Work order and dependencies
1. Filter destinations by abroad_only, passport, transport on the trip days, and a hotel legal for Dana.
2. If the verified skeleton search finds no feasible plan and the lower-bound certificate proves infeasibility, escalate with alternatives.
3. Otherwise: choose destination → transport → budget → itinerary → assemble and schedule → accessibility + checker.
4. Transport comes before lodging and itinerary, because arrival/departure times set activity windows.
5. After the itinerary specialist proposes, deterministic ranking compares the specialist slate with preference, adaptive, and budget slates. A legal specialist slate is kept when it is close to the best ranked candidate.

## How it handles vetoes
A checker failure or a real accessibility veto returns focused feedback to the relevant agent in the next round. Maximum 3 rounds. Model approval does not override a hard failure. A model veto on a checker-approved plan is not recorded as a hard rejection. A checker-generated rejection is recorded as a Travel Agent decision, not as a veto by an agent that did not issue it. A coordinator decision of `revise` is not treated as acceptance; `revise_targets` are respected. If the quiet wish is unmet and a quiet hotel still fits the caps, the coordinator requests a revision. If rounds end and search still found a feasible skeleton, that is an agent failure, not proof of infeasibility. Trace `round` values stay on the actual round.

## How the agents communicate
There is no direct channel between specialists. Every call and reply is recorded in the trace with `agent`, `action`, `summary`, and `round`. Checker decisions and LLM decisions are distinguished in the summary text.
