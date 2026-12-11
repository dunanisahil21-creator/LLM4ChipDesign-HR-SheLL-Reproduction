#!/usr/bin/env python3
"""
Experiments that mirror the evaluation of SheLL (Sec. V) on ISCAS BENCH circuits.

  E1  overhead per benchmark, SheLL defaults            (Table IV, case 4 column)
  E2  shrinking: bitstream / area before and after, and removable resources (step 8)
  E3  objective vectors c1..c5                          (Table VI)
  E4  LGC/ROUTE distance, lgc_depth 0/1/2               (Table VII)
  E5  strategy comparison: no-strategy uniform fabric, no-strategy MUX chains, SheLL
                                                        (Table IV/V, cases 1, 3, 4)
  E6  redacted fraction sweep on large circuits (how overhead scales)
  E7  SAT attack: SheLL vs. random XOR locking and random LUT insertion at equal key size,
      plus SheLL fabric-size sweep                      (Sec. V SAT claim)

  python experiments/run_experiments.py --only E1,E2 [--sat-timeout 300]
Results go to results/<exp>.json and results/<exp>.csv; plots by experiments/plots.py.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "attacks"))
import check     # noqa: E402
import metrics   # noqa: E402

GOLD = os.path.join(ROOT, "benchmarks", "golden")
OUT = os.path.join(ROOT, "results")
WORK = os.path.join(OUT, "work")

E1_BENCH = ["s27", "c17", "c432", "c499", "c880", "c1355", "c1908", "c2670", "c3540", "c5315",
            "c6288", "c7552", "s298", "s344", "s386", "s641", "s1196", "s1238", "s1423", "s5378"]
MID = ["c432", "c880", "c1908", "c2670", "c3540", "s641", "s1238"]


SEEDS = [1, 2, 3]
SIM_ONLY = {"c6288"}   # checked by simulation only (SAT miter on the multiplier is impractical)


def gen(bench, tag, extra=(), seed=1):
    os.makedirs(WORK, exist_ok=True)
    g = os.path.join(GOLD, f"{bench}.bench")
    o = os.path.join(WORK, f"{bench}_{tag}_s{seed}.bench")
    k = os.path.join(WORK, f"{bench}_{tag}_s{seed}.json")
    cmd = [sys.executable, os.path.join(ROOT, "shell_redact.py"), "--in", g, "--out", o,
           "--key-out", k, "--seed", str(seed)] + list(extra)
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return g, o, k


def row_for(bench, tag, g, o, k, verify=True, seed=1):
    key = json.load(open(k))
    m = metrics.compare(g, o, k)
    sm = key["summary"]
    r = {"bench": bench, "case": tag, "seed": seed, "key_bits": key["key_bits"],
         "lgc_gates": sm["lgc_gates"], "lgc_at_depth0": sm["lgc_at_depth0"],
         "fit_iterations": sm["fit"]["iterations"], "fallbacks": len(sm["fallbacks"]),
         "bits_with_chains_pre": sm["bitstream"]["with_mux_chains"]["pre_shrink"],
         "bits_with_chains_post": sm["bitstream"]["with_mux_chains"]["post_shrink"],
         "bits_without_chains_pre": sm["bitstream"]["without_mux_chains"]["pre_shrink"],
         "bits_without_chains_post": sm["bitstream"]["without_mux_chains"]["post_shrink"],
         "redacted_gates": len(key["selection"]["redacted_gates"]),
         "luts": key["fabric"]["luts_used"], "coverage": key["selection"]["coverage"],
         "route_share": round(key["route_lgc"]["route_share"], 3),
         "pins": key["fabric"]["pins_used"], "grid": key["fabric"]["grid_side"],
         "pre_bits": key["bitstream_stats"]["pre_shrink"]["bits"],
         "post_bits": key["bitstream_stats"]["post_shrink"]["bits"]}
    r.update({f"n_{x}": v for x, v in m["normalized"].items()})
    if verify:
        c = check.run(g, o, k, n_wrong=30, n_flip=0, patterns=1024, seed=1,
                      exact=bench not in SIM_ONLY, sat_cap=300.0)
        r["B1"] = c["checks"]["B1_correct_key_equivalent"]
        r["B1_method"] = "simulation" if bench in SIM_ONLY else ("SAT cap hit" if c["sat"]["cap_hit"] else "SAT proof")
        r["B2"] = c["metrics"]["B2_corrupting_share"]
    return r


def save(name, rows):
    os.makedirs(OUT, exist_ok=True)
    json.dump(rows, open(os.path.join(OUT, f"{name}.json"), "w"), indent=1)
    if rows:
        keys = []
        for r in rows:
            for x in r:
                if x not in keys:
                    keys.append(x)
        with open(os.path.join(OUT, f"{name}.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            for r in rows:
                w.writerow({x: r.get(x, "") for x in keys})
    print(f"saved results/{name}.json ({len(rows)} rows)")


def e1():
    rows = []
    for b in E1_BENCH:
        g, o, k = gen(b, "shell")
        rows.append(row_for(b, "shell", g, o, k))
        print(" E1", rows[-1])
    save("E1_overhead", rows)


def removable_cfg(locked, keyfile):
    """Pre-processing an attacker can do without any attack: drop logic that reaches
    no output. Returns the number of cfg bits whose fan-out cone reaches no PO/DFF."""
    nl = check.parse(locked)
    users = {}
    for n, (t, a) in nl["gates"].items():
        for x in a:
            users.setdefault(x, []).append(n)
    live = set(nl["outputs"]) | {nl["gates"][d][1][0] for d in nl["gates"] if nl["gates"][d][0] == "DFF"}
    stack = list(live)
    while stack:
        n = stack.pop()
        if n in nl["gates"]:
            for x in nl["gates"][n][1]:
                if x not in live:
                    live.add(x)
                    stack.append(x)
    cfg = [s for s in nl["inputs"] if s.startswith("cfg_")]
    dead = [s for s in cfg if s not in live]
    dead_gates = sum(1 for n in nl["gates"] if n not in live)
    return len(dead), len(cfg), dead_gates


def e2():
    rows = []
    for b in MID + ["c5315", "c7552"]:
        for tag, extra in (("shell", []), ("noshrink", ["--no-shrink"])):
            g, o, k = gen(b, tag, extra)
            r = row_for(b, tag, g, o, k, verify=(tag == "shell" or b in ("c432", "c880")))
            d, n, dg = removable_cfg(o, k)
            r["removable_cfg_bits"] = d
            r["removable_share"] = round(d / n, 4) if n else 0
            r["dangling_gates"] = dg
            rows.append(r)
            print(" E2", r)
    save("E2_shrink", rows)


def e3():
    rows = []
    for b in MID:
        for c in ("c1", "c2", "c3", "c4", "c5"):
            for sd in SEEDS:
                g, o, k = gen(b, c, ["--objectives", c], sd)
                rows.append(row_for(b, c, g, o, k, verify=(sd == 1), seed=sd))
                print(" E3", rows[-1], flush=True)
    save("E3_objectives", rows)


def e4():
    rows = []
    for b in MID:
        for d in (0, 1, 2):
            for sd in SEEDS:
                g, o, k = gen(b, f"depth{d}", ["--lgc-depth", str(d)], sd)
                rows.append(row_for(b, f"depth{d}", g, o, k, verify=(sd == 1), seed=sd))
                print(" E4", rows[-1], flush=True)
    save("E4_lgc_depth", rows)


# Table IV cases. Case 2 (module/cluster filtering, ALICE [12]) is not reproduced.
CASES = {
    "case1_nostrategy_openfpga_like": ["--selection", "random", "--route-impl", "lut", "--no-shrink"],
    "case3_nostrategy_muxchain": ["--selection", "random", "--no-shrink"],
    "case4_shell": [],
    "ablation_shell_noshrink": ["--no-shrink"],
    "ablation_shell_lut_route": ["--route-impl", "lut"],
    "ablation_random_shrink": ["--selection", "random"],
}


def e5():
    rows = []
    for b in MID:
        for tag, extra in CASES.items():
            for sd in SEEDS:
                g, o, k = gen(b, tag, extra, sd)
                rows.append(row_for(b, tag, g, o, k, verify=(sd == 1), seed=sd))
                print(" E5", rows[-1], flush=True)
    save("E5_strategies", rows)


def e6():
    rows = []
    for b in ("c5315", "c7552", "s5378"):
        for frac in (0.01, 0.02, 0.05, 0.10, 0.20):
            g, o, k = gen(b, f"frac{frac}", ["--max-frac", str(frac)])
            rows.append(row_for(b, f"frac{frac}", g, o, k, verify=False))
            rows[-1]["max_frac"] = frac
            print(" E6", rows[-1])
    save("E6_fraction", rows)


def run_attack(locked, golden, keyfile, timeout):
    p = subprocess.run([sys.executable, os.path.join(ROOT, "attacks", "sat_attack.py"), "--locked", locked,
                        "--golden", golden, "--key", keyfile, "--timeout", str(timeout)],
                       capture_output=True, text=True, timeout=timeout + 600)
    lines = p.stdout.strip().splitlines()
    if p.returncode != 0 or not lines:
        return {"status": "error", "stderr": p.stderr[-600:]}
    return json.loads(lines[-1])


def e7(timeout, benches):
    rows = []
    for b in benches:
        g, o, k = gen(b, "shell")
        bits = json.load(open(k))["key_bits"]
        targets = [("shell", o, k)]
        for scheme in ("rll", "rlut"):
            lo = os.path.join(WORK, f"{b}_{scheme}.bench")
            lk = os.path.join(WORK, f"{b}_{scheme}.json")
            subprocess.run([sys.executable, os.path.join(ROOT, "attacks", "baselines.py"), "--scheme", scheme,
                            "--in", g, "--out", lo, "--key-out", lk, "--bits", str(bits), "--seed", "1"],
                           check=True, capture_output=True)
            targets.append((scheme, lo, lk))
        for scheme, lo, lk in targets:
            r = run_attack(lo, g, lk, timeout)
            r.update({"bench": b, "scheme": scheme, "target_bits": bits})
            rows.append(r)
            print(" E7", r, flush=True)
            save("E7_sat_attack", rows)
    return rows


def e7b(timeout):
    rows = []
    for b in ("c432", "c880"):
        for frac in (0.02, 0.05, 0.10, 0.20, 0.30):
            g, o, k = gen(b, f"sat{frac}", ["--max-frac", str(frac)])
            r = run_attack(o, g, k, timeout)
            key = json.load(open(k))
            r.update({"bench": b, "max_frac": frac, "luts": key["fabric"]["luts_used"]})
            rows.append(r)
            print(" E7b", r, flush=True)
            save("E7b_sat_vs_size", rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="E1,E2,E3,E4,E5,E6")
    ap.add_argument("--sat-timeout", type=float, default=300)
    ap.add_argument("--sat-bench", default="c17,s27,c432,c499,s298,s641,c880,c1355,c1908")
    a = ap.parse_args()
    t0 = time.time()
    todo = a.only.split(",")
    if "E1" in todo:
        e1()
    if "E2" in todo:
        e2()
    if "E3" in todo:
        e3()
    if "E4" in todo:
        e4()
    if "E5" in todo:
        e5()
    if "E6" in todo:
        e6()
    if "E7" in todo:
        e7(a.sat_timeout, a.sat_bench.split(","))
    if "E7b" in todo:
        e7b(a.sat_timeout)
    print(f"done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
