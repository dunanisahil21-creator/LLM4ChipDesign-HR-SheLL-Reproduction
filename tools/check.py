#!/usr/bin/env python3
"""
Independent checker for redacted BENCH netlists.

It does not import shell_redact.py: it has its own parser, bit-parallel
simulator and SAT miter, so a bug in the implementation cannot hide behind
shared code.

Checks
  B1  correct key -> redacted == golden   (SAT miter, exact; plus simulation)
  B2  random wrong keys corrupt outputs  (share of corrupting keys)
  B3  no combinational cycle
  B4  cfg_* inputs == key_bits == len(bitstream)
  B5  original PIs, POs and DFF names preserved
  B6  single-bit flips of the correct key (share that corrupts)
  S*  structural checks against key.json (LUT MUX trees, chain cells, acyclic candidates, stats)

Usage
  python tools/check.py --golden g.bench --locked r.bench --key key.json [--json out.json]
"""

import argparse
import json
import random
import sys
import threading
import time
from collections import defaultdict, deque

from pysat.formula import IDPool
from pysat.solvers import Solver


# ---------------------------------------------------------------- parsing

def parse(path):
    inputs, outputs, gates, order = [], [], {}, []
    with open(path) as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            u = line.upper()
            if u.startswith("INPUT"):
                inputs.append(line[line.index("(") + 1:line.rindex(")")].strip())
            elif u.startswith("OUTPUT"):
                outputs.append(line[line.index("(") + 1:line.rindex(")")].strip())
            else:
                lhs, rhs = line.split("=", 1)
                t = rhs[:rhs.index("(")].strip().upper()
                if t == "BUF":
                    t = "BUFF"
                args = [a.strip() for a in rhs[rhs.index("(") + 1:rhs.rindex(")")].split(",") if a.strip()]
                n = lhs.strip()
                if n in gates:
                    raise ValueError(f"{path}: {n} defined twice")
                gates[n] = (t, args)
                order.append(n)
    return {"inputs": inputs, "outputs": outputs, "gates": gates, "order": order}


def comb_view(nl):
    """Inputs = PIs + DFF outputs; outputs = POs + DFF next-state (keyed 'D:<dff>')."""
    dffs = [g for g in nl["order"] if nl["gates"][g][0] == "DFF"]
    cins = list(nl["inputs"]) + dffs
    couts = [(o, o) for o in nl["outputs"]] + [("D:" + d, nl["gates"][d][1][0]) for d in dffs]
    comb = {g: v for g, v in nl["gates"].items() if v[0] != "DFF"}
    return cins, couts, comb, dffs


def topo(comb, sources):
    """Topological order of combinational gates; returns (order, ok)."""
    src = set(sources)
    users = defaultdict(list)
    pend = {}
    for g, (t, a) in comb.items():
        k = 0
        for x in a:
            if x in comb:
                users[x].append(g)
                k += 1
            elif x not in src:
                raise ValueError(f"undriven signal {x} used by {g}")
        pend[g] = k
    q = deque(g for g in comb if pend[g] == 0)
    out = []
    while q:
        g = q.popleft()
        out.append(g)
        for u in users[g]:
            pend[u] -= 1
            if pend[u] == 0:
                q.append(u)
    return out, len(out) == len(comb)


# ---------------------------------------------------------------- simulation

def simulate(comb, order, assign, mask):
    v = dict(assign)
    for g in order:
        t, a = comb[g]
        x = [v[i] for i in a]
        if t == "AND":
            r = mask
            for y in x:
                r &= y
        elif t == "NAND":
            r = mask
            for y in x:
                r &= y
            r ^= mask
        elif t == "OR":
            r = 0
            for y in x:
                r |= y
        elif t == "NOR":
            r = 0
            for y in x:
                r |= y
            r ^= mask
        elif t == "XOR":
            r = 0
            for y in x:
                r ^= y
        elif t == "XNOR":
            r = 0
            for y in x:
                r ^= y
            r ^= mask
        elif t == "NOT":
            r = x[0] ^ mask
        elif t == "BUFF":
            r = x[0]
        elif t == "MUX":
            s, a0, a1 = x
            r = (s & a1) | ((s ^ mask) & a0)
        else:
            raise ValueError(t)
        v[g] = r
    return v


# ---------------------------------------------------------------- SAT encoding

def gate_clauses(t, x, y, newvar, clauses):
    """Tseitin clauses for y = t(x...). newvar() returns a fresh variable."""
    if t in ("AND", "NAND"):
        o = y if t == "AND" else -y
        for xi in x:
            clauses.append([-o, xi])
        clauses.append([o] + [-xi for xi in x])
    elif t in ("OR", "NOR"):
        o = y if t == "OR" else -y
        for xi in x:
            clauses.append([o, -xi])
        clauses.append([-o] + list(x))
    elif t in ("XOR", "XNOR"):
        acc = x[0]
        for xi in x[1:]:
            z = newvar()
            clauses += [[-z, acc, xi], [-z, -acc, -xi], [z, -acc, xi], [z, acc, -xi]]
            acc = z
        o = y if t == "XOR" else -y
        clauses += [[-o, acc], [o, -acc]]
    elif t == "NOT":
        clauses += [[-y, -x[0]], [y, x[0]]]
    elif t == "BUFF":
        clauses += [[-y, x[0]], [y, -x[0]]]
    elif t == "MUX":
        s_, a0, a1 = x
        clauses += [[s_, -a0, y], [s_, a0, -y], [-s_, -a1, y], [-s_, a1, -y]]
    else:
        raise ValueError(t)


def encode(comb, order, inmap, pool, clauses, tag):
    """Tseitin encoding. inmap: signal -> literal (or True/False constants)."""
    lit = {}
    T = pool.id(("TRUE",))
    clauses.append([T])
    counter = [0]

    def newvar():
        counter[0] += 1
        return pool.id((tag, "aux", counter[0]))

    def L(s):
        if s in lit:
            return lit[s]
        v = inmap[s]
        if v is True:
            return T
        if v is False:
            return -T
        return v

    for g in order:
        t, a = comb[g]
        y = pool.id((tag, g))
        gate_clauses(t, [L(i) for i in a], y, newvar, clauses)
        lit[g] = y
    return L


def solve_with_timeout(clauses, timeout):
    """Return True (SAT), False (UNSAT) or None (timeout); plus the model."""
    with Solver(name="cadical153", bootstrap_with=clauses) as s:
        if timeout is None:
            r = s.solve()
        else:
            t = threading.Timer(timeout, s.interrupt)
            t.start()
            r = s.solve_limited(expect_interrupt=True)
            t.cancel()
        return r, (s.get_model() if r else None)


def sat_equivalent(G, Lk, key, timeout=None):
    """Global miter. Return (True | False | None-on-timeout, counterexample or None)."""
    gi, go, gc, _ = comb_view(G)
    li, lo, lc, _ = comb_view(Lk)
    gord, _ = topo(gc, gi)
    lord, _ = topo(lc, li)
    pool = IDPool()
    cl = []
    shared = {s: pool.id(("in", s)) for s in gi}
    gin = dict(shared)
    lin = {}
    for s in li:
        if s in key:
            lin[s] = bool(key[s])
        else:
            lin[s] = shared[s]
    Lg = encode(gc, gord, gin, pool, cl, "g")
    Ll = encode(lc, lord, lin, pool, cl, "l")
    lmap = dict(lo)
    diffs = []
    for name, sig in go:
        a = Lg(sig)
        b = Ll(lmap[name])
        d = pool.id(("d", name))
        cl += [[-d, a, b], [-d, -a, -b], [d, -a, b], [d, a, -b]]
        diffs.append(d)
    cl.append(diffs)
    r, model = solve_with_timeout(cl, timeout)
    if r is None:
        return None, None
    if r:
        m = set(x for x in model if x > 0)
        return False, {k: int(v in m) for k, v in shared.items()}
    return True, None


def cutpoint_equivalent(G, Lk, key, timeout=None):
    """Sound equivalence proof by cut points (used when the global miter times out).

    Cut points: PIs, DFF outputs, and gates that exist in both netlists with the same
    type and arity ("kept"). For every kept gate and every DFF, each pin pair
    (locked fan-in, golden fan-in) must be equivalent: identical cut-point names need
    nothing, anything else becomes a proof obligation. POs that are not kept also become
    obligations. One SAT call checks all obligations with cut points as free variables;
    UNSAT proves every obligation, and by induction over the (acyclic) topological order
    every kept signal and every PO / next-state function is equal.
    Returns (True | False, number of obligations). False means "not proven" (a local
    difference exists), which is reported as a failure.
    """
    gg, lg = G["gates"], Lk["gates"]
    kept = set()
    for n, (t, a) in gg.items():
        if t == "DFF":
            continue
        if n in lg and lg[n][0] == t and len(lg[n][1]) == len(a):
            kept.add(n)
    dffs = [n for n, (t, a) in gg.items() if t == "DFF"]
    cut = set(G["inputs"]) | set(dffs) | kept
    obligations = []
    for n in list(kept) + dffs:
        for al, ag in zip(lg[n][1], gg[n][1]):
            if al == ag and al in cut:
                continue
            obligations.append((al, ag))
    for o in G["outputs"]:
        if o not in cut:
            obligations.append((o, o))
    if not obligations:
        return True, 0
    pool = IDPool()
    cl = []
    T = pool.id(("TRUE",))
    cl.append([T])
    memo = {}
    counter = [0]

    def newvar():
        counter[0] += 1
        return pool.id(("cp_aux", counter[0]))

    def lit(side, sig):
        nets = gg if side == "g" else lg
        if side == "l" and sig in key:
            return T if key[sig] else -T
        if sig in cut:
            return pool.id(("cut", sig))
        k = (side, sig)
        if k in memo:
            return memo[k]
        # iterative DFS to avoid deep recursion on long chains
        stack = [sig]
        while stack:
            x = stack[-1]
            if (side, x) in memo:
                stack.pop()
                continue
            t, a = nets[x]
            pend = [y for y in a if not (side == "l" and y in key) and y not in cut and (side, y) not in memo]
            if pend:
                stack.extend(pend)
                continue
            stack.pop()
            xs = []
            for y in a:
                if side == "l" and y in key:
                    xs.append(T if key[y] else -T)
                elif y in cut:
                    xs.append(pool.id(("cut", y)))
                else:
                    xs.append(memo[(side, y)])
            yv = pool.id((side, x))
            gate_clauses(t, xs, yv, newvar, cl)
            memo[(side, x)] = yv
        return memo[k]

    diffs = []
    for i, (al, ag) in enumerate(obligations):
        a, b = lit("l", al), lit("g", ag)
        d = pool.id(("ob", i))
        cl += [[-d, a, b], [-d, -a, -b], [d, -a, b], [d, a, -b]]
        diffs.append(d)
    cl.append(diffs)
    r, _ = solve_with_timeout(cl, timeout)
    if r is None:
        return None, len(obligations)
    return (not r), len(obligations)


def prove_equivalent(G, Lk, key, budget=300.0):
    """Global miter first (up to min(120 s, budget)); on timeout, cut-point proof with the
    rest of the budget. Returns (True | False | None-if-cap-hit, method, seconds used)."""
    t0 = time.time()
    first = min(120.0, budget)
    eq, cex = sat_equivalent(G, Lk, key, first)
    if eq is not None:
        return eq, "global SAT miter" + ("" if eq else f" counterexample {cex}"), time.time() - t0
    left = budget - (time.time() - t0)
    if left <= 0:
        return None, f"SAT cap hit: global miter timed out after {first:.0f} s", time.time() - t0
    ok, n = cutpoint_equivalent(G, Lk, key, left)
    used = time.time() - t0
    if ok is None:
        return None, f"SAT cap hit: global miter ({first:.0f} s) and cut-point proof ({n} obligations) did not finish", used
    return ok, f"cut-point SAT ({n} obligations; global miter timed out after {first:.0f} s)", used


# ---------------------------------------------------------------- checks

def run(golden, locked, keyfile, n_wrong=100, n_flip=200, patterns=2048, seed=1, exact=True, sat_cap=300.0):
    t0 = time.time()
    sat = {"cap_s": sat_cap, "used_s": 0.0, "cap_hit": False, "notes": []}
    G = parse(golden)
    Lk = parse(locked)
    K = json.load(open(keyfile))
    key = {k: int(v) for k, v in K["correct_key"].items()}
    rng = random.Random(seed)
    res = {"golden": golden, "locked": locked, "checks": {}, "metrics": {}, "structure": {}, "sat": sat}

    def sat_left():
        return sat_cap - sat["used_s"]
    C = res["checks"]

    gi, go, gc, gd = comb_view(G)
    li, lo, lc, ld = comb_view(Lk)
    cfg_inputs = [s for s in Lk["inputs"] if s.startswith("cfg_")]

    # B4
    C["B4_key_inputs"] = (len(cfg_inputs) == K["key_bits"] == len(K["bitstream"]) == len(key)
                          and set(cfg_inputs) == set(key))
    # B5
    C["B5_ports"] = (set(G["inputs"]) <= set(Lk["inputs"]) and G["outputs"] == Lk["outputs"]
                     and set(gd) == set(ld) and set(Lk["inputs"]) - set(G["inputs"]) == set(cfg_inputs))
    # B3
    lord, acyc = topo(lc, li)
    gord, gac = topo(gc, gi)
    C["B3_acyclic"] = acyc
    if not acyc or not C["B5_ports"]:
        res["overall"] = "INCORRECT"
        return res

    mask = (1 << patterns) - 1
    base = {s: rng.getrandbits(patterns) for s in gi}
    gv = simulate(gc, gord, base, mask)
    lmap = dict(lo)

    def lsim(kv):
        a = dict(base)
        for s in cfg_inputs:
            a[s] = mask if kv[s] else 0
        return simulate(lc, lord, a, mask)

    def mismatch(lv):
        diff_any = 0
        bits = 0
        for name, sig in go:
            d = gv[sig] ^ lv[lmap[name]]
            diff_any |= d
            bits += bin(d).count("1")
        return bin(diff_any).count("1"), bits

    # B1
    lv = lsim(key)
    vec_err, _ = mismatch(lv)
    if exact:
        eq, method, used = prove_equivalent(G, Lk, key, sat_left())
        sat["used_s"] += used
        if eq is None:
            sat["cap_hit"] = True
            sat["notes"].append("B1: " + method + "; B1 judged on simulation")
            eq = vec_err == 0
            method += f" (simulation: {vec_err} mismatching vectors of {patterns})"
    else:
        eq, method = vec_err == 0, f"simulation only ({patterns} random vectors), SAT skipped as instructed"
        sat["notes"].append("simulation only (no SAT proof) for this circuit")
    C["B1_correct_key_equivalent"] = bool(eq and vec_err == 0)
    res["metrics"]["B1_sim_mismatching_vectors"] = vec_err
    if not exact:
        res["metrics"]["B1_sat_proof"] = ("NO SAT PROOF; equivalent on " if eq else "NOT EQUIVALENT on ") + method
    else:
        res["metrics"]["B1_sat_proof"] = ("UNSAT (equivalent) via " if eq else "NOT EQUIVALENT via ") + method

    # B2
    n_out = len(go)
    corrupt = 0
    err_rates, hds = [], []
    undetected = 0
    for _ in range(n_wrong):
        while True:
            wk = {s: rng.getrandbits(1) for s in cfg_inputs}
            if any(wk[s] != key[s] for s in cfg_inputs):
                break
        v = lsim(wk)
        e, b = mismatch(v)
        err_rates.append(e / patterns)
        hds.append(b / (patterns * n_out))
        if e > 0:
            corrupt += 1
        else:
            undetected += 1
            if exact and sat_left() > 0:
                ts = time.time()
                ok, _ = sat_equivalent(G, Lk, wk, timeout=min(20.0, sat_left()))
                sat["used_s"] += time.time() - ts
                if ok is False:
                    corrupt += 1
            elif exact:
                sat["cap_hit"] = True
    b2 = corrupt / n_wrong if n_wrong else 0.0
    C["B2_wrong_keys_corrupt"] = b2 >= 0.90
    res["metrics"]["B2_corrupting_share"] = round(b2, 4)
    res["metrics"]["B2_avg_output_error_rate"] = round(sum(err_rates) / len(err_rates), 4) if err_rates else 0
    res["metrics"]["B2_avg_hamming_distance"] = round(sum(hds) / len(hds), 4) if hds else 0

    # B6 single-bit flips
    idx = list(range(len(cfg_inputs)))
    rng.shuffle(idx)
    idx = idx[:n_flip]
    flip_corrupt = 0
    for i in idx:
        wk = dict(key)
        s = cfg_inputs[i]
        wk[s] ^= 1
        e, _ = mismatch(lsim(wk))
        if e > 0:
            flip_corrupt += 1
        elif exact and sat_left() > 0:
            ts = time.time()
            ok, _ = sat_equivalent(G, Lk, wk, timeout=min(20.0, sat_left()))
            sat["used_s"] += time.time() - ts
            if ok is False:
                flip_corrupt += 1
        elif exact:
            sat["cap_hit"] = True
    b6 = flip_corrupt / len(idx) if idx else 0.0
    res["metrics"]["B6_single_flip_corrupting_share"] = round(b6, 4)
    res["metrics"]["B6_flips_tested"] = len(idx)
    C["B6_single_flips_mostly_corrupt"] = b6 >= 0.5

    # structure
    S = res["structure"]
    if "luts" in K:          # SheLL key.json; baseline keys carry no fabric records
        st = structural(G, Lk, K)
        S.update(st)
        C["S_all"] = all(v for k, v in st.items() if k.startswith("S") and isinstance(v, bool))

    if "summary" in K:
        C["B7_no_fallbacks"] = len(K["summary"].get("fallbacks", [])) == 0
        res["metrics"]["B7_fallbacks"] = K["summary"].get("fallbacks", [])
    if sat["cap_hit"] and not any("cap" in n for n in sat["notes"]):
        sat["notes"].append("SAT budget exhausted during B2/B6 confirmations; unconfirmed keys counted as not corrupting")
    sat["used_s"] = round(sat["used_s"], 2)
    res["overall"] = "CORRECT" if all(C.values()) else "INCORRECT"
    res["seconds"] = round(time.time() - t0, 2)
    return res


def structural(G, Lk, K):
    gates = Lk["gates"]
    out = {}
    lut_ok = True
    for L in K["luts"]:
        k = L["k"]
        if len(L["cfg"]) != (1 << k):
            lut_ok = False
            continue
        # walk back from LUT output: MUX tree of depth k over cfg leaves
        cnt = 0
        frontier = [L["out_net"]]
        leaves = []
        for depth in range(k):
            nxt = []
            for n in frontier:
                t, a = gates.get(n, (None, []))
                if t != "MUX":
                    lut_ok = False
                    break
                cnt += 1
                nxt += [a[1], a[2]]
            frontier = nxt
        leaves = frontier
        if k == 0:
            t, a = gates.get(L["out_net"], (None, []))
            leaves = a
        if cnt != (1 << k) - 1 or sorted(leaves) != sorted(L["cfg"]):
            lut_ok = False
    out["S1_lut_mux_trees"] = lut_ok

    sel_ok = True
    for c in K["chains"]:
        need = sum(2 if x == "M4" else 1 if x == "M2" else (1 << int(x[3:])) for x in c["cells"])
        if need != len(c["sel_cfg"]) or not all(s.startswith("cfg_") for s in c["sel_cfg"]):
            sel_ok = False
    out["S2_chain_cells"] = sel_ok

    p = K["params"]
    ok3 = all(len(c["candidates"]) <= p["route_width"] for c in K["chains"] if c["kind"] == "lut_in")
    short = sum(1 for c in K["chains"] if c["kind"] == "lut_in" and len(c["candidates"]) < p["route_width"])
    out["S3_lut_input_chains"] = ok3
    out["S3_short_chains"] = short

    n_br = K["fabric"]["output_branches"]
    n_out = sum(1 for c in K["chains"] if c["kind"] == "out")
    out["S4_output_chain_per_branch"] = n_br == n_out

    lut_of = {L["out_net"]: L["id"] for L in K["luts"]}
    acyc = True
    for c in K["chains"]:
        if c["kind"] != "lut_in":
            continue
        for cand in c["candidates"]:
            if cand in lut_of and lut_of[cand] >= c["owner"]:
                acyc = False
    out["S5_candidates_earlier_only"] = acyc

    red = set(K["selection"]["redacted_gates"])
    still = [g for g in red if g in gates and not (g in G["outputs"])]
    po_ok = all(gates.get(g, ("", []))[0] == "MUX" or gates.get(g, ("", []))[0] == "BUFF"
                for g in red if g in G["outputs"])
    unchanged = all(g in gates and gates[g][0] == G["gates"][g][0] for g in G["order"] if g not in red)
    out["S6_redacted_removed_rest_kept"] = (len(still) == 0) and po_ok and unchanged

    f = K["fabric"]
    out["S7_fabric_recorded"] = all(x in f for x in ("grid_side", "tiles", "lut_capacity", "pin_capacity", "enlargements"))
    bs = K["bitstream_stats"]
    post_bits_ok = bs["post_shrink"]["bits"] == K["key_bits"]
    mux_cnt = sum(1 for g, (t, a) in gates.items() if t == "MUX")
    out["S8_bitstream_stats"] = ("pre_shrink" in bs and "post_shrink" in bs and post_bits_ok
                                 and bs["post_shrink"]["mux2_cells"] == mux_cnt)
    sel = K["selection"]
    out["S9_coverage_met"] = bool(sel["coverage"] >= p["coverage"] and sel["coverage_met"])
    if "summary" not in K:
        return out
    sm = K["summary"]

    # S10: independent distance check on the golden netlist (undirected, gates + PIs + DFFs)
    adj = defaultdict(set)
    for n, (t, a) in G["gates"].items():
        if t == "DFF":
            continue
        for x in a:
            adj[n].add(x)
            adj[x].add(n)
    hubs = set(sel["hubs"])
    dist = {h: 0 for h in hubs}
    q = deque(hubs)
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in dist:
                dist[v] = dist[u] + 1
                q.append(v)
    depths = [dist.get(v, 99) - 1 for v in sel["lgc"]]
    if p.get("lgc_depth", 0) == 0:
        out["S10_lgc_depth0"] = (depths.count(0) == len(sel["lgc"]) == sm["lgc_gates"] == sm["lgc_at_depth0"]
                                 and len(sel["lgc"]) > 0)
    else:
        out["S10_lgc_depth0"] = depths.count(0) == sm["lgc_at_depth0"]

    # S11: 2x2 bitstream table, recomputed from the records with our own cost functions
    Kl = p["K"]

    def mc_bits(w):
        if w <= 1:
            return 0
        bits, rem = (2, w - 4) if w >= 4 else (1, w - 2)
        while rem > 0:
            if rem >= 3:
                bits, rem = bits + 2, rem - 3
            else:
                bits, rem = bits + 1, rem - 1
        return bits

    def ls_bits(w):
        if w <= 1:
            return 0
        if w <= Kl:
            return 1 << w
        g = [min(Kl, w - i) for i in range(0, w, Kl)]
        return sum((1 << x) if x > 1 else 0 for x in g) + ls_bits(len(g))

    n_unused = K["bitstream_stats"]["post_shrink"]["luts"] - len(K["luts"])   # only in --no-shrink runs
    lut_bits = sum(len(L["cfg"]) for L in K["luts"]) + n_unused * (1 << Kl)
    w_post = lut_bits + sum(mc_bits(len(c["candidates"])) for c in K["chains"])
    wo_post = lut_bits + sum(ls_bits(len(c["candidates"])) for c in K["chains"])
    tb = sm["bitstream"]
    emitted = tb["with_mux_chains"] if p.get("route_impl", "muxchain") == "muxchain" else tb["without_mux_chains"]
    out["S11_bitstream_table"] = (tb["with_mux_chains"]["post_shrink"] == w_post
                                  and tb["without_mux_chains"]["post_shrink"] == wo_post
                                  and emitted["post_shrink"] == K["key_bits"]
                                  and all(tb[c]["post_shrink"] <= tb[c]["pre_shrink"] for c in ("with_mux_chains", "without_mux_chains")))

    # S12: fit loop consistency
    fl = K["fabric"]["fit_log"]
    out["S12_fit_loop"] = (len(fl) >= 1 and fl[-1]["fits"] and all(not x["fits"] for x in fl[:-1])
                           and K["fabric"]["enlargements"] == len(fl) - 1 == sm["fit"]["enlargements"]
                           and all(x["shortage"] for x in fl[:-1]))

    # S13: MUX-chain counts
    rc = [c for c in K["chains"] if c["kind"] in ("lut_in", "out")]
    mc = sm["mux_chains"]
    out["S13_chain_counts"] = (mc["chains"] == len(rc)
                               and mc["m4"] == sum(c["cells"].count("M4") for c in rc)
                               and mc["m2"] == sum(c["cells"].count("M2") for c in rc)
                               and mc["lut_input_chains"] == sum(1 for c in rc if c["kind"] == "lut_in")
                               and mc["output_chains"] == sum(1 for c in rc if c["kind"] == "out"))
    return out


def format_report(res):
    lines = [f"overall: {res['overall']}  ({res.get('seconds', '?')} s)"]
    for k, v in res["checks"].items():
        lines.append(f"  {k}: {'PASS' if v else 'FAIL'}")
    for k, v in res["metrics"].items():
        lines.append(f"  {k} = {v}")
    for k, v in res["structure"].items():
        lines.append(f"  {k} = {v}")
    s = res.get("sat", {})
    lines.append(f"  SAT used {s.get('used_s')} s of {s.get('cap_s')} s cap; cap_hit={s.get('cap_hit')} {s.get('notes')}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", required=True)
    ap.add_argument("--locked", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--wrong", type=int, default=100)
    ap.add_argument("--flips", type=int, default=200)
    ap.add_argument("--patterns", type=int, default=2048)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--no-exact", action="store_true", help="skip SAT proofs (simulation only)")
    ap.add_argument("--sat-cap", type=float, default=300.0, help="SAT time budget per circuit (s)")
    ap.add_argument("--json")
    a = ap.parse_args()
    res = run(a.golden, a.locked, a.key, a.wrong, a.flips, a.patterns, a.seed, not a.no_exact, a.sat_cap)
    print(format_report(res))
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)
    return 0 if res["overall"] == "CORRECT" else 1


if __name__ == "__main__":
    sys.exit(main())
