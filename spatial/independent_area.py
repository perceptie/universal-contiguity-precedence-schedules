"""Standard-library verifier. Inputs are raw masks, original owner IDs and an asserted lower bound."""
from functools import lru_cache
from graphlib import TopologicalSorter


def union_area(regions):
    # Independently integrate the compressed arrangement of region boundaries.
    xx=sorted({a+k for a,b,w,h in regions for k in (0,w)})
    yy=sorted({b+k for a,b,w,h in regions for k in (0,h)})
    return sum((x1-x0)*(y1-y0) for x0,x1 in zip(xx,xx[1:]) for y0,y1 in zip(yy,yy[1:])
               if any(a<=x0 and x1<=a+w and b<=y0 and y1<=b+h for a,b,w,h in regions))


def indexed_problem(d,owners):
    raw=d['predecessor_masks']
    edges={i:[] for i in range(len(raw))}
    for t,mask in enumerate(raw):
        while mask:
            p=mask & -mask
            edges[t].append(p.bit_length()-1)
            mask-=p
    ancestry={}
    for t in TopologicalSorter(edges).static_order():
        ancestry[t]=set(edges[t])
        for p in edges[t]:ancestry[t].update(ancestry[p])
    releases=[]; entries=[]; at=0
    for b in d['blocks']:
        end=at+b['entries']
        entries.append(set(range(at,end)));releases.append(end);at=end+1
    assert at==len(raw)
    locked={owner for owner,_,_ in d['initial']['active']}
    need=[];before=[];weights=[]
    for i in owners:
        t=releases[i]
        assert not (d['initial']['done']>>t)&1
        need.append(sum(1<<k for k,j in enumerate(owners) if j==i or j in locked or entries[j]&ancestry[t]))
        before.append(sum(1<<k for k,j in enumerate(owners) if releases[j] in ancestry[t]))
        weights.append(d['blocks'][i]['width']*d['blocks'][i]['height'])
    return need,before,weights


def enumerate_ideals(owners,needs,preds,weights):
    """Enumerate the full ideal lattice by depth, minimizing the largest transition load."""
    @lru_cache(None)
    def started(s):
        if not s:return 0
        bit=s & -s
        return started(s^bit)|needs[bit.bit_length()-1]
    @lru_cache(None)
    def area(s):
        if not s:return 0
        bit=s & -s
        return area(s^bit)+weights[bit.bit_length()-1]
    full=(1<<len(owners))-1
    layer={0:0}
    parent={}
    counts=[1]
    for _ in owners:
        nxt={}
        for released,previous_peak in layer.items():
            remaining=full^released
            while remaining:
                v=remaining & -remaining
                remaining-=v
                k=v.bit_length()-1
                if preds[k]&~released:continue
                dest=released|v
                load=area(started(dest)&~released)
                peak=max(previous_peak,load)
                if dest not in nxt or peak<nxt[dest]:
                    nxt[dest]=peak; parent[dest]=k
        layer=nxt
        counts.append(len(layer))
    value=layer[full]
    path=[];loads=[];mask=full
    while mask:
        k=parent[mask];before=mask^(1<<k)
        path.append(owners[k])
        loads.append(area(started(mask)&~before))
        mask=before
    started.cache_clear();area.cache_clear()
    return dict(minimum_peak_area=value,ideals_by_cardinality=counts,ideals=sum(counts),
                attaining_release_order=path[::-1],loads=loads[::-1])


def check_relaxed_word(d,result):
    owners=[]
    at=0
    done=d['initial']['done']
    for i,b in enumerate(d['blocks']):
        at+=b['entries']
        if not done>>at&1:owners.append(i)
        at+=1
    word=result['release_order']
    assert sorted(word)==owners
    needs,preds,weights=indexed_problem(d,owners)
    index={i:k for k,i in enumerate(owners)}
    started=released=peak=0
    for i in word:
        k=index[i]
        assert not preds[k]&~released
        started|=needs[k]
        alive=started&~released
        peak=max(peak,sum(w for j,w in enumerate(weights) if alive>>j&1))
        released|=1<<k
    assert peak==result['attained_peak']<=union_area(d['regions'])==result['capacity']
    return peak


def verify(d,certificate):
    owners=sorted(certificate['owners'])
    assert len(owners)==len(set(owners))
    capacity=union_area(d['regions'])
    def solve(selected):
        return enumerate_ideals(selected,*indexed_problem(d,selected))
    whole=solve(owners)
    assert whole['minimum_peak_area']==certificate['minimum_peak_area']>capacity==certificate['capacity']
    deletions=[]
    for i in owners:
        s=[j for j in owners if j!=i]
        opt=solve(s)
        assert opt['minimum_peak_area']<=capacity
        deletions.append(dict(deleted=i,**opt))
    return dict(owners=owners,capacity=capacity,minimum_peak_area=whole['minimum_peak_area'],
                block_dimensions=[[d['blocks'][i]['width'],d['blocks'][i]['height']] for i in owners],
                original_regions=d['regions'],original_done=d['initial']['done'],locked_positions=d['initial']['active'],
                whole=whole,each_single_deletion=deletions,verified=True)


def main():
    import argparse
    import gzip
    import hashlib
    import json
    from pathlib import Path
    ap=argparse.ArgumentParser(description='Recompute spatial area certificates without any solver dependencies.')
    ap.add_argument('--case',help='emit complete independently reconstructed certificates for this input')
    args=ap.parse_args()
    here=Path(__file__).resolve().parent
    models={c['case_id']:c for c in json.load(gzip.open(here/'inputs.json.gz'))}
    if args.case and args.case not in models:ap.error('input identifier is absent from the frozen pack')
    report=json.loads((here/'dual_area_cores.json').read_bytes())
    processed=relaxed=0
    for record in report['by_case']:
        cid=record['case_id']
        if args.case and cid!=args.case:continue
        c=models[cid]
        digest=hashlib.sha256(json.dumps(c['model'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
        assert record['model_sha256']==digest==c['model_sha256']
        derived=verify(c['model'],record)
        assert all(v==record[k] for k,v in derived.items())
        processed+=1
        if args.case:print(json.dumps(dict(case_id=cid,**derived),sort_keys=True))
    for r in report['standalone']:
        if args.case and r['case_id']!=args.case:continue
        if r['standalone']['status']=='RELAXED_FIT':
            check_relaxed_word(models[r['case_id']]['model'],r['standalone'])
            relaxed+=1
    print(json.dumps(dict(checked_cores=processed,checked_relaxed_words=relaxed)))


if __name__=='__main__':main()

