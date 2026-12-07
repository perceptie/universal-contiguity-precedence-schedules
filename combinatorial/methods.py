"""Raw-public and construction-specific compiled tracks use separate timing records."""
import ctypes as C
from time import perf_counter
from native import ROOT,counts,options,run_native,v2,v3,verify
from events import digest
def cp_or_rank(p,method,decision,remaining,stats):
    u=p['u'];root=p['root']
    if method=='cp':
        from ortools.sat.python import cp_model as cp
        m=cp.CpModel();x=[m.new_bool_var('x%d'%i) for i in range(u)]
        for h,a,b in p['clauses']:m.add_bool_or([~x[h]]+[x[z] for z in (a,b) if z>=0])
        for a,b in p['pairs']:m.add_bool_or([~x[a],~x[b]])
        m.maximize(x[root] if decision else sum(x))
        s=cp.CpSolver();s.parameters.num_search_workers=1;s.parameters.random_seed=1701
        if remaining()<=0:return 'TIMEOUT',None
        s.parameters.max_time_in_seconds=remaining();r=s.solve(m)
        stats.update(branches=s.num_branches,conflicts=s.num_conflicts,bound=s.best_objective_bound)
        return s.status_name(r),([i for i in range(u) if s.value(x[i])] if r in (cp.OPTIMAL,cp.FEASIBLE) else None)
    import z3
    m=z3.Optimize();x=[z3.Bool('x%d'%i) for i in range(u)]
    for h,a,b in p['clauses']:m.add(z3.Or(z3.Not(x[h]),*[x[z] for z in (a,b) if z>=0]))
    for a,b in p['pairs']:
        ra,rb=z3.Ints('rank%d rank%d'%(a,b))
        m.add(ra>=0,ra<2,rb>=0,rb<2,z3.Implies(z3.And(x[a],x[b]),ra<rb),z3.Implies(z3.And(x[a],x[b]),rb<ra))
    obj=z3.If(x[root],1,0) if decision else z3.Sum([z3.If(e,1,0) for e in x]);goal=m.maximize(obj)
    if remaining()<=0:return 'TIMEOUT',None
    m.set(timeout=max(1,int(1000*remaining())));r=m.check()
    for k,val in m.statistics():
        if 'decision' in k:stats[k]=val
    if r!=z3.sat:return 'UNKNOWN',None
    model=m.model();sel=[i for i in range(u) if z3.is_true(model.eval(x[i],model_completion=True))]
    return ('OPTIMAL' if str(goal.lower())==str(goal.upper())==str(model.eval(obj)) else 'FEASIBLE'),sel
def benchmark(raw,p,method,task,track,cap,stage=lambda name: None):
    decision=task!='max';root=p['root'];weights=[int(i==root) for i in range(p['u'])] if decision else None
    if track=='raw' and method in ('v2','full','-conflict_horn_fp','-bidir'):
        return run_native(raw,method,cap,weights)
    start=perf_counter();remaining=lambda:cap-(perf_counter()-start);stats={};sel=None
    try:
        if track=='raw':
            # The unified compiler supplies the same raw rows and graph to CP-SAT and HiGHS.
            from baselines import modern
            stage('event preprocessing')
            eng=v3.Engine(raw)
            stats['preprocessing_s']=perf_counter()-start
            stage('compilation')
            eng.set_time_limit(max(0,remaining()));rules,_=eng.compile()
            stats['compile_s']=perf_counter()-start
            stage('model and search')
            status,sel,more=modern(eng,raw,'CP-SAT-Conflict' if method=='cp' else 'Z3-Rank',
                                    rules,weights or [1]*p['u'],remaining,1701)
            stats.update(more)
        elif method in ('cp','z3'):
            stage('compiled model and search')
            status,sel=cp_or_rank(p,method,decision,remaining,stats)
        else:
            stage('compiled model and search')
            mod=v2 if method=='v2' else v3
            if mod is v3:options('full' if method=='-bidir' else method)
            # Model holds the clock/statistics only. This track starts with owner rows ready.
            u=p['u'];empty=dict(candidates=list(range(u)),own=[i//2 for i in range(2*u)],
                 releases=[2*i+1 for i in range(u)],entries=[[2*i] for i in range(u)],declared=[(2*i,2*i+1) for i in range(u)])
            eng=mod.Engine(empty);eng.set_time_limit(max(0,remaining()))
            toints=lambda rows:(mod.I*sum(map(len,rows)))(*(a for row in rows for a in row))
            out=(mod.B*u)();rows=p['clauses'];edges=p['pairs']
            fn=mod.lib.probe_compiled if mod is v2 else mod.lib.usn_compiled
            fn.argtypes=[mod.P,mod.I,mod.IP,mod.I,mod.IP,mod.I,mod.I,mod.I,mod.BP]
            try:mod.checked(fn(eng.handle,len(rows),toints(rows),len(edges),toints(edges),
                         int(all(c<0 for h,a,c in rows)),root if decision else -1,method!='-bidir',out))
            finally:stats.update(counts(eng,mod is v3))
            sel=[i for i,on in enumerate(out) if on];status='OPTIMAL'
    except TimeoutError:status='TIMEOUT'
    search=perf_counter()-start
    if sel is not None:
        stage('event audit')
        assert verify(raw,sel),(track,method,task)
    elapsed=perf_counter()-start
    if elapsed>cap:status='TIMEOUT'
    return dict(status=status,witness=None if sel is None else sorted(sel),audit=True if sel is not None else None,
                elapsed=elapsed,solve_s=search,audit_s=elapsed-search,stats=stats,
                objective=None if sel is None else (int(root in sel) if decision else len(sel)))

