#!/usr/bin/env python3
"""
Build the copy-paste prompts for the judge (LLM-B). The judge must be a different model
in a fresh chat, and it never sees the paper. This script pastes the code, the BCSRP
checklist and the latest execution report into the prompt templates.

  python lockforge/judge_packet/build_packet.py
Writes lockforge/judge_packet/out/{00_system,08_explain,09_score,10_tf}.txt
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "out")

SYSTEM = """You are LLM-B, an independent reviewer in the LockForge framework (LLM-as-Judge and LLM-as-Examiner). You have NOT seen the paper and must reason ONLY from the code and execution reports you are shown. Be strict and literal: credit a mechanism only if you can point to the code that realizes it."""

EXPLAIN = """Explain the hardware IP redaction scheme implemented in this code: what is inserted/removed, how the key/configuration works, the algorithm step by step, and the security rationale it seems to target.

```python
{code}
```"""

SCORE = """Use these BCSRP checklists in the YAML file to evaluate this implementation and score it (1 - 10).
For every item, answer TRUE or FALSE and name the function or line that decides it. Then compute
B = share of B items TRUE (use the execution report for B1-B7), C = share of C items TRUE,
S = share of S items TRUE, R (1.0 clean run, 0.5 minor tweaks, 0.0 failure), P = sum of severities
of the penalties that apply, and Score = max{{1, round(10*(0.4B + 0.3C + 0.2S + 0.1R)) - P}}.

Checklist (YAML):
```yaml
{yaml}
```

Execution report from a local run (round 9; checker tools/check.py): 20 ISCAS-85/89 circuits with default settings, plus 4 runs (c432, s298, c880, c2670) with wider chains (--route-width 6 --out-width 7):
```
{report}
```

Implementation:
```python
{code}
```"""


def main():
    os.makedirs(OUT, exist_ok=True)
    code = open(os.path.join(ROOT, "shell_redact.py")).read()
    yaml = open(os.path.join(ROOT, "lockforge", "03_bcsrp_checklist.yaml")).read()
    rounds = sorted(f for f in os.listdir(os.path.join(ROOT, "lockforge", "rounds")) if re.match(r"round\d+_report\.txt$", f))
    latest = max(rounds, key=lambda f: int(re.findall(r"\d+", f)[0]))
    report = open(os.path.join(ROOT, "lockforge", "rounds", latest)).read()
    tf = open(os.path.join(HERE, "prompt_10_tf_statements.md")).read()
    tf = tf.split("---", 1)[1].strip().replace("[paste shell_redact.py here]", f"```python\n{code}\n```")
    files = {"00_system.txt": SYSTEM, "08_explain.txt": EXPLAIN.format(code=code),
             "09_score.txt": SCORE.format(yaml=yaml, report=report, code=code), "10_tf.txt": tf}
    for name, text in files.items():
        open(os.path.join(OUT, name), "w").write(text + "\n")
        print(f"wrote {name} ({len(text)} chars)")
    print(f"execution report used: {latest}")


if __name__ == "__main__":
    main()
