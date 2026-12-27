"""Recover deterministic formula counts when a timed row expired before its model-build snapshot."""
import csv
import hashlib
import json
import os
import sys
from collections import defaultdict
from bootstrap import ROOT,inputs,atomic
import contact_projection_e2e as spatial
import z3
from bounded import bounded

def work(cpu):
    assert os.sched_getaffinity(0)=={cpu} and os.nice(0)==10
    z3.set_param('parallel.enable',False);z3.set_param('smt.threads',1)
    cases={c['case_id']:c for c in inputs()}
    cells=defaultdict(list)
    for p in (ROOT/'rows/s2').glob('*.json'):
        r=json.loads(p.read_bytes())
        cells[r['case_id'],r['backend'],r['method']].append(r)
    missing=[k for k,rs in sorted(cells.items()) if not any('variables' in r.get('model',{}) for r in rs)]
    for cid,be,geo in missing[cpu-28::24]:
        path=ROOT/'checks/s2_build_only'/f'{cid}__{be}__{geo}.json'
        if path.exists():continue
        def construct(snap):
            attr='cp_solve' if be=='CP' else 'z3_solve'
            original=getattr(spatial,attr)
            def only(form,remaining,stats,seed):
                def built():
                    remaining()
                    raise spatial.Deadline
                return original(form,built,stats,seed)
            setattr(spatial,attr,only)
            return spatial.solve(cases[cid]['model'],'USN',be,180.,True,0,snapshot=snap,
                                 selector='buffered',geometry=geo)
        r,expired=bounded(construct,180.)
        assert not expired and 'variables' in r['model']
        atomic(path,dict(case_id=cid,backend=be,method=geo,cpu=cpu,model_sha256=cases[cid]['model_sha256'],
             selected=r['selected'],model=r['model'],separate_build_seconds=r['seconds'],solve_attempted=False))

def tabulate():
    cells=defaultdict(list)
    for p in sorted((ROOT/'rows/s2').glob('*.json')):
        r=json.loads(p.read_bytes())
        cells[r['case_id'],r['backend'],r['method']].append(r)
    cases={c['case_id']:c for c in inputs()}
    paired={};supplemental=0
    for (cid,be,geo),rs in sorted(cells.items()):
        evidence=[r for r in rs if 'variables' in r.get('model',{})]
        rows=evidence
        if not evidence:
            p=ROOT/'checks/s2_build_only'/f'{cid}__{be}__{geo}.json'
            rows=[json.loads(p.read_bytes())];supplemental+=1
        trial=rows[0]
        chosen=trial['selected']
        assert all(r['selected']==chosen and r['model']['variables']==trial['model']['variables'] for r in rows)
        interface=json.loads((ROOT/'checks/dual'/(cid+'.json')).read_bytes())['interface']
        assert chosen==interface['selected']
        v=paired.setdefault((cid,be),dict(case_id=cid,n=cases[cid]['n'],regime=cases[cid]['regime'],backend=be,
            model_sha256=trial['model_sha256'],selected=chosen,q=interface['q']))
        assert v['selected']==chosen
        for name in ('variables','constraints','macro_coordinate_variables','ir_variables'):
            v[geo+'_'+name]=trial['model'][name]
        v[geo+'_timed_snapshots']=len(evidence)
        v[geo+'_count_source']='timed snapshot' if evidence else 'separate encoding only'
    records=list(paired.values())
    assert len(records)==284
    for r in records:
        assert r['contact_macro_coordinate_variables']==0
        r['delta_variables']=r['contact_variables']-r['explicit_variables']
        r['selected']=json.dumps(r['selected'],separators=(',',':'))
    with (ROOT/'s2_backend_models.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=records[0]);w.writeheader();w.writerows(records)
    atomic(ROOT/'logs/s2_models_audit.json',dict(paired_models=len(records),model_backend_encodings=2*len(records),
            independently_rebuilt=supplemental,missing_counts=0,selection_mismatches=0))

if __name__=='__main__':
    if sys.argv[1]=='table':tabulate()
    else:work(int(sys.argv[1]))

