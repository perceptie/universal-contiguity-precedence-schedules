"""Per-input independent validation and reconstruction of the frozen spectrum and pair census."""
import fcntl
import gzip
import json
import os
import sys
from collections import Counter
from bootstrap import ROOT, inputs, atomic
from run import metadata, CPUS
import z3
from core import Instance, esn, DAG, esn_graph
from pairs import enumerate_pairs
from unified import full, simultaneous, unique_sink, native
from verification import verify
from independent_area import verify as verify_area, check_relaxed_word
from dual import screen
from usn_spatial_solver import prepare_model, audit_positive
from spatial_benchmarks import cycles, shipyard, robot
from contact_projection_e2e import native_selection
import usn_spatial_solver as frozen


def spectrum_check(c,old,oldpairs):
    inst=Instance(c['model'])
    assert old['model_sha256']==c['model_sha256'] and old['U']==len(inst.U)
    from spectrum_reference import spectrum
    fresh=spectrum(inst)
    stats={}
    for b,label in fresh['budgets'].items():
        edges=tuple(map(tuple,label['edges']))
        graph,sel=inst.select(edges)
        chosen=set(label['selected'])
        assert len(edges)==len(set(edges))==label['r']<=int(b)
        assert len(chosen)==len(sel)==len(inst.U)-label['q']
        assert verify(dict(inst.raw,declared=graph.edges),chosen)
        stats[b]=dict(q=label['q'],commitments=label['r'],fixed_dag_optimum=len(sel),
                      edges=edges,selected=sorted(chosen))
    optimum,info=esn(inst,90,True)
    assert info['status']=='OPTIMAL' and len(optimum)==info['retained_upper']
    assert len(inst.U)-len(optimum)==old['esn']['q']
    bans,arcs=esn_graph(inst)
    old_keep=set(old['esn']['selected'])
    assert len(old_keep)==len(optimum) and not old_keep&bans
    DAG(old_keep,[(a,b) for a,b in arcs if a in old_keep and b in old_keep])
    s,_=full(inst)
    whole_units=inst.units(s)
    promoted,units,sub=simultaneous(inst,s)
    census=enumerate_pairs(inst)
    assert json.loads(json.dumps(census['mutual']))==oldpairs['mutual']
    assert census['adjacent_disjoint_failed_pairs']==oldpairs['adjacent_disjoint_failed_pairs']
    # Assay all mutually repairing pairs using exactly the private-sink selector
    # used in the measured architecture. Overlapping pairs need separate pools.
    fixed={(i,tuple(sorted(ev))) for i,ev in sub['groups']}
    q=inst.g.project(whole_units)
    pair_witnesses=[]
    for pair in census['mutual']:
        pool=[(i,tuple(ev)) for i,ev in pair]
        raw=unique_sink(q,pool)
        weights=[len(ev)-1 for _,ev in pool]
        pick,_=native(raw,weights)
        singleton=[verify(raw,[k]) for k in range(2)]
        assert singleton==[False,False] and pick=={0,1} and verify(raw,[0,1])
        pair_witnesses.append(dict(groups=pool,singletons=singleton,selected=sorted(pick),
                  rank_gain=sum(weights),present_in_timed_dictionary_winner=set(pool)<=fixed))
    return dict(case_id=c['case_id'],regime=c['regime'],n=c['n'],model_sha256=c['model_sha256'],
                U=len(inst.U),budgets=stats,frozen_budget_q={k:v['q'] for k,v in old['budgets'].items()},
                greedy_trace=fresh['trace'],esn=dict(q=old['esn']['q'],selected=sorted(old_keep),
                    verified_optimum=len(optimum),dfvs_size=len(inst.U-bans)-len(optimum),**info),
                exact_full=sorted(s),whole_rank=len(set(whole_units.values())),q_full=len(inst.U-s),
                subblock_rank=len(set(units.values())),groups=sub['groups'],q_subblock=len(inst.U-promoted),
                mutual=census['mutual'],mutual_witnesses=pair_witnesses,
                adjacent_disjoint_failed_pairs=census['adjacent_disjoint_failed_pairs'])


def interface_check(c):
    inst=Instance(c['model'])
    m=inst.m
    st=frozen.event_structure(m)
    tg=set(frozen.canonical_target_interfaces(m,inst.state,st,lambda:120.)['serial'])
    chosen,_=native_selection(m,inst.state,st,inst.U,tg,'buffered',lambda:120.)
    assert verify(dict(inst.raw,declared=inst.g.edges),chosen)
    return dict(U=len(inst.U),tg=sorted(tg),selected=sorted(chosen),q=len(inst.U-chosen))


def main(cpu):
    assert cpu in CPUS and os.sched_getaffinity(0)=={cpu} and os.nice(0)==10
    lock=(ROOT/f'logs/lane-{cpu}.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    z3.set_param('parallel.enable',False);z3.set_param('smt.threads',1)
    old={r['case_id']:r for r in json.loads((ROOT/'frozen/spectrum_reference.json').read_bytes())}
    oldpairs=json.load(gzip.open(ROOT/'frozen/pairs_reference.json.gz'))
    atomic(ROOT/f'logs/audit-{cpu}-start.json',metadata(cpu,'audit'))
    for c in inputs()[CPUS.index(cpu)::len(CPUS)]:
        cid=c['case_id']
        path=ROOT/'checks/dual'/(cid+'.json')
        if not path.exists():
            if c['formal'] and c['regime'] in ('R1','R2','R3'):
                regenerated={'R1':shipyard,'R2':robot,'R3':cycles}[c['regime']]
                assert c['model_sha256'] in [regenerated(c['n'],v)['model_sha256'] for v in (False,True)]
            witness=c.get('reference_witness')
            events=None if witness is None else audit_positive(prepare_model(c['model']),witness)
            if c['known']==['YES']:assert events is not None
            out=screen(c['model'],2.0)
            cert=None
            if out['status']=='NO':
                assert events is None and c['known']!=['YES']
                cert=verify_area(c['model'],out)
            if out['status']=='RELAXED_FIT':check_relaxed_word(c['model'],out)
            atomic(path,dict(case_id=cid,regime=c['regime'],n=c['n'],cpu=cpu,model_sha256=c['model_sha256'],
                       source=c['source'],frozen_verdict=c['known'],archive_yes_records=c['archive_yes_records'],
                       historical_witness_events=events,standalone=out,independent_certificate=cert,
                       interface=interface_check(c) if c['formal'] else None))
        if c['regime'] in ('R4','R5'):
            path=ROOT/'checks/spectrum'/(cid+'.json')
            if not path.exists():atomic(path,spectrum_check(c,old[cid],oldpairs[cid]))
    atomic(ROOT/f'logs/audit-{cpu}-finish.json',metadata(cpu,'audit'))


if __name__=='__main__':main(int(sys.argv[1]))

