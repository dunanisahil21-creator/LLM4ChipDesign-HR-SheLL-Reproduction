# SheLL reproduction with LockForge (Hardware Redaction assignment)

Reproduction of "SheLL: Shrinking eFPGA Fabrics for Logic Locking" (H. M. Kamali, K. Z. Azar, F. Farahmandi, M. Tehranipoor, DATE 2023, [doi:10.23919/DATE56975.2023.10137211](https://doi.org/10.23919/DATE56975.2023.10137211)). Paper #9 of the HR sheet. Course: GenAI-based Chip Design, NYU Tandon, Fall 2026.

SheLL redacts a part of a design that is mostly routing (ROUTE) plus a small amount of logic directly attached to it (LGC). It maps the part into a custom eFPGA fabric, ROUTE onto MUX chains and LGC onto LUTs, then shrinks away every fabric resource the bitstream does not use. This repository implements that flow on gate-level BENCH netlists, following the LockForge workflow (LLM-A coder with the paper, LLM-B judge without it).

## Demo video

5-minute demo (Google Drive, view access): https://drive.google.com/file/d/17BiZKJhlbzqm52YQdc8cydSl6SLHDQLU/view?usp=sharing

## Prompt and reply logs

- Full LLM-A (coder) chat, Claude: https://claude.ai/share/112a47fd-8719-4df8-b324-033e2fb50c22
- LLM-B (judge) chat, Gemini: https://share.gemini.google/VRtbvRmmiQ7M

The two models were used in different ways. The judge prompts (LLM-B, 0 and 8 to 10) were built by `lockforge/judge_packet/build_packet.py` and pasted into Gemini word for word. LLM-A worked as an agent in one long chat: the student gave the task and later instructions in plain words, and LLM-A applied the LockForge slide templates for prompts 0 to 7 itself, running the code in its own sandbox. Where a repo file shows the text of one of prompts 0 to 7, that text is the slide template as LLM-A applied it, not a message that was sent. The header of `lockforge/03_bcsrp_checklist.yaml` says "as sent"; that file was judged, so it stays unchanged. The student's actual messages are in the Claude chat link.

| Prompt | Text in the repo | Reply in the repo | Status |
|---|---|---|---|
| 0, system prompt, LLM-A | `lockforge/01_forethought.md`, section "System prompt (LLM-A)" (slide template) | none (role only) | agent run, summarized; full text in the chat link |
| 0, system prompt, LLM-B | `lockforge/judge_packet/out/00_system.txt` | none (sent first, before prompt 8) | sent word for word |
| 1, overview | `lockforge/01_forethought.md` and `lockforge/01b_forethought_fullpdf.md` (slide template) | same files, "Reply 1" (01b is the redo from the full PDF) | agent run, summarized; full text in the chat link |
| 2, concepts | same two files (slide template) | `lockforge/02_concepts.json`, `lockforge/02b_concepts_fullpdf.json` | agent run, summarized; full text in the chat link |
| 3, BCSRP checklist | header comment of `lockforge/03_bcsrp_checklist.yaml` (slide template) | the YAML itself, append-only (S9 added in round 2, 13 items in round 6) | agent run, summarized; full text in the chat link |
| 4, first implementation | no separate copy; the requirements LLM-A worked to are summarized in `docs/AGENT_INTERACTIONS.md`, Steps 3 and 4 | `lockforge/versions/shell_redact_v1.py` | agent run, summarized; full text in the chat link |
| 5, fix from the local run | the real run reports, unedited: `lockforge/rounds/round1_report.txt` to `round9_report.txt` | `lockforge/versions/shell_redact_v2.py` to `v7.py`; diagnosis and fix per round in `docs/AGENT_INTERACTIONS.md` | agent run, summarized; full text in the chat link |
| 6, patch failing checklist items | the failing items appear in the same round reports (for example B7 in rounds 6 and 7) | same code versions and round table | agent run, summarized; full text in the chat link |
| 7, T/F statements | `lockforge/07_tf_answer_key.md`, section "Prompt 7" (slide template) | same file (statements and answer key); statements alone in `lockforge/judge_packet/prompt_10_tf_statements.md` | agent run, summarized; full text in the chat link |
| 8, explain (LLM-B) | `lockforge/judge_packet/out/08_explain.txt` | `lockforge/judge_results/08_explain_reply.md` | sent word for word (followed by one accidental extra message, see the judge round in `docs/AGENT_INTERACTIONS.md`) |
| 9, BCSRP score (LLM-B) | `lockforge/judge_packet/out/09_score.txt` | `lockforge/judge_results/09_score_reply.md` | sent word for word |
| 10, T/F answers (LLM-B) | `lockforge/judge_packet/out/10_tf.txt` | `lockforge/judge_results/10_tf_reply.md` | sent word for word |

## Quick start

```bash
pip install networkx python-sat scipy numpy matplotlib pytest   # Python 3.10+
python shell_redact.py --in benchmarks/golden/c432.bench --out c432_redacted.bench --key-out c432_key.json --seed 1
python tools/check.py --golden benchmarks/golden/c432.bench --locked c432_redacted.bench --key c432_key.json
python -m pytest -q tests                                        # 26 tests
python tools/run_suite.py --all --outdir results/suite           # 20 circuits, about 5 minutes
```

## Fixed CLI

```
python shell_redact.py --in <golden.bench> --out <redacted.bench> --key-out <key.json> --seed <int> [--<param> <value> ...]
```

| Parameter | Default | Meaning (paper source) |
|---|---|---|
| `--K`, `--N` | 4, 8 | LUT inputs, LUTs per tile (Fig. 2) |
| `--objectives` | `c5` | Eq. 1 high/low vector for iDgC, oDgC, ClsC, BtwC, EigC, LUTR; `c1`..`c5` from Table VI |
| `--coverage` | 0.5 | minimum coverage through indirect connections (rule ii) |
| `--max-frac` | 0.10 | LUT budget of the selected fabric, as a share of the gates (assumption) |
| `--lgc-depth` | 0 | distance between a ROUTE hub and its LGC part (Table VII) |
| `--route-width`, `--out-width` | 4, 4 | candidates per MUX chain (assumption; one M4 cell) |
| `--route-impl` | `muxchain` | `lut` maps ROUTE onto CLB LUT selectors (OpenFPGA-like baseline, Table I) |
| `--no-shrink` | off | disables step 8 (ablation) |
| `--selection` | `shell` | `random` = no-strategy baseline |

Every configuration bit becomes a new primary input `cfg_<i>`. `key.json` holds `correct_key`, `bitstream`, and a `summary` block with:
- TfR coverage and ROUTE share.
- LGC gates and how many sit at depth 0.
- MUX-chain counts.
- Fit-loop iterations and shortages.
- A 2x2 bitstream table (with/without MUX chains × before/after shrinking).
- `fallbacks`, which is empty in all default runs.

The MUX convention is `MUX(s, a0, a1) = a1 if s else a0`.

## How the code maps to the paper (Sec. IV, Fig. 4)

The eight steps below are the SheLL flow of Sec. IV (Fig. 4) of the paper.

Erratum: the records written before the full PDF was available (the `shell_redact.py` docstring, the `paper_ref` fields of the original checklist items B2, B4, C1, C3-C6, C8 and C9, and the first forethought `lockforge/01_forethought.md` / `02_concepts.json`) number the paper's sections one too low: the 8-step flow is Sec. IV (Fig. 4), not Sec. III, and the evaluation is Sec. V, not Sec. IV. Those files are left as they were judged.

| Step | Paper | Code |
|---|---|---|
| 1 | Connectivity graph | `build_graph()`, `levelize()` |
| 2 | Six attributes, Eq. 1 score | `compute_attributes()` (type-aware EigC via `propagation_weight()` and `component_eigenvector()`), `score_nodes()` |
| 3 | Selection rules (i)-(iv) for the selected fabric | `select_subcircuit()`: coverage-gain window while coverage < 50%, then fill the budget in score order; LGC part at `lgc_depth` |
| 4 | Decouple ROUTE and LGC | `decouple()` |
| 5 | LGC → LUTs (MUX trees), ROUTE → MUX chains | `map_luts()`, `pick_candidates()`, `emit_muxchain()` (M4/M2 cascades) |
| 6-7 | Size from the LUT estimate, fit check, enlarge the short resource | fit loop in `redact()`, `fit_log` with shortage type |
| 8 | Shrink unused MUX chains, LUTs, FFs | shrink accounting and emission in `redact()` (decoys in used chains are kept) |

## Results (details in [`docs/RESULTS.md`](docs/RESULTS.md))

- Judge (LLM-B, Gemini, no paper): score 10 (B 7/7, C 13/14, S 13/13, R 1.0, P 0), T/F 10/10, with round 9 at 20/20 default runs plus 4/4 wider-chain runs. Accepted under the LockForge rule (score >= 8, T/F >= 8/10, all runs pass). Details are in [`lockforge/judge_results/`](lockforge/judge_results/README.md).
- The only item the judge marked FALSE was C9 (SAT attack and overhead evaluation). It was shown only `shell_redact.py`, and those parts live in [`attacks/sat_attack.py`](attacks/sat_attack.py) and [`tools/metrics.py`](tools/metrics.py). Their results are in `docs/RESULTS.md`: sections 2 to 4 for overheads, section 5 for the SAT attack.

- 20 of 20 ISCAS circuits pass every check.
  - B1: correct key proven equivalent by SAT; c6288 checked by simulation only.
  - B2: 100% of wrong keys corrupt the outputs.
  - No combinational loops; all structure checks pass; no fallbacks.
- Shrinking (step 8) removes 62-78% of the bitstream. It also cuts the share of configuration bits sitting in logic that reaches no output from 33-59% to 0%, which is the pre-processing the paper wants to deny.
- With the same mapping, routing on MUX chains needs 5.2× fewer bits than routing on CLB LUTs (the direction of Table I).
- SheLL beats both no-strategy baselines of Table IV on area, power and delay on 7/7 circuits.
- Three trends come out reversed: objective vector c5 is not the cheapest (c1 is), the depth-0 overhead advantage holds only partly (its pin advantage holds), and SheLL's selection costs more than random selection. All three come from one modeling gap: wires in a BENCH netlist cost nothing, while the paper's ROUTE is real crossbar logic. See `docs/RESULTS.md`, section 3.
- In our oracle-guided SAT attack (300 s timeout), from s298 up, at equal key size, SheLL fabrics resist longer than random XOR locking and random LUT insertion. Small fabrics (36 to 268 bits) are still broken within 52 s, unlike the paper's "none broken in 48 h", whose fabrics are much larger. Fabrics of 450 bits and more survive the 300 s timeout. See `docs/RESULTS.md`, section 5.

## Missing tools and data: what was substituted

| Bottleneck | Paper used | Substitute here | How to plug the original back in |
|---|---|---|---|
| eFPGA generator and P&R | FABulous + nextPNR (SkyWater 130 nm), OpenFPGA baseline | Python fabric model: K-LUT CLBs as MUX trees, MUX-chain routing, square tile grid, LUT and pin capacity, fit loop | Replace steps 5-7 in `redact()` with a call to FABulous; keep `select_subcircuit()` and the key format |
| Benchmarks | PicoSoC, AES, FIR, SPMV, DLA (RTL) | ISCAS-85/89 BENCH (`benchmarks/golden/`) | Synthesize the RTL to BENCH (e.g. Yosys `write_blif` + conversion) and run the same CLI |
| A/P/D numbers | Genus, Innovus, Jaspergold | NAND2-equivalent area with one storage cell per cfg bit, logic depth, toggle-based power proxy (`tools/metrics.py`) | Write the redacted BENCH out as Verilog and run the commercial flow |
| SAT attack (48 h) | cyclic reduction + SAT [26] | own oracle-guided SAT attack, 300 s timeout (`attacks/sat_attack.py`); the fabric is acyclic, so cyclic reduction has nothing to remove | Run any BENCH-based SAT attack tool on `*_redacted.bench` with the `cfg_*` inputs as keys |
| FIRRTL graph | FIRRTL IR | networkx graph of the gate netlist | none needed for BENCH inputs |
| Custom cells, die-size iteration (footnote 3) | FABulous custom M2/M4/CFF | not reproduced | physical design only |

All assumptions are listed in [`lockforge/02b_concepts_fullpdf.json`](lockforge/02b_concepts_fullpdf.json) (A1-A19).

## LockForge workflow and agent interactions

| Step | Files |
|---|---|
| Forethought | `lockforge/01_forethought.md`, `02_concepts.json`, redone from the full PDF in `01b_forethought_fullpdf.md` and `02b_concepts_fullpdf.json` |
| BCSRP checklist (append-only) | `lockforge/03_bcsrp_checklist.yaml` |
| Implementation and refinement | `lockforge/versions/shell_redact_v1.py` ... `v7.py`, real run reports in `lockforge/rounds/round1..8` |
| T/F statements | `lockforge/07_tf_answer_key.md` (key; not for the judge), `lockforge/judge_packet/prompt_10_tf_statements.md` (for the judge) |
| Judge (LLM-B: Gemini, no paper) | `lockforge/judge_packet/build_packet.py` → `out/`; replies and marking in `lockforge/judge_results/` (score 10, T/F 10/10, accepted) |
| Full log | [`docs/AGENT_INTERACTIONS.md`](docs/AGENT_INTERACTIONS.md) |

## Repository layout

```
shell_redact.py            the implementation (one file, fixed CLI)
tools/check.py             independent checker: SAT miter, cut-point proof, simulation, structure checks
tools/metrics.py           area / delay / power proxies
tools/run_suite.py         redact + check over the benchmark list
attacks/sat_attack.py      oracle-guided SAT attack
attacks/baselines.py       random XOR locking and random LUT insertion (SAT comparison only)
experiments/               sweeps (E1-E7), trend comparison, plots
benchmarks/golden/         ISCAS-85/89 BENCH files (from ispras/hdl-benchmarks, Apache-2.0)
results/                   JSON/CSV results, plots, logs, suite outputs
lockforge/                 prompts, replies, checklist, versions, run reports, judge packet
docs/                      AGENT_INTERACTIONS.md, RESULTS.md, DEMO_SCRIPT.md (5-minute video script)
tests/                     pytest suite
```

## Reproducing everything

```bash
python tools/run_suite.py --all --outdir results/suite --seed 1
python experiments/run_experiments.py --only E1,E2,E3,E4,E5,E6
python experiments/run_experiments.py --only E7 --sat-timeout 300     # about 1 hour
python experiments/compare_trends.py
python experiments/plots.py
```
