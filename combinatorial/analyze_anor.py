"""Reconcile every registration and replay event witnesses before reporting statistics."""
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
from dichotomy import materialize
from window_audit import event, main as window_certificates

ROOT=Path(__file__).resolve().parent
HIGHS="HiGHS-MILP"

def emit(path, obj):
    path.write_text(json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False)+"\n")

def groups(rows,*keys):
    out=defaultdict(list)
    for r in rows:
        out[tuple(r.get(k) for k in keys)].append(r)
    return out

def med(xs):
    xs=list(xs)
    return median(xs) if xs else None

def summaries(rows,*keys):
    output=[]
    for key,g in sorted(groups(rows,*keys).items()):
        proven=[r for r in g if r["status"]=="OPTIMAL"]
        out=dict(zip(keys,key),runs=len(g),cases=len({r["case"] for r in g}),optimal=len(proven),
                 status=dict(Counter(r["status"] for r in g)),median_wall_s=med(r["wall_s"] for r in g),
                 median_proof_s=med(r["wall_s"] for r in proven),
                 median_time_to_proof_capped_s=med(r["wall_s"] if r["status"]=="OPTIMAL" else r["cap"] for r in g),
                 cpu_wall=sum(r["process_tree_cpu_s"] for r in g)/sum(r["wall_s"] for r in g))
        for k in ("primary_s","prep_s","audit_s","compile_s","basis_s","solve_s","viable_pairs","boundary_filtered_pairs","irredundant_rules"):
            v=med(r[k] for r in g if r.get(k) is not None)
            if v is not None:
                out["median_"+k]=v
        output.append(out)
    return output

def wilcoxon(difference):
    freq=Counter(abs(v) for v in difference if v)
    ranks={}
    ix=1
    for v,n in sorted(freq.items()):
        ranks[v]=2*ix+n-1
        ix+=n
    r=[ranks[abs(v)] for v in difference if v]
    positive=sum(ranks[abs(v)] for v in difference if v>0)
    threshold=min(positive,sum(r)-positive)
    counts=Counter({0:1})
    for rank in r:
        shifted={s+rank:n for s,n in counts.items()}
        counts.update(shifted)
    p=min(Fraction(1),Fraction(2*sum(n for s,n in counts.items() if s<=threshold),2**len(r)))
    return dict(nonzero=len(r),w_min=str(Fraction(threshold,2)),p_fraction=str(p),p=float(p))

def signed_pairs(rows):
    results=[]
    for (fam,),rr in sorted(groups(rows,"family").items()):
        base={}
        for (key,method),g in groups(rr,"case","method").items():
            assert len(g)==3
            base[key,method]=median(r["wall_s"] if r["status"]=="OPTIMAL" else r["cap"] for r in g)
        methods=sorted({r["method"] for r in rr}-{"USN-Opt"})
        keys=sorted({r["case"] for r in rr})
        tests=[]
        for m in methods:
            pairs=[(base[k,"USN-Opt"],base[k,m]) for k in keys]
            delta=[b-a for a,b in pairs]
            tests.append(dict(family=fam,alternative=m,n=len(keys),slower=sum(v>0 for v in delta),
                              faster=sum(v<0 for v in delta),median_ratio=median(b/a for a,b in pairs),
                              **wilcoxon(delta)))
        last=Fraction(0)
        for i,t in enumerate(sorted(tests,key=lambda t:Fraction(t["p_fraction"]))):
            last=max(last,min(Fraction(1),Fraction(t["p_fraction"])*(len(tests)-i)))
            t.update(holm_fraction=str(last),holm_p=float(last))
        results.extend(tests)
    return results

def write_csv(name, rows):
    first=["suite","case","family","u","seed","method","rep","cap","status","wall_s","objective","audit","core","input_sha256"]
    keys=first+sorted(set().union(*(r.keys() for r in rows))-set(first))
    with (ROOT/name).open("w",newline="") as f:
        writer=csv.DictWriter(f,keys)
        writer.writeheader()
        for r in rows:
            writer.writerow({k:(json.dumps(v,separators=(",",":"),sort_keys=True) if isinstance(v,(dict,list)) else v) for k,v in r.items()})

def load():
    plan=json.loads((ROOT/"preregister_anor.json").read_bytes())
    extra=json.loads((ROOT/"preregister_frontier_five.json").read_bytes())
    plan["jobs"]+=extra["jobs"]
    jobs={j["job_id"]:j for j in plan["jobs"]}
    records={}
    journal=ROOT/"journal"
    for p in sorted([*journal.glob("lane-*.jsonl"),*journal.glob("frontier-five-[0-9]*.jsonl")]):
        lane=int(p.stem.split("-")[-1])
        for line in p.open():
            r=json.loads(line)
            j=jobs[r["job_id"]]
            assert all(r[k]==v for k,v in j.items()) and r["core"]==lane
            spec=plan["cases"][r["case"]]
            assert r["input_sha256"]==spec["sha256"] and j["job_id"] not in records
            records[j["job_id"]]={k:v for k,v in spec.items() if k not in ("formula","sha256")}|r
    assert set(records)==set(jobs),f"{len(records)}/{len(jobs)}"
    return plan,[records[j["job_id"]] for j in plan["jobs"]]

def audit(plan,rows):
    ledger=dict(event_witnesses=0,distinct_event_witnesses=0,event_violations=[],objective_reconstruction_errors=[],
                conflicts=[],reference_disagreements=[],oracle_mismatches=[],run_errors=[],missing_witnesses=[],
                cross_solver_groups=0,independent_solver_family_groups=0,c0_mismatches=[],
                historical={},frontier_checks=[],cross_realization=[])
    with (ROOT/"reference/e1_selector_compiler.csv").open() as f:
        historic_c0={r["job_id"]:r for r in csv.DictReader(f)}
    ledger["c0_shared_native_counters_checked"]=0
    for r in rows:
        if r["status"]=="ERROR":
            ledger["run_errors"].append([r["job_id"],r.get("error")])
        if r["status"] in ("OPTIMAL","APPROX","FEASIBLE") and r.get("witness") is None:
            ledger["missing_witnesses"].append(r["job_id"])
        if r["suite"]=="c0":
            differences=dict(r.get("differences",{}))
            if r["method"]!="Full-Compile":
                archived=json.loads(historic_c0[r["historical_id"]]["stats_json"])
                fresh=r.get("stats",{})
                for k in archived.keys()&fresh.keys():
                    ledger["c0_shared_native_counters_checked"]+=1
                    if archived[k]!=fresh[k]:
                        differences[k]=[archived[k],fresh[k]]
            if r.get("matched") is not True or differences:
                ledger["c0_mismatches"].append([r["job_id"],r["status"],differences])
    for (key,),g in groups([r for r in rows if r["suite"]!="c0"],"case").items():
        s=plan["cases"][key]
        weights=None
        if key.startswith("c3"):
            raw,p=materialize(s)
            root=p["root"]
        else:
            blob=gzip.decompress((ROOT/"inputs"/(key+".json.gz")).read_bytes())
            assert hashlib.sha256(blob).hexdigest()==s["sha256"]
            data=json.loads(blob)
            raw,weights=data["raw"],data["weights"]
            root=None
        checked={}
        prepared=event.preprocess(raw)
        for (task,),rr in groups(g,"task").items():
            opt=[r for r in rr if r["status"]=="OPTIMAL"]
            methods={r["method"] for r in opt}
            values={r["objective"] for r in opt}
            if len(methods)>=2:
                ledger["cross_solver_groups"]+=1
            families={"native" if m.startswith(("-","+","USN-Opt")) else "CP-SAT" if m.startswith("CP-SAT") else m for m in methods}
            if len(families)>=2:
                ledger["independent_solver_family_groups"]+=1
            if len(values)>1:
                ledger["conflicts"].append([key,task,sorted(values)])
            expected=s.get("expected")
            if expected is not None and any(v!=expected for v in values):
                ledger["reference_disagreements"].append([key,task,expected,sorted(values)])
            if task in ("root","nonempty") and s.get("decision") is not None and any(v!=int(s["decision"]) for v in values):
                ledger["oracle_mismatches"].append([key,task,s["decision"],sorted(values)])
            ub=min(values|({expected} if expected is not None else set()),default=None)
            for r in rr:
                w=r.get("witness")
                if w is None:
                    continue
                mask=tuple(sorted(w))
                ledger["event_witnesses"]+=1
                if mask not in checked:
                    checked[mask]=len(mask)==len(set(mask)) and event.verify(raw,mask,prepared=prepared)
                if not checked[mask] or r.get("audit") is not True:
                    ledger["event_violations"].append(r["job_id"])
                score=(int(root in mask) if task in ("root","nonempty") else len(mask) if weights is None else
                       sum(event.indexed(weights,i) for i in mask))
                if score!=r["objective"] or (task=="nonempty" and bool(mask)!=bool(score)):
                    ledger["objective_reconstruction_errors"].append(r["job_id"])
                if ub is not None and score>ub:
                    ledger["conflicts"].append([key,task,r["job_id"],score,ub])
        ledger["distinct_event_witnesses"]+=len(checked)
    for suite in ("audit210","audit246"):
        reference=[]
        for (key,),rr in groups([r for r in rows if r["suite"]==suite],"case").items():
            expected=plan["cases"][key]["expected"]
            assert {r["method"] for r in rr}=={"USN-Opt","USN-Opt-v2",HIGHS} and len(rr)==3
            reference.append(dict(case=key,expected=expected,matched=all(r["status"]=="OPTIMAL" and r["objective"]==expected and r["audit"] for r in rr),
                                  results={r["method"]:[r["status"],r.get("objective")] for r in rr}))
        ledger["historical"][suite]=dict(inputs=len(reference),matched=sum(r["matched"] for r in reference),ledger=reference)
    for key,g in groups([r for r in rows if r["suite"]=="c3cross"],"seed","kind","task").items():
        vals=[r.get("objective") for r in g if r["status"]=="OPTIMAL" and r.get("audit")]
        ledger["cross_realization"].append(dict(key=key,match=len(vals)==len(g)==6 and len(set(vals))==1,objectives=vals))
    for (key,),g in groups([r for r in rows if r["suite"] in ("frontier","frontier_five")],"case").items():
        ub=min(r["upper"] for r in g if r.get("upper") is not None)
        for r in g:
            if r.get("objective") is not None and r["objective"]>ub+1e-6:
                ledger["conflicts"].append([key,"frontier",r["job_id"],r["objective"],ub])
        ledger["frontier_checks"].append(dict(case=key,best_upper=ub,audited_primals=sum(bool(r.get("audit")) for r in g)))
    ledger["window_certificates"]=window_certificates()
    ledger["c0_rows"]=sum(r["suite"]=="c0" for r in rows)
    ledger["c0_matches"]=ledger["c0_rows"]-len(ledger["c0_mismatches"])
    return ledger

def main():
    import fcntl
    guard=(ROOT/"journal/frontier-five.lock").open("r")
    fcntl.flock(guard,fcntl.LOCK_SH)
    plan,rows=load()
    ledger=audit(plan,rows)
    emit(ROOT/"audit_summary.json",ledger)
    def suites(*ss):
        return [r for r in rows if r["suite"] in ss]
    files={"c0_screening_compiler.csv":("c0",),"c1_benchmark.csv":("main","extreme"),"c1_weighted.csv":("weighted",),
           "c2_ablation.csv":("ablation",),"c2_phase_grid.csv":("phase",),"c3_dichotomy.csv":("c3","c3stress","c3cross")}
    for filename,ss in files.items():
        write_csv(filename,suites(*ss))
    emit(ROOT/"c1_frontier.json",suites("frontier","frontier_five"))
    env=[json.loads(l) for l in (ROOT/"journal/environment.jsonl").open()]
    assert env[-1]["stage"]=="end" and env[-1]["exit_codes"]==[0]*24
    extra_env=[json.loads(l) for l in (ROOT/"journal/frontier-five-environment.jsonl").open()]
    assert extra_env[-1]["stage"]=="end" and extra_env[-1]["exit_codes"]==[0]*3
    primary_end=env[-1]
    env.extend(e for e in extra_env if e["utc"]>primary_end["utc"])
    host=dict(start=env[0],end=env[-1],samples=len(env),load_1m_range=[min(r["load"][0] for r in env),max(r["load"][0] for r in env)],
              load_1m_median=median(r["load"][0] for r in env),wall_sum=sum(r["wall_s"] for r in rows),
              tree_cpu_sum=sum(r["process_tree_cpu_s"] for r in rows),thread_hist=dict(Counter(r["sampled_threads"] for r in rows)),
              highs_thread_hist=dict(Counter(r["sampled_threads"] for r in rows if r["method"]==HIGHS)),
              thread_hist_by_method={m[0]:dict(Counter(r["sampled_threads"] for r in g)) for m,g in groups(rows,"method").items()})
    host.update(primary_end=primary_end,supplement_start=extra_env[0],supplement_end=extra_env[-1])
    host["cpu_wall"]=host["tree_cpu_sum"]/host["wall_sum"]
    solver_times=[r["process_tree_cpu_s"]/r["wall_s"] for r in rows if r["wall_s"]>=1]
    host["long_row_cpu_wall_median"]=med(solver_times)
    host["long_rows"]=len(solver_times)
    grid=suites("main","extreme")
    stats=dict(planned=len(plan["jobs"]),recorded=len(rows),host=host,denominators=summaries(rows,"suite"),
               c0=summaries(suites("c0"),"family","u","method"),grid=summaries(grid,"family","u","method"),
               grid_pooled=summaries(grid,"u","method"),weighted=summaries(suites("weighted"),"family","u","method"),
               ablation=signed_pairs(suites("ablation")),ablation_by_size=summaries(suites("ablation"),"family","u","method"),
               phase=summaries(suites("phase"),"h","c","method"),stress=summaries(suites("c3stress"),"method"),
               c3=summaries(suites("c3"),"track","task","kind","method"),c3_sizes=summaries(suites("c3"),"track","task","kind","v","method"),
               c3_cells=summaries(suites("c3"),"track","task","kind","v","ratio","method"))
    stats["main_paired_by_size"]=[]
    for (u,),g in sorted(groups([r for r in grid if r["method"] not in ("LP-Cycle","MaxFlow-2Approx")],"u").items()):
        stats["main_paired_by_size"].extend(dict(u=u,**test) for test in signed_pairs(g))
    stats["ablation_paired_by_size"]=[]
    for (u,),g in sorted(groups(suites("ablation"),"u").items()):
        stats["ablation_paired_by_size"].extend(dict(u=u,**test) for test in signed_pairs(g))
    stats["weighted_ratios"]=[]
    for (m,),rr in groups(suites("weighted"),"method").items():
        if m not in ["MaxFlow-2Approx","LP-Cycle"]:
            continue
        ratios=[]
        failures=[]
        unmatched=0
        for r in rr:
            g=[x for x in suites("weighted") if x["case"]==r["case"] and x["status"]=="OPTIMAL"]
            if not g or r["status"]!="APPROX":
                unmatched+=1
                continue
            weights=json.loads(gzip.decompress((ROOT/"inputs"/(r["case"]+".json.gz")).read_bytes()))["weights"]
            total=sum(weights.values() if isinstance(weights,dict) else weights)
            opt=total-g[0]["objective"]; got=total-r["objective"]
            if opt:
                ratios.append(Fraction(got,opt))
            factor=2 if m=="MaxFlow-2Approx" else r["stats"]["h"]
            if got>factor*opt:
                failures.append(r["job_id"])
        stats["weighted_ratios"].append(dict(method=m,defined=len(ratios),unmatched=unmatched,median=str(med(ratios)),maximum=str(max(ratios,default=None)),factor_violations=failures))
    emit(ROOT/"formal_anor_stats.json",stats)
    from report_anor import render
    render(stats,ledger,suites("frontier","frontier_five"))
    print("planned",len(plan["jobs"]),"recorded",len(rows),"witnesses",ledger["event_witnesses"],"violations",len(ledger["event_violations"]),"conflicts",len(ledger["conflicts"]))

if __name__=="__main__":
    main()

