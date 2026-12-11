#!/usr/bin/env python3
"""
Overhead proxies for golden vs. redacted BENCH netlists (stand-ins for the
Genus/Innovus area, power and delay numbers of the paper, which used SkyWater 130 nm).

  area   NAND2-equivalent (GE) cell area. Configuration bits are primary inputs in the
         netlist, but on silicon each one needs a storage cell, so area_with_cfg adds
         one DFF-sized cell (4.67 GE) per cfg bit. Both numbers are reported.
  delay  longest combinational path in unit gate delays (MUX2 = 1 like any gate) and a
         weighted version (XOR/MUX 2, NOT/BUFF 0.5, others 1).
  power  dynamic-power proxy: average toggles per random input transition, summed over
         all nets and weighted by (1 + fan-out). cfg inputs are held at the correct key,
         so they never toggle.

  python tools/metrics.py --golden g.bench --redacted r.bench --key key.json
"""
import argparse
import json
import os
import random
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check  # noqa: E402

DFF_GE = 4.67


def gate_ge(t, n):
    if t in ("AND", "OR"):
        return 1.33 + 0.33 * max(n - 2, 0)
    if t in ("NAND", "NOR"):
        return 1.0 + 0.33 * max(n - 2, 0)
    if t in ("XOR", "XNOR"):
        return 2.33 * max(n - 1, 1)
    if t == "NOT":
        return 0.67
    if t == "BUFF":
        return 1.0
    if t == "MUX":
        return 2.33
    if t == "DFF":
        return DFF_GE
    raise ValueError(t)


DW = {"XOR": 2.0, "XNOR": 2.0, "MUX": 2.0, "NOT": 0.5, "BUFF": 0.5}


def measure(path, key=None, patterns=4096, seed=7):
    nl = check.parse(path)
    cins, couts, comb, dffs = check.comb_view(nl)
    order, ok = check.topo(comb, cins)
    assert ok
    cfg = [s for s in nl["inputs"] if s.startswith("cfg_")]
    area = sum(gate_ge(t, len(a)) for t, a in nl["gates"].values())
    depth, wdepth = {}, {}
    for s in cins:
        depth[s] = 0
        wdepth[s] = 0.0
    for g in order:
        t, a = comb[g]
        depth[g] = 1 + max(depth[x] for x in a)
        wdepth[g] = DW.get(t, 1.0) + max(wdepth[x] for x in a)
    outs = [sig for _, sig in couts]
    fan = defaultdict(int)
    for t, a in nl["gates"].values():
        for x in a:
            fan[x] += 1
    for o in nl["outputs"]:
        fan[o] += 1
    # toggles: pattern p and p+1 are consecutive vectors
    rng = random.Random(seed)
    mask = (1 << patterns) - 1
    assign = {s: rng.getrandbits(patterns) for s in cins if s not in cfg}
    for s in cfg:
        assign[s] = mask if (key and key.get(s)) else 0
    v = check.simulate(comb, order, assign, mask)
    tog = 0.0
    shift_mask = (1 << (patterns - 1)) - 1
    for s, val in v.items():
        if s in cfg:
            continue
        flips = bin((val ^ (val >> 1)) & shift_mask).count("1")
        tog += flips * (1 + fan[s])
    tog /= (patterns - 1)
    return {
        "gates": len(nl["gates"]),
        "mux2": sum(1 for t, _ in nl["gates"].values() if t == "MUX"),
        "cfg_bits": len(cfg),
        "area_ge": round(area, 2),
        "area_with_cfg_ge": round(area + DFF_GE * len(cfg), 2),
        "depth": max(depth[o] for o in outs),
        "wdepth": round(max(wdepth[o] for o in outs), 2),
        "power_proxy": round(tog, 2),
    }


def compare(golden, redacted, keyfile):
    key = {k: int(v) for k, v in json.load(open(keyfile))["correct_key"].items()} if keyfile else None
    g = measure(golden)
    r = measure(redacted, key)
    norm = {
        "area": round(r["area_with_cfg_ge"] / g["area_ge"], 3),
        "area_logic_only": round(r["area_ge"] / g["area_ge"], 3),
        "delay": round(r["depth"] / g["depth"], 3),
        "delay_weighted": round(r["wdepth"] / g["wdepth"], 3),
        "power": round(r["power_proxy"] / g["power_proxy"], 3),
    }
    return {"golden": g, "redacted": r, "normalized": norm}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", required=True)
    ap.add_argument("--redacted", required=True)
    ap.add_argument("--key")
    a = ap.parse_args()
    print(json.dumps(compare(a.golden, a.redacted, a.key), indent=1))


if __name__ == "__main__":
    main()
