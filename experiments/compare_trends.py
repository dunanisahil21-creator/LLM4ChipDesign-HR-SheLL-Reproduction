#!/usr/bin/env python3
"""
Compare the DIRECTION of each trend in our sweeps with the paper's tables.
Absolute numbers are not comparable (ISCAS gate netlists and GE/depth/toggle proxies
vs. RTL SoCs on SkyWater 130 nm with Genus/Innovus), so only signs are compared.

Paper reference (SheLL, DATE 2023), normalized area/power/delay, lower is better:
  Table VI  c4 (high LUTR) worst on 5/5 benchmarks; c5 below c1 on 5/5; c5 <= c2 on 5/5
            (area tie on SPMV); c3 below c5 on 2/5 (FIR, SPMV, by 0.01 in area).
  Table VII depth 0 below depth 1 and depth 2 on 3/3.
  Table IV  case 4 (SheLL) below case 1 (no-strategy OpenFPGA) and case 3 (no-strategy
            FABulous) on 5/5.
  Table I   MUX chains need fewer configurable resources than CLB-mapped routing.
  Step 8    shrinking reduces the fabric.

  python experiments/compare_trends.py      -> results/trend_comparison.{md,json}
"""
import json
import os
from collections import defaultdict
from statistics import mean

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
METRICS = [("n_area", "area"), ("n_power", "power"), ("n_delay", "delay")]


def load(name):
    p = os.path.join(RES, f"{name}.json")
    return json.load(open(p)) if os.path.exists(p) else []


def means(rows):
    acc = defaultdict(list)
    for r in rows:
        for m, v in r.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                acc[(r["bench"], r["case"], m)].append(v)
    return {k: mean(v) for k, v in acc.items()}


def means_extra(rows, field):
    acc = defaultdict(list)
    for r in rows:
        acc[(r["bench"], r["case"], field)].append(r[field])
    return {k: mean(v) for k, v in acc.items()}


def trend(name, M, worse, better, paper, benches, metrics=METRICS):
    """Expect M[worse] > M[better] (better = lower overhead)."""
    out = {"trend": name, "expected": f"{worse} > {better} (lower is better)", "paper": paper, "per_metric": {}}
    verdicts = []
    for m, label in metrics:
        agree = disagree = tie = 0
        detail = {}
        for b in benches:
            a, c = M.get((b, worse, m)), M.get((b, better, m))
            if a is None or c is None:
                continue
            d = a - c
            detail[b] = round(d, 4)
            if abs(d) <= 0.005 * max(abs(a), abs(c), 1e-9):
                tie += 1
            elif d > 0:
                agree += 1
            else:
                disagree += 1
        n = agree + disagree + tie
        v = "agrees" if agree > disagree else ("REVERSED" if disagree > agree else "mixed")
        out["per_metric"][label] = {"agree": agree, "reversed": disagree, "tie": tie, "n": n,
                                    "verdict": v, "difference_worse_minus_better": detail}
        verdicts.append(v)
    out["verdict"] = ("agrees" if all(v == "agrees" for v in verdicts) else
                      "REVERSED" if all(v == "REVERSED" for v in verdicts) else
                      "partly reversed" if any(v == "REVERSED" for v in verdicts) else "mixed")
    return out


def main():
    E3, E4, E5, E2 = load("E3_objectives"), load("E4_lgc_depth"), load("E5_strategies"), load("E2_shrink")
    results = []
    if E3:
        M = means(E3)
        B = sorted({r["bench"] for r in E3})
        results += [
            trend("Table VI: c4 (high LUTR) vs c5", M, "c4", "c5", "c4 worse on 5/5", B),
            trend("Table VI: c1 (low degree) vs c5", M, "c1", "c5", "c1 worse on 5/5", B),
            trend("Table VI: c2 (high closeness/betweenness) vs c5", M, "c2", "c5", "c2 worse or equal on 5/5", B),
            trend("Table VI: c3 (low eigen) vs c5", M, "c3", "c5", "near tie: c5 lower on 3/5, c3 lower on 2/5 (by 0.01)", B),
        ]
        best = {}
        for b in B:
            vals = {c: M[(b, c, "n_area")] for c in ("c1", "c2", "c3", "c4", "c5") if (b, c, "n_area") in M}
            best[b] = sorted(vals, key=vals.get)
        results.append({"trend": "Table VI: rank of c5 by area (1 = lowest)", "paper": "c5 rank 1 on 3/5, rank 2 on 2/5",
                        "ours": {b: best[b].index("c5") + 1 for b in B}, "order": best})
    if E4:
        M = means(E4)
        B = sorted({r["bench"] for r in E4})
        results += [trend("Table VII: depth 1 vs depth 0", M, "depth1", "depth0", "depth 1 worse on 3/3", B),
                    trend("Table VII: depth 2 vs depth 0", M, "depth2", "depth0", "depth 2 worse on 3/3", B)]
        # the mechanism the paper names for Table VII: back-and-forth inlet/outlet (+ extra pins)
        P = means_extra(E4, "pins")
        results += [trend("Table VII mechanism: fabric pins, depth 1 vs depth 0", P, "depth1", "depth0",
                          "'back-and-forth inlet/outlet (+ extra pins)'", B, metrics=[("pins", "pins")]),
                    trend("Table VII mechanism: fabric pins, depth 2 vs depth 0", P, "depth2", "depth0",
                          "'back-and-forth inlet/outlet (+ extra pins)'", B, metrics=[("pins", "pins")])]
    if E5:
        M = means(E5)
        B = sorted({r["bench"] for r in E5})
        results += [trend("Table IV: case 1 (no strategy, OpenFPGA-like) vs case 4 (SheLL)", M,
                          "case1_nostrategy_openfpga_like", "case4_shell", "case 1 worse on 5/5", B),
                    trend("Table IV: case 3 (no strategy, MUX chains) vs case 4 (SheLL)", M,
                          "case3_nostrategy_muxchain", "case4_shell", "case 3 worse on 5/5", B),
                    trend("Ablation: SheLL without shrinking vs SheLL", M, "ablation_shell_noshrink", "case4_shell",
                          "step 8 reduces overhead (no number given)", B),
                    trend("Ablation: random selection vs SheLL selection (both shrunk, MUX chains)", M,
                          "ablation_random_shrink", "case4_shell", "selection drives overhead (Tables IV-VI)", B),
                    trend("Table I: ROUTE on CLB LUTs vs ROUTE on MUX chains (bitstream after shrink)", M,
                          "ablation_shell_lut_route", "case4_shell", "MUX chains need fewer resources",
                          B, metrics=[("key_bits", "bits_emitted_equivalent"), ("n_area", "area"),
                                      ("n_delay", "delay")])]
        # Table I bitstream comparison within one SheLL run: without vs with MUX chains
        agree = sum(1 for b in B if M[(b, "case4_shell", "bits_without_chains_post")] > M[(b, "case4_shell", "bits_with_chains_post")])
        results.append({"trend": "Table I: bitstream without vs with MUX chains (same SheLL mapping)",
                        "paper": "fewer resources with MUX chains", "agree": agree, "n": len(B),
                        "verdict": "agrees" if agree == len(B) else ("REVERSED" if agree == 0 else "mixed")})
    json.dump(results, open(os.path.join(RES, "trend_comparison.json"), "w"), indent=1)

    lines = ["# Trend comparison with the paper (direction only)", "",
             "Lower is better for every metric. A trend agrees when the case the paper finds worse is also worse in our runs "
             "(mean over seeds, per benchmark; differences under 0.5% count as ties).", "",
             "| Trend | Paper | Area | Power | Delay | Verdict |", "|---|---|---|---|---|---|"]
    for r in results:
        if "per_metric" in r:
            cells = []
            for lab in ("area", "power", "delay"):
                pm = r["per_metric"].get(lab)
                cells.append(f"{pm['agree']}/{pm['n']} agree" + (f", {pm['reversed']} reversed" if pm["reversed"] else "")
                             if pm else "n/a")
            if "bits_emitted_equivalent" in r["per_metric"]:
                pm = r["per_metric"]["bits_emitted_equivalent"]
                cells[1] = f"bits: {pm['agree']}/{pm['n']} agree"
            if "pins" in r["per_metric"]:
                pm = r["per_metric"]["pins"]
                cells = [f"pins: {pm['agree']}/{pm['n']} agree" + (f", {pm['reversed']} reversed" if pm["reversed"] else ""), "", ""]
            lines.append(f"| {r['trend']} | {r['paper']} | {cells[0]} | {cells[1]} | {cells[2]} | {r["verdict"]} |")
        elif "ours" in r:
            lines.append(f"| {r['trend']} | {r['paper']} | ranks: {r['ours']} | | | see ranks |")
        else:
            lines.append(f"| {r['trend']} | {r['paper']} | {r['agree']}/{r['n']} agree | | | {r["verdict"]} |")
    rev = [f"{r['trend']} ({r['verdict']})" for r in results
           if "REVERSED" in str(r.get("verdict", "")) or "reversed" in str(r.get("verdict", "")) or r.get("verdict") == "mixed"]
    lines += ["", "Reversed, partly reversed or mixed: " + ("; ".join(rev) if rev else "none")]
    open(os.path.join(RES, "trend_comparison.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
