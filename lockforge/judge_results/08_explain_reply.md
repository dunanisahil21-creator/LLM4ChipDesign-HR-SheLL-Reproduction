### Overview & Role Stance (LLM-B)

This code implements **SheLL** ("Shrinking eFPGA Fabrics for Logic Locking", Kamali et al., DATE 2023) on combinational/sequential `BENCH` netlists (`shell_redact.py`, `VERSION = "7.0"`). Every mechanism below is grounded strictly in `redact()`, `select_subcircuit()`, `decouple()`, `map_luts()`, `chain_cells()`/`chain_select_values()`, `emit_lut_tree()`, `emit_muxchain()`, `emit_lutsel()`, and `main()`.

---

### 1. What Is Inserted and Removed

In `redact()` and `main()`:

* **Removed from the netlist:**
  * Selected combinational gates in `R = sel["redacted"]` are omitted from `body` when emitting the redacted netlist (`if g in Rset: continue`). Note that `DFF`s are never added to `R` because `select_subcircuit()` operates on `gates = nl.comb` and `build_graph()` treats `DFF` outputs (`dffq`) as controllable nodes and `DFF` D inputs as observable nodes.
* **Inserted into the netlist:**
  * **Configuration primary inputs (`cfg_0` .. `cfg_{n_cfg-1}`):** Added to `io` (`INPUT(cfg_<i>)`) via `new_cfg(v)` whenever a LUT truth-table bit or selector control bit is materialized.
  * **Rewired fan-ins on remaining external gates (`body`):** For external branches of `kind != "po"` (`b["kind"]` is `"gate"` or `"dff"`), `rewired[(b["sink"], b["pin"])] = f"shl_o{bi}"` replaces the original fan-in argument at `pin` in `nl.gates[g][1]`.
  * **Fabric logic under `# ---- eFPGA fabric (SheLL) ----` (`lines`):**
    * When `--route-impl muxchain` (default): `MUX(s, a0, a1)` gates (`MUX(s, a0, a1) = a1 if s == 1 else a0`) implementing cascades of `M4` and `M2` cells (`chain_cells(w)`), and `BUFF(...)` when a candidate list has length `w == 1` (`emit_muxchain()`).
    * When `--route-impl lut`: `MUX(...)` trees implementing $k$-input LUT selectors (`emit_lutsel()` -> `emit_lut_tree()`), with `BUFF(...)` for `w == 1`.
    * **LGC LUTs (`emit_lut_tree()`):** For each mapped LUT `L` (`out_net = f"shl_l{i}_o"`), $2^{\text{len(pin\_nets)}}$ `cfg_*` leaves are fed through a binary tree of `MUX` gates controlled by `pin_nets` (`k == 0` emits a single `BUFF(leaves[0])`).
    * **Output branch chains (`emit_chain()`):** Each external branch `b` in `dec["branches"]` gets a selector chain driving `b["signal"]` (if `b["kind"] == "po"`) or `shl_o{bi}` (rewired into external sink `b["sink"]` at `b["pin"]`).
    * **Spare/unused fabric elements when `--no-shrink` (`args.shrink == False`) is passed:** Extra `lut_in_unused` chains up to `K` pins per LUT, `cap_l - len(luts)` unused LUTs (`shl_l{uid}_o`) with random `cfg_*` bits, and `pre["out_tracks"] - len(dec["branches"])` `out_unused` chains (`shl_spare{t}`). When `args.shrink` is `True` (default), these spare/unused elements are **not** emitted.

---

### 2. How the Key and Configuration Work

* **Configuration bits (`cfg_<i>`):** Every time `new_cfg(v)` is called during emission, `v` (`0` or `1`) is appended to `cfg_vals` and a new primary input `cfg_<index>` is created.
* **Key representation (`key.json`):**
  * `bitstream`: string concatenation of `cfg_vals` in emission order.
  * `correct_key`: dict mapping `"cfg_0"` .. `"cfg_{n_cfg-1}"` to `cfg_vals[i]`.
  * `key_bits`: `len(cfg_vals)`.
* **How functional correctness is encoded:**
  * **LGC LUTs (`map_luts` + `emit_lut_tree`):** Each LUT `L` evaluates the Boolean function of its `leaves` across its merged `members` (`tt` of length $2^{\text{len(L["leaves"])}}$). `emit_lut_tree` assigns `tt` bit `idx` to `cfg_*` leaf `idx` and selects it when `pin_nets` carry `(idx >> j) & 1` for `j in range(len(pin_nets))`.
  * **MUX chains (`chain_select_values` + `emit_muxchain`):** For `w` candidates (`cands`), `chain_cells(w)` splits `w` into an initial cell (`M4` for `4` candidates if `rem >= 4`, else `M2` for `2`) followed by stages adding `3` (`M4`) or `1` (`M2`) candidates while cascading the previous stage output as slot `0`. For `true_idx`, the cell holding `true_idx` (`holder`) sets selector bits to route `true_idx` (`k` on the first cell, `k + 1` on later cells where index `0` is the prior stage). Cells with index `< holder` get **random** bits (`rng.randrange(1 << nb)`), and cells with index `> holder` get `0`.
  * **LUT-based routing (`emit_lutsel`):** Groups `w` candidates into chunks of at most `K` (`lut_sel_groups(w, K)`), sets truth table entries `(idx >> ti) & 1` to pass `ti` (or a random `ti` for non-containing groups), and recurses on group outputs (`tag + "x"`).
* **Shrinking effect on key size:** In `redact()`, `post["bits"]` equals `n_cfg`, and `assert post["bits"] == (post_without if args.route_impl == "lut" else post_with)` enforces that emitted configuration bits match the exact bit cost of the emitted LUTs and selector chains (`pre` computes the unshrunk `cap_l`-sized and `pre["out_tracks"]`-sized fabric cost).

---

### 3. Step-by-Step Algorithm

1. **Parsing & Evaluation (`parse_bench`, `eval_gate`):** Loads `INPUT`, `OUTPUT`, and combinational/`DFF`/`MUX` gates into `Netlist`.
2. **Step 1 — Graph & Levels (`build_graph`, `levelize`):** Builds a directed graph over PIs, `DFF` outputs (`dffq`), and combinational gates with edges from fan-ins to gates. `controllable` = PIs + `DFF` outputs; `observable` = POs + `DFF` D inputs. `levelize` runs Kahn's algorithm on combinational gates (`level = 0` for PIs and `dffq`) and raises `ValueError` on combinational cycles.
3. **Step 2 — Attributes & Scoring (`compute_attributes`, `score_nodes`):**
   * Computes normalized `iDgC` and `oDgC` (`degree / (n - 1)`), `ClsC` (`dist_cnt / dist_sum` over shortest paths from `controllable` and backward from `observable`), `BtwC` (`nx.betweenness_centrality_subset` from `controllable` to `observable`), `EigC` (`component_eigenvector` on an undirected graph with edge weights `propagation_weight(gate_type, fanin)`—`1.0` for `XOR`/`XNOR`/`NOT`/`BUFF`, $2^{-(f-1)}$ otherwise—scaled by $\lambda_C / \lambda_{\max}$), and `LUTR` (`lut_estimate`: `1` if `fanin <= K` or `NOT`/`BUFF`, else $\lceil(\text{fanin} - 1) / (K - 1)\rceil$).
   * Min-max normalizes each attribute across combinational gates and sums $w \cdot x$ (for `"h"`) or $w \cdot (1 - x)$ (for `"l"`) using `objectives` (default `c5` = `"hhllhl"`) and `weights`.
4. **Step 3 — Route-Oriented Selection (`select_subcircuit`):**
   * Orders gates by `(-scores[g], g)` (or shuffled if `--selection random`). Sets `budget = args.lut_budget or max(4, ceil(args.max_frac * len(gates)))`.
   * Tracks `sel_set` plus transitive fan-in (`tfi`) and transitive fan-out (`tfo`) as `coverage = len(sel_set | tfi | tfo) / len(gates)`.
   * `plan_hub(h, budget)` / `add_hub`: selects hub `h` plus up to `args.lgc_per_hub` non-selected gates at undirected distance `args.lgc_depth + 1` from `h`, sorted by `(-EigC, v)`.
   * While `coverage() < args.coverage`, picks from the top `args.gain_window` fitting hubs the one maximizing `coverage_gain / cost`. Then adds remaining hubs in `order` up to `budget` (unless `--stop-at-coverage` and `done()`). If still not `done()` and not `args.strict_budget`, sets `budget_exceeded = True` and continues with `float("inf")` budget.
5. **Step 4 — ROUTE / LGC Decoupling (`decouple`):** Partitions boundary/internal signals of `Rset` into `fabric_inputs` (external drivers into `Rset`), `internal` `(src, dst, pin)` pairs inside `Rset`, and `branches` (external sinks or POs driven by signals in `Rset`). Computes `route_share = n_route / (n_route + n_lgc)`.
6. **Step 5a — LGC LUT Mapping (`map_luts`):** Decomposes wide gates (`> K` inputs, excluding `NOT`/`BUFF`) into chunks of `K` with fractional levels `+ 1e-3`, orders nodes topologically, and merges single-group non-externally-used nodes into their consumer whenever merged leaf count `<= K`. Builds truth tables `tt` per group and sorts LUTs by `(level, topo)`.
7. **Step 5b — Candidate Selection & Routing Chains:** For each LUT leaf and each external branch, `pick_candidates` assembles `true_net` plus up to `width - 1` decoys with `net_level < max_level` (preferring existing `fabric_inputs` and lower-level LUT outputs, then adding lower-level `outside` signals as `extra_pins`).
8. **Steps 6–7 — Fabric Sizing & Fit Loop:** Starts `side = 1` until `side * side * N >= sel["est_luts"]`, then loops until `used_luts <= side * side * N` (`cap_l`) and `used_pins <= pin_capacity(side, args)` (`cap_p`, either `side * side * args.pins_per_tile` or `4 * side * args.pins_per_edge`), incrementing `side` on shortages and logging `fit_log`.
9. **Step 8 & Emission:** Computes `pre` fabric metrics, emits `INPUT`s, non-redacted gates (with `rewired` fan-ins), and eFPGA gates (`emit_chain`, `emit_lut_tree`, plus unshrunk spares if `not args.shrink`), computes `post` metrics, and writes the `.bench` netlist and `key.json`.

---

### 4. Security Rationale & LLM-B Audit Notes

* **Targeted security rationale:**
  * **Hiding high-centrality / routing-critical logic ("ROUTE" + "LGC"):** Scoring gates with structural/controllability/observability/propagation-weighted centrality (`iDgC`, `oDgC`, `ClsC`, `BtwC`, `EigC`, `LUTR`) and growing transitive fan-in/fan-out coverage (`coverage()`) aims to obscure both functional logic (via $K$-LUT truth tables and cone merging) and signal routing/connectivity (via `M4`/`M2` MUX chains and level-constrained decoys).
  * **Acyclicity & decoy routing:** `pick_candidates` restricts decoys to signals with `net_level < max_level` to prevent combinational cycles across the redacted boundary, while randomizing candidate order and don't-care selector bits (`chain_select_values`) hides which candidate is active without probing the bitstream.
  * **Shrinking (`--no-shrink` ablation toggle):** Removing unused LUTs, spare output tracks, and unused LUT input pins reduces observable/configurable fabric surface area compared to a full-tile eFPGA grid (`pre` vs. `post` bitstream stats).
* **Toggles, fallbacks, and conditional/unexecuted paths flagged from the code:**
  * **Fallbacks recorded in `summary["fallbacks"]`:**
    1. `eig_fallback` (`component_eigenvector` returns `False` in this implementation, so that fallback branch is never taken despite being checked in `redact()`).
    2. `selection: LUT budget ... exceeded` when `not args.strict_budget` and `not done()` after phase 0.
    3. `routing: ... chains have fewer candidates than requested` when fewer than `width - 1` lower-level decoys exist.
    4. `routing: ... connections stayed plain wires (one legal source)` when `len(c["candidates"]) == 1` (`BUFF` emitted instead of a multi-input selector).
    5. `no-shrink: unused pin of LUT ... had no legal source` inside `unused_chain` when `not args.shrink` and `pool` is empty (falls back to `fabric_inputs[0]`).
  * **Important behavioral / ablation toggles:** `--no-shrink` (`args.shrink = False`) emits spare LUTs/tracks/pins; `--stop-at-coverage` and `--strict-budget` alter hub selection stopping/budgeting; `--selection random` disables centrality scoring; `--route-impl lut` replaces `M4`/`M2` MUX chains (`chain_cells`) with LUT-based selectors (`emit_lutsel`); `--io-model perimeter` switches pin capacity from `side^2 * pins_per_tile` to `4 * side * pins_per_edge`.
  * **Note on `lgc_depth`:** `select_subcircuit()` queries `d == args.lgc_depth + 1` in `nx.single_source_shortest_path_length(U, h, ...)`, whereas `summary` / `lgc_attach` reports `int(hub_dist[v]) - 1` against `set(sel["hubs"])` (so for default `lgc_depth = 0`, candidates are at undirected hop distance `1` from `h` and reported at `depth = 0`).