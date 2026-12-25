"""Exact funnel reduction and clique/5-cycle inequalities on the actual extracted residual."""
from time import perf_counter
from native import core,run_native
from topology import graph_sets
def cuts(g):
    triples=set();pentagons=set()
    for a in range(len(g)):
        for b in g[a]:
            if b<=a:continue
            for c in g[b]:
                if c<=a or b==c:continue
                if c in g[a]:
                    triples.add(tuple(sorted((a,b,c))));continue
                for d in g[c]:
                    if d<=a or d==b or d in g[a] or d in g[b]:continue
                    for e in g[a]&g[d]:
                        if e in (b,c) or e<=a or e in g[b] or e in g[c]:continue
                        pentagons.add(tuple(sorted((a,b,c,d,e))))
    return triples,pentagons
def run(raw,cap):
    from ortools.sat.python import cp_model as cp
    start=perf_counter();k=core(raw)
    m=cp.CpModel();x=[m.new_bool_var('v%d'%i) for i in range(k['n'])]
    for a,b in k['edges']:m.add(x[a]+x[b]<=1)
    t,p=cuts(graph_sets(k))
    for a in t:m.add_at_most_one([x[i] for i in a])
    for a in p:m.add(sum(x[i] for i in a)<=2)
    m.maximize(sum(x));solver=cp.CpSolver()
    solver.parameters.num_search_workers=1;solver.parameters.random_seed=1701
    # Reserve time for the second replay of root contraction and event verification.
    solver.parameters.max_time_in_seconds=max(.001,cap-(perf_counter()-start)-1.2)
    r=solver.solve(m);st=solver.status_name(r)
    out=dict(status=st,objective=None,witness=None,audit=None,stats=dict(branches=solver.num_branches,
        bound=solver.best_objective_bound,triangles=len(t),chordless_five=len(p)))
    if r in (cp.OPTIMAL,cp.FEASIBLE):
        choice=[i for i in range(k['n']) if solver.value(x[i])]
        lifted=run_native(raw,'full',cap,mode=2,choice=choice)
        assert lifted['audit'] and lifted['objective']==len(choice)+k['projected_pairs']+k['internal_offset']
        out.update(witness=lifted['witness'],objective=lifted['objective'],audit=True,
                   upper=k['internal_offset']+k['projected_pairs']+solver.best_objective_bound)
    out['elapsed']=perf_counter()-start
    if out['elapsed']>cap:out['status']='TIMEOUT'
    return out

