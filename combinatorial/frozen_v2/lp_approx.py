"""Unary-window minimum-exclusion LP with shortest-directed-cycle separation."""
from heapq import heappop, heappush
from baselines import owner_edges


def lightest_cycle(vertices, adj, cost):
    """Dijkstra from each root; an arc entering w costs y[w], including closure."""
    best_cost, best = float("inf"), []
    for root in vertices:
        dist, parent = {root: 0.}, {}
        queue = [(0., root)]
        while queue:
            d, v = heappop(queue)
            if d != dist[v] or d >= best_cost:
                continue
            for w in adj[v]:
                candidate = d+cost[w]
                if w == root:
                    if candidate < best_cost:
                        path = [v]
                        while path[-1] != root:
                            path.append(parent[path[-1]])
                        best_cost, best = candidate, path[::-1]
                elif candidate < dist.get(w, float("inf")) and candidate < best_cost:
                    dist[w], parent[w] = candidate, v
                    heappush(queue, (candidate, w))
    return best_cost, best


def solve_compiled(engine, raw, rules, meta, weights, h, remaining):
    from ortools.linear_solver import pywraplp
    if not meta["unary_exact"]:
        return "INAPPLICABLE_NONUNARY", None, {}
    forced = {b for p, b in rules if not p}
    sccs = engine.sccs(set(engine.ids)-forced)
    actual = max(map(len, sccs), default=0)
    if h is None:
        h = max(1, actual)
    if not isinstance(h, int) or h < 1 or actual > h:
        return "INAPPLICABLE_H", None, {"max_scc": actual}
    stats = dict(h=h, max_scc=actual, cycle_cuts=0, rounds=0)
    if sum(weights) >= 1 << 52:
        raise ValueError("GLOP requires objective coefficients representable as doubles")
    model = pywraplp.Solver.CreateSolver("GLOP")
    y = {v: model.NumVar(0, 1, f"excluded_{v}") for v in engine.ids}
    for premise, b in rules:
        model.Add(y[b] >= (y[premise[0]] if premise else 1))
    model.Minimize(sum(w*y[v] for v, w in zip(engine.ids, weights)))
    groups = [g for g in sccs if len(g)>1]
    group = {v:k for k,g in enumerate(groups) for v in g}
    adj = {v:[] for v in group}
    for a,b in owner_edges(raw, engine.covers(), group):
        if group[a] == group[b]:
            adj[a].append(b)
    seen = set()
    while remaining() > 0:
        model.SetTimeLimit(max(1, int(1000*remaining())))
        status = model.Solve()
        if status != pywraplp.Solver.OPTIMAL:
            return "UNKNOWN", None, stats
        stats["rounds"] += 1
        cost = {v:max(0., y[v].solution_value()) for v in y}
        added = 0
        for g in groups:
            length, cycle = lightest_cycle(g, adj, cost)
            if length >= 1-1e-8:
                continue
            signature = tuple(sorted(cycle))
            if signature in seen:
                return "NUMERICAL", None, stats
            seen.add(signature)
            model.Add(sum(y[v] for v in cycle) >= 1)
            added += 1
        stats["cycle_cuts"] += added
        if not added:
            excluded = {v for v in cost if cost[v] >= 1/h-1e-8}
            # Recheck unary feasibility, integrality gap and acyclicity at the
            # rounded point. Never return an unverified floating-point witness.
            chosen = set(engine.ids)-excluded
            lp = model.Objective().Value()
            score = sum(w for v,w in zip(engine.ids,weights) if v in excluded)
            stats.update(lp_exclusion_normalized=lp, rounded_exclusion_normalized=score)
            if (any(b in chosen and not chosen.intersection(p) for p,b in rules)
                or engine.shortest_cycle(chosen) or score > h*lp+1e-7*max(1,score)):
                return "NUMERICAL", None, stats
            return "APPROX", chosen, stats
    return "TIMEOUT", None, stats


def solve(raw, weights=None, *, h=None, time_limit=60.):
    from baselines import run
    return run(raw, "LP-Approx", weights=weights, h=h, time_limit=time_limit)


def max_flow_2approx(raw, weights=None, *, time_limit=60.):
    """Fixed-conflict double cover for any certified unary window family."""
    from baselines import run
    return run(raw, "MaxFlow-2Approx", weights=weights, time_limit=time_limit)
