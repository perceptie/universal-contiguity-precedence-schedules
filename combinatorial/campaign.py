"""One pinned fork server per registered lane; all backends warmed before opening a clock."""
import gzip
import json
import os
import sys
from native import ROOT, v3, core
import baselines
from run_lane import endpoint, one
from certificates import certificate
from dichotomy import materialize
from frozen_inputs import sha
import methods
import milp
import screening


def evaluate(job, spec, data, stage):
    method, suite = job["method"], job["suite"]
    baselines.Engine = v3.Engine
    if suite == "c0":
        return screening.run(data["raw"], method, spec["seed"], spec["reference"])
    if suite == "frontier":
        if method == "Doubled-Graph Matching UB":
            k=core(data["raw"])
            cert=certificate(dict(input=job["case"],**k))
            return dict(status="CERTIFICATE", upper=cert["original_upper"], certificate=cert,
                        stats=dict(core_n=k["n"],edges=len(k["edges"]),offset=k["internal_offset"]+k["projected_pairs"]))
        if method=="HiGHS-MILP":
            return milp.residual(data["raw"],job["cap"])
    if method=="HiGHS-MILP":
        if suite.startswith("c3"):
            raw,p=data
            root=p["root"] if job["task"]!="max" else None
            r=milp.run(raw,job["cap"],compiled=p if job["track"]=="compiled" else None,root=root)
            if root is not None and r["status"]=="OPTIMAL":
                assert spec.get("decision") is None or r["objective"]==int(spec["decision"])
            if job["task"]=="nonempty" and r["witness"] is not None:
                assert bool(r["witness"])==bool(r["objective"])
            return r
        return milp.run(data["raw"],job["cap"],data.get("weights"))
    return endpoint(job,spec,data,stage)


def warm():
    for name in ("Legacy-Core","CP-SAT-Conflict","Z3-Rank","LP-Approx"):
        baselines.warm_backend(name)
    import lp_approx
    import z3
    z3.set_param("parallel.enable",False)
    z3.set_param("smt.threads",1)
    z3.set_param("sat.threads",1)
    assert z3.get_version_string()=="4.15.3"


def load_input(plan,j):
    spec=plan["cases"][j["case"]]
    if j["suite"].startswith("c3"):
        return spec,materialize(spec)
    blob=gzip.decompress((ROOT/"inputs"/(j["case"]+".json.gz")).read_bytes())
    assert sha(blob)==spec["sha256"]
    if j["suite"]=="c0":
        spec=spec|dict(reference=plan["c0_reference"][j["historical_id"]])
    return spec,json.loads(blob)


def main(lane):
    assert os.sched_getaffinity(0)=={lane} and 0<=lane<24
    warm()
    plan=json.loads((ROOT/"preregister_anor.json").read_bytes())
    log=ROOT/"journal"/f"lane-{lane:02d}.jsonl"
    done={json.loads(line)["job_id"] for line in log.open()} if log.exists() else set()
    for j in plan["jobs"]:
        if j["core"]!=lane or j["job_id"] in done:
            continue
        spec,data=load_input(plan,j)
        r=one(j,spec,data,lane)
        record=j|dict(input_sha256=spec["sha256"])|r
        with log.open("a") as f:
            f.write(json.dumps(record,separators=(",",":"))+"\n")
        if r["status"]=="ERROR":
            print(j,r["error"],flush=True)

if __name__=="__main__":
    main(int(sys.argv[1]))

