# USN-Opt

`make CXX=g++` builds the C++20 shared library for the current platform. The benchmark Linux x86-64 shared library was built with `-std=c++20 -O3 -march=native -fPIC -Wall -Wextra -Wpedantic -shared`. Rebuild on machines with a different instruction set. Put this directory on `PYTHONPATH` to use the Python API.

```python
from usn_opt import Engine, solve
from solver_options import reductions

raw = {
    "candidates": [10, 20], "own": [10, 10, 20, 20],
    "entries": {10: [0], 20: [2]}, "releases": {10: 1, 20: 3},
    "declared": [(0, 1), (2, 3), (0, 3), (2, 1)],
}
answer = solve(raw, weights={10: 2, 20: 3}, time_limit=20)
assert answer["audit"] and answer["objective"] == 3
with reductions(unconfined_2nb=True):
    assert Engine(raw).solve()[0] in ({10}, {20})
```

`Engine(raw)` builds reachability, covers and owner adjacency from a remaining event DAG. Supply one release per candidate and every other event of that owner as an entry. Events of fixed outside owners have owner IDs outside the candidate set. Public selection methods retain supplied owner labels. Weights may be nonnegative integers or exact rational values whose normalized sum fits the signed objective domain. `solve(raw)` returns a witness and runs the independent event recognizer. `Engine.solve` returns the selected owner set and counters, and raises `TimeoutError` on its configured deadline. After a timeout, calling `set_time_limit` rebuilds the Python model before the next query. Keep its input declaration immutable over its lifetime. Direct C clients release an interrupted handle and construct a new one before retrying. A caller requiring a hard wall limit across construction and a long native operation can use process isolation as in the experiment driver.

`Engine.selector` performs SCC-condensed multi-cut selection. `Engine.compile` constructs the pruned Horn basis. `Engine.solve` uses conflict strengthening, dependency-aware domination and twins, local degree-two folding, rollback equal-weight independent-set search, gated matching with path/odd-cycle packing, clique partition bounds, two-sided decisions and the lazy Horn cache. The default reduction mask disables unconfined/two-neighbor reductions. `reductions` enables or disables named components for the current thread and restores the prior Python configuration on exit. `bidir_branch` and `lazy_cache` are keyword switches on `Engine.solve`.

`compiled.solve_compiled(size, clauses, conflicts, root=None)` solves a supplied compiled system with consecutive zero-based owner IDs. A clause `(h, (a,b))` requires a kept head to have at least one kept support. An empty support forbids its head. A conflict forbids keeping both endpoints. The unit objective maximizes retained cardinality. Passing `root` maximizes its 0/1 retention. Callers with an event realization can independently verify the returned witness using `verification.verify(raw, selected)`.

The public C header `usn_opt.h` declares the opaque model handle, flags, query functions, and output buffer conventions. `usn_new`, `usn_free`, `usn_deadline`, `usn_select`, `usn_compile`, `usn_solve` and the query entry points are bound with concrete signatures in `usn_opt.py`. `usn_compiled` accepts packed integer rule triples and conflict pairs. The residual snapshot and lift hooks in `capture.inc` support the frontier certificates. Regression evidence is in the adjacent `combinatorial/audit_summary.json`.
