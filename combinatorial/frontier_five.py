"""Prospective five-method frontier comparison requested in the completion specification."""
import collections
import datetime
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
import z3
import campaign
from native import ROOT,core,run_native
from run_lane import one

CORES=(0,6,7)
PLAN=ROOT/"preregister_frontier_five.json"
JOURNAL=ROOT/"journal"
METHODS=("USN-Opt-core-incumbent","HiGHS-MILP","CP-SAT-OddCuts","Z3-Rank","Doubled-Graph Matching UB")
ORIGINAL=campaign.evaluate

def digest(data):
    return hashlib.sha256(data).hexdigest()

def register():
    main=json.loads((ROOT/"preregister_anor.json").read_bytes())
    cases=sorted({j["case"] for j in main["jobs"] if j["suite"]=="frontier"})
    seed=98513047
    rng=random.Random(seed)
    jobs=[]
    for case,cpu in zip(cases,CORES,strict=True):
        caps=[60,180]
        rng.shuffle(caps)
        for cap in caps:
            methods=list(METHODS)
            rng.shuffle(methods)
            for method in methods:
                j=dict(suite="frontier_five",case=case,method=method,cap=cap,rep=2,core=cpu)
                j["job_id"]=digest(json.dumps(j,sort_keys=True).encode())[:24]
                jobs.append(j)
    plan=dict(order_seed=seed,cases={k:main["cases"][k] for k in cases},jobs=jobs,
              parent_sha256=digest((ROOT/"preregister_anor.json").read_bytes()),
              reason="The detailed design lists four frontier methods; the completion specification also requests Z3 at u=3000. A separately registered five-way paired block preserves the original four-way measurements.",
              timing="Same residual capture, hard wall and original event lift. Z3 uses rank implications of both directed arcs for each residual conflict, one search worker and three seconds reserved for lift.")
    payload=json.dumps(plan,sort_keys=True,separators=(",",":")).encode()
    if PLAN.exists():
        assert PLAN.read_bytes()==payload
    else:
        PLAN.write_bytes(payload)

def rank_residual(raw,cap):
    start=time.perf_counter()
    k=core(raw)
    n=k["n"]
    x=[z3.Bool(f"keep_{i}") for i in range(n)]
    rank=[z3.Int(f"r_{i}") for i in range(n)]
    m=z3.Optimize()
    for v in rank:
        m.add(v>=0,v<n)
    for a,b in k["edges"]:
        joint=z3.And(x[a],x[b])
        m.add(z3.Implies(joint,rank[a]<rank[b]),z3.Implies(joint,rank[b]<rank[a]))
    obj=z3.Sum([z3.If(v,1,0) for v in x])
    goal=m.maximize(obj)
    incumbents=[]
    def capture(model):
        selected=[i for i,v in enumerate(x) if z3.is_true(model.eval(v,model_completion=True))]
        chosen=set(selected)
        if all(a not in chosen or b not in chosen for a,b in k["edges"]):
            if not incumbents or len(selected)>len(incumbents[-1]):
                incumbents.append(selected)
    m.set_on_model(capture)
    remaining=cap-(time.perf_counter()-start)-3
    if remaining<=0:
        return dict(status="TIMEOUT",objective=None,witness=None,audit=None)
    m.set(timeout=max(1,int(1000*remaining)))
    outcome=m.check()
    if outcome==z3.sat:
        capture(m.model())
    proved=outcome==z3.sat and incumbents and str(goal.lower())==str(goal.upper())==str(len(incumbents[-1]))
    stats=dict(core_n=n,conflict_edges=len(k["edges"]),rank_variables=n,backend_status=str(outcome),
               captured_incumbents=len(incumbents),reason=m.reason_unknown() if outcome==z3.unknown else None)
    if not incumbents:
        return dict(status="UNKNOWN",objective=None,witness=None,audit=None,stats=stats)
    chosen=incumbents[-1]
    lifted=run_native(raw,"full",cap-(time.perf_counter()-start),mode=2,choice=chosen)
    assert lifted["audit"] and lifted["objective"]==len(chosen)+k["projected_pairs"]+k["internal_offset"]
    return dict(status="OPTIMAL" if proved else "FEASIBLE",objective=lifted["objective"],witness=lifted["witness"],
                audit=True,upper=lifted["objective"] if proved else None,stats=stats)

def evaluate(j,spec,data,stage):
    if j["method"]=="Z3-Rank":
        return rank_residual(data["raw"],j["cap"])
    return ORIGINAL(j|dict(suite="frontier"),spec,data,stage)

def lane(cpu):
    assert os.sched_getaffinity(0)=={cpu}
    campaign.warm()
    campaign.evaluate=evaluate
    plan=json.loads(PLAN.read_bytes())
    path=JOURNAL/f"frontier-five-{cpu:02d}.jsonl"
    done={json.loads(l)["job_id"] for l in path.open()} if path.exists() else set()
    for j in plan["jobs"]:
        if j["core"]!=cpu or j["job_id"] in done:
            continue
        spec=plan["cases"][j["case"]]
        blob=gzip.decompress((ROOT/"inputs"/(j["case"]+".json.gz")).read_bytes())
        assert digest(blob)==spec["sha256"]
        r=one(j,spec,json.loads(blob),cpu)
        with path.open("a") as f:
            f.write(json.dumps(j|dict(input_sha256=spec["sha256"])|r,separators=(",",":"))+"\n")
        if r["status"]=="ERROR":
            print(j,r.get("error"),flush=True)

def launch():
    guard=(JOURNAL/"frontier-five.lock").open("a")
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    plan=json.loads(PLAN.read_bytes())
    prior=json.loads((ROOT/"preregister_anor.json").read_bytes())
    assert len(plan["jobs"])==30
    for cpu in CORES:
        planned={j["job_id"] for j in prior["jobs"] if j["core"]==cpu}
        completed={json.loads(l)["job_id"] for l in (JOURNAL/f"lane-{cpu:02d}.jsonl").open()}
        assert planned==completed,(cpu,len(planned)-len(completed))
    path=JOURNAL/"frontier-five-environment.jsonl"
    def sample(**data):
        with path.open("a") as f:
            f.write(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),load=os.getloadavg(),**data))+"\n")
    sample(stage="start",cores=CORES,preregistration_sha256=digest(PLAN.read_bytes()),runner_sha256=digest(Path(__file__).read_bytes()))
    procs=[]
    for cpu in CORES:
        with (JOURNAL/f"frontier-five-{cpu:02d}.log").open("a") as f:
            procs.append(subprocess.Popen(["taskset","-c",str(cpu),sys.executable,"-B",str(Path(__file__).resolve()),str(cpu)],stdout=f,stderr=f))
    while any(p.poll() is None for p in procs):
        time.sleep(20)
        sample(stage="running",active_lanes=[c for c,p in zip(CORES,procs) if p.poll() is None])
    sample(stage="end",exit_codes=[p.returncode for p in procs])
    assert all(p.returncode==0 for p in procs)
if __name__=="__main__":
    if sys.argv[1]=="register":
        register()
    elif sys.argv[1]=="launch":
        launch()
    else:
        lane(int(sys.argv[1]))

