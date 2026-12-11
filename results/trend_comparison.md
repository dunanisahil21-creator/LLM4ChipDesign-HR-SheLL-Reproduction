# Trend comparison with the paper (direction only)

Lower is better for every metric. A trend agrees when the case the paper finds worse is also worse in our runs (mean over seeds, per benchmark; differences under 0.5% count as ties).

| Trend | Paper | Area | Power | Delay | Verdict |
|---|---|---|---|---|---|
| Table VI: c4 (high LUTR) vs c5 | c4 worse on 5/5 | 3/7 agree, 1 reversed | 0/7 agree, 4 reversed | 3/7 agree, 1 reversed | partly reversed |
| Table VI: c1 (low degree) vs c5 | c1 worse on 5/5 | 0/7 agree, 7 reversed | 0/7 agree, 7 reversed | 2/7 agree, 5 reversed | REVERSED |
| Table VI: c2 (high closeness/betweenness) vs c5 | c2 worse or equal on 5/5 | 2/7 agree, 4 reversed | 3/7 agree, 3 reversed | 6/7 agree, 1 reversed | partly reversed |
| Table VI: c3 (low eigen) vs c5 | near tie: c5 lower on 3/5, c3 lower on 2/5 (by 0.01) | 5/7 agree, 1 reversed | 3/7 agree, 2 reversed | 5/7 agree, 2 reversed | agrees |
| Table VI: rank of c5 by area (1 = lowest) | c5 rank 1 on 3/5, rank 2 on 2/5 | ranks: {'c1908': 3, 'c2670': 4, 'c3540': 3, 'c432': 3, 'c880': 3, 's1238': 5, 's641': 4} | | | see ranks |
| Table VII: depth 1 vs depth 0 | depth 1 worse on 3/3 | 5/7 agree, 2 reversed | 6/7 agree, 1 reversed | 3/7 agree, 4 reversed | partly reversed |
| Table VII: depth 2 vs depth 0 | depth 2 worse on 3/3 | 2/7 agree, 4 reversed | 6/7 agree, 1 reversed | 3/7 agree, 4 reversed | partly reversed |
| Table VII mechanism: fabric pins, depth 1 vs depth 0 | 'back-and-forth inlet/outlet (+ extra pins)' | pins: 6/7 agree, 1 reversed |  |  | agrees |
| Table VII mechanism: fabric pins, depth 2 vs depth 0 | 'back-and-forth inlet/outlet (+ extra pins)' | pins: 6/7 agree, 1 reversed |  |  | agrees |
| Table IV: case 1 (no strategy, OpenFPGA-like) vs case 4 (SheLL) | case 1 worse on 5/5 | 7/7 agree | 7/7 agree | 7/7 agree | agrees |
| Table IV: case 3 (no strategy, MUX chains) vs case 4 (SheLL) | case 3 worse on 5/5 | 7/7 agree | 7/7 agree | 7/7 agree | agrees |
| Ablation: SheLL without shrinking vs SheLL | step 8 reduces overhead (no number given) | 7/7 agree | 7/7 agree | 7/7 agree | agrees |
| Ablation: random selection vs SheLL selection (both shrunk, MUX chains) | selection drives overhead (Tables IV-VI) | 0/7 agree, 7 reversed | 0/7 agree, 7 reversed | 3/7 agree, 3 reversed | partly reversed |
| Table I: ROUTE on CLB LUTs vs ROUTE on MUX chains (bitstream after shrink) | MUX chains need fewer resources | 7/7 agree | bits: 7/7 agree | 7/7 agree | agrees |
| Table I: bitstream without vs with MUX chains (same SheLL mapping) | fewer resources with MUX chains | 7/7 agree | | | agrees |

Reversed, partly reversed or mixed: Table VI: c4 (high LUTR) vs c5 (partly reversed); Table VI: c1 (low degree) vs c5 (REVERSED); Table VI: c2 (high closeness/betweenness) vs c5 (partly reversed); Table VII: depth 1 vs depth 0 (partly reversed); Table VII: depth 2 vs depth 0 (partly reversed); Ablation: random selection vs SheLL selection (both shrunk, MUX chains) (partly reversed)
