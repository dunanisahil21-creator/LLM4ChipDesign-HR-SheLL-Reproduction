# Prompt 10 for LLM-B (judge): true/false statements

Paste this into the judge chat after the code (prompt 8) and the scoring step (prompt 9). Do not send the paper or the answer key.

---

Answer these questions with only T/F, based solely on what the implementation below does with its default settings. Give one line per statement in the form `n: T` or `n: F`, then one sentence per statement naming the function that decides it.

1. A node's selection score adds the min-max normalized iDgC, oDgC and EigC, and adds one minus the normalized ClsC, BtwC and LUTR (objective vector {h,h,l,l,h,l}).
2. Sub-circuit selection stops as soon as the selected nodes cover 50% of the gates through their fan-in and fan-out cones.
3. Routed connections are implemented with the same K-input LUTs that implement the logic, so routing choices are stored as LUT truth-table bits.
4. With the default lgc_depth of 0, every LGC cell added for a hub is a direct neighbour of that hub in the undirected gate graph.
5. For every MUX chain that feeds a LUT pin, or a gate outside the fabric, all candidates have a strictly lower logic level than that LUT or gate, so the redacted netlist cannot contain a combinational cycle.
6. The shrinking step removes the decoy candidates of every used MUX chain, so each LUT pin is left wired directly to its true source.
7. EigC is plain eigenvector centrality of the unweighted gate graph, so the gate types of neighbouring nodes do not change it.
8. The fabric starts as the smallest square grid whose N LUTs per tile hold the estimated LUT count; each failed fit check records the short resource (LUTs or pins) and then grows the grid side by one.
9. Flip-flops of a sequential benchmark are moved into the eFPGA fabric together with the selected logic.
10. Every configuration bit, both LUT truth-table entries and MUX-chain selects, becomes a new primary input named cfg_<i>, and its correct value is written to key.json under correct_key.

[paste shell_redact.py here]
