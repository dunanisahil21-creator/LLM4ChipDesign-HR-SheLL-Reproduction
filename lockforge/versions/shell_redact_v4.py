#!/usr/bin/env python3
"""
SheLL: Shrinking eFPGA Fabrics for Logic Locking (Kamali et al., DATE 2023),
reproduced on gate-level BENCH netlists.

CLI (fixed contract):
    python shell_redact.py --in <golden.bench> --out <redacted.bench> \
        --key-out <key.json> --seed <int> [--<param> <value> ...]

Flow (Sec. III of the paper):
    1. connectivity graph            build_graph()
    2. Eq. 1 node scores             compute_attributes(), score_nodes()
    3. route-oriented selection      select_subcircuit()
    4. ROUTE / LGC decoupling        decouple()
    5. LUT mapping (LGC) and         map_luts()
       MUX-chain mapping (ROUTE)     build_chains()
    6-7. fabric sizing, fit, enlarge size_fabric(), fit loop in redact()
    8. shrinking                     shrink accounting + emission in redact()

Every configuration bit becomes a new primary input cfg_<i>. key.json holds
the correct bitstream (correct_key) and statistics.
MUX convention: MUX(s, a0, a1) = a1 if s == 1 else a0.
"""

import argparse
import json
import math
import random
import sys
from collections import defaultdict, deque

import networkx as nx

VERSION = "4.0"

# --------------------------------------------------------------------------
# BENCH parsing and writing
# --------------------------------------------------------------------------

COMB_TYPES = {"AND", "NAND", "OR", "NOR", "XOR", "XNOR", "NOT", "BUFF", "BUF"}


class Netlist:
    def __init__(self):
        self.inputs = []      # primary inputs, in file order
        self.outputs = []     # primary outputs, in file order
        self.gates = {}       # name -> (TYPE, [fanins]) ; includes DFF
        self.order = []       # gate names in file order

    @property
    def dffs(self):
        return [g for g in self.order if self.gates[g][0] == "DFF"]

    @property
    def comb(self):
        return [g for g in self.order if self.gates[g][0] != "DFF"]


def parse_bench(path):
    nl = Netlist()
    with open(path) as f:
        for raw in f:
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            up = line.upper()
            if up.startswith("INPUT(") or up.startswith("INPUT ("):
                nl.inputs.append(line[line.index("(") + 1:line.rindex(")")].strip())
            elif up.startswith("OUTPUT(") or up.startswith("OUTPUT ("):
                nl.outputs.append(line[line.index("(") + 1:line.rindex(")")].strip())
            elif "=" in line:
                lhs, rhs = line.split("=", 1)
                name = lhs.strip()
                gtype = rhs[:rhs.index("(")].strip().upper()
                args = [a.strip() for a in rhs[rhs.index("(") + 1:rhs.rindex(")")].split(",") if a.strip()]
                if gtype == "BUF":
                    gtype = "BUFF"
                if gtype not in COMB_TYPES and gtype not in ("DFF", "MUX"):
                    raise ValueError(f"unsupported gate type {gtype} in line: {line}")
                if name in nl.gates:
                    raise ValueError(f"signal {name} defined twice")
                nl.gates[name] = (gtype, args)
                nl.order.append(name)
    return nl


def eval_gate(gtype, vals):
    """Evaluate one gate on 0/1 values."""
    if gtype == "AND":
        return int(all(vals))
    if gtype == "NAND":
        return int(not all(vals))
    if gtype == "OR":
        return int(any(vals))
    if gtype == "NOR":
        return int(not any(vals))
    if gtype == "XOR":
        r = 0
        for v in vals:
            r ^= v
        return r
    if gtype == "XNOR":
        r = 1
        for v in vals:
            r ^= v
        return r
    if gtype == "NOT":
        return 1 - vals[0]
    if gtype == "BUFF":
        return vals[0]
    if gtype == "MUX":
        return vals[2] if vals[0] else vals[1]
    raise ValueError(gtype)


# --------------------------------------------------------------------------
# Step 1: connectivity graph
# --------------------------------------------------------------------------

def build_graph(nl):
    """Directed graph of the combinational netlist.

    Controllable nodes: PIs and DFF outputs (scan access).
    Observable nodes:   POs and DFF D inputs.
    DFFs are cut, so the graph is a DAG.
    """
    G = nx.DiGraph()
    for pi in nl.inputs:
        G.add_node(pi, kind="pi")
    for d in nl.dffs:
        G.add_node(d, kind="dffq")
    for g in nl.comb:
        G.add_node(g, kind="gate", gtype=nl.gates[g][0])
    for g in nl.comb:
        for a in nl.gates[g][1]:
            G.add_edge(a, g)
    controllable = list(nl.inputs) + nl.dffs
    observable = []
    seen = set()
    for o in nl.outputs:
        if o not in seen:
            observable.append(o)
            seen.add(o)
    for d in nl.dffs:
        src = nl.gates[d][1][0]
        if src not in seen:
            observable.append(src)
            seen.add(src)
    return G, controllable, observable


def levelize(nl):
    """Longest-path level of every signal; PIs and DFF outputs are level 0."""
    level = {s: 0 for s in nl.inputs}
    for d in nl.dffs:
        level[d] = 0
    indeg = {}
    users = defaultdict(list)
    for g in nl.comb:
        fan = nl.gates[g][1]
        indeg[g] = sum(1 for a in fan if a not in level or a in nl.gates and nl.gates[a][0] != "DFF")
        for a in fan:
            users[a].append(g)
    # Kahn on combinational gates
    pending = {g: len([a for a in nl.gates[g][1] if not (a in nl.inputs or (a in nl.gates and nl.gates[a][0] == "DFF"))]) for g in nl.comb}
    q = deque(g for g in nl.comb if pending[g] == 0)
    done = 0
    while q:
        g = q.popleft()
        done += 1
        level[g] = 1 + max(level[a] for a in nl.gates[g][1])
        for u in users[g]:
            if nl.gates[u][0] == "DFF":
                continue
            pending[u] -= 1
            if pending[u] == 0:
                q.append(u)
    if done != len(nl.comb):
        raise ValueError("golden netlist has a combinational cycle")
    return level


# --------------------------------------------------------------------------
# Step 2: Eq. 1 attributes and score
# --------------------------------------------------------------------------

ATTRS = ["iDgC", "oDgC", "ClsC", "BtwC", "EigC", "LUTR"]

# Table VI configurations {alpha, beta, gamma, lambda, xi, sigma}
OBJECTIVE_PRESETS = {
    "c1": "llllhl",
    "c2": "hhhhhl",
    "c3": "hhllll",
    "c4": "hhllhh",
    "c5": "hhllhl",   # SheLL
}


def lut_estimate(gtype, fanin, K):
    """Offline LUT-need database keyed by cell type and fan-in (footnote 4)."""
    if gtype in ("NOT", "BUFF"):
        return 1
    if fanin <= K:
        return 1
    return int(math.ceil((fanin - 1) / (K - 1)))


def propagation_weight(gtype, fanin):
    """Share of input patterns for which a change on one input reaches the output."""
    if gtype in ("XOR", "XNOR", "NOT", "BUFF"):
        return 1.0
    return 2.0 ** (-(max(fanin, 1) - 1))


def compute_attributes(nl, G, controllable, observable, K):
    gates = nl.comb
    n = G.number_of_nodes()
    norm = 1.0 / (n - 1) if n > 1 else 1.0
    attrs = {g: {} for g in gates}
    for g in gates:
        attrs[g]["iDgC"] = G.in_degree(g) * norm
        attrs[g]["oDgC"] = G.out_degree(g) * norm

    # ClsC: closeness to the controllable/observable nodes
    dist_sum = defaultdict(float)
    dist_cnt = defaultdict(int)
    for c in controllable:
        for v, d in nx.single_source_shortest_path_length(G, c).items():
            if d > 0:
                dist_sum[v] += d
                dist_cnt[v] += 1
    R = G.reverse(copy=False)
    for o in observable:
        for v, d in nx.single_source_shortest_path_length(R, o).items():
            if d > 0:
                dist_sum[v] += d
                dist_cnt[v] += 1
    for g in gates:
        attrs[g]["ClsC"] = (dist_cnt[g] / dist_sum[g]) if dist_sum[g] > 0 else 0.0

    # BtwC: betweenness on shortest paths between controllable and observable nodes
    btw = nx.betweenness_centrality_subset(G, sources=controllable, targets=observable, normalized=True)
    for g in gates:
        attrs[g]["BtwC"] = btw.get(g, 0.0)

    # EigC: Table II defines it through the neighbouring node types (gate type);
    # the c3 legend reads "low eigen (masking gate type [and/or])". We use an
    # eigenvector centrality whose edge weights are the propagation weight of the
    # consuming gate: 1 for XOR/XNOR/NOT/BUFF (never mask), 2^-(f-1) for an
    # AND/NAND/OR/NOR of fan-in f (chance that the other inputs are non-controlling).
    U = nx.Graph()
    U.add_nodes_from(G.nodes())
    for u, v in G.edges():
        U.add_edge(u, v, w=propagation_weight(nl.gates[v][0], len(nl.gates[v][1])))
    try:
        eig = nx.eigenvector_centrality_numpy(U, weight="w")
    except Exception:
        eig = nx.degree_centrality(U)
    for g in gates:
        attrs[g]["EigC"] = abs(eig.get(g, 0.0))

    # LUTR: estimated LUT need
    for g in gates:
        gtype, fan = nl.gates[g]
        attrs[g]["LUTR"] = float(lut_estimate(gtype, len(fan), K))
    return attrs


def score_nodes(attrs, objectives, weights):
    """Eq. 1 with min-max normalized attributes. 'h' -> w*x, 'l' -> w*(1-x)."""
    gates = list(attrs)
    normed = {g: {} for g in gates}
    for a in ATTRS:
        vals = [attrs[g][a] for g in gates]
        lo, hi = min(vals), max(vals)
        for g in gates:
            normed[g][a] = (attrs[g][a] - lo) / (hi - lo) if hi > lo else 0.0
    scores = {}
    for g in gates:
        s = 0.0
        for a, obj, w in zip(ATTRS, objectives, weights):
            x = normed[g][a]
            s += w * (x if obj == "h" else 1.0 - x)
        scores[g] = s
    return scores, normed


# --------------------------------------------------------------------------
# Step 3: route-oriented sub-circuit selection
# --------------------------------------------------------------------------

def select_subcircuit(nl, G, attrs, scores, args, rng):
    gates = nl.comb
    gate_set = set(gates)
    est = {g: attrs[g]["LUTR"] for g in gates}
    budget = args.lut_budget if args.lut_budget else max(4, int(math.ceil(args.max_frac * len(gates))))
    soft_budget = budget

    if args.selection == "random":
        order = sorted(gates)
        rng.shuffle(order)
    else:
        order = sorted(gates, key=lambda g: (-scores[g], g))

    U = G.to_undirected(as_view=True)
    selected = []
    sel_set = set()
    hubs, lgc = [], []
    tfi, tfo = set(), set()
    used = 0.0

    def grow(start, forward):
        seen = tfo if forward else tfi
        stack = [start]
        while stack:
            v = stack.pop()
            nbrs = G.successors(v) if forward else G.predecessors(v)
            for w in nbrs:
                if w in gate_set and w not in seen:
                    seen.add(w)
                    stack.append(w)

    def coverage():
        return len(sel_set | tfi | tfo) / len(gates)

    def add_hub(h, budget):
        """Rules (i), (iii), (iv): hub h plus a small high-EigC LGC part at lgc_depth."""
        nonlocal used
        if h in sel_set or used + est[h] > budget:
            return False
        cost = est[h]
        lengths = nx.single_source_shortest_path_length(U, h, cutoff=args.lgc_depth + 1)
        ring = [v for v, d in lengths.items()
                if d == args.lgc_depth + 1 and v in gate_set and v not in sel_set]
        ring.sort(key=lambda v: (-attrs[v]["EigC"], v))
        extra = []
        for v in ring:
            if len(extra) >= args.lgc_per_hub:
                break
            if used + cost + est[v] <= budget:
                extra.append(v)
                cost += est[v]
        for v in [h] + extra:
            selected.append(v)
            sel_set.add(v)
            grow(v, True)
            grow(v, False)
        hubs.append(h)
        lgc.extend(extra)
        used += cost
        return True

    def done():
        return coverage() >= args.coverage and len(hubs) >= args.min_hubs

    # phase 0: fill the fabric's LUT budget in score order (rule iii). Coverage
    # (rule ii) is a lower bound, not a stopping point, unless --stop-at-coverage.
    for h in order:
        if add_hub(h, budget) and args.stop_at_coverage and done():
            break
    # phase 1: rule (ii) is mandatory in the paper, the LUT budget is our soft
    # target. If coverage is still short, keep adding hubs in score order beyond
    # the budget; the fit loop of steps 6-7 then sizes the fabric for it.
    over_budget = False
    if not done() and not args.strict_budget:
        over_budget = True
        for h in order:
            if add_hub(h, float("inf")) and done():
                break
    return {
        "redacted": selected,
        "hubs": hubs,
        "lgc": lgc,
        "coverage": coverage() if gates else 0.0,
        "coverage_met": (coverage() >= args.coverage) if gates else False,
        "est_luts": used,
        "lut_budget": soft_budget,
        "budget_exceeded": over_budget,
    }


# --------------------------------------------------------------------------
# Step 4: ROUTE / LGC decoupling
# --------------------------------------------------------------------------

def decouple(nl, R):
    """Split the selected sub-circuit into ROUTE (connections) and LGC (gate functions)."""
    Rset = set(R)
    fabric_inputs = []
    seen = set()
    internal = []
    for g in R:
        for pin, a in enumerate(nl.gates[g][1]):
            if a in Rset:
                internal.append((a, g, pin))
            elif a not in seen:
                fabric_inputs.append(a)
                seen.add(a)
    # external fan-out branches of signals produced inside the fabric
    branches = []
    for g in nl.order:
        if g in Rset:
            continue
        for pin, a in enumerate(nl.gates[g][1]):
            if a in Rset:
                kind = "dff" if nl.gates[g][0] == "DFF" else "gate"
                branches.append({"signal": a, "sink": g, "pin": pin, "kind": kind})
    for o in nl.outputs:
        if o in Rset:
            branches.append({"signal": o, "sink": o, "pin": 0, "kind": "po"})
    n_route = len(fabric_inputs) + len(internal) + len(branches)
    n_lgc = len(R)
    return {
        "fabric_inputs": fabric_inputs,
        "internal": internal,
        "branches": branches,
        "route_connections": n_route,
        "lgc_gates": n_lgc,
        "route_share": n_route / (n_route + n_lgc) if (n_route + n_lgc) else 0.0,
    }


# --------------------------------------------------------------------------
# Step 5a: LUT mapping of LGC
# --------------------------------------------------------------------------

BASE_OP = {"AND": "AND", "NAND": "AND", "OR": "OR", "NOR": "OR", "XOR": "XOR", "XNOR": "XOR"}


def map_luts(nl, R, branches, K, level):
    """K-feasible cover of the selected gates.

    Wide gates are decomposed, then single-fanout nodes with no external use
    are merged into their consumer while the merged cone has <= K leaves.
    Returns a list of LUTs in topological order.
    """
    Rset = set(R)
    nodes = {}          # node name -> (op, inputs)
    nlevel = {}         # node level; decomposition sub-nodes get fractional levels
    for g in R:
        gtype, fan = nl.gates[g]
        fan = list(fan)
        if len(fan) <= K or gtype in ("NOT", "BUFF"):
            nodes[g] = (gtype, fan)
            continue
        base = BASE_OP[gtype]
        tier, idx = fan, 0
        while len(tier) > K:
            nxt = []
            for i in range(0, len(tier), K):
                chunk = tier[i:i + K]
                if len(chunk) == 1:
                    nxt.append(chunk[0])
                    continue
                sub = f"{g}__d{idx}"
                idx += 1
                nodes[sub] = (base, chunk)
                # strictly between its inputs and the parent gate, keeps the level order acyclic
                nlevel[sub] = max(nlevel.get(a, level.get(a, 0)) for a in chunk) + 1e-3
                nxt.append(sub)
            tier = nxt
        nodes[g] = (gtype, tier)

    for g in R:
        nlevel[g] = level[g]
    externally_used = {b["signal"] for b in branches}
    consumers = defaultdict(set)
    for v, (_, ins) in nodes.items():
        for a in ins:
            if a in nodes:
                consumers[a].add(v)

    # topological order of nodes
    indeg = {v: sum(1 for a in set(ins) if a in nodes) for v, (_, ins) in nodes.items()}
    q = deque(sorted(v for v in nodes if indeg[v] == 0))
    topo = []
    while q:
        v = q.popleft()
        topo.append(v)
        for c in sorted(consumers[v]):
            indeg[c] -= 1
            if indeg[c] == 0:
                q.append(c)
    assert len(topo) == len(nodes), "cycle inside selected sub-circuit"

    group_of = {v: v for v in nodes}          # node -> group root
    members = {v: [v] for v in nodes}
    leaves = {v: set(a for a in nodes[v][1]) for v in nodes}

    changed = True
    while changed:
        changed = False
        for u in topo:
            if group_of[u] != u:
                continue
            if u in externally_used:
                continue
            cons_groups = {group_of[c] for c in consumers[u]}
            if len(cons_groups) != 1:
                continue
            c = next(iter(cons_groups))
            new_leaves = (leaves[c] - {u}) | leaves[u]
            if len(new_leaves) <= K:
                for m in members[u]:
                    group_of[m] = c
                members[c].extend(members[u])
                leaves[c] = new_leaves
                del members[u]
                del leaves[u]
                changed = True

    roots = [v for v in topo if group_of[v] == v]
    # group topological order (roots appear in node topo order)
    luts = []
    for r in roots:
        L = sorted(leaves[r])
        mem = set(members[r])

        def ev(v, assign, memo):
            if v in memo:
                return memo[v]
            op, ins = nodes[v]
            vals = [assign[a] if a in assign else ev(a, assign, memo) for a in ins]
            out = eval_gate(op, vals)
            memo[v] = out
            return out

        tt = []
        for idx in range(1 << len(L)):
            assign = {L[i]: (idx >> i) & 1 for i in range(len(L))}
            for a in L:
                assert a not in mem
            tt.append(ev(r, assign, {}))
        luts.append({"root": r, "leaves": L, "members": sorted(members[r]), "tt": tt,
                     "level": nlevel[r], "topo": topo.index(r)})
    # placement order: by level (a valid topological order because every leaf has a lower level)
    luts.sort(key=lambda L: (L["level"], L["topo"]))
    return luts


# --------------------------------------------------------------------------
# Step 5b: MUX-chain mapping of ROUTE
# --------------------------------------------------------------------------

def chain_cells(w):
    """Cascade of M4/M2 cells for w candidates. Returns list of (cell, n_new)."""
    cells = []
    if w <= 1:
        return cells
    rem = w
    if rem >= 4:
        cells.append(("M4", 4))
        rem -= 4
    else:
        cells.append(("M2", 2))
        rem -= 2
    while rem > 0:
        if rem >= 3:
            cells.append(("M4", 3))
            rem -= 3
        else:
            cells.append(("M2", 1))
            rem -= 1
    return cells


def chain_bits(w):
    return sum(2 if c == "M4" else 1 for c, _ in chain_cells(w))


def chain_mux2(w):
    return sum(3 if c == "M4" else 1 for c, _ in chain_cells(w))


def chain_select_values(w, true_idx, rng):
    """Select bits (per cell, LSB first) that route candidate true_idx to the chain output.
    Cells before the one holding the true candidate are don't-care (random)."""
    cells = chain_cells(w)
    # slot map
    pos = 0
    holder = None
    layout = []
    for ci, (cell, nnew) in enumerate(cells):
        first = ci == 0
        slots = list(range(pos, pos + nnew))
        layout.append((cell, first, slots))
        if true_idx in slots:
            holder = ci
        pos += nnew
    vals = []
    for ci, (cell, first, slots) in enumerate(layout):
        nb = 2 if cell == "M4" else 1
        if ci < holder:
            sel = rng.randrange(1 << nb)
        elif ci == holder:
            k = slots.index(true_idx)
            sel = k if first else k + 1   # slot 0 of a later cell is the previous stage
        else:
            sel = 0
        vals.extend([(sel >> b) & 1 for b in range(nb)])
    return vals


# --------------------------------------------------------------------------
# Steps 6-7: fabric sizing
# --------------------------------------------------------------------------

def pin_capacity(side, args):
    """Fabric I/O capacity. 'tile': every tile offers pins_per_tile connections to the
    surrounding ASIC logic (fabric embedded in the design). 'perimeter': I/O only on
    the square's edge, pins_per_edge per tile edge."""
    if args.io_model == "perimeter":
        return 4 * side * args.pins_per_edge
    return side * side * args.pins_per_tile


def size_fabric(est_luts, est_pins, N, args):
    side = 1
    while side * side * N < est_luts or pin_capacity(side, args) < est_pins:
        side += 1
    return side


# --------------------------------------------------------------------------
# Main redaction flow
# --------------------------------------------------------------------------

def parse_objectives(s):
    s = s.strip().lower()
    if s in OBJECTIVE_PRESETS:
        return OBJECTIVE_PRESETS[s]
    if len(s) == 6 and set(s) <= {"h", "l"}:
        return s
    raise ValueError("objectives must be c1..c5 or a 6-letter h/l string")


def redact(nl, args):
    rng = random.Random(args.seed)
    K, N = args.K, args.N
    objectives = parse_objectives(args.objectives)
    weights = [float(x) for x in args.weights.split(",")]
    assert len(weights) == 6

    # Step 1
    G, controllable, observable = build_graph(nl)
    level = levelize(nl)
    # Step 2
    attrs = compute_attributes(nl, G, controllable, observable, K)
    scores, normed = score_nodes(attrs, objectives, weights)
    # Step 3
    sel = select_subcircuit(nl, G, attrs, scores, args, rng)
    R = sel["redacted"]
    Rset = set(R)
    if not R:
        raise SystemExit("selection is empty")
    # Step 4
    dec = decouple(nl, R)
    # Step 5a
    luts = map_luts(nl, R, dec["branches"], K, level)
    for i, L in enumerate(luts):
        L["id"] = i
        L["out_net"] = f"shl_l{i}_o"
    root_to_lut = {L["root"]: L for L in luts}

    # signals visible to the fabric
    outside = [s for s in list(nl.inputs) + nl.order if s not in Rset]

    def src_net(sig):
        return root_to_lut[sig]["out_net"] if sig in root_to_lut else sig

    def src_level(net):
        return net_level[net]

    net_level = {}
    for s in outside:
        net_level[s] = level[s]
    for L in luts:
        net_level[L["out_net"]] = L["level"]

    fabric_inputs = list(dec["fabric_inputs"])
    fi_set = set(fabric_inputs)
    extra_pins = []

    def pick_candidates(true_net, max_level, width, owner_tag):
        """True source plus decoys with level < max_level (acyclic by construction)."""
        pool = [n for n in fabric_inputs if net_level[n] < max_level and n != true_net]
        pool += [L["out_net"] for L in luts if L["level"] < max_level and L["out_net"] != true_net]
        pool = sorted(set(pool))
        rng.shuffle(pool)
        decoys = pool[:width - 1]
        if len(decoys) < width - 1:
            glob = sorted(n for n in outside if net_level[n] < max_level and n != true_net and n not in fi_set and n not in decoys)
            rng.shuffle(glob)
            need = width - 1 - len(decoys)
            for n in glob[:need]:
                decoys.append(n)
                if n not in fi_set:
                    fi_set.add(n)
                    fabric_inputs.append(n)
                    extra_pins.append(n)
        cands = [true_net] + decoys
        rng.shuffle(cands)
        return cands, cands.index(true_net)

    chains = []
    # LUT input chains
    for L in luts:
        L["pins"] = []
        for leaf in L["leaves"]:
            cands, t = pick_candidates(src_net(leaf), L["level"], args.route_width, f"lut{L['id']}")
            cid = len(chains)
            chains.append({"id": cid, "kind": "lut_in", "owner": L["id"], "candidates": cands, "true_index": t})
            L["pins"].append(cid)
    # output chains: one per external branch
    for bi, b in enumerate(dec["branches"]):
        true = src_net(b["signal"])
        if b["kind"] == "gate":
            max_level = level[b["sink"]]
        else:
            max_level = 10 ** 9
        cands, t = pick_candidates(true, max_level, args.out_width, f"out{bi}")
        cid = len(chains)
        chains.append({"id": cid, "kind": "out", "branch": bi, "candidates": cands, "true_index": t})
        b["chain"] = cid

    # Steps 6-7: size, fit, enlarge
    used_luts = len(luts)
    used_pins = len(fabric_inputs) + len(dec["branches"])
    est_pins = len(dec["fabric_inputs"]) + len(dec["branches"])
    side = size_fabric(sel["est_luts"], est_pins, N, args)
    fit_log = []
    enlargements = 0
    while True:
        cap_l = side * side * N
        cap_p = pin_capacity(side, args)
        ok = used_luts <= cap_l and used_pins <= cap_p
        shortage = ([] if used_luts <= cap_l else ["luts"]) + ([] if used_pins <= cap_p else ["pins"])
        fit_log.append({"side": side, "lut_capacity": cap_l, "pin_capacity": cap_p,
                        "luts_needed": used_luts, "pins_needed": used_pins, "fits": ok,
                        "shortage": shortage})
        if ok:
            break
        side += 1
        enlargements += 1
    for L in luts:
        L["tile"] = L["id"] // N

    # ---------------- Step 8: shrink accounting ----------------
    cap_l = side * side * N
    cap_p = pin_capacity(side, args)
    lut_bits_full = 1 << K
    pre = {
        "luts": cap_l,
        "lut_bits": cap_l * lut_bits_full,
        "lut_in_chains": cap_l * K,
        "out_tracks": max(cap_p - len(fabric_inputs), len(dec["branches"])),
    }
    pre["route_bits"] = pre["lut_in_chains"] * chain_bits(args.route_width) + pre["out_tracks"] * chain_bits(args.out_width)
    pre["bits"] = pre["lut_bits"] + pre["route_bits"]
    pre["mux2_cells"] = cap_l * (lut_bits_full - 1) + pre["lut_in_chains"] * chain_mux2(args.route_width) + pre["out_tracks"] * chain_mux2(args.out_width)
    pre["m4"] = sum(1 for c, _ in chain_cells(args.route_width) if c == "M4") * pre["lut_in_chains"] + sum(1 for c, _ in chain_cells(args.out_width) if c == "M4") * pre["out_tracks"]
    pre["m2"] = sum(1 for c, _ in chain_cells(args.route_width) if c == "M2") * pre["lut_in_chains"] + sum(1 for c, _ in chain_cells(args.out_width) if c == "M2") * pre["out_tracks"]

    # ---------------- Emission ----------------
    cfg_vals = []
    lines = []

    def new_cfg(v):
        cfg_vals.append(int(v))
        return f"cfg_{len(cfg_vals) - 1}"

    def emit_mux(out, s, a0, a1):
        lines.append(f"{out} = MUX({s}, {a0}, {a1})")

    def emit_chain(ch, out_net):
        cands = ch["candidates"]
        w = len(cands)
        cells = chain_cells(w)
        sel_vals = chain_select_values(w, ch["true_index"], rng) if w > 1 else []
        ch["cells"] = [c for c, _ in cells]
        ch["sel_cfg"] = []
        ch["out_net"] = out_net
        if w == 1:
            lines.append(f"{out_net} = BUFF({cands[0]})")
            return
        pos = 0
        vi = 0
        prev = None
        for ci, (cell, nnew) in enumerate(cells):
            last = ci == len(cells) - 1
            o = out_net if last else f"shl_c{ch['id']}_s{ci}"
            if ci == 0:
                ins = cands[pos:pos + nnew]
            else:
                ins = [prev] + cands[pos:pos + nnew]
            pos += nnew
            if cell == "M4":
                s0 = new_cfg(sel_vals[vi]); s1 = new_cfg(sel_vals[vi + 1]); vi += 2
                ch["sel_cfg"] += [s0, s1]
                a = f"shl_c{ch['id']}_s{ci}a"
                b = f"shl_c{ch['id']}_s{ci}b"
                emit_mux(a, s0, ins[0], ins[1])
                emit_mux(b, s0, ins[2], ins[3])
                emit_mux(o, s1, a, b)
            else:
                s0 = new_cfg(sel_vals[vi]); vi += 1
                ch["sel_cfg"].append(s0)
                emit_mux(o, s0, ins[0], ins[1])
            prev = o

    def emit_lut(L, pin_nets, tt, prefix):
        k = len(pin_nets)
        leaves = [new_cfg(b) for b in tt]
        L["cfg"] = list(leaves)
        if k == 0:
            lines.append(f"{L['out_net']} = BUFF({leaves[0]})")
            return
        level_nets = leaves
        for j in range(k):
            nxt = []
            for m in range(0, len(level_nets), 2):
                o = L["out_net"] if (j == k - 1) else f"{prefix}_t{j}_{m // 2}"
                emit_mux(o, pin_nets[j], level_nets[m], level_nets[m + 1])
                nxt.append(o)
            level_nets = nxt

    # used LUTs (tile order = id order), each followed by its pin chains
    for L in luts:
        pin_nets = []
        for cid in L["pins"]:
            ch = chains[cid]
            net = f"shl_l{L['id']}_p{len(pin_nets)}"
            emit_chain(ch, net)
            pin_nets.append(net)
        tt = L["tt"]
        if not args.shrink:
            k = len(pin_nets)
            # full K-input LUT: extra pins get chains, truth table ignores them
            for j in range(k, K):
                cands = [n for n in fabric_inputs if net_level[n] < L["level"]]
                cands += [M["out_net"] for M in luts if M["level"] < L["level"]]
                cands = sorted(set(cands))
                rng.shuffle(cands)
                cands = cands[:args.route_width] or [fabric_inputs[0]]
                cid = len(chains)
                ch = {"id": cid, "kind": "lut_in_unused", "owner": L["id"], "candidates": cands,
                      "true_index": rng.randrange(len(cands))}
                chains.append(ch)
                net = f"shl_l{L['id']}_p{j}"
                emit_chain(ch, net)
                pin_nets.append(net)
            tt = [tt[idx & ((1 << k) - 1)] for idx in range(1 << K)]
        emit_lut(L, pin_nets, tt, f"shl_l{L['id']}")

    # output chains
    rewired = {}
    po_set = set(nl.outputs)
    for bi, b in enumerate(dec["branches"]):
        ch = chains[b["chain"]]
        if b["kind"] == "po":
            net = b["signal"]
        else:
            net = f"shl_o{bi}"
            rewired[(b["sink"], b["pin"])] = net
        emit_chain(ch, net)

    unused_luts = []
    if not args.shrink:
        all_nets = sorted(set(fabric_inputs) | {L["out_net"] for L in luts})
        for u in range(cap_l - len(luts)):
            uid = len(luts) + u
            fake = {"id": uid, "out_net": f"shl_l{uid}_o"}
            pin_nets = []
            for j in range(K):
                cands = list(all_nets)
                rng.shuffle(cands)
                cands = cands[:args.route_width]
                cid = len(chains)
                ch = {"id": cid, "kind": "lut_in_unused", "owner": uid, "candidates": cands,
                      "true_index": rng.randrange(len(cands))}
                chains.append(ch)
                net = f"shl_l{uid}_p{j}"
                emit_chain(ch, net)
                pin_nets.append(net)
            emit_lut(fake, pin_nets, [rng.randrange(2) for _ in range(1 << K)], f"shl_l{uid}")
            unused_luts.append(uid)
        spare = pre["out_tracks"] - len(dec["branches"])
        for t in range(spare):
            cands = list(all_nets)
            rng.shuffle(cands)
            cands = cands[:args.out_width]
            cid = len(chains)
            ch = {"id": cid, "kind": "out_unused", "candidates": cands, "true_index": rng.randrange(len(cands))}
            chains.append(ch)
            emit_chain(ch, f"shl_spare{t}")

    # outside netlist with rewired fan-ins
    out_lines = []
    n_cfg = len(cfg_vals)
    key_names = [f"cfg_{i}" for i in range(n_cfg)]
    body = []
    for g in nl.order:
        if g in Rset:
            continue
        gtype, fan = nl.gates[g]
        fan2 = [rewired.get((g, p), a) for p, a in enumerate(fan)]
        body.append(f"{g} = {gtype}({', '.join(fan2)})")

    header = [
        f"# SheLL-redacted netlist generated by shell_redact.py v{VERSION}",
        f"# source: {args.inp}  seed: {args.seed}",
        f"# {len(nl.inputs)} original inputs, {n_cfg} configuration inputs (cfg_*), {len(nl.outputs)} outputs",
        "# MUX(s, a0, a1) = a1 if s else a0",
        "",
    ]
    for pi in nl.inputs:
        out_lines.append(f"INPUT({pi})")
    for k in key_names:
        out_lines.append(f"INPUT({k})")
    out_lines.append("")
    for po in nl.outputs:
        out_lines.append(f"OUTPUT({po})")
    out_lines.append("")
    text = "\n".join(header + out_lines + body + [""] + ["# ---- eFPGA fabric (SheLL) ----"] + lines) + "\n"

    # post-shrink accounting from what was emitted
    post_luts = luts if args.shrink else luts + [None] * len(unused_luts)
    post = {
        "luts": len(luts) + len(unused_luts),
        "lut_bits": sum(len(L["cfg"]) for L in luts) + (len(unused_luts) * lut_bits_full),
        "route_bits": sum(len(c.get("sel_cfg", [])) for c in chains),
    }
    post["bits"] = n_cfg
    post["m4"] = sum(c.get("cells", []).count("M4") for c in chains)
    post["m2"] = sum(c.get("cells", []).count("M2") for c in chains)
    post["mux2_cells"] = sum(1 for ln in lines if "= MUX(" in ln)
    post["lut_in_chains"] = sum(1 for c in chains if c["kind"].startswith("lut_in"))
    post["out_tracks"] = sum(1 for c in chains if c["kind"].startswith("out"))
    if not args.shrink:
        post = dict(post)

    key = {
        "scheme": "SheLL (DATE 2023) reproduction",
        "version": VERSION,
        "seed": args.seed,
        "input": args.inp,
        "params": {
            "K": K, "N": N, "coverage": args.coverage, "objectives": objectives,
            "weights": weights, "route_width": args.route_width, "out_width": args.out_width,
            "lgc_depth": args.lgc_depth, "lgc_per_hub": args.lgc_per_hub, "max_frac": args.max_frac,
            "stop_at_coverage": bool(args.stop_at_coverage),
            "lut_budget": sel["lut_budget"], "io_model": args.io_model,
            "pins_per_tile": args.pins_per_tile, "pins_per_edge": args.pins_per_edge,
            "shrink": bool(args.shrink), "selection": args.selection, "mux_style": "mux",
        },
        "key_bits": n_cfg,
        "key_inputs": key_names,
        "bitstream": "".join(str(v) for v in cfg_vals),
        "correct_key": {k: v for k, v in zip(key_names, cfg_vals)},
        "selection": {
            "redacted_gates": R,
            "hubs": sel["hubs"],
            "lgc": sel["lgc"],
            "coverage": round(sel["coverage"], 4),
            "coverage_met": sel["coverage_met"],
            "budget_exceeded": sel["budget_exceeded"],
            "est_luts": sel["est_luts"],
            "top_scores": [[g, round(scores[g], 4)] for g in sorted(scores, key=lambda g: (-scores[g], g))[:10]],
        },
        "route_lgc": {k: dec[k] for k in ("route_connections", "lgc_gates", "route_share")},
        "fabric": {
            "K": K, "N": N, "grid_side": side, "tiles": side * side,
            "lut_capacity": cap_l, "pin_capacity": cap_p,
            "luts_used": len(luts), "fabric_inputs": len(fabric_inputs),
            "extra_decoy_pins": len(extra_pins), "output_branches": len(dec["branches"]),
            "pins_used": len(fabric_inputs) + len(dec["branches"]),
            "enlargements": enlargements, "fit_log": fit_log,
            "lut_utilization_pre_shrink": round(len(luts) / cap_l, 4),
            "pin_utilization_pre_shrink": round((len(fabric_inputs) + len(dec["branches"])) / cap_p, 4),
        },
        "luts": [{"id": L["id"], "tile": L["tile"], "k": len(L["leaves"]), "root": L["root"],
                  "members": L["members"], "pins": L["pins"], "cfg": L["cfg"], "out_net": L["out_net"]}
                 for L in luts],
        "chains": [{"id": c["id"], "kind": c["kind"], "candidates": c["candidates"],
                    "true_index": c["true_index"], "cells": c.get("cells", []),
                    "sel_cfg": c.get("sel_cfg", []), "out_net": c.get("out_net"),
                    **({"owner": c["owner"]} if "owner" in c else {}),
                    **({"branch": c["branch"]} if "branch" in c else {})}
                   for c in chains],
        "bitstream_stats": {"pre_shrink": pre, "post_shrink": post,
                            "reduction": round(1 - post["bits"] / pre["bits"], 4) if pre["bits"] else 0.0},
    }
    return text, key


def build_argparser():
    p = argparse.ArgumentParser(description="SheLL eFPGA redaction on BENCH netlists")
    p.add_argument("--in", dest="inp", required=True, help="golden BENCH netlist")
    p.add_argument("--out", required=True, help="redacted BENCH netlist")
    p.add_argument("--key-out", required=True, help="key.json with the correct bitstream")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--K", type=int, default=4, help="LUT inputs (Fig. 2: K=4)")
    p.add_argument("--N", type=int, default=8, help="LUTs per tile (Fig. 2: N=8)")
    p.add_argument("--coverage", type=float, default=0.5, help="coverage target through indirect connections")
    p.add_argument("--objectives", default="c5", help="c1..c5 or 6 letters h/l for iDgC,oDgC,ClsC,BtwC,EigC,LUTR")
    p.add_argument("--weights", default="1,1,1,1,1,1", help="alpha..sigma magnitudes")
    p.add_argument("--route-width", type=int, default=4, help="candidates per LUT-input MUX chain")
    p.add_argument("--out-width", type=int, default=4, help="candidates per output MUX chain")
    p.add_argument("--lgc-depth", type=int, default=0, help="distance between ROUTE hub and LGC part (0 = direct)")
    p.add_argument("--lgc-per-hub", type=int, default=2, help="LGC cells added per hub")
    p.add_argument("--max-frac", type=float, default=0.10, help="fabric LUT budget as fraction of gates")
    p.add_argument("--lut-budget", type=int, default=0, help="explicit LUT budget (overrides --max-frac)")
    p.add_argument("--min-hubs", type=int, default=1)
    p.add_argument("--stop-at-coverage", action="store_true", help="stop selecting once coverage is met (smaller fabric)")
    p.add_argument("--strict-budget", action="store_true", help="never exceed the LUT budget, even if coverage is short")
    p.add_argument("--io-model", choices=["tile", "perimeter"], default="tile", help="fabric I/O capacity model")
    p.add_argument("--pins-per-tile", type=int, default=16, help="I/O connections per tile (io-model tile)")
    p.add_argument("--pins-per-edge", type=int, default=8, help="I/O pins per tile edge (io-model perimeter)")
    p.add_argument("--no-shrink", dest="shrink", action="store_false", help="disable step 8 (ablation)")
    p.add_argument("--selection", choices=["shell", "random"], default="shell", help="random = ablation baseline")
    return p


def main(argv=None):
    args = build_argparser().parse_args(argv)
    nl = parse_bench(args.inp)
    text, key = redact(nl, args)
    with open(args.out, "w") as f:
        f.write(text)
    with open(args.key_out, "w") as f:
        json.dump(key, f, indent=1)
    fs = key["fabric"]
    bs = key["bitstream_stats"]
    print(f"[SheLL] {args.inp}: redacted {len(key['selection']['redacted_gates'])} gates "
          f"({len(key['selection']['hubs'])} hubs), coverage {key['selection']['coverage']:.2f}, "
          f"LUTs {fs['luts_used']}, fabric {fs['grid_side']}x{fs['grid_side']} tiles, "
          f"bitstream {bs['pre_shrink']['bits']} -> {bs['post_shrink']['bits']} bits")
    return 0


if __name__ == "__main__":
    sys.exit(main())
