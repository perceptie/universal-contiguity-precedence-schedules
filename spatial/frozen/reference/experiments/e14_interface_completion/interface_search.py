"""Exact progress-interface completion for the frozen E13 event contract.

Ordinary objects are completed atomically; only initially unstarted objects
with unfinished cross-object entry output receive placement branches.
Coordinates include at most b ordinary dimensions, not all subset sums.
"""
from __future__ import annotations

from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'e13_completion_exact'))
from completion import LimitExceeded, result


def interfaces(model):
    exporters = set()
    for target, mask in enumerate(model.pred):
        for source, (block, kind, _) in enumerate(model.tasks):
            if kind == 'entry' and not model.initial.done & (1 << source) and \
                    mask & (1 << source) and block != model.tasks[target][0]:
                exporters.add(block)
    return frozenset(exporters)


def is_unstarted(model, state, block):
    return not any(state.done & (1 << t) for t in model.entries[block])


def subset_sums(values, count):
    """All sums of distinct items, using no more than count items."""
    sums = [{0}] + [set() for _ in range(count)]
    for value in values:
        for used in range(count, 0, -1):
            sums[used] |= {s + value for s in sums[used - 1]}
    return set().union(*sums)


def coordinate_basis(model, exporter_set=None):
    exporters = interfaces(model) if exporter_set is None else exporter_set
    movable = sorted(b for b in exporters if is_unstarted(model, model.initial, b))
    ordinary = [b for b in range(len(model.blocks)) if b not in exporters
                and is_unstarted(model, model.initial, b)]
    b = len(movable)
    width_interface = subset_sums([model.blocks[i].width for i in movable], b)
    height_interface = subset_sums([model.blocks[i].height for i in movable], b)
    width_ordinary = subset_sums([model.blocks[i].width for i in ordinary], b)
    height_ordinary = subset_sums([model.blocks[i].height for i in ordinary], b)
    x_sources = {r[0] for r in model.regions}
    y_sources = {r[1] for r in model.regions}
    for i, x, y in model.initial.active:
        x_sources.add(x + model.blocks[i].width)
        y_sources.add(y + model.blocks[i].height)
    xs = {x + a + o for x in x_sources for a in width_interface for o in width_ordinary}
    ys = {y + a + o for y in y_sources for a in height_interface for o in height_ordinary}
    # Values outside every possible region origin range cannot be selected.
    xs = {x for x in xs if any(rx <= x < rx + rw for rx, ry, rw, rh in model.regions)}
    ys = {y for y in ys if any(ry <= y < ry + rh for rx, ry, rw, rh in model.regions)}
    return tuple(sorted(xs)), tuple(sorted(ys)), movable, ordinary


def fits(model, block, position, active):
    x, y = position
    item = model.blocks[block]
    return (any(rx <= x and ry <= y and x + item.width <= rx + rw and y + item.height <= ry + rh
                for rx, ry, rw, rh in model.regions)
            and all(not model.overlap(block, x, y, i, ax, ay) for i, ax, ay in active))


def immediate_position(model, block, active):
    xs = {r[0] for r in model.regions} | {x + model.blocks[i].width for i, x, y in active}
    ys = {r[1] for r in model.regions} | {y + model.blocks[i].height for i, x, y in active}
    return next(((x, y) for y in sorted(ys) for x in sorted(xs)
                 if fits(model, block, (x, y), active)), None)


def external_predecessors(model, block):
    tasks = (*model.entries[block], model.carries[block])
    own = sum(1 << t for t in tasks)
    required = 0
    for t in tasks:
        required |= model.pred[t] & ~own
    return required


def closed_state(model, state, exporters, external):
    """Saturate resident events and whole ordinary completions to a fixed point."""
    actions, ordinary_completions = [], 0
    while True:
        before = state.done
        state, resident_actions = model.saturate(state)
        actions.extend(resident_actions)
        for block in range(len(model.blocks)):
            if block in exporters or not is_unstarted(model, state, block):
                continue
            if external[block] & state.done != external[block]:
                continue
            position = immediate_position(model, block, state.active)
            if position is None:
                continue
            pending = [*model.entries[block], model.carries[block]]
            while pending:
                task = next(t for t in pending if model.enabled(state, t))
                # Use the verified position directly rather than enumerate a
                # unit grid through Model.execute; all preconditions checked.
                state = execute(model, state, task, position)
                actions.append((task, position))
                position = None
                pending.remove(task)
            ordinary_completions += 1
        if state.done == before:
            return state, actions, ordinary_completions


def execute(model, state, task, position=None):
    """Same contract as E13, with direct rectangle containment/intersection."""
    if not model.enabled(state, task):
        raise ValueError('disabled interface/atomic action')
    block, kind, _ = model.tasks[task]
    active_ids = {i for i, _, _ in state.active}
    active = state.active
    if kind == 'carry':
        if block not in active_ids:
            raise ValueError('release without resident rectangle')
        active = tuple(p for p in active if p[0] != block)
    elif block not in active_ids:
        if position is None or not fits(model, block, position, active):
            raise ValueError('illegal interface/ordinary placement')
        active = tuple(sorted((*active, (block, *position))))
    elif position is not None:
        raise ValueError('resident entry cannot replace position')
    return type(state)(state.done | (1 << task), active)


def solve(model, limit=200000, position_mode='bounded'):
    start = perf_counter()
    exporters = interfaces(model)
    xs, ys, movable, ordinary = coordinate_basis(model, exporters)
    external = {i: external_predecessors(model, i) for i in ordinary}
    seen, dead = set(), set()
    transitions, closure_count, max_depth = 0, 0, 0
    root, prefix, completed = closed_state(model, model.initial, exporters, external)
    closure_count += completed

    def visit(state, depth):
        nonlocal transitions, closure_count, max_depth
        seen.add(state)
        max_depth = max(max_depth, depth)
        if len(seen) > limit:
            raise LimitExceeded
        if state.done == model.full:
            return []
        if state in dead:
            return None
        successors = set()
        for block in movable:
            if not is_unstarted(model, state, block):
                continue
            # Any enabled entry yields the same resident saturation, so the
            # canonical first enabled event needs no additional event branch.
            task = next((t for t in model.entries[block] if model.enabled(state, t)), None)
            if task is None:
                continue
            positions = model.placements(block, state.active) if position_mode == 'grid' else \
                ((x, y) for y in ys for x in xs if fits(model, block, (x, y), state.active))
            for position in positions:
                placed = execute(model, state, task, position)
                successor, actions, ordinary_completed = closed_state(model, placed, exporters, external)
                transitions += 1
                closure_count += ordinary_completed
                if successor in successors:
                    continue
                successors.add(successor)
                suffix = visit(successor, depth + 1)
                if suffix is not None:
                    return [(task, position), *actions, *suffix]
        dead.add(state)
        return None

    try:
        suffix = visit(root, 0)
        complete = suffix is not None
        witness = prefix + suffix if complete else []
    except LimitExceeded:
        complete, witness = None, []
    # E13.result would replay using full unit-grid placement validation, which
    # is inappropriate for binary-large inputs. Positive traces are checked
    # separately by audit_witnesses without invoking the search kernel.
    return {'complete': complete, 'states': len(seen), 'transitions': transitions,
            'elapsed_seconds': perf_counter() - start,
            'witness': [{'task': model.task_name(t), 'position': p} for t, p in witness],
            'interface_objects': sorted(exporters), 'movable_interface_count': len(movable),
            'ordinary_unstarted_count': len(ordinary), 'x_candidates': len(xs), 'y_candidates': len(ys),
            'ordinary_closure_completions': closure_count, 'max_branch_depth': max_depth,
            'position_mode': position_mode}
