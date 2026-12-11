# Results

All numbers come from `shell_redact.py` v7, checked by `tools/check.py`. Raw data is in `results/*.json` and `results/*.csv`, plots in `results/plots/`, logs in `results/logs/`. Overheads are normalized to the golden netlist:
- Area: NAND2-equivalent area, including one storage cell per configuration bit.
- Delay: logic depth.
- Power: a toggle-count proxy.

These stand in for the paper's Genus/Innovus numbers on SkyWater 130 nm, so only the direction of each trend is compared with the paper. The implementation follows the eight-step SheLL flow of Sec. IV (Fig. 4) of the paper. The code docstring and the original checklist references say "Sec. III" for this flow (and "Sec. IV" for the evaluation, which is Sec. V); see the erratum in the README.

## 1. Correctness on 20 circuits (round 8, repeated in round 9: `lockforge/rounds/round9_report.txt`)

- 20/20 CORRECT on ISCAS-85 (c17 to c7552) and ISCAS-89 (s27 to s5378).
- B1 is proven by SAT for 19 circuits. The global miter finished within 23 s on each, and no circuit hit the 300 s cap. c6288 is checked by simulation only (2,048 random vectors), as instructed.
- B2: every one of the 100 random wrong keys corrupts the outputs on all 20 circuits. B6: 79.5% to 100% of single-bit flips corrupt the outputs; the rest are don't-care bits.
- Every `key.json` summary shows:
  - TfR coverage from 0.53 (s298) to 1.00.
  - ROUTE share from 0.70 to 0.87.
  - Every LGC cell at depth 0.
  - All chains are M4 (width 4). Round 9 adds c432, s298, c880 and c2670 with width-6 and width-7 chains (M4+M2+M2 and M4+M4): all 4 are SAT-proven equivalent, with 46 to 528 M2 cells per circuit and all structure checks passing (`lockforge/rounds/round9_report.txt`, `results/suite_wide/`).
  - Empty `fallbacks`.
- The fit loop grew the fabric on 10 of 20 circuits, every time because of a pin shortage. The largest growth was c5315 and c7552, three iterations each.

## 2. Bitstream: MUX chains and shrinking (Table I and step 8)

| Circuit | With MUX chains, before → after shrink | ROUTE on CLB LUTs, before → after shrink |
|---|---|---|
| c432 | 850 → 268 | 3,216 → 1,360 |
| c880 | 1,942 → 450 | 7,472 → 2,256 |
| c3540 | 7,886 → 2,082 | 30,832 → 11,770 |
| c7552 | 17,342 → 5,736 | 66,160 → 27,982 |
| s5378 | 10,194 → 4,058 | 37,648 → 18,394 |

All 20 circuits are in `results/suite/suite_summary.json`.
- Shrinking removes 62% to 78% of the bitstream on the 9 circuits of E2.
- Normalized area after shrinking is 2.5 to 4.2 times lower (for example c880: 34.4 → 8.8).
- Before shrinking, 33% to 59% of the cfg bits sit in logic that reaches no output, so an attacker could drop them without any attack. After shrinking the share is 0% on every circuit (`results/E2_shrink.json`). This is the paper's stated reason for step 8, measured directly.
- With the same mapping, routing on CLB LUT selectors needs 5.2 times more bits on average after shrinking, which is the direction of Table I.

## 3. Sweeps and the paper's trends (`results/trend_comparison.md`)

Seven circuits (c432, c880, c1908, c2670, c3540, s641, s1238), 3 seeds each. The table shows means over circuits and seeds; the verdicts in the next section are counted per circuit.

| Case | Area | Power | Delay | Pins | LUTs | ROUTE share | Key bits |
|---|---|---|---|---|---|---|---|
| c1 {l,l,l,l,h,l} | 5.38 | 1.70 | 1.76 | 96 | 47.6 | 0.695 | 464 |
| c2 {h,h,h,h,h,l} | 10.18 | 2.41 | 2.27 | 202 | 65.0 | 0.794 | 1,000 |
| c3 {h,h,l,l,l,l} | 10.90 | 2.40 | 2.06 | 209 | 70.9 | 0.800 | 1,079 |
| c4 {h,h,l,l,h,h} | 10.92 | 2.39 | 2.14 | 194 | 67.6 | 0.816 | 1,079 |
| c5 {h,h,l,l,h,l} (SheLL) | 10.69 | 2.45 | 2.08 | 212 | 70.9 | 0.810 | 1,050 |
| depth 0 (SheLL) | 10.69 | 2.45 | 2.08 | 212 | 70.9 | 0.810 | 1,050 |
| depth 1 | 11.05 | 2.60 | 2.09 | 280 | 69.3 | 0.805 | 1,109 |
| depth 2 | 10.63 | 2.55 | 2.03 | 248 | 69.6 | 0.807 | 1,032 |
| case 1: no strategy, ROUTE on LUTs, no shrink | 101.01 | 11.00 | 3.19 | 165 | 52.9 | 0.753 | 10,981 |
| case 3: no strategy, MUX chains, no shrink | 29.17 | 5.56 | 2.78 | 165 | 52.9 | 0.753 | 2,887 |
| case 4: SheLL | 10.69 | 2.45 | 2.08 | 212 | 70.9 | 0.810 | 1,050 |
| SheLL without shrinking | 33.89 | 5.93 | 2.67 | 212 | 70.9 | 0.810 | 3,572 |
| SheLL with ROUTE on LUTs | 45.82 | 5.03 | 2.46 | 212 | 70.9 | 0.810 | 5,410 |
| random selection, MUX chains, shrunk | 7.45 | 2.02 | 2.09 | 165 | 52.9 | 0.753 | 712 |

### Trends that agree with the paper

- Table IV: SheLL has lower area, power and delay than no-strategy case 1 (OpenFPGA-like) and case 3 (MUX chains without shrinking) on 7/7 circuits for all three metrics.
- Step 8: shrinking lowers all three metrics on 7/7.
- Table I: routing on MUX chains beats routing on CLB LUTs on 7/7 (bits, area and delay).
- Table VII mechanism: LGC away from the ROUTE needs more fabric pins on 6/7 circuits (depth 1 and depth 2). This is the "back-and-forth inlet/outlet (+ extra pins)" the paper names.
- Table VI, c3 vs c5: a near tie in the paper (0.01 apart) and a near tie here, with area agreeing on 5/7.

### Trends that come out reversed or partly reversed

| Trend | Paper | Ours (per circuit, area / power / delay) |
|---|---|---|
| c1 (low degree) vs c5 | c1 worse on 5/5 | reversed: c1 cheaper on 7/7 / 7/7 / 5/7 |
| c4 (high LUTR) vs c5 | c4 worse on 5/5 | partly reversed: 3/7 agree, 1 reversed, 3 ties (area); power reversed on 4/7 |
| c2 (high closeness/betweenness) vs c5 | c2 worse or equal on 5/5 | partly reversed: area 2/7 agree, 4 reversed; delay agrees 6/7 |
| depth 1 vs depth 0 overhead | depth 1 worse on 3/3 | partly reversed: area 5/7 and power 6/7 agree, delay 4/7 reversed |
| depth 2 vs depth 0 overhead | depth 2 worse on 3/3 | partly reversed: area 4/7 reversed, power agrees 6/7, delay 4/7 reversed |
| SheLL selection vs random selection (both with MUX chains and shrinking) | selection lowers overhead (Tables IV-VI) | reversed on area and power (7/7); random selection is cheaper |
| c5 rank by area | rank 1 on 3/5, rank 2 on 2/5 | rank 3 to 5 |

### Why they reverse

The cause is in the data. Every configuration fills the same LUT budget, and selections that favour high-degree nodes, as c5 and SheLL do by design (rule i, aim 2), pull in more routing: more pins (212 vs 96 for c1, 212 vs 165 for random) and a higher ROUTE share (0.81 vs 0.70 and 0.75). In the paper the ROUTE being redacted is real logic, an AXI crossbar's MUX-based arbitration. Moving it onto MUX chains mostly replaces existing multiplexers, so more ROUTE costs little. In a gate-level BENCH netlist, a wire costs nothing, and every connection moved into the fabric adds a MUX chain and its configuration bits (assumption A8). More ROUTE therefore means more overhead here.

So the selection works as intended (higher ROUTE share, every LGC cell at depth 0, coverage met), but its overhead benefit does not transfer to flat gate netlists. In this reproduction, SheLL's overhead advantage over no-strategy redaction comes entirely from MUX chains and shrinking. Testing the selection claim properly needs RTL designs with real crossbars, which the BENCH-only workflow cannot provide.

## 4. Redacted fraction (E6)

With SheLL defaults, normalized area grows with the LUT budget. At about 1% to 2% of the gates, c7552 costs 2.2 to 3.5 times the golden area and c5315 3.3 to 3.9 times. The paper reports 1.3 to 1.8 times for a small redacted part of a full SoC.

The 50% coverage rule also sets a minimum fabric size. On s5378 at 1% and 2%, and on c5315 at 1%, the budget cannot reach 50% coverage, so those runs exceed it and record a fallback. The default 10% budget has no fallback on any circuit.

## 5. SAT attack (E7)

See `results/E7_sat_attack.json` and `results/plots/E7_sat_attack.png`. The attack is our own oracle-guided SAT attack with a 300 s timeout (the paper used 48 h). Every key it reported as recovered was proven equivalent to the golden circuit by SAT.

Baselines use the same number of key bits as SheLL: random XOR/XNOR key gates, capped at one per gate, so small circuits get fewer bits, and random LUT insertion (Fig. 1a of the paper). DIP = distinguishing input pattern.

| Circuit | SheLL bits | SheLL | Random XOR locking (bits) | Random LUT insertion (bits) |
|---|---|---|---|---|
| c17 | 36 | broken, 0.04 s (14 DIPs) | broken, 0.00 s (6) | broken, 0.04 s (24) |
| s27 | 36 | broken, 0.05 s (17 DIPs) | broken, 0.02 s (10) | broken, 0.08 s (36) |
| s298 | 180 | broken, 2.3 s (68 DIPs) | broken, 0.11 s (119) | broken, 0.37 s (180) |
| c499 | 196 | broken, 20.0 s (147 DIPs) | broken, 6.2 s (196) | broken, 7.3 s (196) |
| c432 | 268 | broken, 52.3 s (232 DIPs) | broken, 1.8 s (160) | broken, 2.6 s (268) |
| c880 | 450 | timeout at 300 s (108 DIPs) | broken, 10.4 s (383) | broken, 3.5 s (450) |
| s641 | 612 | timeout at 300 s (301 DIPs) | broken, 1.5 s (379) | broken, 7.8 s (612) |
| c1355 | 612 | timeout at 300 s (115 DIPs) | timeout (546) | broken, 258.6 s (612) |
| c1908 | 1,328 | timeout at 300 s (52 DIPs) | timeout (880) | timeout (1,328) |

- On the two toy circuits (c17, s27) every scheme falls in under 0.1 s, and the differences there are noise. From s298 up, at equal key size, SheLL took 2.7 to 20 times longer than random LUT insertion where both broke (s298, c499, c432). It survived 300 s on c880 and s641, where both baselines broke within 11 s, and on c1355, where random LUT insertion broke after 259 s.
- This differs from the paper, which reports that no fabric was broken in 48 h. Here the small fabrics (36 to 268 bits, 3 to 16 LUTs) break within 52 s. The paper's fabrics redact whole AXI crossbars and modules, far larger than a 10% slice of an ISCAS circuit. Fabrics of 450 bits and more survived our 300 s timeout, but 300 s is not 48 h, so this does not show they would survive the paper's budget.
- Every key the attack reported as recovered was proven equivalent to the golden circuit by SAT, which validates the attack itself.

## 6. Judge (LockForge step 5)

Gemini, acting as LLM-B without the paper, scored `shell_redact.py` v7 against the BCSRP checklist using the round 9 report. Result: score 10 (B 7/7, C 13/14, S 13/13, R 1.0, P 0) and T/F 10/10. That meets the acceptance rule: score >= 8, T/F >= 8/10, and all local runs pass. The replies and the marking are in `lockforge/judge_results/`.

The judge marked one item FALSE: C9, the oracle-guided SAT attack and the overhead normalized to the golden netlist. Its stated reason was that `shell_redact.py` contains neither. That is correct for the file it was given. Both parts exist in separate tools that were outside the judged file:
- `attacks/sat_attack.py`: SAT attack results in section 5 of this file (`results/E7_sat_attack.json`).
- `tools/metrics.py`: area, delay and power proxies in sections 2 to 4 (`results/E1_overhead.json` to `results/E6_fraction.json`).

The submitted `shell_redact.py` is byte-identical to the judged version (`lockforge/versions/shell_redact_v7.py`).

