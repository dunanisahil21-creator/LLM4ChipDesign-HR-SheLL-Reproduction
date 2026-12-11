# Step 5, prompt 7: true/false statements (LLM-A) with the ANSWER KEY

Do not give this file to the judge. The judge gets `judge_packet/prompt_10_tf_statements.md`, which holds the statements alone.

## Prompt 7 (slide template, applied by LLM-A, which has the paper; the student asked for 10 T/F statements in plain words, see the chat link)

> Generate 10 conceptual questions regarding the implementation with only true/false answers. They must be grounded in the paper (cite where) and in the code (cite the function), and roughly half must be FALSE statements.

## Reply 7

Five statements are TRUE and five are FALSE. The order mixes them. Each line gives the paper location and the code location that decide the answer. The code reference is `shell_redact.py` v7.

| # | Statement | Answer | Paper | Code | Why |
|---|---|---|---|---|---|
| 1 | A node's selection score adds the min-max normalized iDgC, oDgC and EigC, and adds one minus the normalized ClsC, BtwC and LUTR (objective vector {h,h,l,l,h,l}). | **TRUE** | Eq. 1, Table II, Table VI (c5) | `score_nodes()`, `OBJECTIVE_PRESETS["c5"] = "hhllhl"` | 'h' adds w·x and 'l' adds w·(1−x) after min-max normalization, with w = 1. |
| 2 | Sub-circuit selection stops as soon as the selected nodes cover 50% of the gates through their fan-in and fan-out cones. | **FALSE** | Sec. IV step 3, rules (ii) and (iii); Sec. I, aim (1) | `select_subcircuit()`: the coverage loop, then the fill loop; `--stop-at-coverage` is off by default | By default selection keeps adding hubs until the LUT budget is full. 50% is a lower bound that must hold, not the stopping point. |
| 3 | Routed connections are implemented with the same K-input LUTs that implement the logic, so routing choices are stored as LUT truth-table bits. | **FALSE** | Sec. IV step 5, Table I | `emit_muxchain()`, `chain_cells()`; LUT selectors exist only in `emit_lutsel()` under `--route-impl lut` (baseline) | By default ROUTE goes onto cascades of M4/M2 multiplexer cells whose selects are cfg bits. LGC alone goes onto LUTs. |
| 4 | With the default lgc_depth of 0, every LGC cell added for a hub is a direct neighbour of that hub in the undirected gate graph. | **TRUE** | Table VII (SheLL = direct, depth 0); Sec. IV, LGC "close (neighboring)" to the ROUTE | `plan_hub()`: ring = nodes at distance `lgc_depth + 1`; `summary.lgc_at_depth0` | With lgc_depth 0 the ring holds exactly the nodes at distance 1. |
| 5 | For every MUX chain that feeds a LUT pin, or a gate outside the fabric, all candidates have a strictly lower logic level than that LUT or gate, so the redacted netlist cannot contain a combinational cycle. | **TRUE** | Sec. I, aim (3) (non-cyclical MUX chains); Sec. III (ii) (cyclic blocks help the attacker) | `pick_candidates(max_level=...)`, `levelize()`, fractional levels in `map_luts()` | Every edge goes from a lower to a higher level. Only PO and DFF sinks have no level limit, and they feed no combinational logic. |
| 6 | The shrinking step removes the decoy candidates of every used MUX chain, so each LUT pin is left wired directly to its true source. | **FALSE** | Sec. IV step 8 (removes resources *not used*) | `redact()`: the shrink path drops unmapped LUTs, spare tracks and unused LUT pins; `emit_muxchain()` keeps every candidate | Decoys in used chains are kept, because removing them would expose the true routing. |
| 7 | EigC is plain eigenvector centrality of the unweighted gate graph, so the gate types of neighbouring nodes do not change it. | **FALSE** | Table II ("Neighboring node(s) type (gate type)"), Table VI legend ("masking gate type [and/or]") | `compute_attributes()`, `propagation_weight()`, `component_eigenvector()` | Edges are weighted by the consuming gate's propagation weight: 1 for XOR/XNOR/NOT/BUFF, 2^-(f-1) for the AND/OR family. |
| 8 | The fabric starts as the smallest square grid whose N LUTs per tile hold the estimated LUT count; each failed fit check records the short resource (LUTs or pins) and then grows the grid side by one. | **TRUE** | Fig. 2; Sec. IV steps 6-7; footnote 5 | Fit loop in `redact()`; `fit_log[i]["shortage"]`, `pin_capacity()` | The initial side depends only on `est_luts`. Each failing iteration logs its shortage and increments the side. |
| 9 | Flip-flops of a sequential benchmark are moved into the eFPGA fabric together with the selected logic. | **FALSE** | Sec. IV step 8 and Fig. 1 note (the paper's fabric can hold FFs); this reproduction keeps them outside (assumption A11) | `select_subcircuit()` draws only from `nl.comb`; DFF lines are re-emitted in `redact()` | Only combinational gates are redacted. DFFs keep their names outside the fabric, with their D inputs possibly fed by output chains. |
| 10 | Every configuration bit, both LUT truth-table entries and MUX-chain selects, becomes a new primary input named cfg_<i>, and its correct value is written to key.json under correct_key. | **TRUE** | Sec. II-B (the attacker must restore the bitstream) | `new_cfg()`, `key["correct_key"]`, `key["key_inputs"]` | All configuration storage is modeled as primary inputs, following the assignment contract. |

Answer string for scoring: **T F F T T F F T F T**
