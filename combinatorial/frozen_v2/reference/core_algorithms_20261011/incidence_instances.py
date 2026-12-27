"""Event realization of the Independent Set reduction (manuscript thm:selection).

The source graph is simple and undirected.  Roots can have shared incident
constraints; no disconnected-copy or bounded-degree assumption is imposed.
All original events are retained when selection queries change their pool.
The resident's completed first entry is recorded in full_event_graph, while
the FixedEventPoset input is the remaining event graph after that entry.
"""
from __future__ import annotations

import itertools
from pathlib import Path
import sys

PREVIOUS = Path(__file__).resolve().parent.parent / "core_algorithms_20261010"
if str(PREVIOUS) not in sys.path:
    sys.path.insert(0, str(PREVIOUS))
from batched_window import FixedEventPoset


def close_and_reduce(n, edges):
    """Strict event reachability and canonical covers, not owner reachability."""
    edges = tuple(sorted(set(tuple(e) for e in edges)))
    reach = [0] * n
    for a, b in edges:
        if not (0 <= a < n and 0 <= b < n) or a == b:
            raise ValueError("invalid event edge")
        reach[a] |= 1 << b
    for k in range(n):
        for a in range(n):
            if reach[a] >> k & 1:
                reach[a] |= reach[k]
    if any(reach[a] >> a & 1 for a in range(n)):
        raise ValueError("cyclic event graph")
    # A cover must be one of the declared edges; test alternate descendants.
    covers = []
    for a, b in edges:
        intermediates = reach[a] & ~(1 << b)
        if not any(intermediates >> k & 1 and reach[k] >> b & 1
                   for k in range(n)):
            covers.append((a, b))
    return tuple(reach), tuple(covers)


def build_case(vertices, edges, name=None):
    """Return a JSON-compatible FixedEventPoset case from a simple source graph.

    vertices is N, or an iterable containing exactly 0,...,N-1.  IDs are roots
    0,...,N-1, then A_e=N+2e, B_e=N+2e+1, blocker=N+2m; resident ID is -1.
    No maximum-independent-set value is computed by this generator.
    """
    if isinstance(vertices, int):
        if vertices < 0:
            raise ValueError("negative vertex count")
        N = vertices
    else:
        vertex_list = sorted(vertices)
        N = len(vertex_list)
        if vertex_list != list(range(N)):
            raise ValueError("vertices must be numbered 0,...,N-1")
    clean = []
    for u, v in edges:
        if not (0 <= u < N and 0 <= v < N) or u == v:
            raise ValueError("source must be a simple graph without loops")
        clean.append(tuple(sorted((u, v))))
    if len(set(clean)) != len(clean):
        raise ValueError("duplicate source edge")
    source_edges = sorted(clean)
    m = len(source_edges)
    blocker = N + 2 * m
    u_count = blocker + 1
    names = [f"R{v}" for v in range(N)]
    names += [f"{side}{e}" for e in range(m) for side in ("A", "B")]
    names += ["Z"]
    own, labels, entries, releases, declared = [], [], [], [], []
    for owner, label in enumerate(names):
        start = len(own)
        own.extend([owner] * 3)
        labels.extend([label + "0", label + "1", "c" + label])
        entries.append([start, start + 1])
        releases.append(start + 2)
        declared.extend([(start, start + 1), (start + 1, start + 2)])
    p, cp = len(own), len(own) + 1
    own.extend([-1, -1])
    labels.extend(["p", "cP"])
    declared.append((p, cp))
    foreign = [(entries[blocker][0], p), (p, entries[blocker][1])]
    foreign += [(p, entries[v][1]) for v in range(N)]
    children = [[] for _ in range(N)]
    pairs = []
    for e, (u, v) in enumerate(source_edges):
        a, b = N + 2 * e, N + 2 * e + 1
        pairs.append([a, b])
        children[u].append(a)
        children[v].append(b)
        foreign += [(entries[u][0], entries[a][0]),
                    (entries[v][0], entries[b][0]),
                    (entries[a][0], entries[b][1]),
                    (entries[b][0], entries[a][1]),
                    (p, entries[a][1]), (p, entries[b][1])]
    declared += foreign
    reach, covers = close_and_reduce(len(own), declared)
    if not set(foreign) <= set(covers):
        raise AssertionError("a required foreign edge is not a canonical cover")
    p0 = len(own)
    full_edges = sorted(set(declared) | {(p0, p)})
    full_reach, full_covers = close_and_reduce(p0 + 1, full_edges)
    if any(full_reach[a] >> p0 & 1 for a in range(p0 + 1)):
        raise AssertionError("completed prefix is not predecessor-closed")
    if not reach[entries[blocker][0]] >> p & 1:
        raise AssertionError("resident entry is unexpectedly enabled")
    pending_ancestor = [owner for owner in range(u_count)
                        if reach[p] >> releases[owner] & 1]
    if pending_ancestor != list(range(u_count)):
        raise AssertionError("an unstarted owner has no unfinished foreign ancestor")
    return {
        "name": name or f"incidence_N{N}_m{m}",
        "family": "connected_incidence" if is_connected(N, source_edges) else "incidence",
        "source_graph": {"vertices": list(range(N)), "edges": source_edges,
                         "connected": is_connected(N, source_edges)},
        "own": own, "labels": labels, "entries": entries, "releases": releases,
        "reach": list(reach), "covers": list(covers),
        "candidates": list(range(u_count)), "declared": sorted(set(declared)),
        "declared_foreign": foreign,
        "owners": {"names": names, "roots": list(range(N)), "pairs": pairs,
                   "blocker": blocker, "resident": -1, "children": children},
        "full_event_graph": {"own": own + [-1], "labels": labels + ["p0"],
                             "declared": full_edges, "covers": list(full_covers),
                             "completed": [p0], "remaining": list(range(p0))},
        "safe_closure": {"completed_predecessor_closed": True,
                         "pending_resident_entry": p,
                         "resident_entry_waits_for": entries[blocker][0],
                         "unstarted_with_pending_foreign_completion_ancestor": pending_ancestor,
                         "whole_ready_owners": [], "enabled_resident_actions": []},
    }


build_incidence_instance = build_case


def make_model(case):
    return FixedEventPoset(case["reach"], case["covers"], case["own"],
                           case["entries"], case["releases"], case["candidates"])


def is_connected(N, edges):
    if not N:
        return False
    adj = {v: set() for v in range(N)}
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    seen, stack = {0}, [0]
    while stack:
        for v in adj[stack.pop()]:
            if v not in seen:
                seen.add(v)
                stack.append(v)
    return len(seen) == N


def window_formula(case, selected):
    chosen = set(selected)
    meta = case["owners"]
    return (meta["blocker"] not in chosen
            and all(root not in chosen or set(meta["children"][root]) <= chosen
                    for root in meta["roots"]))


def owner_edges(model, selected=None):
    selected = model.candidates if selected is None else frozenset(selected)
    return {(model.own[a], model.own[b]) for a, b in model.covers
            if model.own[a] != model.own[b]
            and model.own[a] in selected and model.own[b] in selected}


def owner_sccs(model, selected=None):
    """Small deterministic reachability-based SCC decomposition."""
    selected = model.candidates if selected is None else frozenset(selected)
    adjacency = {v: set() for v in selected}
    for a, b in owner_edges(model, selected):
        adjacency[a].add(b)
    reachable = {}
    for source in sorted(selected):
        seen, stack = {source}, [source]
        while stack:
            for v in adjacency[stack.pop()]:
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        reachable[source] = seen
    remaining, result = set(selected), []
    while remaining:
        v = min(remaining)
        component = frozenset(w for w in remaining
                              if w in reachable[v] and v in reachable[w])
        result.append(component)
        remaining -= component
    return tuple(result)


def cyclic_core_optimum(model, weights=None, pair_specialization=True):
    """Exact cardinality/nonnegative-weight optimization from relative queries.

    Enumeration is over the cyclic core of K_{R(U)}.  For size-two nontrivial
    SCCs, permit exactly one endpoint per pair; the selector may delete that
    endpoint too.  Weights must be nonnegative, including zero.
    """
    U = model.candidates
    if weights is None:
        weights = {v: 1 for v in U}
    elif not hasattr(weights, "keys"):
        weights = dict(zip(sorted(U), weights))
    if set(weights) != set(U) or any(weights[v] < 0 for v in U):
        raise ValueError("one nonnegative weight is required per candidate")
    V, _ = model.selector(U)
    sccs = [scc for scc in owner_sccs(model, V) if len(scc) >= 2]
    C = frozenset().union(*sccs) if sccs else frozenset()
    outside = V - C
    if pair_specialization and all(len(scc) == 2 for scc in sccs):
        allowed_choices = (frozenset(choice) for choice in
                           itertools.product(*(tuple(sorted(scc)) for scc in sccs)))
        mode = "two_vertex_scc"
    else:
        ordered = sorted(C)
        allowed_choices = (frozenset(v for j, v in enumerate(ordered) if mask >> j & 1)
                           for mask in range(1 << len(ordered)))
        mode = "all_cyclic_core_subsets"
    best, best_value = frozenset(), 0
    enumerated = 0
    queries = 1
    for T in allowed_choices:
        enumerated += 1
        if model.owner_cycle(T) is not None:
            continue
        pool = outside | T
        if model.owner_cycle(pool) is not None:
            raise AssertionError("acyclic cyclic-core choice gave a cyclic allowed pool")
        selected, _ = model.selector(pool)
        queries += 1
        if model.owner_cycle(selected) is not None:
            raise AssertionError("selector output was not USN")
        value = sum(weights[v] for v in selected)
        if value > best_value or (value == best_value and tuple(sorted(selected)) < tuple(sorted(best))):
            best, best_value = selected, value
    return {"selected": sorted(best), "value": best_value,
            "greatest_window": sorted(V), "cyclic_core": sorted(C),
            "kappa": len(C), "nontrivial_scc_count": len(sccs),
            "mode": mode, "enumerated_choices": enumerated,
            "selector_calls": queries}
