# Step 1: Forethought (LLM-A, with the paper)

> Note: the prompt texts in this file are the LockForge slide templates that LLM-A applied during its agent run; they were not sent as separate messages. The student's actual messages are in the Claude chat: https://claude.ai/share/112a47fd-8719-4df8-b324-033e2fb50c22

LLM-A for this run: Claude Opus 5.5 (Anthropic), used through claude.ai with a Linux sandbox.
Paper given to LLM-A: H. M. Kamali, K. Z. Azar, F. Farahmandi, M. Tehranipoor, "SheLL: Shrinking eFPGA Fabrics for Logic Locking," DATE 2023, doi:10.23919/DATE56975.2023.10137211 (open PDF in the DATE 2023 proceedings archive, paper 562).

## System prompt (LLM-A)

> You are LLM-A in the LockForge paper-to-code framework: a senior hardware-security researcher and Python engineer. You have the hardware IP redaction paper "SheLL: Shrinking eFPGA Fabrics for Logic Locking". Your job is to turn the paper into a faithful, executable implementation that operates on gate-level BENCH netlists. Implement the paper's actual mechanisms (not a generic substitute such as random XOR/XNOR key gates), state any assumption you must make where the paper is silent, and prefer the paper's own parameters and terminology.

## Prompt 1 (overview)

> Read the paper and explain the hardware IP redaction scheme in it briefly. Cover: threat model, what is inserted/removed, how the key or configuration restores functionality, and the algorithmic steps in order.

## Reply 1

### Threat model

Oracle-guided. The attacker holds the reverse-engineered redacted netlist and an activated chip with a full scan chain, so it can apply inputs and read outputs and state. The attacker can find the eFPGA fabric and its configuration storage cells. The attack succeeds if it recovers a bitstream that restores the original function. The trusted party is the IP owner, who keeps the bitstream.

### What is removed and inserted

A sub-circuit of the design is removed and replaced by a small eFPGA fabric. SheLL picks a sub-circuit that is mostly routing (ROUTE: wires and switches between modules or gates) plus a small amount of logic (LGC: gates) that sits directly next to that routing. ROUTE goes onto chains of small multiplexers (M2 and M4 cells with custom configuration flip-flops, CFF). LGC goes onto K-input look-up tables inside CLB tiles. The fabric is sized from resource estimates, mapped, and then shrunk: every MUX chain, LUT and FF that the final bitstream does not use is removed from the fabric.

### How functionality is restored

The bitstream (LUT truth tables plus MUX-chain select values) is loaded after fabrication. With the correct bitstream the fabric computes exactly what the removed sub-circuit computed. Without it, the fabric is a generic programmable structure whose function is unknown.

### Algorithm, in order (Sec. III of the paper)
1. Build a connectivity graph of the design (flatten, uniquify, FIRRTL graph; coarse for SoC level, fine for IP level).
2. Score every node with Eq. 1: score = α·iDgC + β·oDgC + γ·ClsC + λ·BtwC + ξ·EigC + σ·LUTR, and sort.
3. Select the sub-circuit: high inlet/outlet degree nodes, coverage of at least 50% of the design through indirect connections while keeping closeness and betweenness low, estimated LUT need that fits the fabric, and for each high-degree node a small generic logic part with high eigen-centrality.
4. Decouple the ROUTE and LGC parts of the selected sub-circuit.
5. Run Yosys twice: LUT mapping for LGC, MUX-chain mapping for ROUTE.
6. Generate the fabric with FABulous, sized from the estimated LUT, MUX and FF needs, and place and route with nextPNR.
7. If the mapping does not fit, enlarge the fabric and go back to step 6.
8. Shrink: physically remove unused MUX chains, LUTs and FFs, based on the bitstream.

Evaluation: overhead (area, power, delay) normalized to the original design, against OpenFPGA without strategy, OpenFPGA with filtering, and FABulous without strategy, on PicoSoC, AES, FIR, SPMV and a DLA accelerator. Security: cyclic reduction plus the SAT attack, 48-hour timeout, no fabric broken.

## Prompt 2 (concepts)

> Can you list the crucial concepts of the hardware IP redaction scheme in this paper? Extract between 5 and 10 concepts that are precise enough to guide coding and to be checked in code. Also list the implementation parameters (with the paper's values where given), the benchmarks the paper uses, and every ambiguity / missing detail with the assumption you will make.
> The user-specified run parameters are: {"K": 4, "N": 8, "coverage": 0.5, "objectives": "c5", "route_width": 4, "out_width": 4, "lgc_depth": 0, "shrink": true}
> Return JSON: concepts, parameters, benchmarks_in_paper, ambiguities

## Reply 2

The JSON is saved as [`02_concepts.json`](02_concepts.json). Summary of the nine concepts:

| ID | Concept | Paper source |
|---|---|---|
| C1 | Connectivity graph of the design with I/O nodes | Sec. III step 1 |
| C2 | Six topological attributes and the Eq. 1 weighted score with a high/low objective per attribute; SheLL uses c5 = {h,h,l,l,h,l} | Eq. 1, Table II, Table VI |
| C3 | Route-oriented selection: high in/out degree hubs, a small high-EigC logic part directly adjacent (depth 0), estimated LUT need within the fabric budget, coverage of at least 50% of the design through indirect connections | Sec. III step 3, Table VII |
| C4 | Decoupling of ROUTE (wires and switches) from LGC (gates) | Sec. III step 4, footnote 2 |
| C5 | Two mappings: LGC to K-input LUTs built as MUX trees, ROUTE to MUX chains of M2/M4 cells with configuration storage | Sec. III step 5, Table I |
| C6 | Fabric generated from resource estimates, mapping, fit check, enlargement on failure | Sec. III steps 6 and 7, Fig. 2 |
| C7 | The bitstream (LUT contents and MUX-chain selects) is the secret key; correct bitstream restores function | Threat model |
| C8 | Shrinking: remove unused MUX chains, LUTs and FFs based on the bitstream after mapping, which cuts overhead and denies pre-processing on unused structures | Sec. III step 8 |
| C9 | Evaluation: oracle-guided SAT attack (after cyclic reduction) and normalized overhead against strategies without SheLL | Sec. IV, Tables IV to VII |

After reading each concept against the paper I made two corrections before Step 2: C3 now says "directly adjacent (depth 0)" because Table VII shows depth 0 is the SheLL setting, and C2 now names c5 explicitly because the coefficient magnitudes are not given anywhere in the paper.
