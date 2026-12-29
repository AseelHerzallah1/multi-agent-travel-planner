# Failure log

The single agent ran on s2 and s3 with `qwen2.5:7b` through Ollama and no tools. Raw output is stored unchanged under `runs/`. No output was repaired and no failure was invented.

The first s2 attempt with the default context window returned an object that was not a plan (`runs/s2_attempt1_default_ctx/`). An attempt with `num_ctx=32768` timed out (`runs/s2_attempt2_timeout_32k/`). The binding runs are `runs/s2/` and `runs/s3/` with `num_ctx=16384`.

## Failure 1: Athens despite Yael's passport
- **Scenario:** s2
- **What happened:** The agent declared `feasible` and chose Athens, even though Yael's passport does not meet the 3-month rule.
- **Quote from the output:**
  > `"status": "feasible", "destination": "ATH"`
  > `"traveler_ids": ["noa", "dana", "itai", "ran", "yael"]`
- **Why this is a failure:** According to `rules.json`, Athens requires validity until 3 months after departure. s2 departs on 2027-03-15, so validity is required through 2027-06-15. Yael's passport expires on 2027-05-20. The independent checker recorded: `passport: yael expires 2027-05-20, ATH requires validity through 2027-06-15`.
- **What it taught:** A compliance agent with veto power over passports and documents is needed before destination choice.

## Failure 2: Plan does not match the schema, and lodging has no rooms
- **Scenario:** s2
- **What happened:** Even after a destination was chosen, the output was not a checkable `trip_plan`.
- **Quote from the output:**
  > `"transport": [{ "id": "T-ATH-F1", "direction": "outbound", ...}]`
  > `"lodging": [{ "id": "H-ATH-2", "price_per_night": 560, "total_price": 2800 }]`
  > `"budget": 17500`
- **Why this is a failure:** `transport_id` and `traveler_ids` are missing; there is no `check_in`/`check_out`/`rooms`; the budget is the scenario cap rather than a package calculation; `total_price: 2800` does not cover 5 travelers for 4 nights. The checker found 0 tickets and 0 beds for each traveler.
- **What it taught:** A budget/lodging agent must return room assignments, and cost must be computed deterministically rather than copied from model text.

## Failure 3: Mixed destinations, wrong weekdays, and a hotel Dana cannot enter
- **Scenario:** s3
- **What happened:** The agent did not choose one destination. It returned all three destinations together, changed operating days, and did not build an itinerary.
- **Quote from the output:**
  > `"destination": ["ETH", "ATH", "LON"]`
  > `"days": ["wed"]`
  > `"id": "H-LON-2"` with `"steps": 18`
  > `"days": ["wed"]` on `T-ETH-F1`
- **Why this is a failure:** s3 starts on 2027-03-21 (Sunday), not Wednesday. `days: ["wed"]` contradicts the transport package. `H-LON-2` with 18 steps is blocked for Dana (`max_steps: 10`). There are no itinerary items, and `budget` was again copied from the scenario cap (30000).
- **What it taught:** Transport and accessibility agents must work on one destination, with real service days and the step limit.

## Failure 4 (additional): London document and preference tradeoffs without a basis
- **Scenario:** s2
- **Quote from the output:**
  > `"documents": [{ "id": "DOC-UK-ETA", ... "total_fee": 375 }]`
  > `"alternative": "בר ומועדון \"אלמוג\" - 90 ש"`
  > `"name": "irlines בגזי"`
- **Why this is a failure:** ETA is required for London, not Athens. Itai's alternative points to an Eilat activity while the destination is Athens. The activity name was corrupted.

## What you learned
The single agent failed both hard rules (passport, steps, single destination) and the output contract (IDs, rooms, budget calculation). The team was therefore split into transport, budget and lodging, itinerary, and accessibility/compliance agents, with a Travel Agent that routes messages and an independent checker that does not trust model approval.
