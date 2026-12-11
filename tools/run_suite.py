#!/usr/bin/env python3
"""
Run shell_redact.py and tools/check.py over a list of benchmarks and print the
LockForge-style execution report that is pasted back to LLM-A.

  python tools/run_suite.py --outdir results/suite --seed 1 s27 c432 c499 ...
  python tools/run_suite.py --outdir results/suite --all
"""
import argparse
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check  # noqa: E402

DEFAULT = ["s27", "c17", "c432", "c499", "c880", "c1355", "c1908", "c2670", "c3540",
           "c5315", "c6288", "c7552", "s298", "s344", "s386", "s641", "s1196", "s1238",
           "s1423", "s5378"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("benches", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--outdir", default="results/suite")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--wrong", type=int, default=100)
    ap.add_argument("--flips", type=int, default=200)
    ap.add_argument("--extra", default="", help="extra args for shell_redact.py, quoted")
    ap.add_argument("--sim-only", default="c6288", help="comma list checked by simulation only (no SAT proof)")
    ap.add_argument("--sat-cap", type=float, default=300.0, help="SAT budget per circuit in the checker (s)")
    a = ap.parse_args()
    benches = DEFAULT if a.all or not a.benches else a.benches
    os.makedirs(a.outdir, exist_ok=True)
    rows = []
    for b in benches:
        g = os.path.join(ROOT, "benchmarks", "golden", f"{b}.bench")
        o = os.path.join(a.outdir, f"{b}_redacted.bench")
        k = os.path.join(a.outdir, f"{b}_key.json")
        t0 = time.time()
        cmd = [sys.executable, os.path.join(ROOT, "shell_redact.py"), "--in", g, "--out", o,
               "--key-out", k, "--seed", str(a.seed)] + a.extra.split()
        p = subprocess.run(cmd, capture_output=True, text=True)
        t1 = time.time()
        if p.returncode != 0:
            rows.append({"bench": b, "status": "CRASH", "stderr": p.stderr[-800:]})
            print(f"- {b}.bench: CRASH ({t1 - t0:.2f}s)\n{p.stderr[-800:]}")
            continue
        sim_only = b in a.sim_only.split(",")
        r = check.run(g, o, k, a.wrong, a.flips, 2048, a.seed, not sim_only, a.sat_cap)
        key = json.load(open(k))
        sm = key["summary"]
        fails = {c: v for c, v in r["checks"].items() if not v}
        fails.update({s: v for s, v in r["structure"].items() if isinstance(v, bool) and not v})
        row = {"bench": b, "status": r["overall"], "gen_s": round(t1 - t0, 2), "check_s": r.get("seconds"),
               "key_bits": key["key_bits"], "redacted": len(key["selection"]["redacted_gates"]),
               "hubs": len(key["selection"]["hubs"]), "coverage": key["selection"]["coverage"],
               "luts": key["fabric"]["luts_used"], "grid": key["fabric"]["grid_side"],
               "enlarge": key["fabric"]["enlargements"],
               "pre_bits": key["bitstream_stats"]["pre_shrink"]["bits"],
               "post_bits": key["bitstream_stats"]["post_shrink"]["bits"],
               "route_share": round(key["route_lgc"]["route_share"], 3),
               "B2": r["metrics"].get("B2_corrupting_share"), "B6": r["metrics"].get("B6_single_flip_corrupting_share"),
               "HD": r["metrics"].get("B2_avg_hamming_distance"), "fails": fails,
               "tfr_coverage": sm["tfr_coverage"], "lgc_gates": sm["lgc_gates"], "lgc_at_depth0": sm["lgc_at_depth0"],
               "mux_chains": sm["mux_chains"], "fit": sm["fit"], "bitstream": sm["bitstream"],
               "fallbacks": sm["fallbacks"], "B1_proof": r["metrics"].get("B1_sat_proof"), "sat": r["sat"]}
        rows.append(row)
        bt = sm["bitstream"]
        print(f"- {b}.bench: {r['overall']} ({t1 - t0:.2f}s gen, {r.get('seconds')}s check) key_bits={row['key_bits']} "
              f"cov={sm['tfr_coverage']} route_share={sm['route_share']} lgc={sm['lgc_gates']} (depth0 {sm['lgc_at_depth0']}) "
              f"luts={row['luts']} chains={sm['mux_chains']['chains']} M4={sm['mux_chains']['m4']} M2={sm['mux_chains']['m2']} "
              f"fit_iter={sm['fit']['iterations']} side {sm['fit']['initial_side']}->{sm['fit']['final_side']} "
              f"bits w/chains {bt['with_mux_chains']['pre_shrink']}->{bt['with_mux_chains']['post_shrink']} "
              f"w/o chains {bt['without_mux_chains']['pre_shrink']}->{bt['without_mux_chains']['post_shrink']} "
              f"B2={row['B2']} B6={row['B6']} fallbacks={sm['fallbacks']} "
              f"proof={'SIM-ONLY' if sim_only else ('CAP HIT' if r['sat']['cap_hit'] else 'SAT')}({r['sat']['used_s']}s)"
              + (f" FAILED={fails}" if fails else ""))
    n_ok = sum(1 for r in rows if r["status"] == "CORRECT")
    caps = [r["bench"] for r in rows if r.get("sat", {}).get("cap_hit")]
    sims = [b for b in benches if b in a.sim_only.split(",")]
    grew = [r["bench"] for r in rows if r.get("fit", {}).get("fabric_grew")]
    fb = [r["bench"] for r in rows if r.get("fallbacks")]
    print(f"SAT cap ({a.sat_cap:.0f} s) hit on: {caps or 'none'}; simulation-only: {sims or 'none'}")
    print(f"fabric grew in the fit loop on: {grew or 'none'}; runs with fallbacks: {fb or 'none'}")
    print(f"overall: {'CORRECT' if n_ok == len(rows) else 'INCORRECT'} pass {n_ok}/{len(rows)}")
    json.dump(rows, open(os.path.join(a.outdir, "suite_summary.json"), "w"), indent=1)
    return 0 if n_ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
