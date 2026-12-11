# Judge results (LLM-B)

Judge: Gemini, in a fresh chat, without the paper and without `lockforge/07_tf_answer_key.md`. It received the four prompts built by `lockforge/judge_packet/build_packet.py` from `shell_redact.py` v7 and the round 9 report: `00_system`, `08_explain`, `09_score`, `10_tf`. Its replies are saved unchanged:

| Prompt | Reply |
|---|---|
| 8, explain the code | [`08_explain_reply.md`](08_explain_reply.md) |
| 9, BCSRP score | [`09_score_reply.md`](09_score_reply.md) |
| 10, T/F statements | [`10_tf_reply.md`](10_tf_reply.md) |

## Result

| Judge model | Score (1-10) | T/F correct | Local runs | Accepted (Score >= 8, T/F >= 8/10, all runs pass) |
|---|---|---|---|---|
| Gemini | 10 (B 7/7, C 13/14, S 13/13, R 1.0, P 0) | 10/10 | 20/20 default + 4/4 wide chains (round 9) | yes |

The judge computed 10 x (0.4 x 1 + 0.3 x 13/14 + 0.2 x 1 + 0.1 x 1) = 9.79 and rounded it to 10. The LockForge paper does not say whether its brackets mean rounding or flooring. Flooring gives 9, which also passes.

The one FALSE item was C9 (SAT attack and overhead evaluation). The judge marked it FALSE because those parts live in `attacks/sat_attack.py` and `tools/metrics.py`, and it was shown only `shell_redact.py`. The results are in `docs/RESULTS.md`, section 5 (SAT attack) and sections 2 to 4 (overheads).

## T/F marking against `lockforge/07_tf_answer_key.md`

| # | Key | Judge | Correct |
|---|---|---|---|
| 1 | T | T | yes |
| 2 | F | F | yes |
| 3 | F | F | yes |
| 4 | T | T | yes |
| 5 | T | T | yes |
| 6 | F | F | yes |
| 7 | F | F | yes |
| 8 | T | T | yes |
| 9 | F | F | yes |
| 10 | T | T | yes |

10/10. The judge's one-line reasons name the same functions as the answer key: `score_nodes()`, `select_subcircuit()`, `emit_muxchain()`/`emit_lutsel()`, `plan_hub()`, `pick_candidates()`, the shrink path in `redact()`, `propagation_weight()`/`component_eigenvector()`, the fit loop, `nl.comb`, and `new_cfg()`.

## How to rerun the judge

1. `python lockforge/judge_packet/build_packet.py`
2. In a fresh chat with a model other than LLM-A, paste `out/00_system.txt`, then `out/08_explain.txt`, `out/09_score.txt` and `out/10_tf.txt`, in that order.
3. Save the replies here and mark the T/F answers against the key.
