"""Fixed-event compilation with global exclusions and elementary subsumption.

Run from any directory.  No events are removed, and no acyclicity hypothesis
is used for window closure.  The full compiler and its Horn implementation
are retained verbatim in core_algorithms_20261010.  Reduced compilation first
uses the greatest global window set, tries its exact unary representation,
and otherwise adds binary-premise rules not subsumed by a unary rule with
the same head.  This is not a minimum rule-basis algorithm.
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

OLD = Path(__file__).resolve().parents[1] / 'core_algorithms_20261010'
sys.path.insert(0, str(OLD))
from batched_window import FixedEventPoset
from audit_batched import closure_and_covers, generate_random
from query_study import HornClosure, compile_rules


def sha(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def full_compile(model):
    start = perf_counter()
    rules, calls, emitted = compile_rules(model)
    compile_time = perf_counter() - start
    start = perf_counter()
    closure = HornClosure(model.candidates, rules)
    index_time = perf_counter() - start
    meta = {'relative_calls': calls, 'emitted_rule_records': emitted,
            'unique_rules': len(rules), 'active_rules': len(rules),
            'global_units': sum(not p for p, _ in rules),
            'phase_seconds': {'relative_queries': compile_time,
                              'propagation_index': index_time}}
    return closure, meta


class ReducedClosure:
    def __init__(self, universe, viable, rules):
        self.universe = frozenset(universe)
        self.viable = frozenset(viable)
        self.forced = self.universe - self.viable
        self.active = HornClosure(self.viable, rules)

    def close(self, forbidden):
        forbidden = frozenset(forbidden)
        if not forbidden <= self.universe:
            raise ValueError('forbidden owners must be candidates')
        answer, fired = self.active.close(forbidden & self.viable)
        # Forced units are resolved once at compilation, rather than firing
        # once per query; the second output counts active rule triggers only.
        return self.forced | answer, fired


def reduced_compile(model):
    universe = model.candidates
    start = perf_counter()
    viable, _ = model.selector(universe)
    phases = {'global_selector': perf_counter() - start}
    calls = 1
    start = perf_counter()
    unary = []
    successors = {b: set() for b in viable}
    for a in sorted(viable):
        allowed = viable - {a}
        remaining, _ = model.selector(allowed)
        calls += 1
        for b in sorted(allowed - remaining):
            unary.append(((a,), b))
            successors[b].add(a)
    phases['singleton_queries'] = perf_counter() - start
    start = perf_counter()
    unary_exact = True
    membership_calls = 0
    for b in sorted(viable):
        reached, todo = {b}, [b]
        while todo:
            for a in successors[todo.pop()]:
                if a not in reached:
                    reached.add(a)
                    todo.append(a)
        membership_calls += 1
        if model.recognize(reached) is not None:
            unary_exact = False
            break
    phases['unary_recognition'] = perf_counter() - start
    start = perf_counter()
    rules = list(unary)
    pair_records = 0
    pair_subsumed = 0
    if not unary_exact:
        unary_causes = {b: set() for b in viable}
        for (a,), b in unary:
            unary_causes[b].add(a)
        for premise in combinations(sorted(viable), 2):
            allowed = viable - set(premise)
            remaining, _ = model.selector(allowed)
            calls += 1
            for b in sorted(allowed - remaining):
                pair_records += 1
                if unary_causes[b].intersection(premise):
                    pair_subsumed += 1
                else:
                    rules.append((premise, b))
    phases['pair_queries_and_subsumption'] = perf_counter() - start
    # Every (head,premise) is generated at most once.  Keep a deduplication
    # check explicit, without suggesting logical minimization.
    unique = sorted(set(rules))
    assert len(unique) == len(rules)
    start = perf_counter()
    closure = ReducedClosure(universe, viable, unique)
    phases['propagation_index'] = perf_counter() - start
    meta = {'viable': sorted(viable), 'global_units': len(universe - viable),
            'unary_exact': unary_exact, 'membership_calls': membership_calls,
            'relative_calls': calls, 'unary_rule_records': len(unary),
            'binary_rule_records_before_subsumption': pair_records,
            'binary_records_subsumed': pair_subsumed,
            'active_rules': len(unique),
            'representation_rules_including_units': len(unique) + len(universe - viable),
            'unique_rules': len(unique), 'phase_seconds': phases}
    return closure, meta


def declared_case(owner_count, foreign, outside=0):
    own, entries, releases, edges = [], [], [], []
    for i in range(owner_count):
        a = len(own)
        own.extend([i] * 3)
        entries.append([a, a + 1])
        releases.append(a + 2)
        edges.extend([(a, a + 1), (a + 1, a + 2)])
    own.extend([-1] * outside)
    edges.extend(foreign)
    reach, covers = closure_and_covers(len(own), edges)
    return {'reach': reach, 'covers': covers, 'own': own, 'entries': entries,
            'releases': releases, 'candidates': list(range(owner_count))}


def choice_copies(k):
    foreign = []
    for j in range(k):
        p, i, t = (9 * j, 9 * j + 3, 9 * j + 6)
        foreign.extend([(p, i), (p + 1, i + 1), (i, t + 1), (p + 1, t + 2)])
    return declared_case(3 * k, foreign)


def gap_case(m):
    # Candidate owners Z=0,A=1,B=2,X_j=3+j and the resident p,cP.
    u = m + 3
    p, cp = 3 * u, 3 * u + 1
    foreign = [(0, p), (p, 1), (p, 4), (p, 7), (3, 7), (6, 4), (p, cp)]
    for x in range(3, u):
        foreign += [(p, 3 * x + 1), (3 * x, 3), (3 * x, 6)]
    return declared_case(u, foreign, outside=2)


def direct_window(model, selected):
    """Independent literal W1--W4 scan, separate from batched recognition."""
    selected = frozenset(selected)
    edges = {i: set() for i in selected}
    incoming = {i: set() for i in selected}
    outgoing = {i: set() for i in selected}
    for a, b in model.covers:
        x, y = model.own[a], model.own[b]
        if x in selected and y in selected and x != y:
            edges[x].add(y)
        if x not in selected and y in selected:
            incoming[y].add(a)
        if x in selected and y not in selected:
            outgoing[x].add(b)
    before = lambda a, b: bool(model.reach[a] & (1 << b))
    for i in selected:
        targets, todo = {i}, [i]
        while todo:
            for j in edges[todo.pop()]:
                if j not in targets:
                    targets.add(j)
                    todo.append(j)
        for j in targets:
            if not any(before(e, model.releases[j]) for e in model.entries[i]):
                return False
            if not all(before(p, model.releases[j]) for p in incoming[i]):
                return False
            for t in outgoing[j]:
                if not any(before(e, t) for e in model.entries[i]):
                    return False
                if not all(before(p, t) for p in incoming[i]):
                    return False
    return True


def powerset(owners):
    owners = sorted(owners)
    return [frozenset(owners[k] for k in range(len(owners)) if mask >> k & 1)
            for mask in range(1 << len(owners))]


def audit():
    cases = []
    for u in (3, 4, 5, 6):
        for seed in range(10):
            for density in (.04, .12):
                cases.append((f'random-{u}-{density}-{seed}', generate_random(
                    u, edge_probability=density, seed=8300 + seed)))
    cases += [(f'choice-{k}', choice_copies(k)) for k in (1, 2)]
    cases += [(f'gap-{m}', gap_case(m)) for m in (1, 2, 5)]
    counts = {'instances': 0, 'selected_subsets': 0, 'forbidden_queries': 0,
              'unary_exact_instances': 0, 'cyclic_viable_instances': 0,
              'cyclic_unary_viable_instances': 0, 'nonunary_instances': 0,
              'mismatches': 0}
    rows = []
    for name, data in cases:
        model = FixedEventPoset(**data)
        original = (model.reach, model.covers, model.own, model.candidates)
        all_sets = powerset(model.candidates)
        family = [s for s in all_sets if direct_window(model, s)]
        full, fm = full_compile(model)
        reduced, rm = reduced_compile(model)
        for forbidden in all_sets:
            allowed = model.candidates - forbidden
            greatest = frozenset().union(*(s for s in family if s <= allowed))
            expected = model.candidates - greatest
            assert full.close(forbidden)[0] == expected, (name, 'full', forbidden)
            assert reduced.close(forbidden)[0] == expected, (name, 'reduced', forbidden)
            assert model.selector(allowed & reduced.viable)[0] == greatest
        assert original == (model.reach, model.covers, model.own, model.candidates)
        cyclic = model.owner_cycle(reduced.viable) is not None
        counts['instances'] += 1
        counts['selected_subsets'] += len(all_sets)
        counts['forbidden_queries'] += len(all_sets)
        counts['unary_exact_instances'] += rm['unary_exact']
        counts['nonunary_instances'] += not rm['unary_exact']
        counts['cyclic_viable_instances'] += cyclic
        counts['cyclic_unary_viable_instances'] += cyclic and rm['unary_exact']
        rows.append({'name': name, 'input': data, 'input_sha256': sha(data),
                     'window_sets': len(family), 'pools': len(all_sets),
                     'full_rules': fm['unique_rules'], 'reduced': rm,
                     'cyclic_viable': cyclic})
    return {'status': 'PASS', 'counts': counts, 'rows': rows,
            'oracle': 'independent direct W1-W4 enumeration; all allowed pools',
            'events_and_model_unchanged_after_compilation': True}


def make_queries(universe, seed, count=128):
    rng = random.Random(seed)
    return [sorted(v for v in sorted(universe)
                   if rng.random() < (.1, .3, .6)[k % 3]) for k in range(count)]


def benchmark(saved, repeats=3):
    old = json.loads(saved.read_text())
    cases = []
    for row in old['rows']:
        cases.append({'name': f"saved-{row['owners']}-{row['density']}-{row['seed']}",
                      'group': 'saved_generated', 'input': row['input'],
                      'queries': row['forbidden_queries'],
                      'historical_records': row['emitted_rule_records'],
                      'historical_input_sha256': row['input_sha256']})
    for k in (2, 4, 8):
        data = choice_copies(k)
        cases.append({'name': f'two-choice-{k}', 'group': 'two_choice_controls',
                      'input': data, 'queries': make_queries(data['candidates'], 8400 + k)})
    for m in (5, 13, 21):
        data = gap_case(m)
        cases.append({'name': f'unary-gap-{m}', 'group': 'unary_gap_controls',
                      'input': data, 'queries': make_queries(data['candidates'], 8500 + m)})
    rows = []
    for case in cases:
        data = case['input']
        if 'historical_input_sha256' in case:
            assert sha(data) == case['historical_input_sha256']
        t0 = perf_counter()
        model = FixedEventPoset(**data)
        model_time = perf_counter() - t0
        universe = model.candidates
        queries = case['queries']
        timings = {k: [] for k in ('direct', 'full_compile', 'full_query',
                                   'reduced_compile', 'reduced_query')}
        full_meta, reduced_meta = [], []
        for rep in range(repeats):
            # Rotate both compiler and query order to avoid a fixed method order.
            compiled = {}
            for mode in (('full', 'reduced') if rep % 2 == 0 else ('reduced', 'full')):
                t0 = perf_counter()
                closure, meta = (full_compile if mode == 'full' else reduced_compile)(model)
                timings[mode + '_compile'].append(perf_counter() - t0)
                compiled[mode] = closure
                (full_meta if mode == 'full' else reduced_meta).append(meta)
            order = ('direct', 'full', 'reduced')
            order = order[rep % 3:] + order[:rep % 3]
            answers = {}
            for mode in order:
                t0 = perf_counter()
                if mode == 'direct':
                    answers[mode] = [(universe - model.selector(universe - set(b))[0], 0)
                                     for b in queries]
                    timings['direct'].append(perf_counter() - t0)
                else:
                    answers[mode] = [compiled[mode].close(b) for b in queries]
                    timings[mode + '_query'].append(perf_counter() - t0)
            assert [a for a, _ in answers['direct']] == [a for a, _ in answers['full']]
            assert [a for a, _ in answers['direct']] == [a for a, _ in answers['reduced']]
        td = statistics.median(timings['direct'])
        summary = {'direct_query_total_seconds': td}
        for mode in ('full', 'reduced'):
            tc = statistics.median(timings[mode + '_compile'])
            tq = statistics.median(timings[mode + '_query'])
            summary[mode] = {'compile_seconds': tc, 'query_batch_seconds': tq,
                             'compiled_total_seconds': tc + tq,
                             'estimated_break_even_queries': (
                                 tc * len(queries) / (td - tq) if td > tq else None)}
        viable = reduced_meta[-1]['viable']
        row = {**case, 'owners': len(universe), 'events': model.n,
               'input_sha256': sha(data), 'query_sha256': sha(queries),
               'query_count': len(queries), 'repetitions': repeats,
               'fixed_model_preparation_seconds': model_time,
               'viable_count': len(viable), 'viable_owner_cyclic': model.owner_cycle(viable) is not None,
               'full_metadata': full_meta, 'reduced_metadata': reduced_meta,
               'timings': timings, 'summary': summary,
               'full_rule_triggers_per_query': [f for _, f in answers['full']],
               'reduced_active_rule_triggers_per_query': [f for _, f in answers['reduced']],
               'mismatches': 0}
        rows.append(row)
        print(case['name'], 'V', len(viable), 'rules', full_meta[-1]['unique_rules'],
              '->', reduced_meta[-1]['representation_rules_including_units'],
              'totals', td, summary['full']['compiled_total_seconds'],
              summary['reduced']['compiled_total_seconds'], flush=True)
    return {'status': 'PASS', 'rows': rows, 'protocol': {
        'saved_input_file_sha256': hashlib.sha256(saved.read_bytes()).hexdigest(),
        'saved_inputs_and_queries_reused_without_selection': True,
        'new_controls_declared_before_measurement': True,
        'shared_fixed_event_model_preparation_reported_separately': True,
        'raw_DAG_generation_not_measured': True,
        'all_compiler_preprocessing_included': True,
        'compiled_units_resolved_once_and_active_triggers_counted_separately': True,
        'query_timing_repeats': repeats, 'query_count': 128,
        'break_even_is_extrapolation_from_measured_workload': True,
        'no_minimum_basis_claim': True}}


def sources():
    paths = [Path(__file__), OLD / 'batched_window.py', OLD / 'audit_batched.py',
             OLD / 'query_study.py']
    return {str(p.relative_to(Path(__file__).resolve().parents[1])):
            hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-directory', type=Path, required=True)
    parser.add_argument('--saved-query-study', type=Path)
    parser.add_argument('--repeats', type=int, default=3)
    args = parser.parse_args()
    args.output_directory.mkdir(parents=True, exist_ok=True)
    environment = {'python': sys.version, 'platform': platform.platform(),
                   'source_sha256': sources()}
    result = {**audit(), **environment}
    (args.output_directory / 'compilation_audit.json').write_text(json.dumps(result, indent=2) + '\n')
    print('audit', result['counts'], flush=True)
    if args.saved_query_study:
        result = {**benchmark(args.saved_query_study, args.repeats), **environment}
        (args.output_directory / 'compilation_benchmark.json').write_text(json.dumps(result, indent=2) + '\n')
