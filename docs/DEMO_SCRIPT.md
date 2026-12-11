# 5-minute demo video script

Recorded on the laptop in PyCharm, with the terminal open at the repo root (`C:\Users\hp\PycharmProjects\shell-redaction`). Every live command below finished in under 2 seconds in testing.

## Before recording

1. `pip install networkx python-sat scipy numpy matplotlib pytest`
2. Run every command in this script once, so nothing is installed or compiled during the take. Then delete the `demo_*` files it created.
3. Open these tabs in PyCharm:
   - `README.md`, `docs/RESULTS.md` and `lockforge/judge_results/README.md`.
   - The plots `results/plots/E5_strategies.png`, `E2_shrink.png` and `E7_sat_attack.png`.
   - The paper PDF, at Fig. 4.
4. Set the terminal font large enough to read in the video, and close notifications.

## Script

| Time | On screen | What to say |
|---|---|---|
| 0:00-0:30 | Paper PDF, Fig. 4. Then the top of `README.md`. | "I reproduced SheLL, a DATE 2023 hardware redaction paper, with the LockForge workflow. SheLL hides a part of the design that is mostly routing, plus a little logic attached to it, inside a small eFPGA fabric. The routing goes onto MUX chains, the logic onto LUTs, and every resource the bitstream doesn't use is removed. Fig. 4 shows the eight steps, and my code follows them on gate-level BENCH netlists." |
| 0:30-1:10 | Terminal: `python shell_redact.py --in benchmarks/golden/s27.bench --out demo_s27.bench --key-out demo_s27.json --seed 1`. Then open `demo_s27.bench` and scroll to the `cfg_` inputs and the `MUX` lines under `# ---- eFPGA fabric (SheLL) ----`. | "This is the fixed CLI from the assignment. On s27 it redacts 4 gates: 2 routing hubs and 2 logic cells directly next to them. Every configuration bit becomes a new input, cfg_0 and up. Here is a MUX chain choosing one of four candidate wires, and here is a LUT, a MUX tree over its truth-table bits." |
| 1:10-1:45 | Terminal: `python tools/check.py --golden benchmarks/golden/s27.bench --locked demo_s27.bench --key demo_s27.json`. Point at `B1 ... UNSAT (equivalent)`, `B2_corrupting_share = 1.0`, `S_all: PASS`. | "The checker is separate from the implementation: its own parser, simulator and SAT solver. With the correct key, SAT proves the redacted netlist equivalent to the original. All 100 random wrong keys break the output, and the structure checks pass." |
| 1:45-2:30 | Terminal: `python shell_redact.py --in benchmarks/golden/c432.bench --out demo_c432.bench --key-out demo_c432.json --seed 1`. Open `demo_c432.json` and show the `summary` block near the top: `tfr_coverage`, `route_share`, `lgc_at_depth0`, `mux_chains`, `fit`, `bitstream`, `fallbacks: []`. | "On c432 the summary shows what the paper asks for. The selection covers 100 percent of the circuit, so well over the 50 percent minimum. 86 percent of what's redacted is routing. Every logic cell sits directly on a routing hub. Shrinking takes the bitstream from 850 to 268 bits, and mapping the routing onto LUTs instead of MUX chains would need 1,360. There are no fallbacks." |
| 2:30-3:00 | `lockforge/rounds/round9_report.txt`: the `overall: CORRECT pass 20/20` line, then Part B with `M2=` counts. | "Round 9 is the final run: 20 of 20 ISCAS circuits pass, with SAT proofs for 19 and simulation for the c6288 multiplier. Part B reruns four circuits with wider chains so the M4 and M2 cascade is exercised too, and all four pass." |
| 3:00-3:40 | `results/plots/E5_strategies.png`, then `E2_shrink.png`. Then `docs/RESULTS.md`, section 3, the "reversed" table. | "Against the paper's no-strategy baselines, SheLL has lower area, power and delay on all seven test circuits. Shrinking also removes every configuration bit an attacker could drop without an attack. Some trends come out reversed. In a gate netlist a wire costs nothing, so SheLL's routing-heavy selection adds MUX chains, while in the paper the routing is real crossbar logic. The overhead savings here come from MUX chains and shrinking, not from the selection." |
| 3:40-4:15 | Terminal: `python attacks/sat_attack.py --locked results/suite/s298_redacted.bench --golden benchmarks/golden/s298.bench --key results/suite/s298_key.json --timeout 60`. Then `results/plots/E7_sat_attack.png`. | "Here is my oracle-guided SAT attack on s298. A small fabric of 180 bits breaks in about a second, and the recovered key is proven correct. In the plot, from s298 up, SheLL resists longer than random locking at the same key size, and fabrics of 450 bits and more survive the 300-second limit. The paper reports nothing broken in 48 hours, but its fabrics are much larger." |
| 4:15-4:45 | The `lockforge/` folder: `rounds/round1..9`, `versions/v1..v7`, `03_bcsrp_checklist.yaml`. Then `lockforge/judge_results/README.md` with the result table. | "This is the LockForge record: nine refinement rounds with real run reports, seven code versions, and an append-only checklist. Gemini judged the code without seeing the paper and gave it 10 out of 10, with all ten true/false answers correct. Its only false item was the SAT and overhead evaluation, which lives in separate scripts outside the judged file." |
| 4:45-5:00 | `README.md`, section "Missing tools and data". | "FABulous, the RTL benchmarks and the commercial tools were replaced by a Python fabric model, ISCAS circuits and simple area, delay and power proxies. The README lists each substitute and where to plug the original back in. Thanks." |

## If something goes wrong during the take

- If a command fails, show the saved output instead: `results/suite/c432_key.json` and `lockforge/rounds/round9_report.txt` hold the same results.
- If a step runs long, cut to the next row. Every number quoted above is in `docs/RESULTS.md`.
