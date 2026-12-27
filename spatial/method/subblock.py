"""Certified partial contractions on a quotient with static whole USN already applied."""
from itertools import combinations
from random import Random




def segments(inst,mode):
    g,selected=inst.select()
    result=[]
    for i in sorted(inst.U-selected):
        ev=inst.events[i]
        for size in range(2,len(ev)):
            for group0 in combinations(sorted(ev),size):
                group=set(group0)
                other=ev-group
                ideal=not any(g.before(p,t) for p in other for t in group)
                filt=not any(g.before(t,p) for p in other for t in group)
                if mode=='prefix' and not ideal or mode=='suffix' and not filt:
                    continue
                if any(any(g.before(a,b) for a in group) and any(g.before(b,c) for c in group) for b in other):
                    continue
                # Among equal sizes prefer a physical release, then an ideal.
                result.append((-size,inst.m.carries[i] not in group,not ideal,i,group0))
    return sorted(result)


def partial(inst, mode):
    g,selected=inst.select()
    units=inst.units(selected)
    current=g.project(units)
    candidates=segments(inst,mode)
    used=set()
    picked=[]
    # Iterate to a fixed point. Each accepted group uses fresh original events.
    while True:
        old=len(picked)
        for _,_,_,i,events in candidates:
            group=set(events)
            if used & group:
                continue
            ins,outs=current.boundary(group)
            if any(not current.before(p,t) for p in ins for t in outs):
                continue
            unit=min(group)
            for t in events:
                units[t]=unit
            current=g.project(units)
            picked.append(dict(owner=i,events=events,unit=unit))
            used.update(group)
        if old==len(picked):
            break
    return units,picked


def sample(inst,picked,seed):
    """Original-event time axis fixed through all partial moves; input trace extends whole macros."""
    g,whole=inst.select()
    units=inst.units(whole)
    q=g.project(units)
    rem={v:len(q.ins[v]) for v in q.nodes}
    ready=[v for v in q.nodes if not rem[v]]
    rng=Random(seed)
    event_order=[]
    groups={v:[] for v in q.nodes}
    for t in g.order:
        groups[units[t]].append(t)
    while ready:
        u=ready.pop(rng.randrange(len(ready)))
        event_order.extend(groups[u])
        for v in sorted(q.outs[u]):
            rem[v]-=1
            if not rem[v]:
                ready.append(v)
    times={t:float(k+1) for k,t in enumerate(event_order)}
    origin=times.copy()
    for pick in picked:
        i=pick['owner']
        items=set(pick['events'])
        previous=sorted(items,key=times.get)
        incoming={units[p] for a,b in g.edges if b in items and a not in items for p in [a]}
        outgoing={units[t] for a,t in g.edges if a in items and t not in items}
        # Raw projected edges can be redundant; the conditions still propagate.
        low=max([times[previous[0]]]+[max(times[t] for t in groups[v]) for v in incoming])
        high=min([times[previous[-1]]]+[min(times[t] for t in groups[v]) for v in outgoing])
        assert low<high
        # Existing outside macro interiors and outside points remain fixed.
        spans=sorted((min(times[t] for t in ts),max(times[t] for t in ts))
                     for ts in groups.values() if not items.intersection(ts))
        gaps=[]
        pos=low
        for a,b in spans:
            if b<=pos or a>=high:
                continue
            if a>pos:
                gaps.append((pos,a))
            pos=max(b,pos)
        if pos<high:
            gaps.append((pos,high))
        assert gaps
        a,b=gaps[0] if inst.m.carries[i] in items else gaps[-1]
        for k,t in enumerate(previous,1):
            times[t]=a+(b-a)*k/(len(previous)+1)
        for t in items:
            del groups[t]
            units[t]=pick['unit']
        groups[pick['unit']]=previous
    assert all(times[a]<times[b] for a,b in g.edges)
    for ts in groups.values():
        if len(ts)>1:
            a,b=min(times[t] for t in ts),max(times[t] for t in ts)
            assert not any(a<times[x]<b for x in g.nodes if x not in ts)
    measured=[]
    for i in sorted({p['owner'] for p in picked}):
        entries=inst.m.entries[i]
        carry=inst.m.carries[i]
        delay=min(times[t] for t in entries)-min(origin[t] for t in entries)
        advance=origin[carry]-times[carry]
        assert min(delay,advance)>=-1e-8
        old_start=min(origin[t] for t in entries)
        new_start=min(times[t] for t in entries)
        foreign=[t for t in g.nodes if t not in inst.events[i]]
        old_count=sum(old_start<origin[t]<origin[carry] for t in foreign)
        new_count=sum(new_start<times[t]<times[carry] for t in foreign)
        removed=sum(old_start<origin[t]<origin[carry] and not new_start<origin[t]<times[carry] for t in foreign)
        measured.append(dict(owner=i,entry_delay=round(delay,8),release_advance=round(advance,8),
                             baseline_span=round(origin[carry]-old_start,8),baseline_foreign_removed=removed,
                             actual_foreign_delta=old_count-new_count))
    return measured

