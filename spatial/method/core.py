"""Probe 2. Frozen solver and native maximum-USN API are read-only dependencies."""
import hashlib
import json
import random
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from types import FunctionType

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
# Runtime module paths are pinned by bootstrap.py.
import usn_spatial_solver as frozen
from usn_opt import Engine
from ortools.sat.python import cp_model
import z3

WALL = 30
z3.set_param('parallel.enable', False)
z3.get_version_string()


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length()-1
        mask ^= bit


def atomic(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, separators=(',', ':'), ensure_ascii=False)+'\n')
    tmp.replace(path)


@lru_cache(None)
def cases():
    rows = []
    for rg, name in [('R4','pilot'),('R5','scale')]:
        obj = json.loads((ROOT/'spatial_e2e'/f'{name}_results.json').read_bytes())
        for c in obj['cases']:
            if c['regime'] == rg:
                digest = hashlib.sha256(json.dumps(c['model'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
                assert digest == c['model_sha256']
                rows.append(c)
    assert len(rows) == 112
    return rows


from order_dag import DAG


class Instance:
    def __init__(self, desc):
        self.desc = desc
        self.prepared = frozen.prepare_model(desc)
        self.m = m = frozen.restore(desc)
        st = frozen.event_structure(m)
        self.state, prefix, _ = frozen.ready_closure(m,m.initial,st)
        self.prefix = [dict(task=m.task_name(t),position=list(p) if p is not None else None) for t,p in prefix]
        self.nodes = tuple(t for t in range(len(m.tasks)) if not self.state.done >> t & 1)
        self.g = DAG(self.nodes, ((p,t) for t in self.nodes for p in bits(st['covers'][t] & ~self.state.done)))
        self.U = frozenset(i for i,es in enumerate(m.entries) if not any(self.state.done >> t & 1 for t in es))
        self.events = {i:set(m.entries[i]) | {m.carries[i]} for i in self.U}
        self.raw = dict(own=[i for i,_,_ in m.tasks],entries=m.entries,releases=m.carries,candidates=sorted(self.U))
        self.cache = {}

    def select(self, extra=()):
        key = tuple(sorted(extra))
        if key not in self.cache:
            g = self.g if not key else DAG(self.nodes, self.g.edges+key)
            eng = Engine(dict(self.raw,declared=g.edges))
            s,_ = eng.solve()
            assert eng.recognize(s) and not eng.shortest_cycle(s)
            self.cache[key] = g,s
        return self.cache[key]

    def units(self, sel):
        return {t:self.m.carries[self.m.tasks[t][0]] if self.m.tasks[t][0] in sel else t for t in self.nodes}

    def candidates(self,g,sel):
        score = Counter()
        for i in sorted(self.U-sel):
            ins,outs = g.boundary(self.events[i])
            fs = [(p,t) for p in sorted(ins) for t in sorted(outs)
                  if p!=t and not g.before(t,p) and not g.before(p,t)]
            for pair in fs:
                score[pair] += 1+1/len(fs)
        return sorted(score,key=lambda pair:(-score[pair],pair))


def branch(inst, extra, thorough=False):
    g,s = inst.select(extra)
    options = inst.candidates(g,s)
    if not options:
        return None
    best = None
    for a,b in options[:8 if thorough else 3]:
        children = [extra+((a,b),),extra+((b,a),)]
        children.sort(key=lambda e:-len(inst.select(e)[1]))
        counts = [len(inst.select(e)[1]) for e in children]
        key = (max(counts),min(counts))
        if best is None or key > best[0]:
            best = key,children
    return best[1]


def esn_graph(inst):
    g = inst.g
    bans = set()
    arcs = []
    for i,ev in inst.events.items():
        mask = sum(1<<t for t in ev)
        if any(g.anc[p] & mask for p in g.boundary(ev)[0]):
            bans.add(i)
        for j in inst.U-{i}:
            if g.anc[inst.m.carries[j]] & mask:
                arcs.append((i,j))
    return bans, sorted(arcs)


def esn(inst, limit, exact=True):
    bans,arcs = esn_graph(inst)
    allowed = inst.U-bans
    # Reversible greedy extension of the unrestricted static optimum.
    _,base = inst.select()
    best = set(base)
    deg = Counter(v for edge in arcs for v in edge if all(t in allowed for t in edge))
    for i in sorted(allowed-best,key=lambda i:(deg[i],i)):
        trial = best|{i}
        try:
            DAG(trial,[(a,b) for a,b in arcs if a in trial and b in trial])
        except ValueError:
            continue
        best = trial
    upper = len(allowed)
    status = 'GREEDY'
    if exact and len(best)<upper:
        m = cp_model.CpModel()
        keep = {i:m.new_bool_var(f'k{i}') for i in sorted(allowed)}
        ranks = {i:m.new_int_var(0,len(allowed)-1,f'r{i}') for i in sorted(allowed)}
        for a,b in arcs:
            if a in allowed and b in allowed:
                m.add(ranks[a]<ranks[b]).only_enforce_if([keep[a],keep[b]])
        m.maximize(sum(keep.values()))
        for i,v in keep.items():
            m.add_hint(v,int(i in best))
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = 0
        solver.parameters.max_time_in_seconds = limit
        res = solver.solve(m)
        status = solver.status_name(res)
        if res in (cp_model.OPTIMAL,cp_model.FEASIBLE):
            chosen = {i for i,v in keep.items() if solver.value(v)}
            if len(chosen)>=len(best):
                best = chosen
            upper = int(solver.best_objective_bound+1e-6)
    elif exact:
        status = 'OPTIMAL'
    inst.g.project(inst.units(best))
    return frozenset(best),dict(status=status,retained_upper=upper,singleton_bans=sorted(bans),arcs=len(arcs))


def solve_leaf(inst,g,s,units,backend,deadline,history,structure_only=False):
    def check():
        remaining = deadline-perf_counter()
        if remaining <= 0:
            raise frozen.Deadline
        return remaining
    def custom_projection(*_):
        qg = g.project(units)
        # Match the frozen rank names and tie-breaks for whole-owner encodings.
        names = {v:(f'm{inst.m.tasks[v][0]}' if inst.m.tasks[v][0] in s else f'e{v}') for v in qg.nodes}
        inv = {name:v for v,name in names.items()}
        rename = lambda d:{names[v]:x for v,x in d.items()}
        return ({t:names[v] for t,v in units.items()}, {(names[a],names[b]) for a,b in qg.edges},
                rename(qg.lo),rename(qg.hi),lambda a,b:qg.before(inv[a],inv[b]))
    env = dict(frozen.encode.__globals__,projected=custom_projection)
    encode = FunctionType(frozen.encode.__code__,env)
    stats = history['model'] = {}
    if backend!='HiGHS-MILP':
        form, us, axes = encode(inst.m,inst.state,None,inst.U,s,stats,check)
    check()
    def backend_start():
        if structure_only:
            raise frozen.Deadline
        return check()
    try:
        if backend=='HiGHS-MILP':
            from highs_spatial import solve_geometry
            projection = custom_projection()
            us,axes = projection[0],[(0,1),(0,1)]
            status,values = solve_geometry(inst.m,inst.state,inst.U,s,projection,check,stats,backend_start)
        else:
            status, values = (frozen.cp_solve if backend=='CP' else frozen.z3_solve)(form,backend_start,stats,0)
    except frozen.Deadline:
        if structure_only:
            assert 'constraints' in stats
            return 'ENCODED',{}
        raise
    check()
    if status == 'YES':
        from copy import copy
        augmented = copy(inst.m)
        augmented.pred = list(inst.m.pred)
        for a,b in g.edges:
            augmented.pred[b] |= 1<<a
        witness = inst.prefix+frozen.expand(augmented,inst.state,us,values,axes)
        wpos = {step['task']:k for k,step in enumerate(witness)}
        assert all(wpos[inst.m.task_name(a)]<wpos[inst.m.task_name(b)] for a,b in g.edges)
        audited = frozen.audit_positive(inst.prepared,witness)
        assert audited == len(witness)
        check()
        return status,dict(witness=witness,audit_events=audited)
    return status,{}

