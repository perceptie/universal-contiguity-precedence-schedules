#!/usr/bin/env python3
"""Event-level audit of ordered selection rules. Pure Python 3.9+, no engine import."""
import hashlib
import itertools
import json
import platform
from collections import Counter
from pathlib import Path


LOW, HIGH = "outside-low", "outside-high"


def bits(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


def pop(mask):
    return bin(mask).count("1")


def require(test, message):
    if not test:
        raise AssertionError(message)


class System:
    """The groups are strictly ordered; tied owners are conflicting literals."""

    def __init__(self, groups, rules):
        self.groups = [[LOW]] + groups + [[HIGH]]
        self.names = [o for group in self.groups for o in group]
        self.eligible = self.names[1:-1]
        self.rank = {o: i for i, group in enumerate(self.groups) for o in group}
        self.rules = list(rules)
        require(len(self.names) == len(set(self.names)), "duplicate owner")
        for a, b, c in self.rules:
            require(self.rank[a] < self.rank[b] < self.rank[c], (a, b, c))

    def assignments(self, keep):
        live_ranks = {self.rank[o] for o in keep}
        window = all(self.rank[b] not in live_ranks or a in keep or c in keep
                     for a, b, c in self.rules)
        acyclic = all(sum(o in keep for o in group) <= 1 for group in self.groups)
        return window, acyclic


def build(system):
    """Return raw event declarations, including the completed entries. No closure."""
    owners, names, arcs = [], [], set()

    def event(owner, name):
        owners.append(owner)
        names.append(name)
        return len(names) - 1

    finished = {event(LOW, "done-low"), event(HIGH, "done-high")}
    sources = [(event(o, "s:" + o), system.rank[o], None) for o in system.names]
    releases = {o: event(o, "c:" + o) for o in system.names}
    targets = []
    for g, (a, b, c) in enumerate(system.rules):
        sources.append((event(a, "p:" + str(g)), system.rank[b], g))
        targets.append((event(c, "t:" + str(g)), system.rank[b], g))
    for x, label, g in sources:
        arcs.add((x, releases[owners[x]]))
        for o in system.names:
            if label <= system.rank[o]:
                arcs.add((x, releases[o]))
        for y, ceiling, h in targets:
            if label <= ceiling and g != h:
                arcs.add((x, y))
    for y in list(finished) + [t for t, _, _ in targets]:
        arcs.add((y, releases[owners[y]]))
    return owners, names, releases, arcs, finished


class Audit:
    """Knows the event declarations, owners and F only. Uses integer event bitsets."""

    def __init__(self, raw):
        own, names, rel, arcs, finished = raw
        self.declared = len(arcs)
        n_full = len(names)
        descendants = [0] * n_full
        for x, y in arcs:
            descendants[x] |= 1 << y
        # Warshall for strict reachability, independent of generator strata/order.
        for k in range(n_full):
            bit = 1 << k
            for x, mask in enumerate(descendants):
                if mask & bit:
                    descendants[x] |= descendants[k]
        require(all(not (row >> i & 1) for i, row in enumerate(descendants)), "event cycle")
        require(all(not (descendants[i] >> f & 1) for f in finished
                    for i in range(n_full) if i not in finished), "F not downward closed")
        for o, c in rel.items():
            es = [e for e, owner in enumerate(own) if owner == o and e != c]
            require(es and all(descendants[e] >> c & 1 for e in es), ("entries", o))

        live = [i for i in range(n_full) if i not in finished]
        pos = {x: i for i, x in enumerate(live)}
        self.names = [names[x] for x in live]
        self.owners = [o for o in rel if all(own[f] != o for f in finished)]
        require(all(rel[o] not in finished for o in self.owners), "finished release eligible")
        numbers = {o: i for i, o in enumerate(self.owners)}
        self.owner = [numbers.get(own[x], -1) for x in live]
        self.release = [pos[rel[o]] for o in self.owners]
        self.n, self.u = len(live), len(self.owners)
        self.anc = [0] * self.n
        self.desc = [0] * self.n
        for i, x in enumerate(live):
            for y in bits(descendants[x]):
                if y in pos:
                    j = pos[y]
                    self.desc[i] |= 1 << j
                    self.anc[j] |= 1 << i
        self.cover = [(i, j) for i, ds in enumerate(self.desc) for j in bits(ds)
                      if not (ds & self.anc[j])]
        self.entries = [0] * self.u
        self.owned = [0] * self.u
        for i, o in enumerate(self.owner):
            if o >= 0:
                self.owned[o] |= 1 << i
                if i != self.release[o]:
                    self.entries[o] |= 1 << i
        self.inputs = [0] * self.u
        self.outputs = [0] * self.u
        self.next = [0] * self.u
        for x, y in self.cover:
            a, b = self.owner[x], self.owner[y]
            if a == b:
                continue
            if a >= 0:
                self.outputs[a] |= 1 << y
            if b >= 0:
                self.inputs[b] |= 1 << x
            if min(a, b) >= 0:
                self.next[a] |= 1 << b
        self.closed = sum(pop(v) for v in self.desc)

    def recognize(self, mask):
        selected = list(bits(mask))
        inside = 0
        for i in selected:
            inside |= self.owned[i]
        paths = [self.next[i] & mask for i in range(self.u)]
        for k in selected:
            for i in selected:
                if paths[i] >> k & 1:
                    paths[i] |= paths[k]
        acyclic = all(not (paths[i] >> i & 1) for i in selected)
        for i in selected:
            outside_inputs = self.inputs[i] & ~inside
            for j in bits(paths[i] | (1 << i)):
                terminal = (self.outputs[j] & ~inside) | (1 << self.release[j])
                for t in bits(terminal):
                    if not (self.entries[i] & self.anc[t]) or outside_inputs & ~self.anc[t]:
                        return False, acyclic
        return True, acyclic

    def clauses(self, allowed=None):
        """An independent exact event-to-CNF specialization checked on this event graph.

        For every induced set, owner reachability equals identity or a direct arc
        when the full reflexive adjacency is transitive. A cycle then contains a
        two-cycle. Enforce the two prerequisites before specializing W1--W4.
        Literals are signed, one-based owner indices. Residents cannot repair rows.
        """
        rows = set()
        if allowed is None:
            allowed = (1 << self.u)-1
        reach = [(row | 1 << i) & allowed if allowed >> i & 1 else 0
                 for i,row in enumerate(self.next)]
        rows.update({(-1-i,) for i in range(self.u) if not (allowed >> i & 1)})
        require(all(not (reach[j] & ~reach[i]) for i in range(self.u) for j in bits(reach[i])),
                "owner adjacency not transitively closed")

        def add(negative, positive=()):
            row = {-1-i for i in negative}
            row.update(1+i for i in positive if i >= 0)
            if all(-lit not in row for lit in row):
                rows.add(tuple(sorted(row)))

        for i in range(self.u):
            for j in bits(reach[i]):
                if i < j and (reach[j] >> i & 1):
                    add((i, j))
                c = self.release[j]
                if not (self.entries[i] & self.anc[c]):
                    add((i, j))
                for p in bits(self.inputs[i] & ~self.anc[c]):
                    add((i, j), (self.owner[p],))
                for t in bits(self.outputs[j]):
                    if not (self.entries[i] & self.anc[t]):
                        add((i, j), (self.owner[t],))
                    for p in bits(self.inputs[i] & ~self.anc[t]):
                        add((i, j), (self.owner[p], self.owner[t]))
        return sorted(rows)


def exact(cnf, u, budget, mandatory=()):
    """DPLL with unit propagation and a bound on unweighted false variables."""
    def visit(fixed):
        while True:
            if sum(v is False for v in fixed.values()) > budget:
                return None
            rest, forced = [], {}
            for row in cnf:
                if any(fixed.get(abs(lit)) is (lit > 0) for lit in row):
                    continue
                free = [lit for lit in row if abs(lit) not in fixed]
                if not free:
                    return None
                if len(free) == 1:
                    v, value = abs(free[0]), free[0] > 0
                    if v in forced and forced[v] != value:
                        return None
                    forced[v] = value
                rest.append(free)
            if forced:
                fixed.update(forced)
                continue
            if all(any(lit > 0 for lit in row) for row in rest):
                return sum(1 << (v-1) for v in range(1, u+1) if fixed.get(v, True))
            # Choosing variables from a currently violated all-negative row speeds up the search.
            row = min((r for r in rest if all(lit < 0 for lit in r)), key=len)
            v = abs(row[0])
            for value in (True, False):
                result = visit(fixed | {v: value})
                if result is not None:
                    return result
            return None

    return visit({v: True for v in mandatory})


def optimum(audit, rows):
    low, high = 0, audit.u
    while low < high:
        middle = (low + high) // 2
        if exact(rows, audit.u, middle) is None:
            low = middle + 1
        else:
            high = middle
    mask = exact(rows, audit.u, low)
    require(mask is not None and all(audit.recognize(mask)) and audit.u - pop(mask) == low,
            "bad optimum witness")
    return low


def normal(clauses):
    result = []
    for clause in clauses:
        require(len(clause) <= 3 and 0 not in clause, clause)
        xs = set(clause)
        if not any(-x in xs for x in xs):
            result.append(tuple(sorted(xs, key=abs)))
    return result


def lit(x):
    return "lit" + str(x)


def sat_system(v, clauses, copies):
    clauses = normal(clauses)
    require(copies >= 1 and all(abs(x) <= v for c in clauses for x in c), "SAT dimensions")
    groups = [["copy" + str(i)] for i in range(1, copies)] + [["root"]]
    rules = [(LOW, group[0], "root") for group in groups[:-1]]
    # Each bin is between consecutive variable ranks. Heads in a bin receive separate ranks.
    bins = [[] for _ in range(v+1)]
    for j, clause in enumerate(clauses):
        h, g = "H" + str(j), "G" + str(j)
        rules.append((LOW, "root", h))
        if len(clause) <= 1:
            bins[0].append([h])
            rules.append((LOW, h, lit(clause[0]) if clause else HIGH))
        else:
            bins[abs(clause[0])].append([h])
            if len(clause) == 2:
                rules.append((lit(clause[0]), h, lit(clause[1])))
            else:
                bins[abs(clause[1])].append([g])
                rules.extend([(lit(clause[0]), h, g), (lit(clause[1]), g, lit(clause[2]))])
    groups.extend(bins[0])
    for x in range(1, v+1):
        groups.append([lit(x), lit(-x)])
        groups.extend(bins[x])
    return System(groups, rules)


def scores(v, clauses):
    clauses = normal(clauses)
    for truth in itertools.product([False, True], repeat=v):
        def val(x):
            return truth[abs(x)-1] == (x > 0)
        sat = sum(any(val(x) for x in c) for c in clauses)
        tail = sum(any(val(x) for x in c[1:]) for c in clauses if len(c) == 3)
        yield sat, tail


def score_opt(v, clauses, copies):
    m = len(normal(clauses))
    three = sum(len(c) == 3 for c in normal(clauses))
    values = list(scores(v, clauses))
    kept = max(v + s + t + copies * (s == m) for s, t in values)
    return any(s == m for s, _ in values), (copies + 2*v + m + three - kept)


def kernel_system(v, formulas):
    """OR-cross-composition. Deleting bit(j,a) means code bit j equals a."""
    require(formulas and all(1 <= len(c) <= 3 and all(1 <= abs(x) <= v for x in c)
                             for f in formulas for c in f), "composition dimensions")
    s = (len(formulas)-1).bit_length()
    leaves = 1 << s
    padded = list(formulas) + [formulas[-1]] * (leaves - len(formulas))
    m = max(len(f) for f in padded)
    q = v + 2*s + 1 + 2*m
    groups, rules = [["P"]], [(LOW, "P", HIGH)]
    level = ["P"]
    for j in range(s):
        new = []
        for parent in level:
            for value in range(2):
                child = parent + str(value)
                groups.append([child])
                rules.append((parent, child, "bit%d.%d" % (j, value)))
                new.append(child)
        level = new
    for leaf, formula in zip(level, padded):
        for i, clause in enumerate(formula):
            prev = leaf
            for k, x in enumerate(clause):
                head = "fail" if k == len(clause)-1 else "%s.%d.%d" % (leaf, i, k)
                if head != "fail":
                    groups.append([head])
                rules.append((prev, head, lit(x)))
                prev = head
    groups.append(["fail"])
    for j in range(q):
        copy = "penalty" + str(j)
        groups.append([copy])
        rules.append(("fail", copy, HIGH))
    groups.extend([["bit%d.0" % j, "bit%d.1" % j] for j in range(s)])
    groups.extend([[lit(x), lit(-x)] for x in range(1, v+1)])
    return System(groups, rules), q


def check_structure(system, raw, audit):
    require(audit.owners == system.eligible, "eligible pool derived from F")
    require(audit.n == 2*(audit.u+2) + 2*len(system.rules), "event count")
    indices = {name: i for i, name in enumerate(audit.names)}
    for g, (_, head, _) in enumerate(system.rules):
        p, t = indices["p:" + str(g)], indices["t:" + str(g)]
        for member in system.groups[system.rank[head]]:
            b = audit.owners.index(member)
            require(not (audit.desc[p] >> t & 1) and audit.inputs[b] >> p & 1
                    and audit.outputs[b] >> t & 1, ("unprotected hole", g, member))
    full_arcs = raw[3]
    require(len(audit.cover) <= len(full_arcs) - 2, "cover/declaration count")
    # Count *actual* equal-rank conflicts from independent entry/release ancestry.
    conflicts = {(a, b) for a in range(audit.u) for b in range(a+1, audit.u)
                 if audit.entries[a] & audit.anc[audit.release[b]]
                 and audit.entries[b] & audit.anc[audit.release[a]]}
    expected = {(a, b) for a, x in enumerate(audit.owners)
                for b, y in enumerate(audit.owners) if a < b and system.rank[x] == system.rank[y]}
    require(conflicts == expected, "extra or missing conflict")
    return {"u": audit.u, "n": audit.n, "rules": len(system.rules),
            "declared_full_arcs": len(full_arcs), "hasse_arcs": len(audit.cover),
            "strict_comparabilities": audit.closed, "conflict_edges": len(conflicts)}


def row_truth(rows, mask):
    return all(any(bool(mask >> (abs(k)-1) & 1) == (k > 0) for k in r) for r in rows)


def check_case(name, v, formula, copies, exhaustive):
    system = sat_system(v, formula, copies)
    raw = build(system)
    audit = Audit(raw)
    info = check_structure(system, raw, audit)
    rows = audit.clauses()
    expected_sat, expected_drop = score_opt(v, formula, copies)
    root = audit.owners.index("root")
    witness = exact(rows, audit.u, audit.u, (root+1,))
    require((witness is not None) == expected_sat, (name, "root"))
    if witness is not None:
        require(all(audit.recognize(witness)) and (witness >> root & 1), "root witness")
    observed_drop = optimum(audit, rows)
    require(observed_drop == expected_drop, (name, "objective", observed_drop, expected_drop))
    pools = 0
    if exhaustive:
        min_drop, any_root = audit.u, False
        for mask in range(1 << audit.u):
            keep = {audit.owners[i] for i in bits(mask)}
            observed = audit.recognize(mask)
            require(observed == system.assignments(keep), (name, mask, "window/cycle"))
            require(all(observed) == row_truth(rows, mask), (name, mask, "event CNF"))
            if all(observed):
                min_drop = min(min_drop, audit.u-pop(mask))
                any_root |= bool(mask >> root & 1)
        pools = 1 << audit.u
        require((any_root, min_drop) == (expected_sat, expected_drop), "subset extrema")
    return dict(info, name=name, variables=v, formula=formula, B=copies,
                event_rows=len(rows), powerset_checked=pools, root_realizable=expected_sat,
                min_drop=observed_drop, max_keep=audit.u-observed_drop)


def guard(raw):
    """Make the existing pending state a fixed point of initial safe closure."""
    own, names, rel, arcs, finished = raw
    own, names, rel, arcs = list(own), list(names), dict(rel), set(arcs)
    z0, g, z1, zc = range(len(own), len(own)+4)
    src = [i for i, name in enumerate(names) if name.startswith(("s:", "p:"))]
    own.extend(["blocker", LOW, "blocker", "blocker"])
    names.extend(["z0", "guard", "z1", "zc"])
    rel["blocker"] = zc
    arcs.update([(z0,g), (g,z1), (z1,zc), (g,rel[LOW])])
    arcs.update((g,i) for i in src)
    return own, names, rel, arcs, finished


def all_eligible(raw):
    """Turn each resident into an impossible pair of unstarted owners using interleaving."""
    own, names, rel, arcs, old_finished = raw
    live = [i for i in range(len(names)) if i not in old_finished]
    ids = {i: j for j,i in enumerate(live)}
    owners, labels = [own[i] for i in live], [names[i] for i in live]
    releases = {o:ids[c] for o,c in rel.items()}
    edges = {(ids[i],ids[j]) for i,j in arcs if i in ids and j in ids}
    for d in (LOW,HIGH):
        mate = "mate-" + d
        a, z, b, w, c = range(len(owners),len(owners)+5)
        owners.extend([d,mate,d,mate,mate])
        labels.extend([d+".a",d+".z",d+".b",d+".w",d+".c-mate"])
        releases[mate] = c
        edges.update([(a,z),(z,b),(b,w),(w,c),(b,releases[d])])
    return owners, labels, releases, edges, set()


def audit_all_eligible(sys, label, exhaustive=False):
    base = Audit(build(sys))
    aud = Audit(all_eligible(build(sys)))
    require(aud.u == base.u+4 and aud.n == base.n+10, "all eligible sizes")
    height = [1]*aud.n
    for i in sorted(range(aud.n),key=lambda i: pop(aud.anc[i])):
        height[i] += max((height[j] for j in bits(aud.anc[i])),default=0)
    require(max(height) == 5, "all-eligible height")
    for d in (LOW,HIGH):
        i,j = [aud.owners.index(name) for name in (d,"mate-"+d)]
        require(aud.inputs[i] & aud.outputs[i] & aud.owned[j]
                and aud.inputs[j] & aud.outputs[j] & aud.owned[i]
                and aud.next[i] >> j & 1 and aud.next[j] >> i & 1, "impossible pair")
    require(all(aud.anc[c] & ~aud.owned[i] for i,c in enumerate(aud.release)),
            "all-eligible initial safe closure")
    keep_indices = [aud.owners.index(o) for o in base.owners]
    pool = sum(1 << i for i in keep_indices)
    rows = aud.clauses(pool)
    base_best = base.u-optimum(base,base.clauses())
    full_best = aud.u-optimum(aud,rows)
    require(base_best == full_best, "all-eligible opt")
    if exhaustive:
        for mask in range(1 << aud.u):
            projected = sum(1 << j for j,i in enumerate(keep_indices) if mask >> i & 1)
            truth = not (mask & ~pool) and all(base.recognize(projected))
            require(all(aud.recognize(mask)) == truth == row_truth(rows,mask),
                    ("all-eligible truth table",mask))
    return {"name":label,"u":aud.u,"n":aud.n,"hasse_arcs":len(aud.cover),
            "all_unstarted":True,"poset_height":max(height),"initial_safe_closure_actions":0,
            "max_keep":full_best,"min_drop":aud.u-full_best,
            "powerset_checked":(1 << aud.u) if exhaustive else 0}


def stress_tests():
    system = System([["A"],["D"],["B"],["C"],["E"]],
                    [("A","B","C"),("D","B","E")])
    raw = build(system)
    base = Audit(raw)
    own, names, rel, arcs, done = raw
    def outcome(add, remove, chosen):
        changed = (own,names,rel,(arcs | add)-remove,done)
        a = Audit(changed)
        return all(a.recognize(sum(1 << a.owners.index(x) for x in chosen)))
    ids = {name: i for i, name in enumerate(names)}
    # The alternate choices for the other rule are explicitly supplied in each case.
    kept = ["B","E"]
    edge = (ids["p:0"],ids["s:B"])
    before = outcome(set(),set(),kept)
    after = outcome({edge},set(),kept)
    require(not before and after, "shortcut stress did not change the outcome")
    kept2 = ["B","A","E"]
    edge2 = (ids["p:1"],ids["t:0"])
    before2 = outcome(set(),set(),kept2)
    after2 = outcome(set(),{edge2},kept2)
    require(before2 and not after2, "cross-rule saturation stress")
    guarded = Audit(guard(raw))
    z = 1 << guarded.owners.index("blocker")
    require(guarded.u == base.u+1 and guarded.n == base.n+4, "guard sizes")
    for mask in range(1 << base.u):
        require(guarded.recognize(mask) == base.recognize(mask)
                and not guarded.recognize(mask | z)[0], "guard family changed")
    can_start_resident = any(not guarded.anc[i] and o < 0 for i,o in enumerate(guarded.owner))
    free_release = any(not (guarded.anc[c] & ~guarded.owned[i])
                       for i,c in enumerate(guarded.release))
    require(not can_start_resident and not free_release, "safe closure can start")
    return {"shortcut_via_mid_source":{"keep":kept,"original_USN":before,"mutant_USN":after},
            "missing_cross_rule_arc":{"keep":kept2,"original_USN":before2,"mutant_USN":after2},
            "guarded_powerset_checked":1 << guarded.u,
            "guarded_eligible":guarded.u,"guarded_events":guarded.n,
            "initial_safe_closure_actions":0}


def unary_transfer(N, edges, B):
    groups, rules = [], []
    for v in range(N):
        master = "M%d" % v
        for k in range(1, B):
            copy = "R%d.%d" % (v,k)
            groups.append([copy])
            rules.append((LOW,copy,master))
        groups.append([master])
        rules.append((LOW,master,lit(v+1)))
    for a,b in edges:
        rules.append((LOW, "M%d" % a, lit(-(b+1))))
    groups.extend([[lit(v+1),lit(-(v+1))] for v in range(N)])
    sys = System(groups,rules)
    raw = build(sys)
    aud = Audit(raw)
    info = check_structure(sys,raw,aud)
    rows = aud.clauses()
    independent = [pop(mask) for mask in range(1 << N)
                   if all(not (mask >> a & mask >> b & 1) for a,b in edges)]
    alpha = max(independent)
    keep = aud.u-optimum(aud,rows)
    require(keep == N+B*alpha and aud.u == (B+2)*N
            and aud.n == 4*B*N+4*N+2*len(edges)+4, "unary MIS objective/size")
    return dict(info,vertex_count=N,edges=edges,B=B,alpha=alpha,max_keep=keep)


def weight_audit(v, formula):
    sys = sat_system(v,formula,1)
    audit = Audit(build(sys))
    root = 1 << audit.owners.index("root")
    masks = [mask for mask in range(1 << audit.u) if all(audit.recognize(mask))]
    m = len(normal(formula))
    truth = list(scores(v,formula))
    sizes = []
    for W, cheap in ((7,1),(128,1),(128,0)):
        opt = min((0 if keep & root else W) + cheap*(audit.u-1-pop(keep & ~root))
                  for keep in masks)
        pred = min(W*(s != m) + cheap*(audit.u-1-(v+s+h)) for s,h in truth)
        require(opt == pred, "weighted optimum")
        sizes.append({"root_cost":W,"other_cost":cheap,"optimum":opt})
    return {"formula":formula,"variables":v,"powerset_checked":1 << audit.u,"results":sizes}


def nonempty_case(name,v,formula):
    base = sat_system(v,formula,1)
    # One (root, group, HIGH) hole gates every member of that nonroot rank.
    groups = base.groups[1:-1]
    sys = System(groups,base.rules + [("root",group[0],HIGH) for group in groups[1:]])
    raw = build(sys)
    audit = Audit(raw)
    info = check_structure(sys,raw,audit)
    rows = audit.clauses()
    value = audit.u-optimum(audit,rows)
    sat, drop = score_opt(v,formula,1)
    # When SAT, only root-containing assignments survive, even if the base optimum drops root.
    m = len(normal(formula))
    expected = max([0]+[v+s+h+1 for s,h in scores(v,formula) if s == m])
    require(value == expected and (value>0) == sat, "nonempty strengthening")
    count = 0
    if audit.u <= 12:
        for mask in range(1 << audit.u):
            outcome = audit.recognize(mask)
            require(outcome == sys.assignments({audit.owners[i] for i in bits(mask)}),
                    ("rank-wide gating",name,mask))
            require(all(outcome) == row_truth(rows,mask), ("nonempty/cnf",name,mask))
        count = 1 << audit.u
    return dict(info,name=name,formula=formula,nonempty=sat,max_keep=value,
                powerset_checked=count,ungated_min_drop=drop)


def full_cube(k):
    return [tuple(v*s for v, s in enumerate(sign, 1))
            for sign in itertools.product([-1,1], repeat=k)]


def main():
    two, three = full_cube(2), full_cube(3)
    sets = [("two-sat",2,two[1:]), ("two-unsat",2,two),
            ("three-shared",3,[(1,2,-3),(-1,-2,3)]),
            ("three-unsat",3,three), ("three-one-model",3,three[1:]),
            ("units",2,[(1,),(-1,),(-2,1)]),
            ("empty/tautological",2,[(),(1,-1,2)])]
    cases = []
    for name, v, f in sets:
        for copies in (1,2,4,8):
            u = len(sat_system(v,f,copies).eligible)
            cases.append(check_case(name,v,f,copies,u <= 12))
    # All sign pairs of all 16 two-variable subformulas at B=1.
    for mask in range(16):
        f = [two[i] for i in range(4) if mask >> i & 1]
        cases.append(check_case("two-subformula-%02d" % mask,2,f,1,True))
    compositions = []
    for title, v, inputs in [
            ("single-yes",1,[[(1,)]]),
            ("single-no",1,[[(1,),(-1,)]]),
            ("no/no",2,[two,two[::-1]]),
            ("yes/no",2,[two[1:],two]),
            ("no/yes",2,[two,two[:-1]]),
            ("padded-no/no/no",1,[[(-1,),(1,)]]*3),
            ("padded-no/no/yes",1,[[(1,),(-1,)],[(1,),(-1,)],[(1,),(1,)]]),
            ("proper3-no/no",3,[three,three[::-1]]),
            ("proper3-no/yes",3,[three,three[1:]])]:
        sys, q = kernel_system(v, inputs)
        raw = build(sys)
        aud = Audit(raw)
        info = check_structure(sys,raw,aud)
        rows = aud.clauses()
        expected = any(score_opt(v, f, 1)[0] for f in inputs)
        model = exact(rows, aud.u, q)
        require((model is not None) == expected, ("OR", title))
        if model is not None:
            require(all(aud.recognize(model)) and aud.u-pop(model) <= q, "OR witness")
        pools = 0
        if aud.u <= 15:
            best = aud.u
            for mask in range(1 << aud.u):
                direct = aud.recognize(mask)
                require(all(direct) == row_truth(rows, mask), ("OR/CNF", title, mask))
                require(direct == sys.assignments({aud.owners[i] for i in bits(mask)}),
                        ("OR rows", title, mask))
                if all(direct):
                    best = min(best, aud.u-pop(mask))
            require((best <= q) == expected, "OR exhaustive decision")
            pools = 1 << aud.u
        compositions.append(dict(info,name=title,t=len(inputs),source_formulas=inputs,
                                 budget=q,answer=expected,powerset_checked=pools,event_rows=len(rows)))
    unary = []
    for N in (2,3):
        possible = list(itertools.combinations(range(N),2))
        for graph in range(1 << len(possible)):
            es = [e for k,e in enumerate(possible) if graph >> k & 1]
            for copies in (1,N):
                unary.append(unary_transfer(N,es,copies))
    unary.append(unary_transfer(5,[(0,1),(1,2),(2,3),(3,4),(0,4)],5))
    weights = [weight_audit(2,f) for f in (two, two[1:])]
    stress = stress_tests()
    nonempty = [nonempty_case(name,v,f) for name,v,f in sets]
    lifts = []
    for name,v,f in sets[:5]:
        sys = sat_system(v,f,1)
        lifts.append(audit_all_eligible(sys,name,exhaustive=name in ("two-sat","two-unsat")))
        groups = sys.groups[1:-1]
        gated = System(groups,sys.rules+[("root",group[0],HIGH) for group in groups[1:]])
        lifts.append(audit_all_eligible(gated,name+"-gated"))
    composed, _ = kernel_system(2,[two,two[1:]])
    lifts.append(audit_all_eligible(composed,"OR-composition"))
    output = {"status":"PASS", "violations":0, "python":platform.python_version(),
              "script_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "method":"strict Warshall, Hasse reduction, direct subset W1-W4/cycles; exact DPLL on event-derived W1-W4/cycle rows",
              "SAT_cases":cases, "OR_compositions":compositions,
              "unary_MIS_transfers":unary,"weighted_cases":weights,"stress_controls":stress,
              "nonempty_gated_cases":nonempty,"all_eligible_lifts":lifts,
              "complete_subsets":sum(x["powerset_checked"] for x in cases+compositions+weights+nonempty+lifts)
                                 + stress["guarded_powerset_checked"],
              "SAT_root_answers":dict(Counter(str(x["root_realizable"]) for x in cases))}
    path = Path(__file__).resolve().with_name("verification_summary.json")
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PASS", len(cases), "SAT/B cases,", len(compositions), "OR cases,",
          output["complete_subsets"], "direct subsets;", path.name)


if __name__ == "__main__":
    main()

