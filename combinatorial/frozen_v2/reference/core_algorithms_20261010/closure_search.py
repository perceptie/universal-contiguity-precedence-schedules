"""Exact USN selection by cycle branching and exclusion closure.

The caller supplies the fixed candidate-owner graph and a greatest-window
selector.  A selector invocation must return (selected_set, certificate_trace).
There is no dependence on an SMT solver or on geometric completion code.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import time
from typing import Callable, Iterable


@dataclass
class SearchStats:
    nodes: int = 0
    branches: int = 0
    closure_calls: int = 0
    recognition_deletions: int = 0
    forced_exclusions: int = 0
    budget_prunes: int = 0
    repeated_states: int = 0
    maximum_depth: int = 0
    maximum_cycle_length: int = 0
    elapsed_seconds: float = 0.0


class SearchLimit(Exception):
    """Resource limit: the caller must report UNKNOWN rather than NO."""


def directed_cycle(vertices: Iterable[int], edges: Iterable[tuple[int, int]]):
    """Deterministically return one simple directed cycle, or None.

    Iterative DFS avoids a Python recursion-depth dependence.  Owners are
    sorted only to make finite experiment records reproducible.
    """
    vertices = frozenset(vertices)
    adjacent = {v: set() for v in vertices}
    for a, b in edges:
        if a in vertices and b in vertices:
            adjacent[a].add(b)
    state, position, path = {}, {}, []
    for start in sorted(vertices):
        if state.get(start):
            continue
        state[start] = 1
        position[start] = len(path)
        path.append(start)
        stack = [(start, iter(sorted(adjacent[start])))]
        while stack:
            v, successors = stack[-1]
            nxt = next(successors, None)
            if nxt is None:
                stack.pop()
                path.pop()
                position.pop(v)
                state[v] = 2
            elif state.get(nxt) == 1:
                return tuple(path[position[nxt]:])
            elif not state.get(nxt):
                state[nxt] = 1
                position[nxt] = len(path)
                path.append(nxt)
                stack.append((nxt, iter(sorted(adjacent[nxt]))))
    return None


def largest_scc(vertices, edges):
    """Largest SCC cardinality, including singleton SCCs; zero for empty U."""
    vertices = sorted(set(vertices))
    reach = {v: {v} for v in vertices}
    for a, b in edges:
        if a in reach and b in reach:
            reach[a].add(b)
    for middle in vertices:
        for origin in vertices:
            if middle in reach[origin]:
                reach[origin].update(reach[middle])
    return max((sum(a in reach[b] and b in reach[a] for b in vertices)
                for a in vertices), default=0)


class ClosureSearch:
    def __init__(self, candidates, owner_edges, selector: Callable):
        self.candidates = frozenset(candidates)
        self.owner_edges = tuple(sorted({(a, b) for a, b in owner_edges
                                        if a != b and a in self.candidates
                                        and b in self.candidates}))
        self.selector = selector

    def close(self, excluded, stats=None):
        r"""Compute cl(B)=U\R(U\B), without deleting events or owner edges."""
        excluded = frozenset(excluded)
        if not excluded <= self.candidates:
            raise ValueError("excluded owners must belong to candidates")
        selected, trace = self.selector(self.candidates - excluded)
        selected = frozenset(selected)
        if not selected <= self.candidates - excluded:
            raise ValueError("selector returned an owner outside its allowed pool")
        closed = self.candidates - selected
        if stats is not None:
            stats.closure_calls += 1
            stats.recognition_deletions += len(trace)
            stats.forced_exclusions += len(closed - excluded)
        return closed

    def decide(self, budget, *, propagation="eager", node_limit=None,
               time_limit=None):
        """Decide whether at most budget owners can be excluded.

        eager applies closure at every node.  The exact comparison algorithm
        deferred applies it only after cycle branching reaches an acyclic
        selected graph.  In either case a surviving leaf is a true USN set.
        UNKNOWN is used for resource exhaustion and is never converted to NO.
        """
        if propagation not in {"eager", "deferred"}:
            raise ValueError("propagation must be eager or deferred")
        if not isinstance(budget, int):
            raise ValueError("budget must be an integer")
        stats = SearchStats()
        started = time.perf_counter()
        seen = set()

        def limits():
            if node_limit is not None and stats.nodes >= node_limit:
                raise SearchLimit("node_limit")
            if time_limit is not None and time.perf_counter() - started >= time_limit:
                raise SearchLimit("time_limit")

        def pack(status, selected=None, reason=None):
            stats.elapsed_seconds = time.perf_counter() - started
            return {"status": status, "budget": budget,
                    "propagation": propagation,
                    "selected": None if selected is None else sorted(selected),
                    "excluded": None if selected is None else sorted(self.candidates - selected),
                    "reason": reason, "stats": asdict(stats)}

        if budget < 0:
            return pack("NO", reason="negative_budget")
        try:
            # Store explicit states on a stack; semantic depth is bounded by q.
            pending = [(frozenset(), 0)]
            while pending:
                limits()
                excluded, depth = pending.pop()
                stats.nodes += 1
                stats.maximum_depth = max(stats.maximum_depth, depth)
                if len(excluded) > budget:
                    stats.budget_prunes += 1
                    continue
                if propagation == "eager":
                    excluded = self.close(excluded, stats)
                    if len(excluded) > budget:
                        stats.budget_prunes += 1
                        continue
                if excluded in seen:
                    stats.repeated_states += 1
                    continue
                seen.add(excluded)
                selected = self.candidates - excluded
                cycle = directed_cycle(selected, self.owner_edges)
                if cycle is None:
                    if propagation == "deferred":
                        excluded = self.close(excluded, stats)
                        if len(excluded) > budget:
                            stats.budget_prunes += 1
                            continue
                        selected = self.candidates - excluded
                    return pack("YES", selected)
                stats.maximum_cycle_length = max(stats.maximum_cycle_length, len(cycle))
                if len(excluded) == budget:
                    stats.budget_prunes += 1
                    continue
                stats.branches += len(cycle)
                pending.extend((excluded | {v}, depth + 1) for v in reversed(cycle))
            return pack("NO")
        except SearchLimit as exc:
            return pack("UNKNOWN", reason=str(exc))

    def maximize(self, *, propagation="eager", node_limit=None, time_limit=None):
        """Iterative budget search; retain every decision record for auditing.

        Limits apply to the whole optimization, not separately to each budget.
        If a limit is hit, no optimality claim is returned.
        """
        started = time.perf_counter()
        decisions = []
        nodes_used = 0
        initial_closed = self.close(frozenset())
        for budget in range(len(initial_closed), len(self.candidates) + 1):
            remaining_nodes = None if node_limit is None else node_limit - nodes_used
            remaining_time = None if time_limit is None else time_limit - (time.perf_counter() - started)
            result = self.decide(budget, propagation=propagation,
                                 node_limit=remaining_nodes, time_limit=remaining_time)
            decisions.append(result)
            nodes_used += result["stats"]["nodes"]
            if result["status"] == "UNKNOWN":
                return {"status": "UNKNOWN", "decisions": decisions,
                        "initial_closure_size": len(initial_closed),
                        "elapsed_seconds": time.perf_counter() - started}
            if result["status"] == "YES":
                return {"status": "OPTIMAL", "cardinality": len(result["selected"]),
                        "initial_closure_size": len(initial_closed),
                        "exclusion_number": budget, "selected": result["selected"],
                        "decisions": decisions,
                        "elapsed_seconds": time.perf_counter() - started}
        raise AssertionError("the empty selected set must be feasible")
