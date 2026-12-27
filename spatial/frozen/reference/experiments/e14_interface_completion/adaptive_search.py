"""Residual-coordinate interface search for the frozen E13 event contract.

The progress-interface set is fixed relative to the original initial state.
After every closure, only remaining unstarted rectangles are normalized;
currently resident rectangles retain their committed coordinates.
"""
from __future__ import annotations

from time import perf_counter

from interface_search import (LimitExceeded, closed_state, execute,
                              external_predecessors, fits, interfaces,
                              is_unstarted, subset_sums)


def residual_coordinate_basis(model, state, exporter_set):
    """Complete uniform basis for unstarted objects from this closed state.

    With m still-unstarted interface objects, a separating-coordinate path
    uses at most m dimensions of unstarted ordinary objects. Previously
    placed interfaces are fixed obstacles and enter through boundary sources.
    The exporter set must remain the original F0 set.
    """
    movable = sorted(i for i in exporter_set if is_unstarted(model, state, i))
    ordinary = [i for i in range(len(model.blocks)) if i not in exporter_set
                and is_unstarted(model, state, i)]
    m = len(movable)
    interface_widths = subset_sums([model.blocks[i].width for i in movable], m)
    interface_heights = subset_sums([model.blocks[i].height for i in movable], m)
    ordinary_widths = subset_sums([model.blocks[i].width for i in ordinary], m)
    ordinary_heights = subset_sums([model.blocks[i].height for i in ordinary], m)
    x_sources = {r[0] for r in model.regions}
    y_sources = {r[1] for r in model.regions}
    for i, x, y in state.active:
        x_sources.add(x + model.blocks[i].width)
        y_sources.add(y + model.blocks[i].height)
    xs = {x + a + o for x in x_sources for a in interface_widths for o in ordinary_widths}
    ys = {y + a + o for y in y_sources for a in interface_heights for o in ordinary_heights}
    xs = {x for x in xs if any(rx <= x < rx + rw for rx, ry, rw, rh in model.regions)}
    ys = {y for y in ys if any(ry <= y < ry + rh for rx, ry, rw, rh in model.regions)}
    return tuple(sorted(xs)), tuple(sorted(ys)), movable, ordinary


def _sums_by_count(values, count):
    sums = [{0}] + [set() for _ in range(count)]
    for value in values:
        for used in range(count, 0, -1):
            sums[used] |= {s + value for s in sums[used - 1]}
    return sums


def _target_dimension_sums(other_interface_dimensions, ordinary_dimensions):
    """A target path with t interface predecessors has ≤t+1 ordinary ones."""
    count = len(other_interface_dimensions)
    interface_sums = _sums_by_count(other_interface_dimensions, count)
    ordinary_sums = _sums_by_count(ordinary_dimensions,
                                  min(count + 1, len(ordinary_dimensions)))
    cumulative_ordinary, result = {0}, set()
    for t, values in enumerate(interface_sums):
        if t + 1 < len(ordinary_sums):
            cumulative_ordinary |= ordinary_sums[t + 1]
        result |= {a + o for a in values for o in cumulative_ordinary}
    return result


def target_coordinate_basis(model, state, exporter_set, target):
    """Residual basis for one target, excluding that target's own dimensions."""
    movable = sorted(i for i in exporter_set if is_unstarted(model, state, i))
    if target not in movable:
        raise ValueError('target is not a remaining unstarted interface')
    ordinary = [i for i in range(len(model.blocks)) if i not in exporter_set
                and is_unstarted(model, state, i)]
    others = [i for i in movable if i != target]
    width_sums = _target_dimension_sums([model.blocks[i].width for i in others],
                                        [model.blocks[i].width for i in ordinary])
    height_sums = _target_dimension_sums([model.blocks[i].height for i in others],
                                         [model.blocks[i].height for i in ordinary])
    x_sources = {r[0] for r in model.regions}
    y_sources = {r[1] for r in model.regions}
    for i, x, y in state.active:
        x_sources.add(x + model.blocks[i].width)
        y_sources.add(y + model.blocks[i].height)
    xs = {x + a for x in x_sources for a in width_sums}
    ys = {y + a for y in y_sources for a in height_sums}
    xs = {x for x in xs if any(rx <= x < rx + rw for rx, ry, rw, rh in model.regions)}
    ys = {y for y in ys if any(ry <= y < ry + rh for rx, ry, rw, rh in model.regions)}
    return tuple(sorted(xs)), tuple(sorted(ys)), movable, ordinary


def solve_adaptive(model, limit=200000, domain_mode='target_specific'):
    """Exact interface DFS with a residual coordinate basis at each node.

    Result fields shared with the frozen solver retain their meanings.
    Default target-specific domains exclude the target's own size. Uniform
    residual domains remain available as a development comparison mode.
    x_candidates/y_candidates are maxima of domains actually constructed at
    the root closed state, not coordinate unions. Maxima over the tree and
    individual root-domain counts are reported separately. Completed roots
    need no domain and report zero counts. A None decision means state cap.
    """
    start = perf_counter()
    if domain_mode not in ('target_specific', 'uniform'):
        raise ValueError('unknown residual coordinate domain mode')
    exporters = interfaces(model)
    initial_movable = sorted(i for i in exporters if is_unstarted(model, model.initial, i))
    initial_ordinary = [i for i in range(len(model.blocks)) if i not in exporters
                        and is_unstarted(model, model.initial, i)]
    external = {i: external_predecessors(model, i) for i in initial_ordinary}
    seen, dead = set(), set()
    transitions, closure_count, max_depth = 0, 0, 0
    rebuilds, max_x_candidates, max_y_candidates = 0, 0, 0
    root_x_candidates, root_y_candidates = 0, 0
    root_candidate_domains = []
    root, prefix, completed = closed_state(model, model.initial, exporters, external)
    closure_count += completed

    def visit(state, depth):
        nonlocal transitions, closure_count, max_depth, rebuilds
        nonlocal max_x_candidates, max_y_candidates, root_x_candidates, root_y_candidates
        seen.add(state)
        max_depth = max(max_depth, depth)
        if len(seen) > limit:
            raise LimitExceeded
        if state.done == model.full:
            return []
        if state in dead:
            return None

        # All completed facts remain in state. Only future coordinates are
        # normalized; currently resident interfaces are fixed obstacles.
        movable = sorted(i for i in exporters if is_unstarted(model, state, i))
        if domain_mode == 'uniform':
            xs, ys, _, _ = residual_coordinate_basis(model, state, exporters)
            rebuilds += 1
            max_x_candidates = max(max_x_candidates, len(xs))
            max_y_candidates = max(max_y_candidates, len(ys))
            if depth == 0:
                root_x_candidates, root_y_candidates = len(xs), len(ys)
                root_candidate_domains.append({'target': None,
                                               'x': len(xs), 'y': len(ys)})
        successors = set()
        for block in movable:
            task = next((t for t in model.entries[block] if model.enabled(state, t)), None)
            if task is None:
                continue
            if domain_mode == 'target_specific':
                xs, ys, _, _ = target_coordinate_basis(model, state, exporters, block)
                rebuilds += 1
                max_x_candidates = max(max_x_candidates, len(xs))
                max_y_candidates = max(max_y_candidates, len(ys))
                if depth == 0:
                    root_x_candidates = max(root_x_candidates, len(xs))
                    root_y_candidates = max(root_y_candidates, len(ys))
                    root_candidate_domains.append({'target': block,
                                                   'x': len(xs), 'y': len(ys)})
            for y in ys:
                for x in xs:
                    position = (x, y)
                    if not fits(model, block, position, state.active):
                        continue
                    placed = execute(model, state, task, position)
                    successor, actions, ordinary_completed = closed_state(
                        model, placed, exporters, external)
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
    return {
        'complete': complete, 'states': len(seen), 'transitions': transitions,
        'elapsed_seconds': perf_counter() - start,
        'witness': [{'task': model.task_name(t), 'position': p} for t, p in witness],
        'interface_objects': sorted(exporters),
        'movable_interface_count': len(initial_movable),
        'ordinary_unstarted_count': len(initial_ordinary),
        'x_candidates': root_x_candidates, 'y_candidates': root_y_candidates,
        'max_x_candidates': max_x_candidates, 'max_y_candidates': max_y_candidates,
        'coordinate_domain_rebuilds': rebuilds,
        'root_candidate_domains': root_candidate_domains,
        'ordinary_closure_completions': closure_count,
        'max_branch_depth': max_depth,
        'position_mode': 'residual_' + domain_mode, 'domain_mode': domain_mode,
    }
