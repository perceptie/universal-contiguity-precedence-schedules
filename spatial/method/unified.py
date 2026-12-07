"""Weighted private-sink USN selection and time-budgeted spatial search."""
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from time import perf_counter

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
P2 = ROOT / "next_dim/round1/probe2_spectrum"
P3 = ROOT / "next_dim/round1/probe3_solver_contact"
# Runtime module paths are pinned by bootstrap.py.
from core import Instance, DAG, frozen, solve_leaf, esn_graph
from subblock import partial
import usn_opt
from verification import verify, preprocess
from spatial_benchmarks import cycles, digest


def cases():
    pilot, scale = [json.loads((ROOT / "spatial_e2e" / (f + "_results.json")).read_bytes())["cases"]
                    for f in ("pilot", "scale")]
    data = [c for c in pilot if c["regime"] == "R4"]
    data += [c for c in scale if c["regime"] == "R5" or c["n"] in (60,120,150)]
    data += [dict(cycles(150, tight), source="frozen generator extension") for tight in (False,True)]
    assert len(data) == len({c["case_id"] for c in data}) == 130
    assert all(digest(c["model"]) == c["model_sha256"] for c in data)
    return data


def native(raw, weights):
    start = perf_counter()
    engine = usn_opt.Engine(raw)
    chosen, _ = engine.solve(weights)
    native_ms = 1000 * (perf_counter() - start)
    assert verify(raw, chosen)
    return chosen, native_ms


def full(inst):
    raw = dict(inst.raw, declared=inst.g.edges)
    chosen, ms = native(raw, {i:len(inst.events[i])-1 for i in inst.U})
    inst.cache[()] = (inst.g, chosen)
    return chosen, ms


def unique_sink(q, groups):
    idx = {v:k for k,v in enumerate(q.nodes)}
    n = len(idx)
    own = [-1]*n + list(range(len(groups)))
    entries = []
    edges = [(idx[a],idx[b]) for a,b in q.edges]
    for k,(_,ev) in enumerate(groups):
        entries.append([idx[t] for t in ev])
        for t in entries[-1]:
            assert own[t] == -1
            own[t] = k
            edges.append((t,n+k))
    return dict(own=own, entries=entries, releases=list(range(n,len(own))),
                declared=edges, candidates=list(range(len(groups))))


def partition_pools(inst, chosen, q, greedy):
    pools = defaultdict(list)
    by_owner = defaultdict(list)
    for x in greedy:
        by_owner[x["owner"]].append(tuple(sorted(x["events"])))
    def err(ev):
        ins, outs = q.boundary(set(ev))
        return sum(not q.before(p,t) for p in ins for t in outs)
    for i in sorted(inst.U-chosen):
        ev = set(inst.events[i])
        seq = tuple(t for t in q.order if t in ev)
        def convex(part):
            return all(not(any(q.before(a,t) for a in part) and any(q.before(t,b) for b in part))
                       for t in q.nodes if t not in part)
        # Fixed disjoint dictionaries. Never put a full owner and its overlapping
        # segments into the same native invocation.
        for name, chunks in [
            ("whole", [seq]), ("prefix", [seq[:-1]]), ("suffix", [seq[1:]]),
            ("middle", [seq[:len(seq)//2],seq[len(seq)//2:]]),
            ("pairs", [seq[k:k+2] for k in range(0,len(seq),2)]),
            ("shift_pairs", [seq[k:k+2] for k in range(1,len(seq),2)])]:
            pools[name].extend((i,tuple(sorted(x))) for x in chunks if len(x)>=2 and convex(x))
        subsets = [s for n in range(2,len(ev)+1) for s in combinations(sorted(ev),n) if convex(s)]
        for name, first in [("window",[]),("greedy_dict",by_owner[i])]:
            used = set().union(*first) if first else set()
            picks = list(first)
            for chunk in sorted(subsets, key=lambda x:(err(x),-len(x),x)):
                if not used.intersection(chunk):
                    picks.append(chunk)
                    used.update(chunk)
            pools[name].extend((i,x) for x in picks)
    return pools


def simultaneous(inst, chosen, detailed=False):
    g = inst.g
    base = inst.units(chosen)
    q = g.project(base)
    start = perf_counter()
    _, greedy = partial(inst,"general")
    pools = partition_pools(inst,chosen,q,greedy)
    best = (0, 0)
    winner = "empty"
    picks = []
    stats = []
    cache = {}
    repair = []
    for name, candidate in pools.items():
        key = tuple(candidate)
        if key not in cache:
            raw = unique_sink(q,candidate)
            keep,ms = native(raw,[len(x)-1 for _,x in candidate])
            cache[key] = (keep, ms)
            if detailed:
                prep = preprocess(raw)
                failed = [j for j in range(len(candidate)) if not verify(raw,[j],prepared=prep)]
                member = {t:k for k,(_,ev) in enumerate(candidate) for t in ev}
                cross = {tuple(sorted((member[a],member[b]))) for a,b in q.edges
                         if a in member and b in member and member[a]!=member[b]}
                failed_set = set(failed)
                for a,b in sorted(cross):
                    if a in failed_set and b in failed_set and verify(raw,[a,b],prepared=prep):
                        repair.append(dict(pool=name,pair=[candidate[a],candidate[b]],both_in_optimum={a,b}<=keep,
                                           greedy_omitted=[x not in [(y["owner"],tuple(y["events"])) for y in greedy]
                                                           for x in [candidate[a],candidate[b]]]))
        else:
            keep,_ = cache[key]
            ms = 0
        sel = [candidate[j] for j in sorted(keep)]
        objective = sum(len(es)-1 for _,es in sel)
        promoted = sum(set(es)==inst.events[i] for i,es in sel)
        stats.append(dict(pool=name,candidates=len(candidate),objective=objective,native_ms=ms))
        if (objective,promoted)>best:
            best = (objective,promoted)
            winner,picks = name,sel
    units = base.copy()
    promoted = set(chosen)
    for i,ev in picks:
        entire = set(ev)==inst.events[i]
        if entire:
            promoted.add(i)
        for t in ev:
            units[t]=inst.m.carries[i] if entire else min(ev)
    g.project(units)
    assert len(set(base.values())) - len(set(units.values())) == best[0]
    return frozenset(promoted), units, dict(pool=winner, groups=picks,rank_gain=best[0],
          pools=stats, mutual_pairs=repair,greedy=greedy,selector_ms=(perf_counter()-start)*1000)


def esn_select(inst,exact,seed):
    bans,arcs = esn_graph(inst)
    keep = set(exact)
    allowed = inst.U-bans
    degree = Counter(t for a,b in arcs if {a,b} <= allowed for t in (a,b))
    rng = random.Random(seed)
    def score(i):
        area = inst.m.blocks[i].width*inst.m.blocks[i].height
        return degree[i] if seed==0 else degree[i]*(.35+rng.random())/(1+area*.20)
    for i in sorted(sorted(allowed-keep),key=score):
        trial = keep|{i}
        try:
            DAG(trial, [(a,b) for a,b in arcs if a in trial and b in trial])
        except ValueError:
            continue
        keep = trial
    inst.g.project(inst.units(keep))
    return frozenset(keep)


def run_case(case,method,backend,cap,snap):
    begin = perf_counter()
    deadline = begin+cap
    out = dict(status="UNKNOWN", audited=False, stages=[])
    inst = Instance(case["model"])
    chosen, ms = full(inst)
    out.update(full=sorted(chosen),full_native_ms=ms,q_full=len(inst.U-chosen))
    units = inst.units(chosen)
    if method!="full":
        chosen,units,record = simultaneous(inst,chosen)
        out.update(pool=record["pool"],groups=record["groups"],sub_select_ms=record["selector_ms"])
    out.update(q=len(inst.U-chosen),ranks=len(set(units.values())),preparation_s=perf_counter()-begin)
    snap(out)
    def leaf(kind,s,u,end,seed=None):
        row=dict(kind=kind,q=len(inst.U-s),ranks=len(set(u.values())),seed=seed)
        out["stages"].append(row)
        snap(out)
        t=perf_counter()
        try:
            status,wit=solve_leaf(inst,inst.g,s,u,backend,end,row)
        except frozen.Deadline:
            status,wit="UNKNOWN",{}
        row.update(status=status,seconds=perf_counter()-t)
        if status=="YES":
            out.update(**wit,audited=True)
        snap(out)
        return status
    if method=="hybrid" and len(inst.U-chosen)>=10:
        from bounded import bounded
        t=perf_counter()
        edge=min(deadline,t+2.)
        def primal(log):
            s=esn_select(inst,chosen,0)
            meta=dict(kind="primal",q=len(inst.U-s),ranks=len(set(inst.units(s).values())),seed=0)
            log(meta)
            try:
                status,wit=solve_leaf(inst,inst.g,s,inst.units(s),backend,edge,meta)
            except frozen.Deadline:
                status,wit="UNKNOWN",{}
            return dict(**meta,status=status,wit=wit)
        row,expired=bounded(primal,max(0.,edge-perf_counter()))
        row=row or dict(kind="primal",seed=0)
        status=row.get("status","UNKNOWN")
        wit=row.pop("wit",{})
        if expired or perf_counter()>edge:
            status,wit="UNKNOWN",{}
        row.update(status=status,seconds=perf_counter()-t)
        out["stages"].append(row)
        if status=="YES":
            out.update(**wit,audited=True,status="YES",seconds=perf_counter()-begin)
            return out
        snap(out)
    out["status"]=leaf("exact",chosen,units,deadline)
    out["seconds"]=perf_counter()-begin
    return out
