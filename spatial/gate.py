"""Gate all large calls on a fresh BFS oracle and original-event replay audit."""
from collections import Counter
from bootstrap import ROOT,atomic,inputs
from run import all_jobs
from usn_spatial_solver import prepare_model,audit_positive
import json

def gate():
    cases=inputs()
    expected={(c['case_id'],m,b,cl):cpu for cpu,c,s,r,m,b,cl in all_jobs(cases) if s=='control'}
    records={}
    totals=Counter()
    checks={c['case_id']:(c,prepare_model(c['model'])) for c in cases if c['regime']=='audit'}
    for p in (ROOT/'rows/control').glob('*.json'):
        r=json.loads(p.read_bytes())
        cid=r['case_id']
        c,prepared=checks[cid]
        k=(cid,r['method'],r['backend'],r['closure'])
        assert k not in records and expected[k]==r['cpu'] and c['model_sha256']==r['model_sha256']
        assert r['status']==c['expected']
        totals[r['status']]+=1
        if r['status']=='YES':
            assert r['audited'] and audit_positive(prepared,r['witness'])==r['audit_events']
            totals['actions']+=r['audit_events']
        records[k]=r['status']
    assert len(records)==len(expected)==702
    assert set(records)==set(expected) and len(checks)==39
    atomic(ROOT/'logs/control_gate.json',dict(inputs=39,runs=702,backends=['CP','Z3','HiGHS-MILP'],
         counts=totals,replay_violations=0,bfs_disagreements=0))
if __name__=='__main__':gate()
