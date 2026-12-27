"""Independent area, commitment, and locked initial-state checks for nested bay widths."""
import json
import os
import sys
from bootstrap import ROOT,atomic,inputs
from run import all_jobs
from core import Instance
from spectrum_reference import spectrum
from verification import verify as verify_selection
from dual import screen,capacity
from independent_area import verify,check_relaxed_word
from usn_spatial_solver import prepare_model

def work(cpu):
    assert os.sched_getaffinity(0)=={cpu}
    import z3
    z3.set_param('parallel.enable',False)
    z3.set_param('smt.threads',1)
    for lane,c,s,rep,m,b,cl in all_jobs(inputs()):
        if s!='s4a' or lane!=cpu:
            continue
        p=ROOT/'checks/sensitivity'/(c['case_id']+'.json')
        if p.exists():
            continue
        d=c['model']
        prepare_model(d)
        area=screen(d,2.)
        cert=verify(d,area) if area['status']=='NO' else None
        if area['status']=='RELAXED_FIT':
            check_relaxed_word(d,area)
        inst=Instance(d)
        spec=spectrum(inst)
        for budget,row in spec['budgets'].items():
            g,chosen=inst.select(tuple(map(tuple,row['edges'])))
            assert row['r']==len(row['edges'])<=int(budget) and len(inst.U)-row['q']==len(chosen)
            assert verify_selection(dict(inst.raw,declared=g.edges),row['selected'])
        assert spec['esn']['status']=='OPTIMAL'
        atomic(p,dict(case_id=c['case_id'],base_id=c['base_id'],model_sha256=c['model_sha256'],cpu=cpu,
                     model=d,delta_width=c['delta_width'],area_delta=c['area_delta'],bay_index=c['bay_index'],
                     moved_edge=c['moved_edge'],capacity=capacity(d['regions']),standalone=area,
                     independent_certificate=cert,U=len(inst.U),spectrum=spec))
if __name__=='__main__':
    work(int(sys.argv[1]))
