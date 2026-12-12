"""Factorized contact choices for locked completion and frozen original-action replay."""
from pathlib import Path
import sys
from itertools import combinations
from time import perf_counter
import usn_opt
import usn_spatial_solver as frozen
from usn_spatial_solver import (Formula,const,offset,projected,coordinate_axes,Deadline,prepare_model,restore,event_structure,
    ready_closure,canonical_target_interfaces,bits,expand,audit_positive,cp_solve,z3_solve)

def native_selection(m,state,st,candidates,tg,version,check):
    pending=[t for t in range(len(m.tasks)) if not state.done>>t&1]
    ix={t:k for k,t in enumerate(pending)}
    raw=dict(candidates=sorted(candidates),own=[m.tasks[t][0] for t in pending],
             entries={i:[ix[t] for t in m.entries[i]] for i in candidates},
             releases={i:ix[m.carries[i]] for i in candidates},
             declared=[(ix[p],ix[t]) for t in pending for p in bits(st['covers'][t]&~state.done)])
    engine=usn_opt.Engine(raw)
    engine.set_time_limit(check())
    # Lexicographic: cardinality first, then overlap with the frozen TG incumbent.
    weights={i:len(candidates)+1+int(i in tg) for i in candidates}
    chosen,stats=engine.solve(weights)
    assert tg<=chosen
    return chosen,stats

def contact_model(m,state,st,unstarted,selected,stats,check):
    f=Formula()
    units,edges,lo,hi,before=projected(m,state,st,selected)
    ranks={u:f.var(u,lo[u],hi[u]) for u in lo}
    for a,b in sorted(edges):f.require([f.le(offset(ranks[a],1),ranks[b])])
    residents={i:(x,y) for i,x,y in state.active}
    persistent=sorted(residents.keys()|(unstarted-selected))
    axes=coordinate_axes(m,state)
    regions=[[(r[d]-axes[d][0])//axes[d][1] for d in range(2)]+[r[d+2]//axes[d][1] for d in range(2)] for r in m.regions]
    parts=sorted(set(persistent)|selected)
    release={i:units[m.carries[i]] for i in parts}
    size={i:(m.blocks[i].width//axes[0][1],m.blocks[i].height//axes[1][1]) for i in parts}
    entries,starts,low,high={},{},{},{}
    choices={}
    counter=0
    def flag():
        nonlocal counter
        counter+=1
        v=f.var('g'+str(counter),0,1)
        return (f.le(const(1),v),f.le(v,const(0)),v[0])
    for i in parts:
        check()
        if i in residents:
            entries[i]=()
            starts[i]=const(0)
            low[i]=tuple(const((v-axes[d][0])//axes[d][1]) for d,v in enumerate(residents[i]))
        else:
            entries[i]=tuple(dict.fromkeys(units[t] for t in m.entries[i]))
            es=[ranks[u] for u in entries[i]]
            if len(es)==1:starts[i]=es[0]
            else:
                starts[i]=f.var('s'+str(i),min(lo[u] for u in entries[i]),min(hi[u] for u in entries[i]))
                f.minima.append((starts[i],es))
            if i in selected:continue
            fits=[r for r in regions if all(size[i][d]<=r[d+2] for d in range(2))]
            low[i]=tuple(f.var(f'{axis}{i}',min((r[d] for r in fits),default=0),
                    max((r[d]+r[d+2]-size[i][d] for r in fits),default=0)) for d,axis in enumerate('xy'))
            f.require(*[[atom for d in range(2) for atom in
                    (f.le(const(r[d]),low[i][d]),f.le(low[i][d],const(r[d]+r[d+2]-size[i][d])))] for r in fits])
        high[i]=tuple(offset(e,w) for e,w in zip(low[i],size[i]))
    def separated(a,b):
        if not entries[b]:return False
        rel=release[a]
        if all(before(rel,e) for e in entries[b]):return True
        if any(e==rel or before(e,rel) for e in entries[b]):return False
        return f.le(offset(ranks[rel],1),starts[b])
    def require_any(atoms): f.require(*[[a] for a in atoms])
    for i,j in combinations(persistent,2):
        check()
        require_any([separated(i,j),separated(j,i)]+[f.le(high[a][d],low[b][d]) for a,b in ((i,j),(j,i)) for d in range(2)])
    active_pairs=axis_count=0
    for i in sorted(selected):
        check()
        times={j:(separated(i,j),separated(j,i)) for j in persistent}
        live=[j for j in persistent if True not in times[j]]
        active_pairs+=len(live)
        fits=[r for r in regions if all(size[i][d]<=r[d+2] for d in range(2))]
        # A singleton choice has no Boolean or equality variable.
        def alternatives(items):
            if len(items)==1:return [(items[0],(True,False,None))]
            result=[(e,flag()) for e in items]
            require_any([g[0] for e,g in result])
            return result
        regs=alternatives(fits)
        axes_i=[]
        for d in range(2):
            cand=list(dict.fromkeys([const(r[d]) for r in fits]+[high[j][d] for j in live]))
            # An affine contact cannot fit any region even at its extremal bounds.
            cand=[e for e in cand if any(f.le(const(r[d]),e) is not False and
                        f.le(offset(e,size[i][d]),const(r[d]+r[d+2])) is not False for r in fits)]
            opts=alternatives(cand)
            axes_i.append(opts)
            for r,rg in regs:
                for e,cg in opts:
                    for atom in [f.le(const(r[d]),e),f.le(offset(e,size[i][d]),const(r[d]+r[d+2]))]:
                        require_any([rg[1],cg[1],atom])
        choices[i]=axes_i
        axis_count+=sum(map(len,axes_i))
        for j in live:
            check()
            dirs=[]
            for d,opts in enumerate(axes_i):
                for left in (True,False):
                    comparisons=[f.le(offset(e,size[i][d]),low[j][d]) if left else f.le(high[j][d],e) for e,cg in opts]
                    if all(x is True for x in comparisons):dirs.append(True)
                    elif all(x is False for x in comparisons):continue
                    elif len(opts)==1:dirs.append(comparisons[0])
                    else:
                        pos,neg,_=flag()
                        dirs.append(pos)
                        for (e,cg),atom in zip(opts,comparisons):require_any([neg,cg[1],atom])
            require_any([*times[j],*dirs])
    stats.update(ranks=len(ranks),ir_variables=len(f.bounds),ir_clauses=len(f.clauses),ir_minima=len(f.minima),
                 contact_axis_options=axis_count,macro_possible_obstacles=active_pairs,choice_flags=counter,
                 macro_coordinate_variables=sum(f'{d}{i}' in f.bounds for d in 'xy' for i in selected),
                 persistent_future_coordinates=2*len(unstarted-selected))
    return f,units,axes,choices

def lift_values(values,choices):
    for i,axes_i in choices.items():
        for d,opts in enumerate(axes_i):
            (name,add)=next(e for e,g in opts if g[2] is None or values[g[2]])
            values[f'{"xy"[d]}{i}']=add+(values[name] if name is not None else 0)



def solve(description, method, backend, timeout=15.0, closure=True, seed=0, state=None, snapshot=None, selector="buffered", geometry="contact"):
    """Decision on the supplied initial state or an explicit original-event frontier."""
    begin = perf_counter()
    deadline = begin + timeout
    timestamps = {}
    out = dict(method=method, backend=backend, status='UNKNOWN', audited=False, timing=timestamps)
    last = begin
    def check():
        left = deadline - perf_counter()
        if left <= 0:
            raise Deadline
        return left
    def stamp(name):
        nonlocal last
        now = perf_counter()
        timestamps[name] = now-last
        last = now
        check()
    def remaining():
        stamp('backend_encoding')
        if snapshot:
            snapshot(out)
        return check()

    if (method not in ('Full','TG','USN') or backend not in ('CP','Z3','HiGHS-MILP') or
            (method=='USN' and selector not in ('legacy','v2','v3','buffered')) or
            geometry not in ('explicit','contact')):
        raise ValueError((method,backend,selector,geometry))
    try:
        if state is not None:
            description = dict(description, initial={'done':state.done,'active':state.active})
        prepared = prepare_model(description)
        m = restore(description)
        st = event_structure(m)
        stamp('input_structure')
        state, actions, completed = (ready_closure(m, m.initial, st) if closure
                                     else (m.initial, [], 0))
        prefix = [dict(task=m.task_name(t), position=list(p) if p is not None else None)
                  for t,p in actions]
        unstarted = frozenset(i for i in range(len(m.blocks)) if
                              not any(state.done >> t & 1 for t in m.entries[i]))
        out.update(closure_events=len(prefix), closure_whole=completed, U=len(unstarted),
                   residents=[a[0] for a in state.active], frontier_done=state.done)
        stamp('closure')
        selected = frozenset()
        if method in ('TG','USN'):
            selected = frozenset(canonical_target_interfaces(m, state, st, check)['serial'])
            out['tg'] = sorted(selected)
        if method == 'USN':
            if selector=="legacy":
                poset=frozen.pending_poset(m,state,st,unstarted)
                selected,out["selector"]=frozen.maximum_usn(poset,selected,check)
            else:
                selected,out["selector"]=native_selection(m,state,st,unstarted,selected,selector,check)
        out.update(selected=sorted(selected), q=len(unstarted - selected),
                   persistent=len(state.active)+len(unstarted - selected))
        stamp('selection')
        stats = out['model'] = {}
        contacts={}
        if backend=='HiGHS-MILP':
            from highs_spatial import solve_geometry
            assert geometry=='explicit'
            projection = projected(m,state,st,selected)
            units,axes = projection[0],[(0,1),(0,1)]
            stamp('shared_encoding')
            status,values = solve_geometry(m,state,unstarted,selected,projection,check,stats,remaining)
        elif geometry=="explicit":
            formula,units,axes=frozen.encode(m,state,st,unstarted,selected,stats,check)
        else:
            formula,units,axes,contacts=contact_model(m,state,st,unstarted,selected,stats,check)
        if backend!='HiGHS-MILP':
            stats['macro_coordinate_variables'] = sum(f'{axis}{i}' in formula.bounds for axis in 'xy' for i in selected)
            stamp('shared_encoding')
            status, values = (cp_solve if backend == 'CP' else z3_solve)(formula, remaining, stats, seed)
        stamp('solve_and_read_model')
        if status == 'YES':
            lift_values(values,contacts)
            witness = prefix + expand(m, state, units, values, axes)
            stamp('expansion')
            count = audit_positive(prepared, witness)
            stamp('independent_audit')
            out.update(audited=True, audit_events=count, witness=witness)
        out['status'] = status
    except (Deadline,TimeoutError):
        out.update(status='UNKNOWN', audited=False, reason='end-to-end deadline')
    out['seconds'] = perf_counter() - begin
    return out

