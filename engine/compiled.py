"""Exact unit-reward or specified-owner optimization on an already compiled conflict system."""
from usn_opt import B, BP, Engine, I, IP, P, checked, lib

def solve_compiled(size, clauses, conflicts, *, root=None, time_limit=None, bidir_branch=True):
    """Clauses (head, bodies) mean kept(head) implies at least one kept body, with arity 0..2."""
    if size<0 or (root is not None and not 0<=root<size):
        raise ValueError("invalid size or root")
    def vertex(v):
        if type(v) is not int or not 0<=v<size:
            raise ValueError("owner index outside compiled universe")
        return v
    rows=[];unary=True
    for head,bodies in clauses:
        body=tuple(dict.fromkeys(vertex(v) for v in bodies))
        if len(body)>2:raise ValueError("compiled clause exceeds arity two")
        rows.extend((vertex(head),*body,*([-1]*(2-len(body)))))
        unary=unary and len(body)<=1
    edges=[]
    for a,b in conflicts:
        if a==b:raise ValueError("conflict endpoints must differ")
        edges.extend((vertex(a),vertex(b)))
    raw=dict(candidates=list(range(size)),own=[v//2 for v in range(2*size)],
             entries=[[2*v] for v in range(size)],releases=[2*v+1 for v in range(size)],
             declared=[(2*v,2*v+1) for v in range(size)])
    engine=Engine(raw)
    engine.set_time_limit(time_limit)
    fn=lib.usn_compiled
    fn.argtypes=[P,I,IP,I,IP,I,I,I,BP];fn.restype=I
    result=(B*size)()
    checked(fn(engine.handle,len(rows)//3,(I*len(rows))(*rows),len(edges)//2,(I*len(edges))(*edges),
               int(unary),-1 if root is None else root,int(bidir_branch),result))
    selected=frozenset(i for i,on in enumerate(result) if on)
    return selected,engine.stats()
