# Baseline vs multi-agent evaluation

Date: 2026-12-28. Model for both systems: local Ollama `qwen2.5:7b`, `num_ctx=16384`. Cloud cost is not applicable. Token and latency figures below are measured from saved run artifacts.

The baseline had no tools. The submitted multi-agent results come from the complete hybrid system: four specialists, a Travel Agent coordinator, fixture lookup, deterministic costing and scheduling, an independent checker, and bounded search. The improvement over the baseline is therefore not attributable solely to the number of agents. Compute budgets are also not identical.

## Official scenarios s2 and s3

| Check | Baseline s2 | Multi-agent s2 | Baseline s3 | Multi-agent s3 |
|---|---|---|---|---|
| Parsed as official `trip_plan` | No | Yes | No | Yes |
| Destination grounded and legal | ATH, passport fail for Yael | ETH | `["ETH","ATH","LON"]` | ETH |
| Hard-constraint checker | Fail | Pass | Fail | Pass |
| Official validator | Not a valid submission file | Pass | Not a valid submission file | Pass |
| Group total recomputed from fixtures | Claimed `budget: 17500` | 13910 | Claimed `budget: 30000` | 13910 |
| Per-traveler cap | Not computable from the raw schema | Ran 2680 / cap 3200 | Not computable | Ran 2680 / cap 6000 |
| Quiet lodging for Noa | H-ATH-2, not quiet | H-ETH-1, quiet | Mixed / invalid | H-ETH-1, quiet |
| Latency | 158.42 s | 960.57 s summed LLM calls | 261.51 s | 171.14 s summed LLM calls |
| Tokens | 8044 prompt + 719 completion | 16949 prompt + 1006 completion | 8034 prompt + 1123 completion | 17523 prompt + 1013 completion |

Baseline sources: `your_solution/stage1-single-agent/runs/s2/` and `runs/s3/`.  
Multi-agent sources: `your_solution/outputs/trip_plan_s2.json`, `trip_plan_s3.json`, and `evidence/runs/s2_20261228T205604Z.json`, `s3_20261228T211237Z.json`.

## What improved

1. **Passport and destination legality.** Baseline s2 declared Athens feasible even though Yael's passport expires 2027-05-20 and Athens on s2 needs validity through 2027-06-15. The team run selected Eilat, which has no passport rule.
2. **Output contract.** Baseline transport used `id` instead of `transport_id`, lodging had no rooms, and budget was copied from the scenario cap. The team output uses fixture IDs, room assignments, and a recomputed total of 13910.
3. **s3 destination and Dana steps.** Baseline s3 returned all three cities and hotel H-LON-2 with 18 steps. The team run used one destination and H-ETH-1 with 0 steps.
4. **Soft wishes.** Final s1/s2/s3 plans put Noa in quiet H-ETH-1, include nature A-ETH-01, and include nightlife A-ETH-07 for Itai. `tradeoffs` is empty because those wishes are actually present in the serialized plans.

## What did not improve, or cost extra

- Multi-agent s2 used more wall-clock LLM time than the baseline (960.57 s vs 158.42 s) because six specialist/coordinator calls ran sequentially.
- Final feasible traces for s1, s2, and s3 contain no `veto`. The official validator warns about that and still passes. An earlier genuine s2 run did veto `personal budget: ran cost 3320 > cap 3200` and then revised; that trace is preserved in `evidence/runs/s2_20261228T200753Z.json` and `evidence/outputs_validator_pass_20261228/`. The later s2 run selected H-ETH-1 with a cheaper activity slate, so Ran stayed at 2680 and no hard veto was required.
- Specialist text is still sometimes imprecise. The isolated itinerary output proposed A-ETH-07 on the return date 2027-03-15; the deterministic scheduler dropped that slot. Trace summaries can also mis-assign dietary notes. Fixture IDs and the independent checker remain the source of truth.
- Search is bounded. It is not a proof of global optimality over every activity combination.

## s4 infeasibility and alternatives

Checked skeleton search found 0 feasible plans under the original s4 constraints. The submitted output is `infeasible` with four complete alternatives:

| Relaxation | Destination | Total ILS | Measured impact |
|---|---|---|---|
| passport | ATH | 14485 | Within 17000; conditional on renewing/fulfilling Yael's passport rule |
| abroad_only | ETH | 9815 | Domestic alternative |
| budget | LON | 22185 | Extra group budget 5185 vs 17000 |
| everyone_travels | ATH | 11160 | Yael left behind |

Each alternative was rechecked with only its declared relaxation. The official validator checks alternative structure and constraints; it does not itself prove that the original trip is impossible. The historical s4 submission claimed infeasibility from bounded search plus destination blockers. A later offline certificate, derived from the same fixtures, shows that ETH is blocked by `abroad_only`, ATH is blocked by Yael's passport rule, and London's lower bound before activities is 21305 ILS, which exceeds the 17000 budget by 4305 ILS. That certificate was not used to rewrite the historical s4 output.

## Validator and tests

- Official validator: `evidence/official_validator_20261228.txt` — all four scenarios passed.
- Internal `python -m trip_agents check`: all four plans and traces passed.
- `pytest your_solution/yourProjectCode/tests`: 16 passed.

## Later offline engineering pass

A later review pass hardened the checker, coordinator, infeasibility certificate, and itinerary ranking. It did not rerun baseline, specialist, or coordinator LLM commands, and it did not overwrite the historical outputs in `your_solution/outputs/` or the saved live traces. Those files remain evidence of the earlier hybrid runs. Regenerating submission artifacts after the code changes requires new live runs listed in the project README.
