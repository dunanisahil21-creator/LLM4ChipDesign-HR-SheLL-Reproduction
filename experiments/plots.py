#!/usr/bin/env python3
"""Plots for the report: python experiments/plots.py  -> results/plots/*.png"""
import json
import os
from collections import defaultdict
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
OUT = os.path.join(RES, "plots")
BLUE, ORANGE, GREY, GREEN, RED = "#2a6fb0", "#e08a2b", "#9aa0a6", "#3c9a5f", "#c0392b"


def load(n):
    p = os.path.join(RES, f"{n}.json")
    return json.load(open(p)) if os.path.exists(p) else []


def grouped(rows, cases, metric):
    acc = defaultdict(list)
    for r in rows:
        acc[(r["bench"], r["case"])].append(r[metric])
    benches = sorted({r["bench"] for r in rows}, key=lambda b: (b[0], int("".join(c for c in b if c.isdigit()))))
    return benches, {c: [mean(acc[(b, c)]) if acc[(b, c)] else 0 for b in benches] for c in cases}


def bars(ax, benches, series, labels, colors, ylabel, title, legend=True):
    n = len(series)
    w = 0.8 / n
    for i, (key, vals) in enumerate(series.items()):
        ax.bar([x + i * w - 0.4 + w / 2 for x in range(len(benches))], vals, w, label=labels[key], color=colors[i])
    ax.set_xticks(range(len(benches)))
    ax.set_xticklabels(benches, rotation=0)
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    if legend:
        ax.legend(frameon=False, fontsize=8, ncol=min(n, 3))


def main():
    os.makedirs(OUT, exist_ok=True)
    E2, E3, E4, E5, E7, E1 = (load(x) for x in ("E2_shrink", "E3_objectives", "E4_lgc_depth", "E5_strategies",
                                                 "E7_sat_attack", "E1_overhead"))
    if E3:
        cases = ["c1", "c2", "c3", "c4", "c5"]
        b, s = grouped(E3, cases, "n_area")
        fig, ax = plt.subplots(figsize=(9, 3.6))
        bars(ax, b, s, {c: c for c in cases}, [GREY, "#b9c4d0", ORANGE, RED, BLUE], "normalized area (x golden)",
             "Objective vectors c1-c5 (Table VI analogue), mean of 3 seeds")
        fig.tight_layout(); fig.savefig(os.path.join(OUT, "E3_objectives_area.png"), dpi=150); plt.close(fig)
    if E4:
        cases = ["depth0", "depth1", "depth2"]
        fig, axs = plt.subplots(1, 2, figsize=(11, 3.6))
        for ax, m, yl in ((axs[0], "n_area", "normalized area"), (axs[1], "pins", "fabric pins")):
            b, s = grouped(E4, cases, m)
            bars(ax, b, s, {c: c.replace("depth", "depth ") for c in cases}, [BLUE, ORANGE, GREY], yl,
                 f"LGC/ROUTE distance (Table VII analogue): {yl}")
        fig.tight_layout(); fig.savefig(os.path.join(OUT, "E4_lgc_depth.png"), dpi=150); plt.close(fig)
    if E5:
        cases = ["case1_nostrategy_openfpga_like", "case3_nostrategy_muxchain", "case4_shell"]
        labels = {"case1_nostrategy_openfpga_like": "case 1: no strategy, ROUTE on LUTs, no shrink",
                  "case3_nostrategy_muxchain": "case 3: no strategy, MUX chains, no shrink",
                  "case4_shell": "case 4: SheLL"}
        fig, axs = plt.subplots(1, 2, figsize=(12, 4.2))
        for ax, m, yl in ((axs[0], "n_area", "normalized area (log)"), (axs[1], "n_delay", "normalized delay")):
            b, s = grouped(E5, cases, m)
            bars(ax, b, s, labels, [GREY, ORANGE, BLUE], yl, yl.replace(" (log)", ""), legend=False)
            ax.tick_params(axis="x", labelsize=8)
            if m == "n_area":
                ax.set_yscale("log")
        h, l = axs[0].get_legend_handles_labels()
        fig.legend(h, l, loc="upper center", ncol=3, frameon=False, fontsize=8)
        fig.suptitle("Strategy comparison (Table IV analogue), mean of 3 seeds", y=0.9, fontsize=11)
        fig.tight_layout(rect=[0, 0, 1, 0.84]); fig.savefig(os.path.join(OUT, "E5_strategies.png"), dpi=150); plt.close(fig)
    if E2:
        b, s = grouped(E2, ["noshrink", "shell"], "key_bits")
        fig, axs = plt.subplots(1, 2, figsize=(12, 3.6))
        bars(axs[0], b, s, {"noshrink": "before shrinking", "shell": "after shrinking"}, [GREY, BLUE], "bitstream bits",
             "Step 8: bitstream before/after shrinking")
        axs[0].set_yscale("log")
        b, s = grouped(E2, ["noshrink", "shell"], "removable_share")
        bars(axs[1], b, s, {"noshrink": "before shrinking", "shell": "after shrinking"}, [GREY, BLUE],
             "share of cfg bits removable", "Pre-processing: cfg bits in logic that reaches no output")
        fig.tight_layout(); fig.savefig(os.path.join(OUT, "E2_shrink.png"), dpi=150); plt.close(fig)
    if E1:
        rows = [r for r in E1]
        b = [r["bench"] for r in rows]
        fig, ax = plt.subplots(figsize=(11, 3.4))
        ax.bar(range(len(b)), [r["bits_without_chains_post"] for r in rows], 0.4, label="ROUTE on CLB LUTs", color=GREY)
        ax.bar([x + 0.4 for x in range(len(b))], [r["bits_with_chains_post"] for r in rows], 0.4, label="ROUTE on MUX chains", color=BLUE)
        ax.set_xticks([x + 0.2 for x in range(len(b))]); ax.set_xticklabels(b, rotation=45, fontsize=8)
        ax.set_yscale("log"); ax.set_ylabel("bitstream bits (after shrink)")
        ax.set_title("Table I analogue: same mapping, routing on MUX chains vs CLB LUTs", fontsize=11)
        ax.spines[["top", "right"]].set_visible(False); ax.legend(frameon=False, fontsize=8)
        fig.tight_layout(); fig.savefig(os.path.join(OUT, "E1_mux_chains_vs_luts.png"), dpi=150); plt.close(fig)
    if E7:
        fig, ax = plt.subplots(figsize=(9, 3.6))
        colors = {"shell": BLUE, "rll": GREY, "rlut": ORANGE}
        names = {"shell": "SheLL fabric", "rll": "random XOR locking", "rlut": "random LUT insertion"}
        for sch in ("rll", "rlut", "shell"):
            R = [r for r in E7 if r["scheme"] == sch and "seconds" in r]
            br = [r for r in R if r["status"].startswith("broken")]
            to = [r for r in R if r["status"] == "timeout"]
            ax.scatter([r["key_bits"] for r in br], [max(r["seconds"], 0.01) for r in br], s=36, color=colors[sch],
                       label=f"{names[sch]}: broken")
            ax.scatter([r["key_bits"] for r in to], [300 for r in to], s=60, facecolors="none", edgecolors=colors[sch],
                       linewidths=1.6, label=f"{names[sch]}: not broken in 300 s")
        ax.axhline(300, color="#666", linestyle="--", linewidth=0.8)
        ax.text(5.5, 330, "timeout (300 s)", fontsize=8, color="#444")
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_ylim(0.005, 1000)
        ax.set_xlabel("key bits"); ax.set_ylabel("SAT attack time (s)")
        ax.set_title("Oracle-guided SAT attack, equal key sizes (300 s timeout)", fontsize=11)
        ax.spines[["top", "right"]].set_visible(False); ax.legend(frameon=False, fontsize=7, loc="lower right", ncol=2)
        fig.tight_layout(); fig.savefig(os.path.join(OUT, "E7_sat_attack.png"), dpi=150); plt.close(fig)
    print("plots in", OUT, os.listdir(OUT))


if __name__ == "__main__":
    main()
