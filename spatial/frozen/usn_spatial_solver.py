"""Exact USN contraction at a completed ideal of a locked-rectangle event DAG."""
from __future__ import annotations

from collections import deque
from itertools import combinations
from math import gcd
from pathlib import Path
import sys
from time import perf_counter

HERE = Path(__file__).resolve().parent
REFERENCE = HERE / 'reference'
if not REFERENCE.exists():
    REFERENCE = HERE.parents[1] / 'Online_Resource_1'
sys.dont_write_bytecode = True
for folder in ('e13_completion_exact', 'e14_interface_completion', 'e15_structural_completion',
               'e16_joint_support_forests', 'e18_target_guard'):
    sys.path.insert(0, str(REFERENCE / 'experiments' / folder))
sys.path.insert(0, str(REFERENCE / 'code/core_algorithms_20261010'))
from completion import Model, State
from causal_search import event_structure, ready_closure
from anchor_target import canonical_target_interfaces
from audit_witnesses import prepare_model, audit_positive
from batched_window import FixedEventPoset, bits
from closure_search import directed_cycle
from rank_geometry import Formula, const, offset, cp_solve, z3_solve


class Deadline(Exception):
    pass


def restore(d):
    model = Model(d['name'], d['regions'], d['blocks'])
    model.pred = list(d['predecessor_masks'])
    model.initial = State(d['initial']['done'], tuple(tuple(a) for a in d['initial']['active']))
    # prepare_model independently validates d at the public solver entry.
    return model


def pending_poset(m, state, st, candidates):
    pending = [t for t in range(len(m.tasks)) if not state.done >> t & 1]
    index = {t: k for k, t in enumerate(pending)}
    reach = [0] * len(index)
    covers = []
    for t, k in index.items():
        for p in bits(st['ancestors'][t] & ~state.done):
            reach[index[p]] |= 1 << k
        covers.extend((index[p], k) for p in bits(st['covers'][t] & ~state.done))
    return FixedEventPoset(reach, covers, [m.tasks[t][0] for t in pending],
                           {i: [index[t] for t in m.entries[i]] for i in candidates},
                           {i: index[m.carries[i]] for i in candidates}, candidates)


def maximum_usn(poset, tg, check):
    # Optimize unrestricted cardinality first; TG is only an incumbent/tie preference.
    root, deleted = poset.selector(poset.candidates)
    check()
    owner_edges = {(poset.own[p], poset.own[t]) for p, t in poset.covers
                   if poset.own[p] != poset.own[t]}
    assert tg <= root and poset.recognize(tg) is None and directed_cycle(tg, owner_edges) is None
    stack, visited = [root], set()
    best = tg
    nodes = branch_count = 0
    first_cycle = None
    while stack:
        check()
        owners = stack.pop()
        if owners in visited or len(owners) < len(best):
            continue
        visited.add(owners)
        nodes += 1
        cycle = directed_cycle(owners, owner_edges)
        if not cycle:
            if (len(owners), len(owners & tg)) > (len(best), len(best & tg)):
                best = owners
            continue
        if first_cycle is None:
            first_cycle = cycle
        if len(owners) <= len(best):
            continue
        branch_count += 1
        for i in sorted(cycle, key=lambda j: (j not in tg, j)):
            allowed = owners - {i}
            if len(allowed) < len(best):
                continue
            closed, _ = poset.selector(allowed)
            stack.append(closed)
    if not tg <= best:
        raise AssertionError(f'TG inclusion failed at global optimum: {tg}, {best}')
    return best, dict(root_window=sorted(root), root_cycle=first_cycle,
                      root_deletions=len(deleted), search_nodes=nodes, branch_nodes=branch_count)


def projected(m, state, st, selected):
    """Projected cover DAG and precedence-implied rank bounds and reachability."""
    owner_unit = {}
    edges = set()
    for t, (i, _, _) in enumerate(m.tasks):
        if state.done >> t & 1:
            continue
        name = f'm{i}' if i in selected else f'e{t}'
        owner_unit[t] = name
    units = list(dict.fromkeys(owner_unit.values()))
    for t, v in owner_unit.items():
        for p in bits(st['covers'][t] & ~state.done):
            u = owner_unit[p]
            if u != v:
                edges.add((u, v))
    uindex = {u: i for i, u in enumerate(units)}
    succ = {u: [] for u in units}
    degree = dict.fromkeys(units, 0)
    for u, v in sorted(edges):
        succ[u].append(v)
        degree[v] += 1
    queue = deque(u for u in units if degree[u] == 0)
    order, lo = [], dict.fromkeys(units, 1)
    while queue:
        u = queue.popleft()
        order.append(u)
        for v in succ[u]:
            lo[v] = max(lo[v], lo[u] + 1)
            degree[v] -= 1
            if not degree[v]:
                queue.append(v)
    if len(order) != len(units):
        raise AssertionError('cyclic projected event precedence')
    reach, hi = dict.fromkeys(units, 0), dict.fromkeys(units, len(units))
    for u in reversed(order):
        for v in succ[u]:
            hi[u] = min(hi[u], hi[v] - 1)
            reach[u] |= (1 << uindex[v]) | reach[v]
    return owner_unit, edges, lo, hi, lambda u, v: bool(reach[u] >> uindex[v] & 1)


def coordinate_axes(m, state):
    result = []
    for axis in range(2):
        origin = min(r[axis] for r in m.regions)
        values = [v for r in m.regions for v in (r[axis]-origin, r[axis+2])]
        values += [b.width if axis == 0 else b.height for b in m.blocks]
        values += [p[axis+1]-origin for p in state.active]
        result.append((origin, gcd(*values)))
    return result


def encode(m, state, st, unstarted, selected, stats, check):
    f = Formula()
    units, edges, lo, hi, before = projected(m, state, st, selected)
    ranks = {u: f.var(u, lo[u], hi[u]) for u in lo}
    for a, b in sorted(edges):
        f.require([f.le(offset(ranks[a], 1), ranks[b])])
    residents = {i: (x,y) for i,x,y in state.active}
    persistent = sorted(residents.keys() | (unstarted - selected))
    axes = coordinate_axes(m, state)
    regions = [[(r[d]-axes[d][0])//axes[d][1] for d in range(2)] +
               [r[d+2]//axes[d][1] for d in range(2)] for r in m.regions]
    lower, upper, starts, entry_units = {}, {}, {}, {}
    releases = {i: units[m.carries[i]] for i in set(persistent) | selected}
    for i in sorted(set(persistent) | selected):
        check()
        size = (m.blocks[i].width // axes[0][1], m.blocks[i].height // axes[1][1])
        if i in residents:
            xy = tuple(const((v-axes[d][0]) // axes[d][1]) for d,v in enumerate(residents[i]))
            starts[i] = const(0)
            entry_units[i] = ()
        else:
            fits = [r for r in regions if size[0] <= r[2] and size[1] <= r[3]]
            if not fits:
                f.require()
            xy = tuple(f.var(f'{label}{i}', min((r[d] for r in fits), default=0),
                             max((r[d]+r[d+2]-size[d] for r in fits), default=0))
                       for d,label in enumerate('xy'))
            f.require(*[[atom for d in range(2) for atom in
                         (f.le(const(r[d]), xy[d]), f.le(xy[d], const(r[d]+r[d+2]-size[d])))]
                        for r in fits])
            entry_units[i] = tuple(dict.fromkeys(units[t] for t in m.entries[i]))
            es = [ranks[u] for u in entry_units[i]]
            if len(es) == 1:
                starts[i] = es[0]
            else:
                starts[i] = f.var(f's{i}', min(lo[u] for u in entry_units[i]),
                                  min(hi[u] for u in entry_units[i]))
                f.minima.append((starts[i], es))
        lower[i] = xy
        upper[i] = tuple(offset(v, n) for v,n in zip(xy,size))
    potential = emitted = 0

    def lifetime_pair(i, j):
        nonlocal potential, emitted
        check()
        potential += 1
        def separated(a, b):
            if not entry_units[b]:
                return False
            rel = releases[a]
            if all(before(rel, e) for e in entry_units[b]):
                return True
            if any(e == rel or before(e, rel) for e in entry_units[b]):
                return False
            return f.le(offset(ranks[rel], 1), starts[b])
        options = [separated(i,j), separated(j,i)]
        options.extend(f.le(upper[a][d], lower[b][d])
                       for a,b in ((i,j),(j,i)) for d in range(2))
        count = len(f.clauses)
        f.require(*[[v] for v in options])
        emitted += len(f.clauses) - count

    for i,j in combinations(persistent, 2):
        lifetime_pair(i,j)
    for i in sorted(selected):
        for j in persistent:
            lifetime_pair(i,j)
    stats.update(ranks=len(ranks), precedence_edges=len(edges), lifetime_pairs=potential,
                 emitted_pair_clauses=emitted, macro_macro_pairs=0,
                 axis_divisors=[v[1] for v in axes], ir_variables=len(f.bounds),
                 ir_clauses=len(f.clauses), ir_minima=len(f.minima))
    return f, units, axes


def expand(m, state, units, values, axes):
    groups = {}
    for t, u in units.items():
        groups.setdefault(u, []).append(t)
    witness = []
    done = state.done
    active = {a[0] for a in state.active}
    for u, tasks in sorted(groups.items(), key=lambda item: (values[item[0]], item[0])):
        remaining = set(tasks)
        while remaining:
            t = next((t for t in sorted(remaining) if not m.pred[t] & ~done), None)
            if t is None:
                raise AssertionError('macro expansion violates precedence')
            remaining.remove(t)
            i, kind, _ = m.tasks[t]
            pos = None
            if kind == 'carry':
                active.remove(i)
            elif i not in active:
                pos = [axes[d][0] + axes[d][1] * values[f'{axis}{i}']
                       for d,axis in enumerate('xy')]
                active.add(i)
            done |= 1 << t
            witness.append(dict(task=m.task_name(t), position=pos))
    return witness


def solve(description, method, backend, timeout=15.0, closure=True, seed=0, state=None, snapshot=None):
    """Decision on the supplied initial state or an explicit original-event frontier."""
    begin = perf_counter()
    deadline = begin + timeout
    timestamps = {}
    out = dict(method=method, backend=backend, status='UNKNOWN', audited=False, timing=timestamps)
    last = begin
    def check():
        left = deadline - perf_counter()
        if left <= 0:
            raise Deadline
        return left
    def stamp(name):
        nonlocal last
        now = perf_counter()
        timestamps[name] = now-last
        last = now
        check()
    def remaining():
        stamp('backend_encoding')
        if snapshot:
            snapshot(out)
        return check()

    if method not in ('Full','TG','USN') or backend not in ('CP','Z3'):
        raise ValueError((method, backend))
    try:
        if state is not None:
            description = dict(description, initial={'done':state.done,'active':state.active})
        prepared = prepare_model(description)
        m = restore(description)
        st = event_structure(m)
        stamp('input_structure')
        state, actions, completed = (ready_closure(m, m.initial, st) if closure
                                     else (m.initial, [], 0))
        prefix = [dict(task=m.task_name(t), position=list(p) if p is not None else None)
                  for t,p in actions]
        unstarted = frozenset(i for i in range(len(m.blocks)) if
                              not any(state.done >> t & 1 for t in m.entries[i]))
        out.update(closure_events=len(prefix), closure_whole=completed, U=len(unstarted),
                   residents=[a[0] for a in state.active], frontier_done=state.done)
        stamp('closure')
        selected = frozenset()
        if method in ('TG','USN'):
            selected = frozenset(canonical_target_interfaces(m, state, st, check)['serial'])
            out['tg'] = sorted(selected)
        if method == 'USN':
            poset = pending_poset(m, state, st, unstarted)
            selected, out['selector'] = maximum_usn(poset, selected, check)
        out.update(selected=sorted(selected), q=len(unstarted - selected),
                   persistent=len(state.active)+len(unstarted - selected))
        stamp('selection')
        stats = out['model'] = {}
        formula, units, axes = encode(m, state, st, unstarted, selected, stats, check)
        stamp('shared_encoding')
        status, values = (cp_solve if backend == 'CP' else z3_solve)(formula, remaining, stats, seed)
        stamp('solve_and_read_model')
        if status == 'YES':
            witness = prefix + expand(m, state, units, values, axes)
            stamp('expansion')
            count = audit_positive(prepared, witness)
            stamp('independent_audit')
            out.update(audited=True, audit_events=count, witness=witness)
        out['status'] = status
    except Deadline:
        out.update(status='UNKNOWN', audited=False, reason='end-to-end deadline')
    out['seconds'] = perf_counter() - begin
    return out

