"""Matched raw-to-verified endpoints for USN-Opt and its comparison methods."""
from pathlib import Path
import sys
from time import perf_counter
from usn_opt import Engine, integer_weights
from verification import preprocess, verify

ROOT = Path(__file__).resolve().parent
for directory in ("core_algorithms_20261010", "core_algorithms_20261011"):
    sys.path.insert(0, str(ROOT / "reference" / directory))

EXACT = ("USN-Opt", "CP-SAT-LazyCut", "CP-SAT-Rank", "Z3-Rank", "CP-SAT-Conflict")
METHODS = EXACT + ("Legacy-Eager", "Legacy-Core", "LP-Approx", "R_fast", "Compile_fast", "MaxFlow-2Approx")


def warm_backend(method):
    if method.startswith("CP-SAT"):
        from ortools.sat.python import cp_model
    elif method == "Z3-Rank":
        import z3
    elif method == "LP-Approx":
        from ortools.linear_solver import pywraplp
    elif method.startswith("Legacy"):
        import batched_window, incidence_instances, search_strategies


def owner_edges(raw, covers, selected):
    selected = set(selected)
    own = raw["own"]
    return sorted({(own[p], own[t]) for p, t in covers
                   if own[p] != own[t] and own[p] in selected and own[t] in selected})


def modern(engine, raw, method, rules, values, remaining, seed):
    forced = {b for premise, b in rules if not premise}
    groups = ([g for g in engine.sccs(set(engine.ids)-forced) if len(g) > 1]
              if method.endswith("Rank") else [])
    group = {v: i for i, g in enumerate(groups) for v in g}
    edges = ([(a, b) for a, b in owner_edges(raw, engine.covers(), group) if group[a] == group[b]]
             if group else [])
    stats = dict(rank_variables=len(group) if method.endswith("Rank") else 0,
                 cyclic_sccs=len(groups) if method.endswith("Rank") else None, cycle_cuts=0, rounds=0)
    if method == "Z3-Rank":
        import z3
        model = z3.Optimize()
        x = {v: z3.Bool(f"x_{v}") for v in engine.ids}
        for premise, b in rules:
            model.add(z3.Or(z3.Not(x[b]), *[x[v] for v in premise]))
        r = {v: z3.Int(f"r_{v}") for v in group}
        for v in r:
            model.add(0 <= r[v], r[v] < len(groups[group[v]]))
        for a, b in edges:
            model.add(z3.Implies(z3.And(x[a], x[b]), r[a] < r[b]))
        obj = z3.IntVal(0) + z3.Sum([z3.If(x[v], w, 0) for v, w in zip(engine.ids, values)])
        goal = model.maximize(obj)
        if remaining() <= 0:
            return "TIMEOUT", None, stats
        model.set(timeout=max(1, int(remaining()*1000)))
        result = model.check()
        stats["rounds"] = 1
        if result != z3.sat:
            stats["reason"] = model.reason_unknown()
            return "UNKNOWN", None, stats
        solution = model.model()
        chosen = {v for v in x if z3.is_true(solution.eval(x[v], model_completion=True))}
        value = solution.eval(obj).as_long()
        closed = str(goal.lower()) == str(goal.upper()) == str(value)
        return ("OPTIMAL" if closed else "FEASIBLE"), chosen, stats
    from ortools.sat.python import cp_model
    model = cp_model.CpModel()
    x = {v: model.new_bool_var(f"x_{v}") for v in engine.ids}
    for premise, b in rules:
        model.add_bool_or([~x[b]] + [x[v] for v in premise])
    if method == "CP-SAT-Conflict":
        edges = engine.conflicts()
        for a,b in edges:
            model.add_bool_or([~x[a], ~x[b]])
        stats["conflict_edges"] = len(edges)
    if method == "CP-SAT-Rank":
        rank = {v: model.new_int_var(0, len(groups[group[v]])-1, f"r_{v}") for v in group}
        for a, b in edges:
            model.add(rank[a] < rank[b]).only_enforce_if([x[a], x[b]])
    model.maximize(sum(w*x[v] for v, w in zip(engine.ids, values)))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = seed
    while remaining() > 0:
        solver.parameters.max_time_in_seconds = max(0.001, remaining())
        status = solver.solve(model)
        stats["rounds"] += 1
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return solver.status_name(status), None, stats
        chosen = {v for v in x if solver.boolean_value(x[v])}
        if method in ("CP-SAT-Rank", "CP-SAT-Conflict"):
            return solver.status_name(status), chosen, stats
        available = set(chosen)
        before = stats["cycle_cuts"]
        while cycle := engine.shortest_cycle(available):
            model.add(sum(x[v] for v in cycle) <= len(cycle)-1)
            available.difference_update(cycle)
            stats["cycle_cuts"] += 1
        if before == stats["cycle_cuts"]:
            return solver.status_name(status), chosen, stats
    return "TIMEOUT", None, stats


def run(raw, method="USN-Opt", weights=None, *, time_limit=60., seed=1701, h=None, **switches):
    if method == "LP-Cycle":
        result = run(raw, "LP-Approx", weights, time_limit=time_limit, seed=seed, h=h, **switches)
        return dict(result, method=method)
    if method not in METHODS:
        raise ValueError(method)
    warm_backend(method)
    start = perf_counter()
    try:
        return _run(start, raw, method, weights, time_limit, seed, h, switches)
    except TimeoutError:
        return dict(method=method,status="TIMEOUT",objective=None,selected=None,audit=None,
                    total_seconds=perf_counter()-start,stats={})


def _run(start, raw, method, weights, time_limit, seed, h, switches):
    remaining = lambda: time_limit - (perf_counter()-start)
    ids = sorted(raw["candidates"])
    values, unit = integer_weights(ids, weights)
    value_map = dict(zip(ids, values))
    chosen, stats = None, {}
    rules = None
    if method.startswith("Legacy"):
        from batched_window import FixedEventPoset
        from incidence_instances import cyclic_core_optimum
        from search_strategies import MatchedClosureSearch
        reach, covers = preprocess(raw)
        from usn_opt import indexed
        model = FixedEventPoset(reach, covers, raw["own"],
                                {v: indexed(raw["entries"], v) for v in ids},
                                {v: indexed(raw["releases"], v) for v in ids}, ids)
        construction = perf_counter()-start
        if method == "Legacy-Core":
            result = cyclic_core_optimum(model, value_map)
            chosen = result.pop("selected")
            stats = {k: v for k, v in result.items() if k not in ("greatest_window", "cyclic_core")}
            status = "OPTIMAL"
        elif len(set(values)) <= 1:
            search = MatchedClosureSearch(ids, owner_edges(raw, covers, ids), model.selector)
            result = search.maximize(propagation="eager", time_limit=remaining())
            status, chosen = result["status"], result.get("selected")
            stats = {"decisions": len(result["decisions"])}
        else:
            status = "UNSUPPORTED_WEIGHTS"
    else:
        eng = Engine(raw)
        eng.set_time_limit(remaining())
        construction = perf_counter()-start
        if method == "USN-Opt":
            chosen, stats = eng.solve(weights, **switches)
            status = "OPTIMAL"
        elif method == "MaxFlow-2Approx":
            labels, twice_lb = eng.flow_relaxation(weights)
            status = "INAPPLICABLE_NONUNARY" if labels is None else "APPROX"
            chosen = None if labels is None else {v for v,d in labels.items() if d==0}
            stats = dict(eng.stats(), h=2, twice_lp_exclusion_normalized=twice_lb)
        elif method == "R_fast":
            chosen, certificates = eng.selector(**switches)
            stats = eng.stats()
            stats["certificates"] = len(certificates)
            status = "WINDOW"
        else:
            rules, meta = eng.compile()
            stats["compile_seconds"] = perf_counter()-start-construction
            stats.update(compiler=meta, rule_count=len(rules))
            if method == "Compile_fast":
                status = "COMPILED"
            elif method == "LP-Approx":
                from lp_approx import solve_compiled
                status, chosen, extra = solve_compiled(eng, raw, rules, meta, values, h, remaining)
                stats.update(extra)
            else:
                status, chosen, extra = modern(eng, raw, method, rules, values, remaining, seed)
                stats.update(extra)
    check = perf_counter()
    audit = None
    if chosen is not None:
        audit = verify(raw, chosen, require_acyclic=(method != "R_fast"))
        if not audit:
            raise AssertionError(f"{method}: independent event audit failed")
    score = None if chosen is None else sum(value_map[v] for v in chosen)
    exclusion = None if score is None else sum(values)-score
    def display(val):
        if val is None:
            return None
        exact = val*unit
        return int(exact) if exact.denominator == 1 else str(exact)
    return dict(method=method, status=status, selected=None if chosen is None else sorted(chosen),
                cardinality=None if chosen is None else len(chosen), objective=display(score),
                exclusion=display(exclusion), audit=audit, preparation_seconds=construction,
                audit_seconds=perf_counter()-check, total_seconds=perf_counter()-start, stats=stats)
