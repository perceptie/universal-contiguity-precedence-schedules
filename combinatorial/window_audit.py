"""Event-level non-unarity certificates: two windows whose intersection fails a window obligation."""
import gzip
import importlib.util
import json
from pathlib import Path
from dichotomy import materialize

ROOT=Path(__file__).resolve().parent
source=ROOT.parent/'engine'/'verification.py'
spec=importlib.util.spec_from_file_location('standalone_event_verifier',source)
event=importlib.util.module_from_spec(spec)
spec.loader.exec_module(event)

def certify(raw,first,second,also_acyclic):
    prepared=event.preprocess(raw)
    valid=lambda s,acyclic:event.verify(raw,s,require_acyclic=acyclic,prepared=prepared)
    assert valid(first,also_acyclic) and valid(second,also_acyclic)
    assert not valid(first&second,False)
    universe=set(raw['candidates'])
    def compact(s):
        return dict(selected=sorted(s)) if len(s)<=len(universe)//2 else dict(excluded=sorted(universe-s))
    return dict(first=compact(first),second=compact(second),first_and_second_are_windows=True,
                both_also_acyclic=also_acyclic,intersection_window=False)

def main():
    c12=json.loads((ROOT/'preregister_c12.json').read_bytes());c3=json.loads((ROOT/'preregister_c3.json').read_bytes())
    rows=[]
    for k in sorted({j['case'] for j in c12['jobs'] if j['suite'] in ('main','extreme') and c12['cases'][j['case']]['family']=='overlap_cycle'}):
        raw=json.loads(gzip.decompress((ROOT/'inputs'/(k+'.json.gz')).read_bytes()))['raw']
        full=set(raw['candidates']);t=1+(len(full)-3)//2
        rows.append(dict(case=k,input_sha256=c12['cases'][k]['sha256'],**certify(raw,full-{0},full-{t},False)))
    for key,s in sorted(c3['cases'].items()):
        if s['realization']!='three-level' or not key.startswith(('c3-','c3stress-')) or s['kind'] not in ('plain','gated','signed-stress'):continue
        raw,p=materialize(s);names={n:i for i,n in enumerate(p['names'])}
        clause=1 if s['kind']=='signed-stress' else 0
        l1,l2,_=sorted(s['formula'][clause],key=abs)
        a,b,h,g=names[f'lit{l1}'],names[f'lit{l2}'],names[f'H{clause}'],names[f'G{clause}']
        gated=s['kind']=='gated'
        if gated:
            full=set(raw['candidates']);first=full-{a};second=full-{g}
        else:first,second={h,a},{h,g,b}
        rows.append(dict(case=key,input_sha256=s['sha256'],**certify(raw,first,second,not gated)))
    assert len(rows)==250
    (ROOT/'window_certificates.json').write_text(json.dumps(rows,separators=(',',':'))+'\n')
    return len(rows)
if __name__=='__main__':print(main())
