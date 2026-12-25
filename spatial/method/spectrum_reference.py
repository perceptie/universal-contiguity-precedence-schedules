"""Per-input A/B profiles. Model copies and chosen commitments are fully recoverable."""
from core import *
from subblock import partial,sample


def spectrum(inst):
    g,s=inst.select()
    trace=[dict(r=0,q=len(inst.U-s),edges=[],selected=sorted(s))]
    steps=()
    for k in range(1,17):
        candidates=inst.candidates(g,s)
        if not candidates:
            break
        # Compare at most 8 directed W4 repairs, then prefer high bottleneck score.
        tests=[]
        for p,t in candidates[:8]:
            gg,ss=inst.select(steps+((p,t),))
            tests.append((len(ss),(p,t),gg,ss))
        size,pair,gg,ss=max(tests,key=lambda v:v[0])
        if size<len(s):
            break
        steps+=(pair,)
        g,s=gg,ss
        trace.append(dict(r=k,q=len(inst.U-s),edges=steps,selected=sorted(s)))
    front={}
    for r in (0,1,2,4,8,16):
        row=min((t for t in trace if t['r']<=r),key=lambda t:(t['q'],t['r']))
        front[str(r)]=row
    chosen,info=esn(inst,45,True)
    return dict(budgets=front,trace=trace,esn=dict(q=len(inst.U-chosen),selected=sorted(chosen),**info))


def measure_more(c):
    inst=Instance(c['model'])
    g,s=inst.select()
    encodings={}
    for code,mode in [('AS','suffix'),('AP','prefix')]:
        units,_=partial(inst,mode)
        encodings[code]={}
        for backend in ('CP','Z3'):
            rec={}
            solve_leaf(inst,g,s,units,backend,float('inf'),rec,True)
            encodings[code][backend]=rec['model']
    return dict(case_id=c['case_id'],model_sha256=c['model_sha256'],encodings=encodings)


def measure(c):
    inst=Instance(c['model'])
    g,s=inst.select()
    frozen_ref=next(r for r in c['runs'] if r['method']=='USN' and 'q' in r)
    assert len(inst.U-s)==frozen_ref['q'] and inst.state.done==frozen_ref['frontier_done']
    sub={}
    for mode in ['suffix','prefix','general']:
        units,groups=partial(inst,mode)
        sub[mode]=dict(rank_units=len(set(units.values())),groups=groups,
                       touched=sorted({p['owner'] for p in groups}),
                       span_samples=[sample(inst,groups,20261201+k) for k in range(4)] if groups else [])
    encodings={}
    for method,units in [('D0',inst.units(s)),('A',partial(inst,'general')[0])]:
        encodings[method]={}
        for backend in ('CP','Z3'):
            rec={}
            solve_leaf(inst,g,s,units,backend,float('inf'),rec,True)
            encodings[method][backend]=rec['model']
    spec=spectrum(inst)
    return dict(case_id=c['case_id'],n=c['n'],regime=c['regime'],model_sha256=c['model_sha256'],
                U=len(inst.U),unstarted=sorted(inst.U),resident_count=len(inst.state.active),q0=len(inst.U-s),
                selected=sorted(s),frozen_selected=frozen_ref['selected'],original_ranks=len(g.nodes),
                baseline_ranks=len(set(inst.units(s).values())),sub=sub,spectrum=spec,encodings=encodings)

