"""Fixed-event window recognition and certifying greatest-window selection.

Input reach[a] is a bit mask of the STRICT descendants of event a.  Covers
are the canonical covers of that SAME fixed event poset.  Candidate removal
only changes the selected owner set: events, covers and ancestry never change.

The batched implementation unions incoming boundaries over owner ancestors,
retaining a source owner for every event.  A failure is converted to the
release-carrier certificate of the manuscript.  Owner reachability is reflexive
and allows owner cycles.  An accepted window set need not be a USN set.

No third-party imports or imports from historical audit programs are needed.
The scalar-operation bounds do not assume constant-time arbitrary-size integers.
"""

from collections import deque


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


class FixedEventPoset:
    """Reusable fixed preprocessing, compatible with E30 positional inputs.

    entries and releases may be sequences or dictionaries indexed by owner.
    candidates defaults to all their owner indices.  Pass it explicitly when
    these arrays also contain resident/noncandidate owners.
    """

    def __init__(self, reach, covers, own, entries, releases, candidates=None):
        self.reach = tuple(reach)
        self.covers = tuple(sorted(set(map(tuple, covers))))
        self.own = tuple(own)
        self.n = len(own)
        if len(self.reach) != self.n:
            raise ValueError("reach and own must have the same event count")
        if candidates is None:
            candidates = entries.keys() if hasattr(entries, "keys") else range(len(entries))
        self.candidates = frozenset(candidates)
        self.entries = {i: tuple(entries[i]) for i in self.candidates}
        self.releases = {i: releases[i] for i in self.candidates}
        limit = (1 << self.n) - 1
        for a, row in enumerate(self.reach):
            if row < 0 or row & ~limit or (row >> a) & 1:
                raise ValueError("reach must encode strict, irreflexive event ancestry")
        for i in self.candidates:
            es, c = self.entries[i], self.releases[i]
            if not es or c in es or self.own[c] != i:
                raise ValueError("each candidate needs nonempty entries and a distinct own release")
            if {e for e, o in enumerate(self.own) if o == i} != set(es) | {c}:
                raise ValueError("candidate own events must be exactly entries plus release")
            if any(self.own[e] != i or not self.before(e, c) for e in es):
                raise ValueError("each candidate entry must strictly precede its release")
        self.entry_desc = {}
        for i, es in self.entries.items():
            row = 0
            for e in es:
                row |= self.reach[e]
            self.entry_desc[i] = row
        self.ancestors = [0] * self.n
        for a, row in enumerate(self.reach):
            for b in bits(row):
                self.ancestors[b] |= 1 << a
        self.full_mask = limit

    def before(self, a, b):
        return bool((self.reach[a] >> b) & 1)

    def _state(self, selected):
        selected = frozenset(selected)
        if not selected <= self.candidates:
            raise ValueError("selected set contains a noncandidate owner")
        owners = sorted(selected)
        adj = {i: set() for i in owners}
        incoming = {i: set() for i in owners}
        outgoing = {i: set() for i in owners}
        realizing = {}
        for a, b in self.covers:
            x, y = self.own[a], self.own[b]
            if x in selected and y in selected and x != y:
                adj[x].add(y)
                realizing.setdefault((x, y), (a, b))
            if y in selected and x not in selected:
                incoming[y].add(a)
            if x in selected and y not in selected:
                outgoing[x].add(b)
        ancestors = {j: [] for j in owners}
        for i in owners:
            seen, pending = {i}, [i]
            while pending:
                x = pending.pop()
                for y in adj[x]:
                    if y not in seen:
                        seen.add(y)
                        pending.append(y)
            for j in seen:
                ancestors[j].append(i)
        return owners, adj, realizing, incoming, outgoing, ancestors

    @staticmethod
    def _path(adj, i, j):
        predecessor, pending = {i: None}, deque([i])
        while pending:
            x = pending.popleft()
            if x == j:
                path = []
                while x is not None:
                    path.append(x)
                    x = predecessor[x]
                return path[::-1]
            for y in sorted(adj[x]):
                if y not in predecessor:
                    predecessor[y] = x
                    pending.append(y)
        raise AssertionError("reported owner reachability has no realizing path")

    def _certificate(self, state, kind, i, j, p=None, t=None):
        _, adj, realizing, incoming, outgoing, _ = state
        path = self._path(adj, i, j)
        seed = self.entries[i] if kind in ("W1", "W3") else (p,)
        terminal = self.releases[j] if kind in ("W1", "W2") else t
        cone = 0
        for e in seed:
            cone |= self.reach[e]
        carriers = [self.releases[o] for o in path]
        inside = [k for k, c in enumerate(carriers) if (cone >> c) & 1]
        if not inside or (cone >> terminal) & 1:
            raise AssertionError("invalid strict-descendant failure certificate")
        h = inside[-1]
        if any((cone >> e) & 1 for e, o in enumerate(self.own) if o in path[h + 1:]):
            raise AssertionError("later own event lies in the strict descendant cone")
        endpoint_events = ([p] if p is not None else []) + ([t] if t is not None else [])
        P = sorted({self.own[e] for e in endpoint_events} & self.candidates)
        return {"kind": kind, "i": i, "j": j, "p": p, "t": t,
                "path": path, "realizing_covers": [list(realizing[x, y])
                         for x, y in zip(path, path[1:])],
                "seed": list(seed), "terminal": terminal,
                "carriers": carriers, "h": h, "b": path[h], "P": P,
                "carrier_mode": "release_events"}

    def recognize(self, selected, method="batched"):
        """Return None for W membership; otherwise return a global certificate.

        Both methods use the same deterministic obligation order.  The direct
        reference repeats all incoming checks for each ancestor owner; batching
        checks each propagated event once per terminal.  Duplicate boundary
        events retain their earliest source owner, so failures also agree.
        """
        if method not in ("batched", "direct"):
            raise ValueError("method must be batched or direct")
        state = self._state(selected)
        owners, _, _, incoming, outgoing, ancestors = state
        # Sort each boundary once, not once for every reachable terminal.
        incoming = {i: sorted(boundary) for i, boundary in incoming.items()}
        outgoing = {i: sorted(boundary) for i, boundary in outgoing.items()}
        for j in owners:
            source = {}
            if method == "batched":
                for i in ancestors[j]:
                    for p in incoming[i]:
                        source.setdefault(p, i)
                pairs = tuple((i, p) for p, i in source.items())
            else:
                pairs = tuple((i, p) for i in ancestors[j] for p in incoming[i])
            for i in ancestors[j]:
                if not ((self.entry_desc[i] >> self.releases[j]) & 1):
                    return self._certificate(state, "W1", i, j)
            for i, p in pairs:
                if not self.before(p, self.releases[j]):
                    return self._certificate(state, "W2", i, j, p=p)
            for t in outgoing[j]:
                for i in ancestors[j]:
                    if not ((self.entry_desc[i] >> t) & 1):
                        return self._certificate(state, "W3", i, j, t=t)
                for i, p in pairs:
                    if not self.before(p, t):
                        return self._certificate(state, "W4", i, j, p=p, t=t)
        return None

    def selector(self, allowed, method="batched"):
        """Return (greatest window subset, deletion certificate chain)."""
        selected, chain = set(allowed), []
        while True:
            certificate = self.recognize(selected, method=method)
            if certificate is None:
                return frozenset(selected), chain
            b = certificate["b"]
            if b not in selected or set(certificate["P"]) & selected:
                raise AssertionError("certificate does not justify deleting its head")
            chain.append(certificate)
            selected.remove(b)

    def owner_cycle(self, selected):
        """Return one simple directed owner cycle, or None; separate from W."""
        owners, adj, _, _, _, _ = self._state(selected)
        colour, active, pos = {}, [], {}

        def visit(x):
            colour[x] = 1
            pos[x] = len(active)
            active.append(x)
            for y in sorted(adj[x]):
                if colour.get(y) == 1:
                    return active[pos[y]:]
                if not colour.get(y):
                    cycle = visit(y)
                    if cycle is not None:
                        return cycle
            active.pop()
            colour[x] = 2
            return None

        for x in owners:
            if not colour.get(x):
                cycle = visit(x)
                if cycle is not None:
                    return cycle
        return None


def selector(reach, covers, own, entries, releases, allowed, candidates=None, method="batched"):
    return FixedEventPoset(reach, covers, own, entries, releases, candidates).selector(allowed, method)


def recognize(reach, covers, own, entries, releases, selected, candidates=None, method="batched"):
    return FixedEventPoset(reach, covers, own, entries, releases, candidates).recognize(selected, method)
