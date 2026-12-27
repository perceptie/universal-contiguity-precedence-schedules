"""Nested one-bay width changes preserving all original locks and other bays."""
from copy import deepcopy
import hashlib
import json


def variants(c):
    rg,n,cid,md = (c[k] for k in ('regime','n','case_id','metadata'))
    take = ((rg=='R1' and n in (60,100) and cid.endswith('_tight')) or
            (rg=='R4' and md['scale']==1 and md['regime'] in ('forced_co_residence','fragmented_locked')
             and (n,md['replicate']) in ((6,0),(12,0),(12,1))) or
            (rg=='R5' and (n==80 or (n in (40,60) and cid.endswith('_s0')))))
    if not take or not c['formal']:
        return
    d = c['model']
    options = []
    for k,(x,y,w,h) in enumerate(d['regions']):
        locked = [(u,d['blocks'][i]['width']) for i,u,v in d['initial']['active']
                  if x<=u<x+w and y<=v<y+h]
        for side in ('right','left'):
            free = (x+w-max((u+ww for u,ww in locked),default=x) if side=='right'
                    else min((u for u,_ in locked),default=x+w)-x)
            options.append((min(w-1,free),-k,side=='right'))
    free,nk,right = max(options)
    k = -nk
    lo = -min(2,free)
    for delta in range(lo,lo+6):
        model = deepcopy(d)
        box = model['regions'][k]
        box[2] += delta
        if not right:
            box[0] -= delta
        for j,other in enumerate(model['regions']):
            assert j==k or any(box[t]+box[t+2]<=other[t] or other[t]+other[t+2]<=box[t] for t in (0,1))
        digest = hashlib.sha256(json.dumps(model,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        yield dict(c,case_id=f'{cid}__width{delta:+d}',model=model,model_sha256=digest,known=[],
                   base_id=cid,delta_width=delta,bay_index=k,moved_edge='right' if right else 'left',
                   area_delta=delta*box[3])
