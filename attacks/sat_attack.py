#!/usr/bin/env python3
"""
Oracle-guided SAT attack (Subramanyan et al., HOST 2015; ref. [6] of SheLL).

Threat model of SheLL (Sec. II-B): the attacker has the locked netlist and an
activated chip with full scan, so DFF outputs are controllable inputs and DFF
inputs are observable outputs (combinational view). The golden netlist is used
only as the black-box oracle (simulated).

SheLL also applies cyclic reduction before the SAT attack. The fabrics produced
by shell_redact.py are acyclic by construction (checked by tools/check.py B3), so
there is nothing for cyclic reduction to remove and the plain SAT attack applies.

Usage:
  python attacks/sat_attack.py --locked r.bench --golden g.bench [--key key.json] --timeout 300 [--json out.json]
"""
import argparse
import json
import os
import sys
import threading
import time

from pysat.formula import IDPool
from pysat.solvers import Solver

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import check  # noqa: E402  (parser, simulator, encoder, equivalence proof)


def attack(locked, golden, timeout=300.0, key_prefix="cfg_", keyfile=None):
    t0 = time.time()
    G = check.parse(golden)
    Lk = check.parse(locked)
    gi, go, gc, _ = check.comb_view(G)
    li, lo, lc, _ = check.comb_view(Lk)
    gord, _ = check.topo(gc, gi)
    lord, ok = check.topo(lc, li)
    if not ok:
        return {"status": "cyclic netlist (cyclic reduction needed)", "seconds": 0}
    kins = [s for s in li if s.startswith(key_prefix)]
    xins = [s for s in li if not s.startswith(key_prefix)]
    assert set(xins) == set(gi), "locked and golden inputs differ"
    lmap = dict(lo)
    outs = [lmap[name] for name, _ in go]

    pool = IDPool()
    X = {s: pool.id(("x", s)) for s in xins}
    K1 = {s: pool.id(("k1", s)) for s in kins}
    K2 = {s: pool.id(("k2", s)) for s in kins}
    copy_id = [0]

    def circuit(inmap):
        copy_id[0] += 1
        cl = []
        L = check.encode(lc, lord, inmap, pool, cl, ("c", copy_id[0]))
        return cl, [L(o) for o in outs]

    # miter: same X, two keys, outputs differ
    m1, y1 = circuit({**X, **K1})
    m2, y2 = circuit({**X, **K2})
    miter = m1 + m2
    diffs = []
    for a, b in zip(y1, y2):
        d = pool.id(("diff", a, b))
        miter += [[-d, a, b], [-d, -a, -b], [d, -a, b], [d, a, -b]]
        diffs.append(d)
    miter.append(diffs)

    S = Solver(name="cadical153", bootstrap_with=miter)
    Skey = Solver(name="cadical153")
    gmask = 1
    dips = 0
    status = "timeout"
    timer = None
    try:
        while True:
            left = timeout - (time.time() - t0)
            if left <= 0:
                break
            timer = threading.Timer(left, S.interrupt)
            timer.start()
            r = S.solve_limited(expect_interrupt=True)
            timer.cancel()
            if r is None:
                break
            if r is False:
                status = "broken (no more DIPs)"
                break
            model = set(v for v in S.get_model() if v > 0)
            xd = {s: int(X[s] in model) for s in xins}
            gv = check.simulate(gc, gord, {s: (gmask if xd[s] else 0) for s in gi}, gmask)
            yd = [gv[sig] for _, sig in go]
            dips += 1
            for K in (K1, K2):
                cl, y = circuit({**{s: bool(xd[s]) for s in xins}, **K})
                for lit, val in zip(y, yd):
                    cl.append([lit] if val else [-lit])
                S.append_formula(cl)
                if K is K1:
                    Skey.append_formula(cl)
        result = {"status": status, "dips": dips, "key_bits": len(kins),
                  "seconds": round(time.time() - t0, 2), "timeout": timeout}
        if status.startswith("broken"):
            Skey.solve()
            m = set(v for v in Skey.get_model() if v > 0) if Skey.get_model() else set()
            rec = {s: int(K1[s] in m) for s in kins}
            eq, method, _ = check.prove_equivalent(G, Lk, rec, 300.0)
            result["recovered_key_equivalent"] = bool(eq)
            result["proof"] = method
            if keyfile:
                ck = json.load(open(keyfile))["correct_key"]
                result["bits_equal_to_correct_key"] = sum(int(ck[s]) == rec[s] for s in kins)
    finally:
        if timer:
            timer.cancel()
        S.delete()
        Skey.delete()
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--locked", required=True)
    ap.add_argument("--golden", required=True)
    ap.add_argument("--key", help="key.json, only to report how many bits match")
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("--key-prefix", default="cfg_")
    ap.add_argument("--json")
    a = ap.parse_args()
    r = attack(a.locked, a.golden, a.timeout, a.key_prefix, a.key)
    print(json.dumps(r))
    if a.json:
        json.dump(r, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
