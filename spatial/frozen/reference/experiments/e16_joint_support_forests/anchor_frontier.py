"""Canonical first-frontier normalization certificates, development E16.

For a specified set S, domain propagation is polynomial and complete within
this sufficient certificate class. Choosing a minimum excluded set explicitly
enumerates object subsets; it is not claimed to be polynomial or FPT.
"""
from __future__ import annotations

from itertools import combinations
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'e15_structural_completion'))
from causal_search import causal_interfaces, event_structure
from interface_search import is_unstarted


def unstarted_objects(model, state):
    return frozenset(i for i in range(len(model.blocks))
                     if is_unstarted(model, state, i))


def certify_frontiers(model, state, S, structure=None, budget=None):
    """Return greatest supported K domains and the boundary coverage verdict.

    budget, if supplied, is a no-argument callback which may raise a caller's
    budget exception. Resident objects must stay outside S.
    """
    structure = event_structure(model) if structure is None else structure
    S = frozenset(S)
    if not S <= unstarted_objects(model, state):
        raise ValueError('S must contain only currently unstarted objects')
    ancestors = structure['ancestors']
    K = {}
    for i in sorted(S):
        if budget is not None:
            budget()
        missing = structure['required'][i] & ~state.done
        K[i] = {a for a in (*model.entries[i], model.carries[i])
                if missing & ~ancestors[a] == 0}
    owner_pairs, boundary = set(), set()
    for target, mask in enumerate(structure['covers']):
        if budget is not None:
            budget()
        j = model.tasks[target][0]
        while mask:
            source_bit = mask & -mask
            source = source_bit.bit_length()-1
            mask -= source_bit
            i,kind,_ = model.tasks[source]
            if i not in S or i == j:
                continue
            if j in S:
                owner_pairs.add((i,j))
            elif kind == 'entry':
                boundary.add((i,source,target))
    rounds, removed = 0,0
    while True:
        changed = False
        rounds += 1
        for i,j in sorted(owner_pairs):
            if budget is not None:
                budget()
            source_mask = sum(1 << p for p in K[i])
            drop = {a for a in K[j] if ancestors[a] & source_mask == 0}
            if drop:
                K[j] -= drop
                removed += len(drop)
                changed = True
        if not changed:
            break
    empty = [i for i in sorted(S) if not K[i]]
    boundary_bad = []
    for i,source,target in sorted(boundary):
        if budget is not None:
            budget()
        source_mask = sum(1 << p for p in K[i])
        if source_mask & (ancestors[source] | (1 << source)) == 0:
            boundary_bad.append((i,source,target))
    return {'valid': not empty and not boundary_bad,
            'serial': sorted(S), 'frontiers': {i: sorted(K[i]) for i in sorted(S)},
            'empty': empty, 'boundary_bad': boundary_bad,
            'owner_pairs': sorted(owner_pairs),
            'rounds': rounds, 'removed': removed}


def minimum_frontier_interfaces(model, state, structure=None, budget=None):
    """Find q* by increasing excluded cardinality and explicit combinations.

    E15's serial set is always a feasible certificate, bounding the number of
    excluded objects searched. This is N^O(q*) subset selection, not a greedy
    optimizer. Returns None only if an imported model violates that theorem;
    it normally raises AssertionError in that impossible case.
    """
    structure = event_structure(model) if structure is None else structure
    unstarted = unstarted_objects(model,state)
    outdegree = {i:0 for i in unstarted}
    for target,mask in enumerate(structure['covers']):
        target_owner = model.tasks[target][0]
        while mask:
            source_bit = mask & -mask
            source = source_bit.bit_length()-1
            mask -= source_bit
            i,kind,_ = model.tasks[source]
            if kind == 'entry' and i in unstarted and i != target_owner:
                outdegree[i] += 1
    U = sorted(unstarted,key=lambda i:(-outdegree[i],i))
    previous = causal_interfaces(model,state,structure) & set(U)
    evaluations = 0
    for size in range(len(previous)+1):
        for excluded in combinations(U,size):
            if budget is not None:
                budget()
            S = set(U)-set(excluded)
            certificate = certify_frontiers(model,state,S,structure,budget)
            evaluations += 1
            if certificate['valid']:
                return {'interfaces': list(excluded),
                        'serial': sorted(S), 'q':size,
                        'certificate_evaluations':evaluations,
                        'certificate':certificate,
                        'previous_causal_q':len(previous),
                        'excluded_search_order':U}
    raise AssertionError('E15 serial set failed its frontier embedding')
