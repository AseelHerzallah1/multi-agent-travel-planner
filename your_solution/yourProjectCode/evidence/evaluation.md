# Baseline vs multi-agent evaluation

Baseline date: 2026-12-28. Final multi-agent live runs: 2026-12-29. Model for both systems: local Ollama `qwen2.5:7b`. Cloud cost is not applicable. Token and latency figures below are measured from saved run artifacts.

The baseline had no tools. The submitted multi-agent results come from the complete hybrid system: four specialists, a Travel Agent coordinator, fixture lookup, deterministic costing and scheduling, an independent checker, bounded search, and a destination-level infeasibility certificate. The improvement over the baseline is therefore not attributable solely to the number of agents. Compute budgets are also not identical.

The single-agent baseline was not rerun for this final pass. Historical baseline artifacts remain under `your_solution/stage1-single-agent/runs/`.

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
| Latency | 158.42 s | 599.66 s summed LLM calls | 261.51 s | 756.27 s summed LLM calls |
| Tokens | 8044 prompt + 719 completion | 16949 prompt + 1092 completion | 8034 prompt + 1123 completion | 17523 prompt + 1136 completion |

Baseline sources: `your_solution/stage1-single-agent/runs/s2/` and `runs/s3/`.  
Final multi-agent sources: `your_solution/outputs/trip_plan_s2.json`, `trip_plan_s3.json`, and `evidence/runs/s2_20261229T122823Z.json`, `s3_20261229T124106Z.json`.

s1 final run: ETH, H-ETH-1, total 13910, 4 activities, 677.54 s summed LLM calls, 17523 prompt + 1061 completion tokens. Source: `evidence/runs/s1_20261229T121815Z.json`.

## What improved

1. **Passport and destination legality.** Baseline s2 declared Athens feasible even though Yael's passport expires 2027-05-20 and Athens on s2 needs validity through 2027-06-15. The team run selected Eilat, which has no passport rule. On s2 the certificate also excluded London because its lower bound of 21305 exceeds the 17500 group budget.
2. **Output contract.** Baseline transport used `id` instead of `transport_id`, lodging had no rooms, and budget was copied from the scenario cap. The team output uses fixture IDs, room assignments, and a recomputed total of 13910.
3. **s3 destination and Dana steps.** Baseline s3 returned all three cities and hotel H-LON-2 with 18 steps. The team run used one destination and H-ETH-1 with 0 steps.
4. **Soft wishes.** Final s1/s2/s3 plans put Noa in quiet H-ETH-1, include nature A-ETH-01, and include nightlife A-ETH-07 for Itai. `tradeoffs` is empty because those wishes are actually present in the serialized plans.

## What did not improve, or cost extra

- Multi-agent s2 used more wall-clock LLM time than the baseline (599.66 s vs 158.42 s) because six specialist/coordinator calls ran sequentially.
- Final feasible traces for s1, s2, and s3 contain no `veto`. The official validator warns about that and still passes. No veto was added after the fact. An earlier genuine s2 run did veto `personal budget: ran cost 3320 > cap 3200`; that historical trace remains in `evidence/runs/s2_20261228T200753Z.json` and `evidence/outputs_validator_pass_20261228/`.
- The itinerary specialist proposed a 5-selection preference slate. Deterministic ranking found richer legal candidates with 12 activities on s1/s3 (total 17540) and 10 activities on s2 (total 16140). The coordinator kept the specialist slate because its score was within 0.35 of the best ranked candidate. The submitted feasible plans therefore still contain 4 activities and total 13910.
- Specialist text is still sometimes imprecise. Trace summaries can mis-assign dietary or step notes. Fixture IDs and the independent checker remain the source of truth.
- Search is bounded. It is not a proof of global optimality over every activity combination.

## s4 infeasibility and alternatives

The 2026-12-29 s4 run used the fixture-derived certificate. ETH is blocked by `abroad_only`, ATH is blocked by Yael's passport rule, and London's lower bound before activities is 21305 ILS, which exceeds the 17000 budget by 4305 ILS. The accessibility specialist issued a live `veto` on that pre-screen. The Travel Agent then escalated in round 1.

The submitted output is `infeasible` with four complete alternatives:

| Relaxation | Destination | Total ILS | Measured impact |
|---|---|---|---|
| passport | ATH | 14485 | Within 17000; Ran 2765; conditional on renewing/fulfilling Yael's passport rule |
| abroad_only | ETH | 9815 | Domestic alternative; Ran 1825 |
| budget | LON | 22185 | Extra group budget 5185 vs 17000; Ran 4315, within the 4500 personal cap |
| everyone_travels | ATH | 11160 | Yael left behind; Ran 2765 |

Each alternative was rechecked with only its declared relaxation. Budget-relaxation ranking used the actual extra group budget plus any personal-cap overrun. The official validator checks alternative structure and constraints; it does not itself prove that the original trip is impossible. The infeasibility claim here rests on the certificate, not on a missing search result.

s4 live source: `evidence/runs/s4_20261229T124254Z.json` — 1 LLM call, 96.12 s, 1766 prompt + 351 completion tokens.

## Isolated accessibility specialist

The 2026-12-29 isolated accessibility call used a real s2/ETH candidate plan and the actual independent checker result (`ok: true`). The specialist returned `approve`. Measured usage: 1303 prompt + 51 completion tokens. Artifacts: `stage3-agents/accessibility/test_input.json`, `test_output.json`, and `evidence/specialists/accessibility_s2.json`.

## Validator and tests

- Official validator: all four final scenarios passed. s1, s2, and s3 still warn that the traces contain no `veto`.
- Internal `python -m trip_agents check`: all four final plans and traces passed.
- `pytest your_solution/yourProjectCode/tests`: 37 passed.

## Historical evidence preserved

The previous submission outputs were copied to `evidence/outputs_before_final_live_20261229/` before the final live overwrite. The previous isolated accessibility artifacts were copied to `evidence/specialists_before_final_live_20261229/`. Earlier timestamped coordinator runs remain under `evidence/runs/`.
