"""Exact completion with canonical prerequisite-complete entry interfaces.

Classification uses the event partial order, not redundant input-edge syntax.
Current resident coordinates and the full completed-event history are fixed.
"""
from __future__ import annotations

from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'e14_interface_completion'))
from interface_search import LimitExceeded, execute, fits, immediate_position, is_unstarted
from adaptive_search import target_coordinate_basis


def event_structure(model):
    """Ancestors, unique cover edges, and foreign ancestors of each release."""
    ancestors = [0] * len(model.tasks)
    processed = 0
    while processed != model.full:
        ready = [t for t in range(len(model.tasks)) if not processed & (1 << t)
                 and model.pred[t] & processed == model.pred[t]]
        if not ready:
            raise ValueError('cyclic event graph')
        for t in ready:
            mask = model.pred[t]
            for p in range(len(model.tasks)):
                if model.pred[t] & (1 << p):
                    mask |= ancestors[p]
            ancestors[t] = mask
            processed |= 1 << t
    covers = []
    for mask in model.pred:
        indirect = 0
        for p in range(len(model.tasks)):
            if mask & (1 << p):
                indirect |= ancestors[p]
        covers.append(mask & ~indirect)
    exports = [set() for _ in model.blocks]
    for target, mask in enumerate(covers):
        for source, (block, kind, _) in enumerate(model.tasks):
            if kind == 'entry' and mask & (1 << source) and block != model.tasks[target][0]:
                exports[block].add(source)
    required = []
    for i in range(len(model.blocks)):
        own = sum(1 << t for t in (*model.entries[i], model.carries[i]))
        required.append(ancestors[model.carries[i]] & ~own)
    return {'ancestors': ancestors, 'covers': covers, 'exports': exports, 'required': required}


def causal_interfaces(model, state, structure=None):
    """Objects whose first possible cover-edge export may precede required input."""
    structure = event_structure(model) if structure is None else structure
    ancestors, required = structure['ancestors'], structure['required']
    critical = set()
    for block, all_exports in enumerate(structure['exports']):
        remaining = [t for t in all_exports if not state.done & (1 << t)]
        minimal = [t for t in remaining if not any(p != t and ancestors[t] & (1 << p)
                                                  for p in remaining)]
        missing = required[block] & ~state.done
        if any(missing & ~ancestors[t] for t in minimal):
            critical.add(block)
    return frozenset(critical)


def ready_closure(model, state, structure):
    """All resident events plus every whole-input-ready new object; never relocate."""
    actions, completions = [], 0
    while True:
        before = state.done
        state, resident = model.saturate(state)
        actions.extend(resident)
        for block in range(len(model.blocks)):
            if not is_unstarted(model, state, block):
                continue
            if structure['required'][block] & ~state.done:
                continue
            position = immediate_position(model, block, state.active)
            if position is None:
                continue
            pending = [*model.entries[block], model.carries[block]]
            while pending:
                task = next(t for t in pending if model.enabled(state, t))
                state = execute(model, state, task, position)
                actions.append((task, position))
                position = None
                pending.remove(task)
            completions += 1
        if state.done == before:
            return state, actions, completions


def solve_causal(model, limit=200000, timeout_seconds=None):
    start = perf_counter()
    structure = event_structure(model)
    initial_interfaces = causal_interfaces(model, model.initial, structure)
    initial_b = sum(is_unstarted(model, model.initial, i) for i in initial_interfaces)
    seen, dead = set(), set()
    max_depth = transitions = domains = max_x = max_y = macro_count = 0
    root, prefix, completed = ready_closure(model, model.initial, structure)
    macro_count += completed
    root_interfaces = causal_interfaces(model, root, structure)
    root_b = sum(is_unstarted(model, root, i) for i in root_interfaces)
    root_domains = []

    def check_budget():
        if len(seen) > limit or timeout_seconds is not None and perf_counter() - start > timeout_seconds:
            raise LimitExceeded

    def visit(state, depth):
        nonlocal max_depth, transitions, domains, max_x, max_y, macro_count
        seen.add(state)
        max_depth = max(max_depth, depth)
        check_budget()
        if state.done == model.full:
            return []
        if state in dead:
            return None
        critical = causal_interfaces(model, state, structure)
        for block in sorted(critical):
            if not is_unstarted(model, state, block):
                continue
            task = next((t for t in model.entries[block] if model.enabled(state, t)), None)
            if task is None:
                continue
            xs, ys, _, _ = target_coordinate_basis(model, state, critical, block)
            domains += 1
            max_x, max_y = max(max_x, len(xs)), max(max_y, len(ys))
            if depth == 0:
                root_domains.append({'target': block, 'x': len(xs), 'y': len(ys)})
            for y in ys:
                for x in xs:
                    check_budget()
                    if not fits(model, block, (x, y), state.active):
                        continue
                    placed = execute(model, state, task, (x, y))
                    successor, actions, count = ready_closure(model, placed, structure)
                    transitions += 1
                    macro_count += count
                    suffix = visit(successor, depth + 1)
                    if suffix is not None:
                        return [(task, (x, y)), *actions, *suffix]
        dead.add(state)
        return None

    try:
        suffix = visit(root, 0)
        complete = suffix is not None
        witness = prefix + suffix if complete else []
        incomplete = None
    except LimitExceeded:
        complete, witness, incomplete = None, [], 'state-or-wall-budget'
    return {'complete': complete, 'states': len(seen), 'transitions': transitions,
            'elapsed_seconds': perf_counter() - start,
            'witness': [{'task': model.task_name(t), 'position': p} for t, p in witness],
            'causal_interfaces_initial': sorted(initial_interfaces), 'initial_causal_b': initial_b,
            'causal_interfaces_after_root_closure': sorted(root_interfaces), 'root_causal_b': root_b,
            'max_branch_depth': max_depth, 'max_x_candidates': max_x, 'max_y_candidates': max_y,
            'root_candidate_domains': root_domains, 'coordinate_domain_rebuilds': domains,
            'atomic_completions': macro_count, 'incomplete_reason': incomplete}
