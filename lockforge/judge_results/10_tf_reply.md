1: T
2: F
3: F
4: T
5: T
6: F
7: F
8: T
9: F
10: T

1: `score_nodes()` combines the min-max normalized attributes with `c5` (`"hhllhl"`, with default weights `[1.0]*6`) so `iDgC`, `oDgC`, and `EigC` use `w * x` and `ClsC`, `BtwC`, and `LUTR` use `w * (1.0 - x)`.
2: `select_subcircuit()` does not stop as soon as `coverage() >= args.coverage` (0.5) by default (`--stop-at-coverage` is false), continuing to add hubs in score order up to the LUT `budget` (and even beyond if needed unless `--strict-budget` is set).
3: With default `--route-impl muxchain`, routed connections are implemented as MUX cascades (`M4`/`M2` `MUX` cells) via `emit_muxchain()`, not `K`-input LUT truth tables (`emit_lutsel()` is only used when `--route-impl lut`).
4: `select_subcircuit()` (`plan_hub` and `add_hub`) selects LGC candidates at distance `args.lgc_depth + 1` in undirected graph `U`, which equals `1` (direct neighbors) when `args.lgc_depth` defaults to `0`.
5: `redact()` calls `pick_candidates()` with `max_level = L["level"]` for LUT pins and `max_level = level[b["sink"]]` (or `10**9` for non-gate sinks) for branches, filtering candidate pools to `net_level[n] < max_level`.
6: With default `--shrink` (`args.shrink` is true), `redact()` does not strip decoy candidates from used chains' `candidates` lists or `emit_muxchain()` inputs; shrinking simply omits emitting unused/spare LUTs, pins, and output tracks.
7: `compute_attributes()` weights edges in `U` by `propagation_weight(nl.gates[v][0], len(nl.gates[v][1]))` before calling `component_eigenvector()`, making `EigC` depend on consuming gate types and fan-in.
8: `redact()` initializes `side` so `side * side * N >= sel["est_luts"]` and then runs the `while True:` fit loop recording `shortage` (`"luts"` and/or `"pins"`) and incrementing `side += 1` until both fit.
9: `select_subcircuit()` operates only on `gates = nl.comb` and `redact()` emits `DFF` gates unchanged in `body`, leaving flip-flops outside the eFPGA fabric.
10: `redact()` allocates every configuration bit via `new_cfg()`, creating `INPUT(cfg_<i>)` entries and recording all bit values in `key["correct_key"]` (and `key["bitstream"]`).