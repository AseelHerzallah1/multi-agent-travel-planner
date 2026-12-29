# 2–3 minute demo outline

1. **Single-agent failure.** Open `your_solution/stage1-single-agent/runs/s2/raw_response.txt`. Show `"destination": "ATH"` with `"status": "feasible"` and Yael's passport `2027-05-20`. Athens on s2 needs validity through `2027-06-15`.
2. **Team and a real specialist output.** Show `stage2-team-design/team-diagram.md`, then `stage3-agents/transport/test_output.json` (`T-ETH-F1` / `T-ETH-R1`), `stage3-agents/budget/test_output.json` (quiet `H-ETH-1` as `L2`), and `stage3-agents/accessibility/test_output.json` (approve after the independent check passed).
3. **Checked result.** Open `your_solution/outputs/trip_plan_s2.json` (ETH, quiet H-ETH-1, total 13910) and `trace_s2.json`. For a genuine earlier Ran-cap veto, open `evidence/outputs_validator_pass_20261228/trace_s2.json` (`personal budget: ran cost 3320 > cap 3200`). Then open s4: Hebrew constraints, the question to Noa, and alternatives with measured totals 14485 / 9815 / 22185 / 11160.
4. **Validator.** Run `python instructions_and_data/selfValidationTool/validate.py` and `python -m trip_agents check`. Show `evidence/evaluation.md`.
