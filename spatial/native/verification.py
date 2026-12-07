"""Independent Python verifier, reconstructing ancestry and covers from declarations."""
from collections import deque
from graphlib import TopologicalSorter

def indexed(table, key):
    if isinstance(table, dict):
        return table[key] if key in table else table[str(key)]
    return table[key]


def preprocess(raw):
    n = len(raw["own"])
    pred = [set() for _ in range(n)]
    succ = [set() for _ in range(n)]
    for a, b in raw["declared"]:
        pred[b].add(a)
        succ[a].add(b)
    order = tuple(TopologicalSorter(dict(enumerate(pred))).static_order())
    desc, anc = [0]*n, [0]*n
    for v in order:
        for a in pred[v]:
            anc[v] |= (1 << a) | anc[a]
    for v in reversed(order):
        for b in succ[v]:
            desc[v] |= (1 << b) | desc[b]
    covers = [(a, b) for a in order for b in succ[a] if not (desc[a] & anc[b])]
    return desc, covers


def verify(raw, selected, *, require_acyclic=True, prepared=None):
    reach, covers = preprocess(raw) if prepared is None else prepared
    selected = set(selected)
    if not selected <= set(raw["candidates"]):
        return False
    own = raw["own"]
    adj = {v: set() for v in selected}
    inc = {v: set() for v in selected}
    out = {v: set() for v in selected}
    for p, t in covers:
        a, b = own[p], own[t]
        if a == b:
            continue
        if a in adj:
            if b in adj:
                adj[a].add(b)
            else:
                out[a].add(t)
        elif b in inc:
            inc[b].add(p)
    if require_acyclic:
        degree = {v: 0 for v in adj}
        for row in adj.values():
            for w in row:
                degree[w] += 1
        queue = deque(v for v, d in degree.items() if d == 0)
        removed = 0
        while queue:
            v = queue.popleft()
            removed += 1
            for w in adj[v]:
                degree[w] -= 1
                if degree[w] == 0:
                    queue.append(w)
        if removed != len(adj):
            return False
    # Direct per-source scan: all reachable release and outgoing event obligations
    # are tested for the entry cone and for each actual incoming boundary event.
    terminals = {v: (1 << indexed(raw["releases"], v)) | sum(1 << t for t in out[v])
                 for v in adj}
    for i in adj:
        targets, todo = {i}, [i]
        needed = 0
        while todo:
            j = todo.pop()
            needed |= terminals[j]
            for w in adj[j] - targets:
                targets.add(w)
                todo.append(w)
        cone = 0
        for e in indexed(raw["entries"], i):
            cone |= reach[e]
        if needed & ~cone or any(needed & ~reach[p] for p in inc[i]):
            return False
    return True

