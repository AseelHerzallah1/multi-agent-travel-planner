# Stopping, veto, and human-escalation rules

## Round limit
Up to 3 revision rounds. Trace `round` stays between 1 and 3 and does not decrease.

## When the plan is ready (`feasible`)
The independent checker passes the serialized output: package IDs, transport on service days, one bed every night, itinerary without overlap, steps, diet, passport and documents, group and personal budget. The Travel Agent records `approve`. A coordinator `revise` decision is not approval.

## When to stop and ask Noa (`infeasible`)
When no plan satisfies every constraint together and the fixture-derived certificate proves infeasibility: destination blockers plus lower bounds for transport, room capacity and prices, required nights, local transport, and documents. The output includes Hebrew `violated_constraints`, `question_for_human` to Noa, and at least two complete alternatives with `relaxes`. Each alternative is checked against every constraint that was not relaxed. A passport relaxation is presented as a condition to renew or fulfill the document, not as permission to ignore it without a decision. An unsuccessful bounded search without a certificate is not treated as proven infeasibility.

## What it does not do
It does not silently relax a constraint. It does not invent a price or ID. It does not present a model failure as trip infeasibility. It does not approve a plan only because a model wrote feasible. Tradeoffs in the output are written only from the actual plan, including a hotel that is not quiet if that is what was chosen.
