# Agent interactions (LockForge workflow)

This file records every prompt, reply, local run and fix in the reproduction of SheLL (Kamali et al., DATE 2023) with the LockForge workflow. The raw material lives in `lockforge/`: prompts and replies as Markdown and JSON, every run report under `lockforge/rounds/`, and every code version under `lockforge/versions/`.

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

## Roles

| Role | Model | Sees the paper | What it did |
|---|---|---|---|
| LLM-A (coder) | Claude Opus 5.5 (Anthropic), in claude.ai with a Linux sandbox | yes | Forethought, BCSRP checklist, implementation, refinement from real local runs, T/F statements |
| LLM-B (judge) | a different model in a fresh chat (Gemini or DeepSeek), run by the student | no | Explains the code, scores it against BCSRP, answers the T/F statements. Prompts are in `lockforge/judge_packet/out/`; replies go into `lockforge/judge_results/` |
| Human (student) | Sahil Dunani | yes | Chose the paper, attached the PDF, set the run rules (c6288 by simulation, 300 s SAT cap), asked for the PDF-based redo of Steps 1 and 2 and for the JSON fields |

"Local execution" means the code ran in LLM-A's sandbox (Python 3, networkx 3.7, python-sat with CaDiCaL 1.5.3). Every report pasted back to LLM-A is the real output, saved unedited in `lockforge/rounds/`.

## Step 0: system prompts

- LLM-A: the slide template adapted to SheLL, in `lockforge/01_forethought.md`.
- LLM-B: the slide template, in `lockforge/judge_packet/out/00_system.txt`.

## Step 1: Forethought (prompts 1 and 2)

| Version | Source LLM-A worked from | Files |
|---|---|---|
| First | A web reader that returns summaries of the open DATE PDF. The paper hosts were blocked from the sandbox's shell. | `lockforge/01_forethought.md`, `lockforge/02_concepts.json` (9 concepts, 16 ambiguities) |
| Redone | The full published PDF, attached by the student while the build was running | `lockforge/01b_forethought_fullpdf.md`, `lockforge/02b_concepts_fullpdf.json` (11 concepts, 19 ambiguities) |

What the full PDF changed (the table in `01b_forethought_fullpdf.md` has the details):
- EigC must be type-aware (Table II; c3 legend "masking gate type [and/or]").
- Selection fills the selected fabric (aim 1), with coverage as a lower bound.
- The LUTR h/l question is resolved by the Sec. V wording.
- Table I calls for a with/without MUX chains comparison.
- The fit loop expands by shortage type (footnote 5).
- The LGC part guards against a removal attack.

## Step 2: BCSRP checklist (prompt 3)

`lockforge/03_bcsrp_checklist.yaml`. The list is append-only, and a script checked that no item was deleted or changed (output in the Round 6 entry below).

| When | Items added |
|---|---|
| Initial | B1-B6, C1-C9, S1-S8, R1-R3, P1-P8 |
| Round 2 | S9 (coverage target met) |
| After the full PDF / round 6 | B7 (no fallbacks), C3b (fill budget; C3 text unchanged, annotated `clarified_by: C3b`), C10 (type-aware EigC), C11 (LGC at depth 0 against removal), C12 (with/without MUX chains), C13 (fit loop by shortage), S10-S13, R4 (300 s SAT cap), P9-P11 |

## Steps 3 and 4: implementation and refinement rounds (prompts 4, 5, 6)

Prompt 4 (the slide template, applied by LLM-A; not sent as a separate message) calls for one Python file with the fixed CLI `python shell_redact.py --in <golden.bench> --out <locked.bench> --key-out <key.json> --seed <int> [--<param> <value> ...]`, with cfg bits as new primary inputs, LUTs as MUX trees and the MUX-chain mapping, tested on s27 first. The independent checker `tools/check.py` has its own parser, simulator and SAT miter, and never imports the implementation.

In every round below, LLM-A applied the slide's prompt 5 template ("Local execution of your code produced the following report ... Diagnose the root cause, fix it while keeping the paper's mechanisms intact, and return the complete corrected file") or prompt 6 ("The following checklist items are not yet satisfied ... Patch the implementation") itself: it ran the code in its sandbox, read the real report and patched the code.

| Round | Code | Circuits | Result (real output in `lockforge/rounds/`) | Root cause | Fix |
|---|---|---|---|---|---|
| 1 | v1 | s27 | INCORRECT: `S_all` failed, all functional checks passed (SAT proof UNSAT) | Checker bug: the integer `S3_short_chains = 0` was read as False | Checker counts only boolean entries |
| 2 | v1 | 8 | 5/8: c432 and c1355 crashed (`KeyError: '1016__d0'`); s298 failed S5 and reached only 0.479 coverage | (a) Decomposed wide-gate sub-nodes had no logic level. (b) LUT order did not follow level order. (c) Coverage was not enforced. | v2: fractional levels for sub-nodes; LUTs sorted by level; coverage made mandatory; S9 added. Two bugs in the first v2 patch (a broken loop indent, and a variable `level` shadowing the new parameter) were caught on review before any run. |
| 3 | v2 | 9 | 9/9 CORRECT | Review: selection stopped at 50% coverage, leaving tiny fabrics (3-5 LUTs on c432/c499) | v3: fill the LUT budget; coverage is a lower bound (`--stop-at-coverage` keeps the old behaviour) |
| 4 | v3 | 20 | 10 CORRECT, then the checker ran more than 8 minutes on c6288 | (a) Global SAT miter on the 16x16 multiplier. (b) Edge-only I/O made pin-heavy fabrics huge (c5315: 8,192 LUT slots for 222 used). | v4: per-tile I/O model; cut-point equivalence fallback in the checker (validated against the global miter on 119 corrupting flips, zero disagreements); type-aware EigC from the PDF; key.json LUT size fix for `--no-shrink` |
| 5 | v4 | 20 | 10 CORRECT, then c6288 again more than 5 minutes | Same multiplier proof | Student's rule: c6288 by simulation only; SAT proofs capped at 300 s per circuit, cap hits logged |
| 6 | v5 | 10 (stopped) | New check B7 failed on c880, c2670, c5315 | `eigenvector_centrality_numpy` raises `AmbiguousSolution` on disconnected graphs, and the code silently fell back to degree centrality | v6: per-component Perron vector scaled by lambda_C / lambda_max; matches networkx to 3.6e-15 on a connected graph |
| 7 | v6 | 20 | 19/20: s298 recorded a fallback (LUT budget 12 exceeded, 21 LUTs used to reach coverage) | Rule (ii) worked only as a stopping check; the score-ordered hubs on s298 overlap (largest single cone = 22% of the gates) | v7: rules applied together. While coverage is below target, the next hub is the best coverage gain per LUT among the 10 top-scored hubs; then pure score order fills the budget. s298 reaches 0.53 within 12 LUTs on 3 seeds. |
| 8 | v7 | 20 | 20/20 CORRECT, no fallbacks, no SAT cap hit, c6288 by simulation, fabric grew in the fit loop on 10 circuits | none | final |
| 9 | v7 (unchanged) | 20 + 4 | 24/24 CORRECT. Part A: the 20 circuits with default settings, identical to round 8 apart from timings. Part B: c432, s298, c880, c2670 with `--route-width 6 --out-width 7`, so chains are M4+M2+M2 (width 6) and M4+M4 (width 7); 46 to 528 M2 cells per circuit, SAT-proven equivalent, no fallbacks, all structure checks pass, B6 0.77 to 0.83 | Requested by the student: every earlier reported run used width-4 chains (one M4 each, M2 = 0), so the multi-cell cascade never appeared in a report | none (report only) |

Round 5 to 6 also added what the student asked for in the JSON (`key.json` → `summary`):
- TfR coverage and ROUTE share.
- LGC gates and how many sit at depth 0.
- MUX-chain counts.
- Fit-loop iterations and shortages.
- The 2x2 bitstream table (with/without MUX chains, before/after shrinking).
- The `fallbacks` list.

The LUT-routed fabric (`--route-impl lut`) was added for the Table I and Table IV baselines and was verified on c432 (SAT-proven equivalent, structure checks pass).

Output of the append-only check run in round 6:

```
B_requirements 6 -> 7 added ['B7']
C_requirements 9 -> 14 added ['C3b', 'C10', 'C11', 'C12', 'C13']
S_requirements 9 -> 13 added ['S10', 'S11', 'S12', 'S13']
R_requirements 3 -> 4 added ['R4']
P_penalties 8 -> 11 added ['P9', 'P10', 'P11']
```

## Step 5: judging (prompts 7 to 10)

- Prompt 7 (LLM-A): 10 paper-grounded T/F statements, 5 TRUE and 5 FALSE. The answer key is in `lockforge/07_tf_answer_key.md` and is never sent to the judge.
- Prompts 8 to 10 (LLM-B): built by `lockforge/judge_packet/build_packet.py` into `lockforge/judge_packet/out/` (code, checklist and round-9 report pasted in). The statements alone are in `lockforge/judge_packet/prompt_10_tf_statements.md`.
- Judge replies, score and T/F results: `lockforge/judge_results/` (see "Judge round" below).

## Human instructions during the run

| Time (ET, Dec 11) | Instruction | What changed |
|---|---|---|
| 00:27 | "Make a really good quality assignment, no mistakes" | Independent checker with SAT proofs; every round logged |
| 00:47-00:48 | Attached the full SheLL PDF | Steps 1-2 redone from the PDF (`01b`, `02b`); type-aware EigC; fill-budget selection |
| 01:11 | Skip c6288 profiling: check it by simulation only; cap SAT proofs at 5 minutes per circuit and log cap hits | `--sim-only c6288` in the suite; 300 s SAT budget per circuit in `tools/check.py` with `sat.cap_hit` logging (R4) |
| 01:11 | Redo Steps 1 and 2 from the PDF as explicit LLM-A outputs; append new items to BCSRP (append only) | `01b_forethought_fullpdf.md`, `02b_concepts_fullpdf.json`, 13 new BCSRP items, verified append-only |
| 01:11 | Per-circuit JSON must show TfR coverage (>= 0.5), ROUTE share, LGC gates at depth 0, MUX-chain counts, fit-loop iterations (at least one run where the fabric grows), bitstream with/without MUX chains and before/after shrink, and an empty fallbacks list | `key.json` → `summary`; new checks B7, S10-S13; round 8: all 20 circuits comply, fabric grew on 10 |
| 01:11 | Sweeps: c1-c5, LGC depth 0/1/2, SheLL vs no-strategy; compare directions only and report reversed trends | `experiments/run_experiments.py` E3/E4/E5 (3 seeds); `experiments/compare_trends.py`; reversed trends listed in `docs/RESULTS.md` |
| 01:11 | 10 T/F statements, about half FALSE, citing paper and code; keep the key; statements alone for the judge | `lockforge/07_tf_answer_key.md` (5 TRUE, 5 FALSE), `lockforge/judge_packet/prompt_10_tf_statements.md` |

## Changes before running the judge (Dec 11, 02:26 ET, requested by the student)

1. Round 9 report: ran the 20-circuit suite with default settings plus c432, s298, c880 and c2670 with `--route-width 6 --out-width 7`, each checked by `tools/check.py`. Saved both parts as `lockforge/rounds/round9_report.txt`. The wide-chain outputs are in `results/suite_wide/`. The code did not change.
2. Judge T/F instruction: in `lockforge/judge_packet/prompt_10_tf_statements.md`, the instruction now reads: "Answer these questions with only T/F, based solely on what the implementation below does with its default settings." This removes any ambiguity from options such as `--stop-at-coverage` or `--route-impl lut`.
3. Execution-report description: in `lockforge/judge_packet/build_packet.py`, the line introducing the report now says it is round 9: 20 circuits with default settings plus 4 runs with wider chains (`--route-width 6 --out-width 7`). `build_packet.py` was rerun, and the four files in `lockforge/judge_packet/out/` now carry the round 9 report and the new instruction.

## Judge round (Dec 11, before 02:41 ET)

- Judge (LLM-B): Gemini, in a fresh chat, run by the student. It saw no paper and no answer key. Prompts were sent in order: `00_system.txt`, `08_explain.txt`, `09_score.txt`, `10_tf.txt`, all built from `shell_redact.py` v7 and the round 9 report.
- Deviation from the protocol: after prompt 8, the student accidentally sent Gemini one extra message, "Save the reply as 08_explain_reply.md". That was a note meant for the student's own workflow, and Gemini could not act on it. It carried no information about the paper or the answers. The next message was prompt 9.
- Replies, saved byte-identical: `lockforge/judge_results/08_explain_reply.md`, `09_score_reply.md`, `10_tf_reply.md`.
- Score (prompt 9): 10, from B 7/7, C 13/14, S 13/13, R 1.0, P 0. The weighted sum is 9.79; the judge rounded it, and flooring would give 9.
- T/F (prompt 10): 10/10 against `lockforge/07_tf_answer_key.md` (T F F T T F F T F T). The judge's one-line reasons name the same functions as the key.
- Local runs: 20/20 default and 4/4 wider-chain (round 9). Accepted: score >= 8, T/F >= 8/10, all runs pass.
- The one FALSE item, C9 (SAT attack and overhead evaluation): the judge's reason is that `shell_redact.py` contains neither. Both are in separate tools outside the judged file, `attacks/sat_attack.py` and `tools/metrics.py`, with results in `docs/RESULTS.md` sections 2 to 5. A note was added to the README and to `docs/RESULTS.md` (section 6).
- Documentation changes after the judge round, with no code change: the README and `docs/RESULTS.md` cite the 8-step flow as Sec. IV (Fig. 4) of the paper, and the README has a one-line erratum about the section numbers in the pre-PDF records (code docstring, original checklist references, first forethought). Those records stay unchanged because they were judged. `shell_redact.py` is byte-identical to the judged `lockforge/versions/shell_redact_v7.py`.

## Prompt-log links (Dec 11, 03:30 ET, requested by the student)

- Added the "Prompt and reply logs" section, with the Claude and Gemini chat links and the prompt table, to `README.md` and to this file.
- Corrected labels that said prompts were "sent" when LLM-A had applied the slide templates itself. `lockforge/01_forethought.md` and `lockforge/01b_forethought_fullpdf.md` got a note at the top, and the 01b headings now say "applied again with the PDF" instead of "re-sent with the PDF attached". The prompt 7 heading in `lockforge/07_tf_answer_key.md` now says "slide template, applied by LLM-A" instead of "as sent". No prompt wording was changed or added.
- Left unchanged because they were judged: the "Prompt 3 (as sent)" header of `lockforge/03_bcsrp_checklist.yaml`, `shell_redact.py`, and the judge packet. The prompt table notes the checklist header.

## Experiments

Results and the trend comparison are in `docs/RESULTS.md`. Raw data is in `results/`, and each experiment's log in `results/logs/`. Two problems were found and fixed while the experiments ran:
- `attacks/sat_attack.py` still unpacked two values from `prove_equivalent()` after the SAT cap made it return three. The E7 runner crashed on its first attack and was restarted after the fix.
- The trend comparator first compared the counterfactual bitstream column for the LUT-routed run instead of the bits that run actually emits. That made the Table I row show 0/7. After the fix it shows 7/7.
