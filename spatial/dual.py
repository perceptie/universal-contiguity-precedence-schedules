"""Necessary coordinate-free area relaxation on pending owners of the ORIGINAL ideal."""
from functools import reduce
from math import gcd
import subprocess
from time import perf_counter

from bootstrap import ROOT

PEAK_SOLVER = ROOT / 'native/peak_area'


class _DeadlineExpired(Exception):
    """Carry the clock sample that ended the screen."""


def _checked(items, check):
    for n, item in enumerate(items):
        if n % 64 == 0:
            check()
        yield item


def mask_items(word):
    while word:
        v = word & -word
        yield v.bit_length() - 1
        word -= v


def capacity(regions, check=lambda: None):
    # Exact union area, including overlapping regions, without enumerating cells.
    xs = sorted({v for x,y,w,h in _checked(regions, check) for v in (x, x+w)})
    total = 0
    for a,b in zip(xs, xs[1:]):
        intervals = sorted((y, y+h) for x,y,w,h in _checked(regions, check) if x <= a and b <= x+w)
        top = None
        for y,z in _checked(intervals, check):
            total += (b-a)*(z-y if top is None else max(0, z-max(y, top)))
            top = z if top is None else max(top, z)
    return total


def project(d, check=lambda: None):
    pred = d['predecessor_masks']
    anc = {}

    def ancestors(t):
        if t not in anc:
            parents = pred[t]
            an = parents
            for p in _checked(mask_items(parents), check):
                an |= ancestors(p)
            anc[t] = an
        return anc[t]

    done = d['initial']['done']
    residents = {v[0] for v in _checked(d['initial']['active'], check)}
    at = 0
    entries = {}
    ends = {}
    for i,b in enumerate(_checked(d['blocks'], check)):
        carry = at + b['entries']
        if not done >> carry & 1:
            entries[i] = ((1 << b['entries']) - 1) << at
            ends[i] = carry
        at = carry + 1
    owners = sorted(ends)
    need = {}
    prior = {}
    reach = {}
    for i in owners:
        a = ancestors(ends[i])
        need[i] = {j for j in _checked(owners, check) if j == i or j in residents or a & entries[j]}
        prior[i] = {j for j in _checked(owners, check) if a >> ends[j] & 1}
        reach[i] = sum(1 << j for j in _checked(need[i] | prior[i], check))
    # Earlier components can finish before later ones enter. All ancestry includes omitted events.
    for j in owners:
        for i in _checked(owners, check):
            if reach[i] >> j & 1:
                reach[i] |= reach[j]
    seen = set()
    components = []
    for i in _checked(owners, check):
        if i not in seen:
            group = [j for j in _checked(owners, check) if reach[i] >> j & 1 and reach[j] >> i & 1]
            components.append(group)
            seen.update(group)
    return owners, components, need, prior, residents


def screen(d, seconds):
    start = perf_counter()
    end = start + seconds
    diagnostics = dict(capacity=None, component_sizes=[], component_calls=0)

    def check():
        now = perf_counter()
        if now >= end:
            raise _DeadlineExpired(now)
        return now

    try:
        result = _screen(d, end, check, diagnostics)
        stopped = check()
    except _DeadlineExpired as expired:
        stopped, = expired.args
        result = dict(status='UNKNOWN')
    except subprocess.TimeoutExpired:
        stopped = perf_counter()
        result = dict(status='UNKNOWN')
    return dict(**result, seconds=stopped-start, **diagnostics)


def _screen(d, end, check, diagnostics):
    cap = capacity(d['regions'], check)
    diagnostics['capacity'] = cap
    weights = [b['width']*b['height'] for b in _checked(d['blocks'], check)]
    owners, parts, need, prior, residents = project(d, check)
    diagnostics['component_sizes'] = [len(p) for p in _checked(parts, check)]
    unit = reduce(gcd, _checked(weights, check), cap)
    assert sum(weights)//unit < 1 << 127

    def area(items):
        return sum(weights[i] for i in _checked(items, check))

    fits = {}
    # Try the largest component weights first. Only complete words enter fits.
    for group in sorted(parts, key=lambda p: (-area(p), p[0])):
        check()
        if area(group) <= cap or len(group) > 126:
            begun = residents.intersection(group)
            pending = set(group)
            word = []
            while pending:
                check()
                choices = []
                for i in _checked(pending, check):
                    if prior[i].isdisjoint(pending):
                        load = area((need[i] | begun) & pending)
                        if load <= cap:
                            choices.append((load-weights[i], i))
                if not choices:
                    break
                _, i = min(choices)
                begun.update(need[i])
                pending.remove(i)
                word.append(i)
            if not pending:
                fits[group[0]] = word
                continue

        subsets = (group[i:i+126] for i in range(0, len(group), 63)) if len(group) > 126 else (group,)
        for sub in subsets:
            if area(sub) <= cap:
                continue
            ids = {i:k for k,i in enumerate(sub)}

            def mask(items):
                return sum(1 << ids[i] for i in _checked(items, check) if i in ids)

            resident_mask = mask(residents)
            rows = [f'{weights[i]//unit} {mask(need[i])} {mask(prior[i])}' for i in _checked(sub, check)]
            left = end - check() - .005
            if left <= 0:
                return dict(status='UNKNOWN')
            header = f'{len(sub)} {left:.8f} {cap//unit} {resident_mask}'
            diagnostics['component_calls'] += 1
            proc = subprocess.run([str(PEAK_SOLVER)], input='\n'.join([header, *rows])+'\n',
                                  capture_output=True, text=True, timeout=end-check(), check=True)
            check()
            result = proc.stdout.split()
            if result[0] == 'NO':
                core = [sub[j] for j in mask_items(int(result[1]))]
                return dict(status='NO', owners=core, minimum_peak_area=int(result[2])*unit,
                            necessary_tests=int(result[3]))
            if result[0] != 'UNKNOWN' and sub == group:
                fits[group[0]] = [sub[int(k)] for k in result[1:]]

    if len(fits) != len(parts):
        return dict(status='UNKNOWN')

    # Assemble complete component words in precedence order and replay the original area trace.
    remain = {p[0]:set(p) for p in _checked(parts, check)}
    released = set()
    begun = set(residents)
    word = []
    peak = 0
    while remain:
        check()
        key = next(k for k,p in _checked(remain.items(), check)
                   if all((need[i] | prior[i]) <= released | p for i in _checked(p, check)))
        for i in _checked(fits[key], check):
            assert i not in released and prior[i] <= released
            begun.update(need[i])
            peak = max(peak, area(begun-released))
            released.add(i)
            word.append(i)
        del remain[key]
    assert len(word) == len(released) == len(owners) and peak <= cap
    return dict(status='RELAXED_FIT', release_order=word, attained_peak=peak)
