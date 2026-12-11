# Step 1 (redone): Forethought from the full PDF (LLM-A)

> Note: the prompt texts in this file are the LockForge slide templates that LLM-A applied during its agent run; they were not sent as separate messages. The student's actual messages are in the Claude chat: https://claude.ai/share/112a47fd-8719-4df8-b324-033e2fb50c22

The first forethought (`01_forethought.md`, `02_concepts.json`) was written before the full paper was available: the paper sites were blocked from the sandbox, and LLM-A worked from a web reader that returns summaries of the PDF. The user then attached the published PDF (DATE 2023, 6 pages, IEEE Xplore copy). LLM-A applied prompts 1 and 2 again with the PDF, after the student asked for a redo from the PDF, and the replies below replace the earlier ones. The earlier files are kept unchanged as part of the record.

Paper: H. M. Kamali, K. Z. Azar, F. Farahmandi, M. Tehranipoor, "SheLL: Shrinking eFPGA Fabrics for Logic Locking," DATE 2023, doi:10.23919/DATE56975.2023.10137211.

## Prompt 1 (overview), applied again with the PDF

> Read the paper and explain the hardware IP redaction scheme in it briefly. Cover: threat model, what is inserted/removed, how the key or configuration restores functionality, and the algorithmic steps in order.

## Reply 1 (from the PDF)

### Threat model (Sec. II-B)

Oracle-guided, the same model as earlier eFPGA redaction work. The attacker has the reverse-engineered locked netlist and an activated chip (oracle) with a fully scanned architecture. The attacker can find the eFPGA fabric in the netlist and the bitstream storage cells (FFs). An attack succeeds when it restores the correct bitstream.

### Goal and what changes (Sec. I, IV)

SheLL "primarily embeds the interconnects (routing channels) of the design and secondarily twists the minimal logic parts of the design into the eFPGA architecture" (abstract). The paper states three aims: (1) use the fabric as fully as possible (highest utilization ratio), (2) select a redacted part that is more ROUTE than LGC, to reduce the number of tiles and their dependency, (3) use the non-cyclical MUX chains of the eFPGA as a resource for ROUTE-based locking. LGC means logic cells (gates). ROUTE means routing wires and switches: in Fig. 1 every g_ij is LGC, and every wire between gates or between I/O and gates is ROUTE (footnote 2).

At SoC level (Fig. 3a/c) the eFPGA implements the AXI crossbar between IPs plus a small LGC part of two cores, chosen next to the crossbar's PI/PO. The LGC part protects the redacted part against a removal attack, in which the adversary replaces the whole eFPGA with a plain crossbar. At IP level (Fig. 3b/d) the target is the signals passing between `@always` blocks plus the logic directly attached to those transfers, chosen by a connectivity analysis for better propagation (corruptibility).

### Fabric

Built with FABulous on SkyWater 130 nm. ROUTE maps onto MUX chains made of custom cells (Table I: M2 = Mux2, M4 = Mux4, CFF = custom FF). LGC maps onto LUTs in CLBs through LUT-based synthesis (tree of MUXes). Table I compares resources for an 8-channel AXI crossbar: OpenFPGA 1650 M2 + 650 DFF; FABulous with standard cells 560 M4 + 80 M2 + 20 CFF + 650 latches; FABulous with MUX chains 185 M4 + 63 M2 + 12 CFF + 431 latches. OpenFPGA has no MUX chains, so it maps LGC and ROUTE onto CLBs, which enlarges the fabric (Sec. III).

### How function is restored

The bitstream (LUT contents and MUX-chain selects) is loaded after fabrication; with the correct bitstream the fabric behaves like the removed part. After shrinking, the fabric keeps only the resources the bitstream uses.

### Algorithm (Sec. IV, Fig. 4, eight steps)
1. Connectivity and modular analysis: flatten, uniquify, build a graph through FIRRTL (coarse for SoC, fine for IP).
2. Connectivity score and sorting: six attributes (Table II) combined by Eq. 1, score = α·iDgC + β·oDgC + γ·ClsC + λ·BtwC + ξ·EigC + σ·LUTR. LUTR comes from an offline database keyed by gate/module type (footnote 4).
3. Sub-circuit selection for "the selected eFPGA fabric", by four rules: (i) highest inlet/outlet degree nodes are best for routing-based locking; (ii) selected nodes should cover, through indirect connection, at least 50% of the design nodes, with low ClsC/BtwC; (iii) the estimated LUT sum of the logic associated with the selected nodes must fit the fabric's resources (low LUTR); (iv) each high-degree node gets a small but generic logic part (high EigC). Most of the result is ROUTE with a small LGC part.
4. Decouple the ROUTE and LGC sub-circuits.
5. Yosys twice: LGC to LUTs (tree of MUXes), ROUTE to MUX chains (not LUTs).
6. Generate the fabric with FABulous and map both parts with nextPNR; size from estimated LUTs, MUXes and other resources.
7. Fit check: if routing, mapping or placement constraints prevent a fit, go back to step 6 with a larger fabric; the tool log tells which resource is short and the scripts expand it (footnote 5).
8. Shrink: remove (physically) the MUX chains, LUTs and FFs that the bitstream does not use, which reduces pre-processing that guesses key values without an attack (for example removal of combinational stateful cycles).

### Evaluation (Sec. V)

Benchmarks: PicoSoC, AES, FIR, SPMV, DLA (Table III). Four cases (Table IV): (1) no-strategy OpenFPGA, (2) module/cluster filtering OpenFPGA, (3) no-strategy FABulous, (4) SheLL with FABulous. SheLL lowers A/P/D overhead by 53%, 55% and 67% against cases 1 to 3. All fabrics resisted cyclic reduction + SAT attack for 48 hours. Table V repeats the comparison with the same ROUTE target. Table VI sweeps the objective vector (c1 to c5; c5 = {h,h,l,l,h,l} is the SheLL choice; c4 with high LUTR is worst everywhere). Table VII shows that LGC directly connected to ROUTE (depth 0) costs about half of depth 1 or 2.

## Prompt 2 (concepts), applied again with the PDF

> Can you list the crucial concepts of the hardware IP redaction scheme in this paper? Extract between 5 and 10 concepts that are precise enough to guide coding and to be checked in code. Also list the implementation parameters (with the paper's values where given), the benchmarks the paper uses, and every ambiguity / missing detail with the assumption you will make.
> The user-specified run parameters are: {"K": 4, "N": 8, "coverage": 0.5, "objectives": "c5", "route_width": 4, "out_width": 4, "lgc_depth": 0, "shrink": true}
> Return JSON: concepts, parameters, benchmarks_in_paper, ambiguities

## Reply 2

Saved as [`02b_concepts_fullpdf.json`](02b_concepts_fullpdf.json). What changed against the first version, item by item:

| Item | First version (summary-based) | From the PDF |
|---|---|---|
| C2 / A15 EigC | plain eigenvector centrality | Table II defines EigC by "neighboring node(s) type (gate type)", and the c3 legend says "low eigen (masking gate type [and/or])". EigC must be type-aware: AND/OR-type neighbours (masking) lower it. |
| C3 selection | stop once coverage reaches 50% | Rule (iii) maps onto "the selected eFPGA fabric", and aim (1) is the highest utilization. Selection fills the fabric's LUT budget; 50% coverage is a lower bound. |
| A3 LUTR | flagged as inconsistent | Not inconsistent. Sec. V: "high LUTR means that ... the sub-circuit with the highest required LUT estimation will be selected". So "h" prefers high values, and c5 sets LUTR to "l" (prefer small LUT needs). |
| C5 / new C10 | MUX chains only named | Table I quantifies the gain of MUX chains over CLB-mapped routing (OpenFPGA maps ROUTE onto CLBs). The bitstream must be reported with and without MUX chains. |
| C6 fit loop | size from all estimates | Size from estimates (Fig. 2 divides estimated LUTs by tile capacity), then the fit check finds the short resource and expands (footnote 5). |
| new C11 | not present | The LGC part guards against a removal attack (replacing the eFPGA with a plain crossbar) and must sit directly on the ROUTE (Table VII). |
| C8 shrinking | as before | Same, plus the stated reason: deny pre-processing such as removal of combinational stateful cycles. |
| C9 evaluation | as before | Plus the exact trend references: Table IV (case 4 lowest), Table VI (c4 worst, c5 best or within 0.01 of best), Table VII (depth 0 lowest). |
