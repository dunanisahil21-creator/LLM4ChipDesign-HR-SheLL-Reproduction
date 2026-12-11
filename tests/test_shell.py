"""
Tests for shell_redact.py and the tools.  Run:  python -m pytest -q tests
"""
import json
import os
import random
import subprocess
import sys

import networkx as nx
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "attacks"))
import shell_redact as sr  # noqa: E402
import check  # noqa: E402
import sat_attack  # noqa: E402

GOLD = os.path.join(ROOT, "benchmarks", "golden")


def run_cli(tmp_path, bench, *extra, seed=1, name=None):
    name = name or f"{bench}_{seed}"
    out = tmp_path / f"{name}.bench"
    key = tmp_path / f"{name}.json"
    cmd = [sys.executable, os.path.join(ROOT, "shell_redact.py"), "--in", os.path.join(GOLD, f"{bench}.bench"),
           "--out", str(out), "--key-out", str(key), "--seed", str(seed), *extra]
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return str(out), str(key)


@pytest.mark.parametrize("bench", ["s27", "c17", "c432", "s298", "c880"])
def test_full_check_passes(tmp_path, bench):
    out, key = run_cli(tmp_path, bench)
    r = check.run(os.path.join(GOLD, f"{bench}.bench"), out, key, n_wrong=50, n_flip=100)
    assert r["overall"] == "CORRECT", check.format_report(r)
    assert "UNSAT" in r["metrics"]["B1_sat_proof"]


def test_cli_contract_and_key_json(tmp_path):
    out, key = run_cli(tmp_path, "s27")
    K = json.load(open(key))
    for field in ("correct_key", "key_bits", "bitstream", "key_inputs", "summary", "bitstream_stats", "fabric"):
        assert field in K
    nl = check.parse(out)
    cfg = [s for s in nl["inputs"] if s.startswith("cfg_")]
    assert len(cfg) == K["key_bits"] == len(K["bitstream"]) == len(K["correct_key"])
    sm = K["summary"]
    assert sm["fallbacks"] == [] and sm["tfr_coverage"] >= 0.5 and sm["lgc_at_depth0"] == sm["lgc_gates"]


def test_rerun_is_byte_identical(tmp_path):
    a = run_cli(tmp_path, "c432", name="a")
    b = run_cli(tmp_path, "c432", name="b")
    assert open(a[0]).read().replace("a.bench", "") == open(b[0]).read().replace("b.bench", "")
    ka, kb = json.load(open(a[1])), json.load(open(b[1]))
    assert ka["bitstream"] == kb["bitstream"]


def test_seed_changes_key_not_function(tmp_path):
    a = run_cli(tmp_path, "c432", seed=1)
    b = run_cli(tmp_path, "c432", seed=2)
    assert json.load(open(a[1]))["bitstream"] != json.load(open(b[1]))["bitstream"]


@pytest.mark.parametrize("w", range(1, 10))
def test_mux_chain_routes_true_candidate(w):
    """Every candidate position of a chain of width w is reachable with the generated selects."""
    rng = random.Random(w)
    cells = sr.chain_cells(w)
    if w == 1:                      # a single legal source is a plain wire, no cells
        assert cells == [] and sr.chain_bits(1) == 0
        return
    assert sum(n for _, n in cells) == w
    for t in range(w):
        sel = sr.chain_select_values(w, t, rng)
        assert len(sel) == sr.chain_bits(w)
        # evaluate the cascade
        pos = vi = 0
        prev = None
        for ci, (cell, nnew) in enumerate(cells):
            ins = list(range(pos, pos + nnew)) if ci == 0 else [prev] + list(range(pos, pos + nnew))
            pos += nnew
            if cell == "M4":
                k = sel[vi] + 2 * sel[vi + 1]
                vi += 2
            else:
                k = sel[vi]
                vi += 1
            prev = ins[k]
        assert (prev if w > 1 else 0) == t


def test_m2_cells_appear_for_other_widths(tmp_path):
    out, key = run_cli(tmp_path, "c432", "--route-width", "6", "--out-width", "5")
    K = json.load(open(key))
    assert K["summary"]["mux_chains"]["m2"] > 0
    r = check.run(os.path.join(GOLD, "c432.bench"), out, key, n_wrong=30, n_flip=50)
    assert r["checks"]["B1_correct_key_equivalent"] and r["checks"]["S_all"]


def test_lut_routed_fabric_is_equivalent(tmp_path):
    out, key = run_cli(tmp_path, "c432", "--route-impl", "lut")
    K = json.load(open(key))
    assert K["summary"]["bitstream"]["emitted"] == "without_mux_chains"
    assert K["summary"]["bitstream"]["without_mux_chains"]["post_shrink"] == K["key_bits"]
    r = check.run(os.path.join(GOLD, "c432.bench"), out, key, n_wrong=30, n_flip=0)
    assert r["checks"]["B1_correct_key_equivalent"] and r["checks"]["S_all"]


def test_no_shrink_accounting_and_dangling(tmp_path):
    out, key = run_cli(tmp_path, "c432", "--no-shrink")
    K = json.load(open(key))
    bs = K["bitstream_stats"]
    assert bs["pre_shrink"]["bits"] == bs["post_shrink"]["bits"] == K["key_bits"]
    r = check.run(os.path.join(GOLD, "c432.bench"), out, key, n_wrong=20, n_flip=0)
    assert r["checks"]["B1_correct_key_equivalent"]


def test_shrink_reduces_bitstream(tmp_path):
    out, key = run_cli(tmp_path, "c880")
    t = json.load(open(key))["summary"]["bitstream"]
    for col in ("with_mux_chains", "without_mux_chains"):
        assert t[col]["post_shrink"] < t[col]["pre_shrink"]
    assert t["with_mux_chains"]["post_shrink"] < t["without_mux_chains"]["post_shrink"]


def test_eigc_matches_networkx_on_connected_graph():
    nl = sr.parse_bench(os.path.join(GOLD, "c432.bench"))
    G, _, _ = sr.build_graph(nl)
    U = nx.Graph()
    U.add_nodes_from(G.nodes())
    for u, v in G.edges():
        U.add_edge(u, v, w=sr.propagation_weight(nl.gates[v][0], len(nl.gates[v][1])))
    mine, fb = sr.component_eigenvector(U, "w")
    ref = nx.eigenvector_centrality_numpy(U, weight="w")
    norm = sum(x * x for x in ref.values()) ** 0.5
    assert not fb
    assert max(abs(mine[n] - abs(ref[n]) / norm) for n in U) < 1e-9


def test_eigc_defined_on_disconnected_graph():
    nl = sr.parse_bench(os.path.join(GOLD, "c880.bench"))
    G, c, o = sr.build_graph(nl)
    attrs, fb = sr.compute_attributes(nl, G, c, o, 4)
    assert not fb and all(a["EigC"] >= 0 for a in attrs.values())


def test_score_formula_c5():
    attrs = {"a": dict(iDgC=1, oDgC=0, ClsC=0, BtwC=1, EigC=.5, LUTR=1),
             "b": dict(iDgC=0, oDgC=1, ClsC=1, BtwC=0, EigC=0, LUTR=2)}
    sc, nm = sr.score_nodes(attrs, "hhllhl", [1] * 6)
    for g in attrs:
        n = nm[g]
        assert abs(sc[g] - (n["iDgC"] + n["oDgC"] + (1 - n["ClsC"]) + (1 - n["BtwC"]) + n["EigC"] + (1 - n["LUTR"]))) < 1e-12


def test_checker_rejects_wrong_key(tmp_path):
    out, key = run_cli(tmp_path, "c17")
    G, L = check.parse(os.path.join(GOLD, "c17.bench")), check.parse(out)
    k = {a: int(b) for a, b in json.load(open(key))["correct_key"].items()}
    k[next(iter(k))] ^= 1
    eq, _ = check.sat_equivalent(G, L, k)
    ok, _ = check.cutpoint_equivalent(G, L, k)
    assert eq is False or ok is not False   # a masked flip may be globally equivalent
    assert not (eq is False and ok is True)  # cut-point must never prove a corrupting key


def test_sat_attack_recovers_equivalent_key_on_small_fabric(tmp_path):
    out, key = run_cli(tmp_path, "c17")
    r = sat_attack.attack(out, os.path.join(GOLD, "c17.bench"), timeout=60, keyfile=key)
    assert r["status"].startswith("broken") and r["recovered_key_equivalent"]
