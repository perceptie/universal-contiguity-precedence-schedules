"""Matched exact search with deferred, root-only, or eager window closure.

The three strategies share deterministic cycle selection, branch order, budget
checks, and repeated-state elimination. No original event is removed.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import sys
import time

OLD = Path(__file__).resolve().parents[1] / 'core_algorithms_20261010'
if str(OLD) not in sys.path:
    sys.path.insert(0, str(OLD))
from closure_search import ClosureSearch, SearchLimit, directed_cycle, largest_scc


@dataclass
class StrategyStats:
    nodes: int = 0
    branches: int = 0
    closure_calls: int = 0
    root_closure_calls: int = 0
    internal_closure_calls: int = 0
    leaf_closure_calls: int = 0
    recognition_deletions: int = 0
    forced_exclusions: int = 0
    root_forced_exclusions: int = 0
    internal_forced_exclusions: int = 0
    leaf_forced_exclusions: int = 0
    budget_prunes: int = 0
    repeated_states: int = 0
    maximum_depth: int = 0
    maximum_cycle_length: int = 0
    elapsed_seconds: float = 0.0


class MatchedClosureSearch(ClosureSearch):
    def decide(self, budget, *, propagation='eager', node_limit=None, time_limit=None):
        if propagation not in {'deferred', 'root-only', 'eager'}:
            raise ValueError('unknown propagation strategy')
        if not isinstance(budget, int):
            raise ValueError('budget must be an integer')
        stats = StrategyStats()
        started = time.perf_counter()
        seen = set()

        def limits(check_nodes=True):
            if check_nodes and node_limit is not None and stats.nodes >= node_limit:
                raise SearchLimit('node_limit')
            if time_limit is not None and time.perf_counter() - started >= time_limit:
                raise SearchLimit('time_limit')

        def closure(excluded, phase):
            before = stats.forced_exclusions
            result = self.close(excluded, stats)
            setattr(stats, phase + '_closure_calls', getattr(stats, phase + '_closure_calls') + 1)
            setattr(stats, phase + '_forced_exclusions',
                    getattr(stats, phase + '_forced_exclusions') + stats.forced_exclusions - before)
            limits(False)
            return result

        def pack(status, selected=None, reason=None):
            stats.elapsed_seconds = time.perf_counter() - started
            return {'status': status, 'budget': budget, 'propagation': propagation,
                    'selected': None if selected is None else sorted(selected),
                    'excluded': None if selected is None else sorted(self.candidates - selected),
                    'reason': reason, 'root_resolved': stats.nodes == 1 and status != 'UNKNOWN',
                    'stats': asdict(stats)}

        if budget < 0:
            return pack('NO', reason='negative_budget')
        try:
            pending = [(frozenset(), 0)]
            while pending:
                limits()
                excluded, depth = pending.pop()
                stats.nodes += 1
                stats.maximum_depth = max(stats.maximum_depth, depth)
                if len(excluded) > budget:
                    stats.budget_prunes += 1
                    continue
                closed = propagation == 'eager' or (propagation == 'root-only' and depth == 0)
                if closed:
                    excluded = closure(excluded, 'root' if depth == 0 else 'internal')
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
                    if not closed:
                        excluded = closure(excluded, 'root' if depth == 0 else 'leaf')
                        if len(excluded) > budget:
                            stats.budget_prunes += 1
                            continue
                        selected = self.candidates - excluded
                    return pack('YES', selected)
                stats.maximum_cycle_length = max(stats.maximum_cycle_length, len(cycle))
                if len(excluded) == budget:
                    stats.budget_prunes += 1
                    continue
                stats.branches += len(cycle)
                pending.extend((excluded | {v}, depth + 1) for v in reversed(cycle))
            return pack('NO')
        except SearchLimit as exc:
            return pack('UNKNOWN', reason=str(exc))

    def maximize(self, *, propagation='eager', node_limit=None, time_limit=None):
        started = time.perf_counter()
        initial = StrategyStats()
        if node_limit is not None and node_limit <= 0:
            return {'status': 'UNKNOWN', 'reason': 'node_limit', 'decisions': [],
                    'elapsed_seconds': time.perf_counter() - started}
        if time_limit is not None and time_limit <= 0:
            return {'status': 'UNKNOWN', 'reason': 'time_limit', 'decisions': [],
                    'elapsed_seconds': time.perf_counter() - started}
        initial_closed = self.close(frozenset(), initial)
        initial.elapsed_seconds = time.perf_counter() - started
        nodes_used, decisions = 0, []
        for budget in range(len(initial_closed), len(self.candidates) + 1):
            remaining_nodes = None if node_limit is None else node_limit - nodes_used
            remaining_time = None if time_limit is None else time_limit - (time.perf_counter() - started)
            result = self.decide(budget, propagation=propagation,
                                 node_limit=remaining_nodes, time_limit=remaining_time)
            decisions.append(result)
            nodes_used += result['stats']['nodes']
            if result['status'] in {'UNKNOWN', 'YES'}:
                packed = {'status': 'UNKNOWN' if result['status'] == 'UNKNOWN' else 'OPTIMAL',
                          'decisions': decisions, 'propagation': propagation,
                          'initial_closure_size': len(initial_closed),
                          'initial_closure_stats': asdict(initial),
                          'elapsed_seconds': time.perf_counter() - started}
                if result['status'] == 'YES':
                    packed.update(cardinality=len(result['selected']), exclusion_number=budget,
                                  selected=result['selected'])
                return packed
        raise AssertionError('empty set must be feasible')

