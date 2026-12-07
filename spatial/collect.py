"""Fail-closed matrix accounting, original-event replays, independent certificate checks and tables."""
import csv
import json
from collections import defaultdict
from statistics import median
from bootstrap import ROOT

STAGES=('input_structure','closure','selection','shared_encoding','backend_encoding','solve_and_read_model','expansion','independent_audit')
METHODS=('Full','TG','USN-Full','USN-SubBlock','USN-PrimalDual')


def read(path):return json.loads(path.read_bytes())


def csvfile(name,rows):
    with (ROOT/name).open('w',newline='') as f:
        fields=dict.fromkeys(k for row in rows for k in row)
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader();w.writerows(rows)


def key(r):return (r['suite'],r['case_id'],r['rep'],r['method'],r['backend'],r['closure'])


def safe_med(values):
    v=[x for x in values if x is not None]
    return median(v) if v else None


def capped(r):
    return 30. if r['status']=='UNKNOWN' else r['seconds']


def flatten(r):
    flat={k:r.get(k) for k in ('suite','phase','row_written_utc','case_id','model_sha256','regime','n','rep','method','backend','closure',
            'seed','cpu','status','seconds','external_wall_s','hard_timeout','audited','audit_events','q','U','q_full',
            'ranks','full_native_ms','sub_select_ms','dual_s')}
    flat.update({stage+'_s':r.get('timing',{}).get(stage) for stage in STAGES})
    stats=r.get('model') or {}
    flat.update({k:stats.get(k) for k in ('variables','constraints','ir_variables','ir_clauses','ir_minima','macro_coordinate_variables',
                'persistent_future_coordinates','choice_flags','contact_axis_options')})
    flat['ranks']=r.get('ranks',stats.get('ranks'))
    flat['selection']=json.dumps(r.get('selected',r.get('full'))) if ('selected' in r or 'full' in r) else None
    dual=r.get('dual',{})
    flat.update(dual_status=dual.get('status'),core=json.dumps(dual.get('owners')) if 'owners' in dual else None,
                minimum_peak_area=dual.get('minimum_peak_area'),capacity=dual.get('capacity'),
                stage_outcomes=json.dumps([(s['kind'],s.get('status','UNKNOWN')) for s in r.get('stages',[])]),
                raw_file=r['raw_file'])
    return flat


def compare(rows,a,b,features=()):
    grouped=defaultdict(dict)
    for r in rows:
        if r['method'] in (a,b):grouped[r['case_id'],r['backend'],r['rep']][r['method']]=r
    bycase=defaultdict(list)
    for (cid,be,rep),g in grouped.items():
        assert set(g)=={a,b}
        x,y=g[a],g[b]
        assert x['cpu']==y['cpu']
        bycase[cid,be].append((x,y))
    paired=[]
    for (cid,be),v in sorted(bycase.items()):
        good=all(x['status']!='UNKNOWN' and x['status']==y['status'] for x,y in v)
        a_s=median(capped(x) for x,y in v);b_s=median(capped(y) for x,y in v)
        row=dict(case_id=cid,regime=v[0][0]['regime'],n=v[0][0]['n'],backend=be,repeats=len(v),all_decided=good,
                 left_method=a,right_method=b,left_seconds=a_s,right_seconds=b_s,ratio=a_s/b_s)
        for name,func in features:
            xs=[func(x) for x,y in v];ys=[func(y) for x,y in v]
            row['left_'+name]=safe_med(xs);row['right_'+name]=safe_med(ys)
            row['paired_delta_'+name]=safe_med([v-u for u,v in zip(xs,ys) if u is not None and v is not None])
        paired.append(row)
    return paired


if __name__=="__main__":
    from summarize import main
    main()
