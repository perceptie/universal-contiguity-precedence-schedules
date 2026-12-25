"""Target-guarded first frontiers; E16 and E17 remain read-only.

The boundary output need only be supplied before its unchanged recipient,
not before its original source occurrence. Exactness is within this class.
"""
from __future__ import annotations

from collections import deque
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'e16_joint_support_forests'))
from anchor_frontier import unstarted_objects
from causal_search import event_structure


def certify_target_frontiers(model, state, serial, structure=None, budget=None):
    """Independent fixed-set domain propagation with recipient coverage."""
    st = event_structure(model) if structure is None else structure
    serial = frozenset(serial)
    if not serial <= unstarted_objects(model, state):
        raise ValueError('serial set must be currently unstarted')
    ancestors = st['ancestors']
    domains = {}
    for i in sorted(serial):
        if budget:
            budget()
        missing = st['required'][i] & ~state.done
        domains[i] = {a for a in (*model.entries[i], model.carries[i])
                      if missing & ~ancestors[a] == 0}
    pairs, boundary = set(), set()
    for target, mask in enumerate(st['covers']):
        if budget:
            budget()
        j = model.tasks[target][0]
        while mask:
            bit = mask & -mask
            source = bit.bit_length() - 1
            mask -= bit
            i, kind, _ = model.tasks[source]
            if i not in serial or i == j:
                continue
            if j in serial:
                pairs.add((i, j))
            elif kind == 'entry':
                boundary.add((i, source, target))
    rounds, removed = 0, 0
    while True:
        rounds += 1
        changed = False
        for i, j in sorted(pairs):
            if budget:
                budget()
            support = sum(1 << a for a in domains[i])
            dropped = {a for a in domains[j] if ancestors[a] & support == 0}
            if dropped:
                domains[j] -= dropped
                removed += len(dropped)
                changed = True
        if not changed:
            break
    empty = [i for i in sorted(serial) if not domains[i]]
    bad = []
    for i, source, target in sorted(boundary):
        if budget:
            budget()
        support = sum(1 << a for a in domains[i])
        if support & ancestors[target] == 0:
            bad.append((i, source, target))
    return {'valid': not empty and not bad, 'serial': sorted(serial),
            'frontiers': {i: sorted(domains[i]) for i in sorted(serial)},
            'empty': empty, 'boundary_bad': bad, 'owner_pairs': sorted(pairs),
            'rounds': rounds, 'removed': removed, 'guard': 'recipient-target'}


def canonical_target_interfaces(model, state, structure=None, budget=None):
    """Polynomial unique greatest certified serial set under target guards."""
    st = event_structure(model) if structure is None else structure
    unstarted = unstarted_objects(model, state)
    domains, masks = {}, {}
    for i in sorted(unstarted):
        if budget:
            budget()
        missing = st['required'][i] & ~state.done
        domains[i] = [a for a in (*model.entries[i], model.carries[i])
                      if missing & ~st['ancestors'][a] == 0]
        masks[i] = sum(1 << a for a in domains[i])
    forbidden, implications, guarded = set(), set(), []
    reasons, witnesses = {}, {}
    for target, mask in enumerate(st['covers']):
        if budget:
            budget()
        j = model.tasks[target][0]
        while mask:
            bit = mask & -mask
            source = bit.bit_length() - 1
            mask -= bit
            i, kind, _ = model.tasks[source]
            if kind != 'entry' or i not in unstarted or i == j:
                continue
            witness = {'source_event': source, 'target_event': target,
                       'source_object': i, 'target_object': j}
            if masks[i] & st['ancestors'][target]:
                guarded.append(witness)
            elif j not in unstarted:
                forbidden.add(i)
                reasons.setdefault(i, []).append({**witness, 'reason': 'unguarded-outside-recipient'})
            elif masks[i] & st['ancestors'][model.carries[j]] == 0:
                forbidden.add(i)
                reasons.setdefault(i, []).append({**witness, 'reason': 'no-input-complete-source-before-receiver-release'})
            else:
                implications.add((i, j))
                witnesses.setdefault((i, j), []).append(witness)
    reverse = {i: set() for i in unstarted}
    for i, j in implications:
        reverse[j].add(i)
    excluded = set(forbidden)
    queue = deque(sorted(forbidden))
    propagation = []
    while queue:
        if budget:
            budget()
        j = queue.popleft()
        for i in sorted(reverse[j]):
            if i not in excluded:
                excluded.add(i)
                queue.append(i)
                propagation.append({'excluded': i, 'required_receiver': j})
    serial = unstarted - excluded
    certificate = certify_target_frontiers(model, state, serial, st, budget)
    if not certificate['valid'] or any(certificate['frontiers'][i] != domains[i] for i in serial):
        raise AssertionError('target Horn set failed full-domain certificate')
    return {'interfaces': sorted(excluded), 'serial': sorted(serial), 'q': len(excluded),
            'certificate': certificate, 'certificate_evaluations': 1,
            'initial_forbidden': sorted(forbidden), 'implications': sorted(implications),
            'propagation': propagation, 'target_guarded_edges': guarded,
            'initial_reasons': reasons, 'implication_witnesses': [
                {'source': i, 'target': j, 'cover_edges': witnesses[(i, j)]}
                for i, j in sorted(implications)],
            'selector': 'polynomial-greatest-target-guarded-serial-set'}
