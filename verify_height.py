"""Finite checks of the height bounds in the paper. Python 3.9+, standard library.

No timing data enter these examples. Generate the order from the stage roles,
recover its covers, then solve by the four window tests. Do not use the desired
Boolean implications in the solver. Finite checks do not replace the proofs.
"""
from collections import deque
from itertools import combinations, product


def subsets(seq, limit=None):
    seq = list(seq)
    end = len(seq) if limit is None else min(limit, len(seq))
    for k in range(end + 1):
        yield from map(frozenset, combinations(seq, k))


class Order:
    def __init__(self, owners, arcs):
        self.U = frozenset(owners)
        adj = {}
        for x, y in arcs:
            adj.setdefault(x, set()).add(y)
            adj.setdefault(y, set())
        self.E = {i: set() for i in owners}
        for i, k in adj:
            if k != "c":
                self.E[i].add((i, k))
        self.desc = {}
        depth = {}

        def visit(x):
            if x not in depth:
                depth[x] = 1 + max((visit(y) for y in adj[x]), default=0)
                self.desc[x] = adj[x].union(*(self.desc[y] for y in adj[x]))
            return depth[x]

        self.height = max(map(visit, adj))
        self.Bin = {i: set() for i in owners}
        self.Bout = {i: set() for i in owners}
        self.from_i = {}
        for i in owners:
            assert self.E[i] and all((i, "c") in self.desc[e] for e in self.E[i])
            self.from_i[i] = set().union(*(self.desc[e] for e in self.E[i]))
        self.conf = [(i, j) for i, j in combinations(sorted(owners), 2)
                     if (i, "c") in self.from_i[j] and (j, "c") in self.from_i[i]]
        for x in adj:
            covers = adj[x].difference(*(self.desc[y] for y in adj[x]))
            for y in covers:
                if x[0] != y[0]:
                    self.Bin[y[0]].add(x)
                    self.Bout[x[0]].add(y)

    def failure(self, S):
        # Keep the last marked release on a path for each source separately.
        for i in sorted(S):
            starts = [self.from_i[i]]
            starts.extend(self.desc[x] for x in self.Bin[i] if x[0] not in S)
            marked = set.intersection(*starts)
            todo = deque([i])
            reached = {i}
            while todo:
                j = todo.popleft()
                for t in self.Bout[j]:
                    k = t[0]
                    if k not in S:
                        if t not in marked:
                            return j
                    elif k not in reached:
                        if (k, "c") not in marked:
                            return j
                        reached.add(k)
                        todo.append(k)
        return None

    def greatest(self, pool):
        S = set(pool)
        while True:
            # A failed reflexive comparison excludes its head from the pool.
            # Batch all such eliminations before searching longer walks.
            bad = set()
            for i in S:
                terms = {t for t in self.Bout[i] if t[0] not in S}
                if not terms <= self.from_i[i] or any(
                    x[0] not in S and not terms <= self.desc[x] for x in self.Bin[i]
                ):
                    bad.add(i)
            if bad:
                S -= bad
                continue
            b = self.failure(S)
            if b is None:
                return frozenset(S)
            S.remove(b)

    def solutions(self):
        # Every independent window avoids an endpoint of each edge.
        for drop in product(*self.conf):
            yield self.greatest(self.U.difference(drop))


def small_orders():
    """All labelled three-job orders of height at most three."""
    U = frozenset(range(3))
    pairs = [((i, "s"), (i, "c")) for i in U]
    found = set()
    for layers in product(combinations(range(3), 2), repeat=3):
        level = dict(zip(sum(pairs, ()), sum(layers, ())))
        choices = [(x, y) for x in level for y in level
                   if x[0] != y[0] and level[x] < level[y]]
        for extra in subsets(choices):
            po = Order(U, set(pairs) | extra)
            key = frozenset((x, y) for x in level for y in po.desc[x])
            if key not in found:
                found.add(key)
                yield po


def kernel(po, U, budget):
    """Construct the small event order, starting from all events, including outsiders.

    Return an order and its budget. Also return the retained trigger sets so
    that the test driver can check all small seed sets, even non-covers.
    """
    assert budget >= 0 and po.height <= 3 and U <= po.U
    assert all(po.E[i] == {(i, "s")} for i in U)
    V = po.greatest(U)
    k = min(budget, len(U)) - len(U - V)
    edges = [(i, j) for i, j in po.conf if i in V and j in V]
    C = {i for edge in edges for i in edge}
    m = len(C)
    if not m or m > 2 * k:
        # One independent pair of jobs or one conflict, both tested at zero.
        no = m > 2 * k
        arcs = {((i, "s"), (j, "c")) for i, j in product(range(2), repeat=2)
                if i == j or no}
        return Order({0, 1}, arcs), 0, None
    forced = {i: V - po.greatest(V - {i}) for i in C}
    N = {b: {i for i in C if b in forced[i]} for b in V}
    heads = {b for b in V if not po.desc[b, "c"] and
             all((b, "s") not in out for out in po.desc.values())}
    first, second = {b: N[b].copy() for b in V}, {b: N[b].copy() for b in V}
    for b in heads:
        for i in V:
            if (b, "c") in po.desc[i, "c"]:
                first[b].update(N[i])
            if (i, "s") in po.desc[b, "s"]:
                second[b].update(N[i])

    Y = {}
    for i, j in product(C, repeat=2):
        triggers = [b for b in sorted(V) if i in first[b] and j in second[b]]
        for b in triggers[:k + 1]:
            A, B = Y.setdefault(b, (set(), set()))
            A.add(i)
            B.add(j)

    # Each endpoint is a (stage, index, superscript) triple.
    arcs, L, R = set(), set(), set()
    for i in C:
        for stage, owners in (("L", L), ("R", R)):
            pair = [(stage, i, bit) for bit in range(2)]
            owners.update(pair)
            arcs.update(((x, "s"), (y, "c")) for x, y in product(pair, repeat=2))
    for x, y in product(L, R):
        arcs.update(((x, h), (y, h)) for h in ("s", "c"))
    owners = L | R

    def middle(P, Q):
        b = ("A", len(owners), 0)
        owners.add(b)
        arcs.add(((b, "s"), (b, "c")))
        arcs.update(((x, "c"), (b, "c")) for x in P)
        arcs.update(((b, "s"), (z, "s")) for z in Q)

    guards = [(("L", i, h), ("R", i, 1 - h)) for i in C for h in range(2)]
    guards.extend((("L", i, 0), ("R", j, 0)) for i, j in edges)
    for x, z in guards:
        for _ in range(k + 1):
            middle([x], [z])
    for A, B in Y.values():
        middle([("L", i, 1) for i in A], [("R", i, 1) for i in B])
    out = Order(owners, arcs)
    G = len(guards) * (k + 1)
    occ = sum(len(A) + len(B) for A, B in Y.values())
    assert len(Y) <= m**2 * (k + 1) and occ <= 2 * m**2 * (k + 1)
    assert len(arcs) == 8 * m + 8 * m**2 + 3 * G + len(Y) + occ
    assert out.height == 3 and len(out.conf) == 2 * m
    assert len({i for edge in out.conf for i in edge}) == 4 * m
    return out, 2 * m + k, (V, C, k, Y)


def audit_kernel(po, U):
    feasible = [W for W in subsets(U)
                if not any(i in W and j in W for i, j in po.conf)
                and po.failure(W) is None]
    optimum = len(U) - max(map(len, feasible))
    capped = 0
    for budget in range(len(U) + 2):
        out, cost, audit = kernel(po, U, budget)
        assert cost <= 5 * budget and out.height <= 3
        assert (optimum <= budget) == any(len(out.U - S) <= cost for S in out.solutions())
        if audit is not None:
            V, C, k, Y = audit
            for T in subsets(C):
                forced = V - po.greatest(V - T)
                reduced = {b for b, (A, B) in Y.items() if T & A and T & B}
                assert reduced <= forced
                assert min(k + 1, len(reduced)) == min(k + 1, len(forced))
                capped += len(reduced) != len(forced)
    return capped


def shallow_examples():
    # Two conflict pairs, external event comparisons and replicated cost jobs.
    arcs = {((x, "s"), (y, "c")) for pair in ((0, 1), (2, 3))
            for x, y in product(pair, repeat=2)}
    arcs.update(((i, h), (j, h)) for i, j, h in product((0, 1), (2, 3), ("s", "c")))
    for b in range(4, 9):
        arcs.update({((b, "s"), (b, "c")), ((0, "c"), (b, "c")), ((b, "s"), (2, "s"))})
    po = Order(set(range(9)), arcs)
    capped = audit_kernel(po, po.U)
    assert capped > 0
    audit_kernel(po, po.U - {0})
    audit_kernel(po, po.U - {0, 2})
    print(f"  Direct kernel: {capped} above-budget trigger counts shortened in the replicated example")


def check_shallow():
    count = strict = 0
    for po in small_orders():
        count += 1
        U = po.U
        allsets = list(subsets(U))
        win = {S for S in allsets if po.failure(S) is None}
        strict += any(A & B not in win for A, B in product(win, repeat=2))
        if po.height == 2:
            assert win == set(subsets(po.greatest(U)))
        X = {i for i in U if not po.desc[i, "c"]
             and all((i, "s") not in out for out in po.desc.values())}
        D = {T: U - frozenset().union(*(W for W in win if not W & T))
             for T in allsets}
        edges = list(map(set, po.conf))
        ok = [W for W in win if all(not e <= W for e in edges)]
        rows = [(i, P) for P in subsets(U - X, 2) for i in D[P] - P
                if i in X or len(P) <= 1]
        for S in allsets:
            assert U - po.greatest(U - S) == D[S]
            assert D[S] == frozenset().union(*(D[A] for A in subsets(S, 2)))
            assert (S in win) == all(i not in S or S & P for i, P in rows)
            assert any(S <= W for W in ok) == any(S <= W and W & X <= S for W in ok)
        audit_kernel(po, U)
    assert (count, strict) == (916, 6)
    print(f"  {count} labelled small orders, {strict} of strict width two")


class Stages:
    def __init__(self):
        self.stage, self.mate, self.rule = {}, {}, {}

    def add(self, stage, name, left=(), right=()):
        assert name not in self.stage
        self.stage[name] = stage
        self.rule[name] = set(left), set(right)
        return name

    def pair(self, stage, name):
        a, b = (self.add(stage, name + str(v)) for v in (0, 1))
        self.mate[a], self.mate[b] = b, a
        return a, b

    def realize(self, sinks, guards=False):
        # Stages L,A,B,R have indices 0,1,2,3. Omit every equality
        # comparison between an extra left port and an extra right port.
        levels = self.stage
        left, right = {}, {}
        for j, (P, Q) in self.rule.items():
            for port, role in [(a, left) for a in P] + [(z, right) for z in Q]:
                assert role.setdefault(port, levels[j]) == levels[j]
                assert levels[port] < levels[j] if port in P else levels[j] < levels[port]
        assert not left.keys() & right.keys()
        arcs = set()
        src, dst = {}, {}
        for i, k in levels.items():
            src[i, "s"] = dst[i, "c"] = k
            arcs.add(((i, "s"), (i, "c")))
            if sinks:
                arcs.add(((i, "e"), (i, "c")))
            if i in left:
                src[i, "e" if sinks else "c"] = left[i]
            if i in right:
                dst[i, "e" if sinks else "s"] = right[i]
        for x, l in src.items():
            i, h = x
            for y, k in dst.items():
                j, w = y
                if l < k or (l == k and (
                    (h == "s" and w == "c" and self.mate.get(i) == j)
                    or (h != "s" and w == "c" and i in self.rule[j][0])
                    or (h == "s" and w != "c" and j in self.rule[i][1]))):
                    arcs.add((x, y))
        alljobs = set(levels)
        if guards:
            p, t = ("in0", "s"), ("out0", "c")
            for triangle in ("in", "out"):
                for a in range(3):
                    i = triangle + str(a)
                    alljobs.add(i)
                    arcs.add(((i, "s"), (i, "c")))
                    arcs.add(((i, "s"), (triangle + str((a + 1) % 3), "c")))
                    if sinks:
                        arcs.add(((i, "e"), (i, "c")))
            arcs.add((p, t))
            for i, k in levels.items():
                arcs.add((p, (i, "c")))
                arcs.add(((i, "s"), t))
                if i != "y" and (i in right if sinks else k >= 2):
                    arcs.add((p, (i, "e" if sinks else "s")))
                if i != "r" and (i in left if sinks else k <= 1):
                    arcs.add(((i, "e" if sinks else "c"), t))
        po = Order(alljobs, arcs)
        assert po.height == (3 if sinks else 4)
        assert not sinks or not any(po.desc[i, "c"] for i in po.U)
        assert set(po.conf) == {(i, j) for i, j in self.mate.items() if i < j}
        return po


def literals(st):
    return [st.pair(k, "v" + str(h)) for h, k in enumerate((3, 0, 3))]


def sat(clauses):
    return any(all(any(b == z for b, z in zip(bits, c)) for c in clauses)
               for bits in product((0, 1), repeat=3))


def strict_width(po, base, P, Q):
    assert po.failure(base - P) is None and po.failure(base - Q) is None
    assert po.failure(base - P - Q) is not None


def root_test(clauses, sinks, guards, copies=0):
    st = Stages()
    lit = literals(st)
    D, H = st.pair(0, "d"), st.pair(3, "h")
    Y = st.add(2, "y", ["r"], H)
    req = {Y}
    for j, (a, b, c) in enumerate(clauses):
        G = st.add(1, "g" + str(j), [lit[1][b]], [lit[0][a]])
        req.add(st.add(2, "f" + str(j), [G], [lit[2][c]]))
    st.add(1, "r", D, req)
    for i in range(copies):
        st.add(1, "extra" + str(i), D, req)
    po = st.realize(sinks, guards)
    sol = list(po.solutions())
    assert any("r" in W for W in sol) == sat(clauses)
    if guards:
        assert any(sol) == sat(clauses)
    else:
        assert all(po.failure({i}) is None for pair in lit for i in pair)
        assert all(("r" in W) == ("extra" + str(i) in W)
                   for W in sol for i in range(copies))
    strict_width(po, set(st.stage), {G}, {lit[2][c]})


def compose_test(batch, sinks):
    st = Stages()
    lit = literals(st)
    D, H = st.pair(0, "d"), st.pair(3, "h")
    s = (len(batch) - 1).bit_length()
    s += s % 2
    assert len(set(map(len, batch))) == 1
    q0 = len(lit) + 2 * s + 1 + 2 * len(batch[0])
    root = st.add(1, "p", D, H)
    nodes = [root]
    for k in range(1, s + 1):
        pair = st.pair(3 if k % 2 else 0, "bit" + str(k))
        new = []
        for p, b in product(nodes, (0, 1)):
            x, z = (p, pair[b]) if k % 2 else (pair[b], p)
            new.append(st.add(2 if k % 2 else 1, p + str(b), [x], [z]))
        nodes = new
    bad, second = set(), set()
    for a, node in enumerate(nodes):
        for j, (b, c, d) in enumerate(batch[min(a, len(batch) - 1)]):
            tag = str(a) + "_" + str(j)
            V = st.add(2, "u" + tag, [node], [lit[0][b]])
            W = st.add(1, "w" + tag, [lit[1][c]], [V])
            second.add(W)
            bad.add(st.add(2, "f" + tag, [W], [lit[2][d]]))
    for i in range(q0):
        st.add(1, "penalty" + str(i), D, bad)
    po = st.realize(sinks)
    assert any(len(po.U - W) <= q0 + 2 for W in po.solutions()) == any(map(sat, batch))
    strict_width(po, po.U - set(D + H) - {root}, second, set(lit[2]))


def rewards(vertices, edges, k, copies=1):
    """Build the height-three sink instance directly from an oriented graph.

    The three extra jobs forbid the external entry p even in a window.
    A tuple may repeat vertices. Its support must be independent.
    """
    literals = [(v, bit) for v in vertices for bit in (0, 1)]
    who = {z: i for i, z in enumerate(literals)}
    a = len(literals)
    U = set(range(a + 3))
    arcs = {((a + i, "s"), (a + (i + 1) % 3, "c")) for i in range(3)}
    p = (a, "s")
    for (v, bit), z in who.items():
        arcs.add((p, (z, "c")))
        arcs.add(((z, "s"), (who[v, 1 - bit], "c")))
    tuples, required = {}, {}
    for row in product(vertices, repeat=k):
        if any(v in row and w in row for v, w in edges):
            continue
        demand = {who[v, 1] for v in row}
        demand.update(who[w, 0] for v, w in edges if v in row)
        for _ in range(copies):
            r = len(U)
            U.add(r)
            tuples[r], required[r] = row, demand
            arcs.add((p, (r, "c")))
            arcs.update(((r, "s"), (z, "c")) for z in range(a))
            arcs.update(((r, "s"), (z, "s")) for z in demand)
    arcs.update(((i, "s"), (i, "c")) for i in U)
    po = Order(U, arcs)
    assert po.height == 3 and all(not po.desc[i, "c"] for i in U)
    assert set(po.conf) == {(who[v, 0], who[v, 1]) for v in vertices}
    V = U - {a, a + 1, a + 2}
    assert po.greatest(U) == V
    # Each principal set is a window. Excluding a literal eliminates
    # exactly those rewards that list it as compulsory.
    for z in range(a):
        assert po.failure({z}) is None
        forbidden = {r for r, D in required.items() if z in D}
        assert po.greatest(V - {z}) == V - forbidden - {z}
    for r, D in required.items():
        assert po.failure({r} | D) is None
    best = 0
    for S in po.solutions():
        used = {v for r in S if r in tuples for v in tuples[r]}
        assert all(v not in used or w not in used for v, w in edges)
        assert len(S) <= len(vertices) + copies * len(used)**k
        best = max(best, len(S))
    independent = [I for I in subsets(vertices)
                   if all(u not in I or v not in I for u, v in edges)]
    alpha = max(map(len, independent))
    assert best == len(vertices) + copies * alpha**k
    if k == 1:
        assert len(po.U) - best == len(vertices) + copies * (len(vertices) - alpha) + 3


def check_rewards():
    n = 3
    vertices = range(n)
    for directions in product((-1, 0, 1), repeat=3):
        edges = {(a, b) if sign == 1 else (b, a)
                 for sign, (a, b) in zip(directions, combinations(vertices, 2)) if sign}
        for k in (2, 3):
            rewards(vertices, edges, k)
        rewards(vertices, edges, 1, n**2)
    print("  Height-three rewards: 27 oriented graphs, tuple lengths 2 and 3, and replicated costs")


def main(*_):
    if not __debug__:
        raise RuntimeError("Run without -O.")
    check_shallow()
    shallow_examples()
    check_rewards()
    no = list(product((0, 1), repeat=3))
    yes = no[:-1] + no[:1]
    assert sat(yes) and not sat(no)
    for sinks in (False, True):
        for clauses in (no, yes):
            root_test(clauses, sinks, False)
            root_test(clauses, sinks, True)
            root_test(clauses, sinks, False, 5)
        for batch in ([no], [yes], [no, yes], [no, no, no], [no, yes, no]):
            compose_test(batch, sinks)
    print("  12 selection and 10 composition instances checked from covers")


if __name__ == "__main__":
    main()
