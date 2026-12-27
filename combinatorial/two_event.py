"""Probe A phased two-event construction for cross-realization checks."""
from collections import defaultdict
from itertools import product

def compact_lift(raw):
    """Delete completed resident seeds; insert a two-event mate around each old sink release."""
    own, names, rel, arcs, done = raw
    residents = {own[e] for e in done}
    live = [i for i in range(len(own)) if i not in done]
    ids = {e: i for i, e in enumerate(live)}
    new_own = [own[e] for e in live]
    new_names = [names[e] for e in live]
    releases = {o: ids[c] for o, c in rel.items()}
    edges = {(ids[x], ids[y]) for x, y in arcs if x in ids and y in ids}
    for o in sorted(residents):
        c = releases[o]
        a = next((e for e, k in enumerate(new_own) if k == o and e != c))
        mate = 'mate-' + o
        first, last = (len(new_own), len(new_own) + 1)
        new_own.extend((mate, mate))
        new_names.extend(('mate-entry/' + o, 'mate-release/' + o))
        releases[mate] = last
        edges.update(((a, first), (first, c), (c, last)))
    return (new_own, new_names, releases, edges, set())

class Phased:
    """Rank phases may contain independent conflict cliques. Filter holes per clique."""

    def __init__(self, groups, rules, residents, key):
        self.groups = groups
        self.rules = rules
        self.residents = set(residents)
        self.names = [o for g in groups for o in g]
        values = sorted({key(g[0]) for g in groups})
        self.phase = {o: values.index(key(g[0])) for g in groups for o in g}
        self.component = {o: i for i, g in enumerate(groups) for o in g}
        self.eligible = [o for o in self.names if o not in self.residents]
        self.L = defaultdict(set)
        self.R = defaultdict(set)
        self.holes = defaultdict(set)
        expected = defaultdict(set)
        for a, b, c in rules:
            k = self.phase[b]
            assert self.phase[a] < k < self.phase[c]
            h = self.component[b]
            self.L[h].add(a)
            self.R[h].add(c)
            self.holes[k].add((a, c))
            expected[h].add((a, c))
        for h, g in enumerate(groups):
            realized = set(product(self.L[h], self.R[h])) & self.holes[self.phase[g[0]]]
            assert realized == expected[h], ('same-phase spurious rule', g, realized - expected[h])

def triangle_lift(raw):
    own, names, rel, arcs, done = raw
    live = [e for e in range(len(own)) if e not in done]
    ids = {e: i for i, e in enumerate(live)}
    owners = [own[e] for e in live]
    labels = [names[e] for e in live]
    releases = {o: ids[c] for o, c in rel.items()}
    edges = {(ids[x], ids[y]) for x, y in arcs if x in ids and y in ids}
    for o in sorted({own[e] for e in done}):
        c = releases[o]
        a = next((e for e, z in enumerate(owners) if z == o and e != c))
        x, y = ('triangle-x/' + o, 'triangle-y/' + o)
        ex, cx, ey, cy = range(len(owners), len(owners) + 4)
        owners.extend([x, x, y, y])
        labels.extend(['entry/' + x, 'release/' + x, 'entry/' + y, 'release/' + y])
        releases[x], releases[y] = (cx, cy)
        edges.update(((ex, cx), (ey, cy), (a, cx), (ex, cy), (ey, c)))
    return (owners, labels, releases, edges, set())

def role_sat(v, f):
    z1, z3 = (3 * v + 1, 3 * v + 2)
    result = [tuple(((1 if x > 0 else -1) * (j * v + abs(x)) for j, x in enumerate(c))) for c in f]
    for x in range(1, v + 1):
        a, b, c = (x, x + v, x + 2 * v)
        for sign in (-1, 1):
            result.extend([(-a, b, sign * z3), (a, -b, sign * z3), (sign * z1, -b, c), (sign * z1, b, -c)])
    return result

def two_event_raw(p):
    """One start/release pair per owner, plus a completed seed on residents before sealing."""
    groups = p.names
    own = groups + groups
    names = ['s:' + o for o in groups] + ['c:' + o for o in groups]
    n = len(groups)
    start = {o: i for i, o in enumerate(groups)}
    release = {o: n + i for i, o in enumerate(groups)}
    left, right = ({}, {})
    for a, b, c in p.rules:
        k = p.phase[b]
        assert left.setdefault(a, k) == k and right.setdefault(c, k) == k
    out = {start[o]: (o, p.phase[o], True) for o in groups}
    out.update({release[o]: (o, k, False) for o, k in left.items()})
    inc = {release[o]: (o, p.phase[o], True) for o in groups}
    inc.update({start[o]: (o, k, False) for o, k in right.items()})
    arcs = {(start[o], release[o]) for o in groups}
    for x, (a, k, base) in out.items():
        for y, (c, j, finish) in inc.items():
            if k > j:
                continue
            if k == j:
                if base and finish:
                    permitted = p.component[a] == p.component[c]
                elif base:
                    permitted = c in p.R[p.component[a]]
                elif finish:
                    permitted = a in p.L[p.component[c]]
                else:
                    permitted = (a, c) not in p.holes[k]
                if not permitted:
                    continue
            assert x != y
            arcs.add((x, y))
    done = set()
    for o in sorted(p.residents):
        f = len(own)
        own.append(o)
        names.append('done/' + o)
        arcs.add((f, start[o]))
        done.add(f)
    return (own, names, release, arcs, done)

def phased_sat(v, clauses, B=1, gated=False, already_partite=False):
    if already_partite:
        f = clauses
        role = {abs(x): j for c in f for j, x in enumerate(c)}
        assert all((role[abs(x)] == j for c in f for j, x in enumerate(c)))
    else:
        f = role_sat(v, clauses)
        role = {x: (x - 1) // v for x in range(1, 3 * v + 1)}
        role.update({3 * v + 1: 0, 3 * v + 2: 2})
    groups, rules, residents, phase = ([], [], set(), {})

    def add(g, k, ext=False):
        groups.append(g)
        for o in g:
            phase[o] = k
            if ext:
                residents.add(o)

    def lit(x):
        return 'l' + str(x)
    add(['lo-root'], 0, True)
    add(['root'], 3)
    if B > 1:
        add(['lo-bonus'], -1, True)
        for i in range(B - 1):
            o = 'bonus' + str(i)
            add([o], 2)
            rules.append(('lo-bonus', o, 'root'))
    for x, j in role.items():
        add([lit(x), lit(-x)], 5 + 2 * j)
    for i, (x, y, z) in enumerate(f):
        h, g = ('h' + str(i), 'g' + str(i))
        add([h], 6)
        add([g], 8)
        rules.extend([('lo-root', 'root', h), (lit(x), h, g), (lit(y), g, lit(z))])
    if gated:
        assert B == 1
        add(['hi-gates'], 11, True)
        for k in (5, 6, 7, 8, 9):
            heads = [g[0] for g in groups if phase[g[0]] == k]
            if not heads:
                continue
            gate, high = ('back' + str(k), 'hi' + str(k))
            add([gate], 4)
            add([high], 11 + k, True)
            rules.append(('root', gate, 'hi-gates'))
            rules.extend(((gate, b, high) for b in heads))
    return Phased(groups, rules, residents, phase.__getitem__)
