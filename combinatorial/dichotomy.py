"""Regenerate event DAGs and independent SAT/closure references from registered formulas."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from events import instance, digest, sat_oracle
from two_event import phased_sat, two_event_raw, triangle_lift

def two_event(v,formula,gated):
    p=phased_sat(v,formula,gated=gated,already_partite=True)
    owners,_,release,arcs,done=triangle_lift(two_event_raw(p))
    assert not done
    names=list(release);index={owner:i for i,owner in enumerate(names)}
    raw=dict(candidates=list(range(len(names))),own=[index[o] for o in owners],
             releases=[release[o] for o in names],entries=[[] for _ in names],declared=sorted(arcs))
    for i,o in enumerate(owners):
        if i!=release[o]:raw['entries'][index[o]].append(i)
    assert len(owners)==2*len(names) and all(len(e)==1 for e in raw['entries'])
    return raw,dict(root=index['root'],u=len(names))

def unary_root(p):
    required={p['root']}
    while True:
        old=len(required)
        for h,a,b in p['clauses']:
            assert b<0
            if h in required:
                if a<0:return False
                required.add(a)
        if len(required)==old:break
    return not any(a in required and b in required for a,b in p['pairs'])

@lru_cache(maxsize=1)
def build_case(v,formula,kind,realization):
    if realization=='two-event':return two_event(v,formula,'gated' in kind)
    return instance(v,formula,kind)

def materialize(spec):
    raw,p=build_case(spec['v'],tuple(tuple(c) for c in spec['formula']),spec['kind'],spec['realization'])
    if not getattr(materialize,'last_key',None)==spec['case']:
        assert digest(raw)==spec['sha256'] and digest(p)==spec['compiled_sha256']
        materialize.last_key=spec['case']
    return raw,p

def evaluate(job,spec,data,stage=lambda name: None):
    from native import v3, v2, options, verify, counts
    from methods import benchmark
    from time import perf_counter
    names={'USN-Opt':'full','USN-Opt-v2':'v2','CP-SAT-Conflict':'cp','Z3-Rank':'z3','-conflict_horn_fp':'-conflict_horn_fp'}
    method=names[job['method']]
    raw,p=data;task=job['task'];track=job['track']
    if track=='raw' and method in ('full','-conflict_horn_fp','v2'):
        mod=v2 if method=='v2' else v3
        if mod is v3:options(method)
        start=perf_counter();stage('event preprocessing');engine=mod.Engine(raw);prep=perf_counter()-start
        weights=[int(i==p['root']) for i in range(p['u'])] if task!='max' else None
        engine.set_time_limit(max(0, job['cap']-(perf_counter()-start)))
        sel=None
        stage('native closure, compilation and search')
        try:
            sel,_=engine.solve(weights)
            status='OPTIMAL'
        except TimeoutError:status='TIMEOUT'
        finished=perf_counter();basis=None
        if mod is v3:
            basis=engine.basis_seconds()
        if sel is not None:
            stage('event audit')
            if not verify(raw,sel):raise ValueError('event verifier rejected native witness')
        elapsed=perf_counter()-start
        result=dict(status=status,witness=None if sel is None else sorted(sel),
            objective=None if sel is None else (len(sel) if task=='max' else int(p['root'] in sel)),
            audit=True if sel is not None else None,elapsed=elapsed,prep_s=prep,basis_s=basis,
            search_other_s=None if basis is None else finished-start-prep-basis,solve_s=finished-start,audit_s=elapsed-(finished-start),stats=counts(engine,mod is v3))
    else:
        result=benchmark(raw,p,method,task,track,job['cap'],stage)
        if track=='raw' and 'compile_s' in result['stats']:
            result['compile_s']=result['stats']['compile_s']
            result['search_other_s']=result['solve_s']-result['compile_s']
    sol=result.get('witness')
    if sol is not None and task=='nonempty' and bool(sol)!=bool(result['objective']):
        raise ValueError('gated witness disagrees with root')
    if result['status']=='OPTIMAL' and task!='max' and spec.get('decision') is not None:
        if result['objective']!=int(spec['decision']):raise ValueError('independent decision oracle mismatch')
    return result
