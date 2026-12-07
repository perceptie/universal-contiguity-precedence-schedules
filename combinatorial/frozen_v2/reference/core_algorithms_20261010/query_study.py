"""Total-cost comparison of repeated selector queries and compiled Horn closure.

Uses fixed generated inputs; never selects an input by observed performance.
Only the Python standard library is required. Both methods share the fixed
event preprocessing. Compilation is charged in full to the compiled method.
"""
from itertools import combinations
from pathlib import Path
from time import perf_counter
import argparse
import hashlib
import json
import platform
import random
import statistics
import sys

from batched_window import FixedEventPoset
from audit_batched import generate_random


def compile_rules(model):
    universe = set(model.candidates)
    emitted = []
    calls = 0
    for width in range(3):
        for premise in combinations(sorted(universe), width):
            allowed = universe - set(premise)
            remaining, _ = model.selector(allowed)
            calls += 1
            emitted.extend((tuple(premise), b) for b in sorted(allowed - remaining))
    rules = sorted(set(emitted))
    return rules, calls, len(emitted)


class HornClosure:
    def __init__(self, universe, rules):
        self.universe = frozenset(universe)
        self.rules = rules
        self.watch = {v: [] for v in universe}
        self.units = []
        for k, (premise, head) in enumerate(rules):
            if not premise:
                self.units.append((k, head))
            for v in premise:
                self.watch[v].append(k)

    def close(self, forbidden):
        reached = set(forbidden)
        queue = list(sorted(reached))
        remaining = [len(p) for p, _ in self.rules]
        fired = set()
        for k, b in self.units:
            fired.add(k)
            if b not in reached:
                reached.add(b)
                queue.append(b)
        index = 0
        while index < len(queue):
            a = queue[index]
            index += 1
            for k in self.watch[a]:
                remaining[k] -= 1
                if remaining[k] == 0:
                    fired.add(k)
                    b = self.rules[k][1]
                    if b not in reached:
                        reached.add(b)
                        queue.append(b)
        return frozenset(reached), len(fired)


def study(owners=(8, 16, 24), seeds=(7101, 7102), repeats=3, query_count=128):
    rows = []
    for u in owners:
        for density in (0.04, 0.12):
            for seed in seeds:
                data = generate_random(u, entries_per_owner=2, residents=1,
                                       edge_probability=density, seed=seed)
                start = perf_counter()
                model = FixedEventPoset(**data)
                preparation = perf_counter() - start
                universe = set(model.candidates)
                rng = random.Random(seed + 17)
                queries = [sorted(v for v in universe if rng.random() < (0.1, 0.3, 0.6)[k % 3])
                           for k in range(query_count)]
                compile_times, selector_times, propagate_times = [], [], []
                for repeat in range(repeats):
                    start = perf_counter()
                    rules, calls, emitted = compile_rules(model)
                    closure = HornClosure(universe, rules)
                    compile_times.append(perf_counter() - start)
                    timings = {}
                    for method in (('selector', 'propagate') if repeat % 2 == 0 else ('propagate', 'selector')):
                        start = perf_counter()
                        if method == 'selector':
                            direct = [frozenset(universe - set(model.selector(universe - set(b))[0])) for b in queries]
                        else:
                            propagated = [closure.close(b) for b in queries]
                        timings[method] = perf_counter() - start
                    assert direct == [s for s, _ in propagated]
                    selector_times.append(timings['selector'])
                    propagate_times.append(timings['propagate'])
                tc = statistics.median(compile_times)
                td = statistics.median(selector_times) / query_count
                th = statistics.median(propagate_times) / query_count
                break_even = None if td <= th else tc / (td - th)
                rows.append({
                    'owners': u, 'events': len(model.reach), 'density': density, 'seed': seed,
                    'input': data, 'input_sha256': hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest(),
                    'forbidden_queries': queries, 'queries': query_count, 'repetitions': repeats,
                    'fixed_model_preparation_seconds': preparation,
                    'compile_seconds': compile_times, 'selector_batch_seconds': selector_times,
                    'propagate_batch_seconds': propagate_times, 'relative_calls': calls,
                    'emitted_rule_records': emitted, 'unique_rules': len(rules),
                    'triggered_rule_counts': [f for _, f in propagated],
                    'median_compile_seconds': tc, 'median_selector_per_query_seconds': td,
                    'median_propagate_per_query_seconds': th, 'estimated_break_even_queries': break_even,
                    'compiled_total_for_reported_queries': tc + query_count * th,
                    'direct_total_for_reported_queries': query_count * td,
                    'mismatches': 0,
                })
                print('query study', u, density, seed, 'rules', len(rules), 'break-even', break_even, file=sys.stderr)
    return {'status': 'PASS', 'python': sys.version, 'platform': platform.platform(),
            'machine': platform.machine(), 'protocol': {
                'shared_fixed_event_preprocessing': True,
                'compilation_includes_index_construction': True,
                'query_forbidden_probabilities': [0.1,0.3,0.6],
                'timing_repeats': repeats,
                'break_even_is_descriptive_estimate': True,
                'performance_claim_scope': 'Declared synthetic inputs and measured workload only',
            }, 'rows': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--quick', action='store_true')
    args = parser.parse_args()
    result = study(owners=(8,) if args.quick else (8,16,24),
                   seeds=(7101,) if args.quick else (7101,7102),
                   repeats=1 if args.quick else 3, query_count=16 if args.quick else 128)
    result['source_sha256'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in Path(__file__).parent.glob('*.py')}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
