"""Support and conflict integer model, with the installed OR-Tools HiGHS adapter."""
import math
import os
import re
import tempfile
from pathlib import Path
from time import perf_counter
from ortools.linear_solver import pywraplp
from native import ROOT, core, run_native, v3, verify
from weapons import cuts
from topology import graph_sets


def read_incumbent(path, ids, values):
    if not path.exists() or not path.stat().st_size:
        return None
    block = path.read_text().rsplit("Objective ", 1)[-1].splitlines()
    score = float(block[0])
    columns = dict(line.split() for line in block[2:])
    assert len(columns) == len(ids) and all(abs(float(v) - round(float(v))) < 1e-6 for v in columns.values())
    chosen = [i for i in ids if int(round(float(columns[f"x{i}"])))]
    assert abs(sum(values[v] for v in chosen) - score) < 1e-5
    return chosen


def solve_rows(ids, rules, edges, values, remaining, odd_cuts=((), ()), frontier=False):
    solver = pywraplp.Solver.CreateSolver("HIGHS")
    assert solver and solver.IsMip() and solver.SetNumThreads(1)
    x = {i: solver.BoolVar(f"x{i}") for i in ids}
    for premise, head in rules:
        constraint = solver.RowConstraint(-solver.infinity(), 0, "")
        assert head not in premise
        constraint.SetCoefficient(x[head], 1)
        for v in set(premise):
            constraint.SetCoefficient(x[v], -1)
    def at_most(vertices, limit):
        row = solver.RowConstraint(-solver.infinity(), limit, "")
        for i in vertices:
            row.SetCoefficient(x[i], 1)
    for edge in edges:
        at_most(edge, 1)
    triangles, five = odd_cuts
    for row in sorted(triangles):
        at_most(row, 1)
    for row in sorted(five):
        at_most(row, 2)
    objective=solver.Objective()
    objective.SetMaximization()
    for v in ids:
        objective.SetCoefficient(x[v], values[v])
    stats = dict(rule_count=len(rules), conflict_edges=len(edges), triangles=len(triangles),
                 chordless_five=len(five), requested_threads=1)
    if remaining() <= 0:
        return "TIMEOUT", None, stats
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp)/"solver.log"
        sol = Path(tmp)/"incumbents.sol"
        # OR-Tools stores this string even though the 9.15 adapter setter returns false.
        # HighsSolveProto consumes it. SetNumThreads alone leaves 56 OS threads here.
        params = f"threads=1,mip_abs_gap=0,mip_rel_gap=0,mip_improving_solution_file={sol}"
        if frontier:
            params += f",log_file={log}"
            solver.EnableOutput()
        solver.SetSolverSpecificParametersAsString(params)
        solver.SetTimeLimit(max(1, int(1000*remaining())))
        assert len(os.listdir("/proc/self/task")) == 1
        status = solver.Solve()
        threads = len(os.listdir("/proc/self/task"))
        assert threads == 1, threads
        stats.update(observed_threads=threads, adapter_status=status)
        if status == solver.OPTIMAL:
            chosen = [i for i in ids if x[i].solution_value() > .5]
            assert abs(objective.Value()-sum(values[v] for v in chosen)) < 1e-5
            stats["bound"] = objective.BestBound()
            result = "OPTIMAL"
        else:
            # The 9.15 adapter does not export columns for a time-limited incumbent.
            chosen = read_incumbent(sol, ids, values)
            result = "FEASIBLE" if chosen is not None else "TIMEOUT"
        if log.exists():
            match = re.search(r"^\s*Dual bound\s+(\S+)", log.read_text(), re.M)
            if match and math.isfinite(float(match[1])):
                stats["bound"] = float(match[1])
    return result, chosen, stats


def run(raw, cap, weights=None, compiled=None, root=None):
    start = perf_counter()
    remaining = lambda: cap - (perf_counter() - start)
    if compiled is None:
        engine = v3.Engine(raw)
        engine.set_time_limit(max(0, remaining()))
        rules, _ = engine.compile()
        edges = engine.conflicts()
        ids = engine.ids
    else:
        ids=range(compiled["u"])
        rules=[(tuple(i for i in (a,b) if i>=0),h) for h,a,b in compiled["clauses"]]
        edges=compiled["pairs"]
    ready = perf_counter()
    if root is not None:
        weights = {v: int(v==root) for v in ids}
    ints, unit = v3.integer_weights(ids, weights)
    values = dict(zip(ids, ints))
    status, chosen, stats = solve_rows(ids, rules, edges, values, remaining)
    solved = perf_counter()
    if chosen is not None:
        assert verify(raw, chosen)
        score = sum(values[v] for v in chosen) * unit
        assert score.denominator == 1
        score = int(score)
    else:
        score = None
    return dict(status=status, witness=chosen, objective=score, audit=True if chosen is not None else None,
                compile_s=ready-start, solve_s=solved-start, audit_s=perf_counter()-solved, stats=stats)


def residual(raw, cap):
    start=perf_counter()
    k=core(raw)
    odd_cuts=cuts(graph_sets(k))
    ids=range(k["n"])
    remaining=lambda: cap-(perf_counter()-start)-3
    status, choice, stats=solve_rows(ids, [], k["edges"], dict.fromkeys(ids,1), remaining, odd_cuts, True)
    offset=k["internal_offset"]+k["projected_pairs"]
    result=dict(status=status, witness=None, objective=None, audit=None, stats=stats)
    if choice is not None:
        lifted=run_native(raw,"full",cap-(perf_counter()-start),mode=2,choice=choice)
        assert lifted["audit"] and lifted["objective"]==len(choice)+offset
        result.update(witness=lifted["witness"],objective=lifted["objective"],audit=True)
    if "bound" in stats:
        result["upper"]=offset+stats["bound"]
    return result

