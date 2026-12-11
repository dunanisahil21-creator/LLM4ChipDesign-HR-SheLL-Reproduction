#!/usr/bin/env python3
"""
Baseline lockers for the SAT-attack comparison (not part of SheLL).

  rll   random XOR/XNOR key gates (EPIC-style random logic locking)
  rlut  random LUT insertion, Fig. 1(a) of SheLL / ref. [17]: random gates with
        fan-in <= K are replaced by LUTs whose truth tables are the key

Key inputs are named cfg_<i> so that tools/check.py and attacks/sat_attack.py
work unchanged. The number of key bits is chosen to match a SheLL key.

  python attacks/baselines.py --scheme rll --in g.bench --out l.bench --key-out k.json --bits 300 --seed 1
"""
import argparse
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shell_redact as sr  # noqa: E402  (BENCH parser only)


def write(nl, gates, extra_inputs, path):
    lines = [f"INPUT({x})" for x in nl.inputs] + [f"INPUT({k})" for k in extra_inputs] + [""]
    lines += [f"OUTPUT({o})" for o in nl.outputs] + [""]
    for n, (t, a) in gates:
        lines.append(f"{n} = {t}({', '.join(a)})")
    open(path, "w").write("\n".join(lines) + "\n")


def rll(nl, bits, rng):
    comb = nl.comb
    targets = rng.sample(comb, min(bits, len(comb)))
    keyv = {}
    rename = {}
    gates = []
    for i, g in enumerate(targets):
        rename[g] = f"{g}__pre"
    for g in nl.order:
        t, a = nl.gates[g]
        if g in rename:
            gates.append((rename[g], (t, a)))
        else:
            gates.append((g, (t, a)))
    for i, g in enumerate(targets):
        k = f"cfg_{i}"
        v = rng.randrange(2)
        keyv[k] = v
        gates.append((g, ("XNOR" if v else "XOR", [rename[g], k])))
    return gates, keyv


def rlut(nl, bits, rng, K=4):
    cand = [g for g in nl.comb if len(nl.gates[g][1]) <= K]
    rng.shuffle(cand)
    gates = []
    keyv = {}
    chosen = []
    total = 0
    for g in cand:
        n = 1 << len(nl.gates[g][1])
        if total + n > bits:
            continue
        chosen.append(g)
        total += n
        if total >= bits:
            break
    chosen_set = set(chosen)
    idx = 0
    for g in nl.order:
        t, a = nl.gates[g]
        if g not in chosen_set:
            gates.append((g, (t, a)))
            continue
        k = len(a)
        leaves = []
        for row in range(1 << k):
            name = f"cfg_{idx}"
            idx += 1
            keyv[name] = sr.eval_gate(t, [(row >> j) & 1 for j in range(k)])
            leaves.append(name)
        level = leaves
        for j in range(k):
            nxt = []
            for m in range(0, len(level), 2):
                o = g if j == k - 1 else f"{g}__t{j}_{m // 2}"
                gates.append((o, ("MUX", [a[j], level[m], level[m + 1]])))
                nxt.append(o)
            level = nxt
    return gates, keyv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scheme", choices=["rll", "rlut"], required=True)
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--key-out", required=True)
    ap.add_argument("--bits", type=int, required=True)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    nl = sr.parse_bench(a.inp)
    rng = random.Random(a.seed)
    gates, keyv = (rll if a.scheme == "rll" else rlut)(nl, a.bits, rng)
    names = sorted(keyv, key=lambda s: int(s.split("_")[1]))
    write(nl, gates, names, a.out)
    json.dump({"scheme": a.scheme, "key_bits": len(names), "key_inputs": names,
               "bitstream": "".join(str(keyv[k]) for k in names),
               "correct_key": {k: keyv[k] for k in names}}, open(a.key_out, "w"), indent=1)
    print(f"[{a.scheme}] {a.inp}: {len(names)} key bits")


if __name__ == "__main__":
    main()
