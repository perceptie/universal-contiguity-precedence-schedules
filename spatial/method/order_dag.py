"""Event partial orders shared by the encoder and span reconstruction."""

class DAG:
    """Integer event identifiers remain stable under contraction and refinement."""
    def __init__(self, nodes, edges):
        self.nodes = tuple(sorted(nodes))
        self.edges = tuple(sorted(set(edges)))
        ps = {v: set() for v in self.nodes}
        ns = {v: set() for v in self.nodes}
        for a,b in self.edges:
            ps[b].add(a)
            ns[a].add(b)
        deg = {v:len(p) for v,p in ps.items()}
        queue = [v for v in self.nodes if not deg[v]]
        anc = dict.fromkeys(self.nodes, 0)
        lo = dict.fromkeys(self.nodes, 1)
        for u in queue:
            for v in sorted(ns[u]):
                anc[v] |= anc[u] | (1<<u)
                lo[v] = max(lo[v], lo[u]+1)
                deg[v] -= 1
                if not deg[v]:
                    queue.append(v)
        if len(queue) != len(self.nodes):
            raise ValueError('cyclic quotient')
        self.order, self.anc, self.lo = queue, anc, lo
        self.hi = dict.fromkeys(self.nodes,len(queue))
        for u in reversed(queue):
            for v in ns[u]:
                self.hi[u] = min(self.hi[u],self.hi[v]-1)
        self.ins = {u:set() for u in self.nodes}
        self.outs = {u:set() for u in self.nodes}
        for v in self.nodes:
            indirect = 0
            for p in ps[v]:
                indirect |= anc[p]
            for p in ps[v]:
                if not indirect >> p & 1:
                    self.ins[v].add(p)
                    self.outs[p].add(v)

    def before(self, a, b):
        return bool(self.anc[b] >> a & 1)

    def project(self, units):
        return DAG(set(units.values()), ((units[a],units[b]) for a,b in self.edges if units[a]!=units[b]))

    def boundary(self, group):
        return (set.union(*(self.ins[t] for t in group))-group,
                set.union(*(self.outs[t] for t in group))-group)


