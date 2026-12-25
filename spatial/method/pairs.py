"""Census over all disjoint order-convex single-owner candidate pairs on the full quotient."""
from collections import defaultdict
from itertools import combinations
from unified import *
from core import atomic


def enumerate_pairs(inst):
    chosen,_=full(inst)
    q=inst.g.project(inst.units(chosen))
    choices=[]
    at=defaultdict(set)
    individually_bad=0
    all_segments=0
    for i in sorted(inst.U-chosen):
        ev=sorted(inst.events[i])
        for length in range(2,len(ev)+1):
            for seq in combinations(ev,length):
                s=set(seq)
                if any(any(q.before(a,t) for a in s) and any(q.before(t,b) for b in s)
                       for t in q.nodes if t not in s):
                    continue
                all_segments+=1
                inc,out=q.boundary(s)
                if all(q.before(p,t) for p in inc for t in out):
                    continue
                individually_bad+=1
                index=len(choices)
                choices.append((i,seq,s,inc,out))
                for t in s:
                    at[t].add(index)
    adjacent={tuple(sorted((u,v))) for t in q.nodes for x in q.outs[t]
              for u in at[t] for v in at[x] if u!=v}
    valid=[]
    checked=0
    for a,b in adjacent:
        ia,sa,A,pA,tA=choices[a]
        ib,sb,B,pB,tB=choices[b]
        if A&B:
            continue
        checked+=1
        if tA&B and tB&A:
            continue
        if not tA&B:
            ia,ib,sa,sb,A,B,pA,pB,tA,tB=ib,ia,sb,sa,B,A,pB,pA,tB,tA
        assert tA&B and not tB&A
        insA,outsA=pA-B,tA-B
        insB,outsB=pB-A,tB-A
        if not all(q.before(p,t) for ins,outs in ((insA,outsA),(insB,outsB),(insA,outsB))
                   for p in ins for t in outs):
            continue
        if not all(any(q.before(p,t) for t in B) for p in insA):
            continue
        if not all(any(q.before(p,t) for p in A) for t in outsB):
            continue
        groups=[(ia,sa),(ib,sb)]
        raw=unique_sink(q,groups)
        assert native(raw,[len(sa)-1,len(sb)-1])[0]=={0,1}
        assert not verify(raw,[0]) and not verify(raw,[1])
        valid.append(groups)
    return dict(candidate_segments=all_segments,singletons_failing=individually_bad,
                adjacent_disjoint_failed_pairs=checked,mutual=sorted(valid))

