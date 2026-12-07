"""Check exported tables and summary identities against the registered jobs on either host."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def read(name):
    return json.loads((ROOT/name).read_bytes())

def main():
    plan=read("preregister_anor.json")
    assert len(plan["jobs"])==13386
    plan["jobs"]+=read("preregister_frontier_five.json")["jobs"]
    stats=read("formal_anor_stats.json");audit=read("audit_summary.json")
    assert len(plan["jobs"])==stats["planned"]==stats["recorded"]==13416
    jobs={j["job_id"]:j for j in plan["jobs"]}
    assert len(jobs)==13416
    by_suite=Counter(j["suite"] for j in jobs.values())
    coverage={}
    def check(rows,suites):
        ids={r["job_id"] for r in rows}
        assert ids=={k for k,j in jobs.items() if j["suite"] in suites} and len(rows)==len(ids)
        assert all(int(r["core"])==jobs[r["job_id"]]["core"] and r["input_sha256"]==plan["cases"][r["case"]]["sha256"] for r in rows)
    files={"c0_screening_compiler.csv":("c0",),"c1_benchmark.csv":("main","extreme"),"c1_weighted.csv":("weighted",),
           "c2_ablation.csv":("ablation",),"c2_phase_grid.csv":("phase",),"c3_dichotomy.csv":("c3","c3stress","c3cross")}
    for name,suites in files.items():
        with (ROOT/name).open() as f:
            rows=list(csv.DictReader(f))
        check(rows,suites)
        coverage[name]=len(rows)
    rows=read("c1_frontier.json");check(rows,("frontier","frontier_five"))
    assert len({(r["rep"],r["seed"],r["cap"],r["method"]) for r in rows})==54
    assert {r["cap"] for r in rows}=={60,180}
    coverage["c1_frontier.json"]=len(rows)
    assert by_suite["audit210"]==630 and by_suite["audit246"]==738
    assert audit["c0_rows"]==900 and len(read("window_certificates.json"))==250
    assert len(audit["historical"]["audit210"]["ledger"])==210 and len(audit["historical"]["audit246"]["ledger"])==246
    assert len(audit["cross_realization"])==9 and len(stats["ablation"])==16
    assert stats["host"]["highs_thread_hist"]=={"1":sum(j["method"]=="HiGHS-MILP" for j in plan["jobs"])}
    assert len(stats["phase"])==24*5
    assert (ROOT/"EXPERIMENTS_ANOR_REPORT.md").read_text().count("|")>1000
    expected="308e92750b8668ebf491e21a3cd5710497e80bc7058b9bfe41c6d6f3c2ed510b"
    assert hashlib.sha256((ROOT.parent/"engine/libusn_core.so").read_bytes()).hexdigest()==expected
    assert (ROOT.parent/"engine/build.log").read_text().count(expected)==2
    for k,v in read("public_api_audit.json").items():
        assert v
    print("Reconciled",coverage,"and 1368 historical audit records.")
    print("Scientific outcomes:",{k:len(audit[k]) for k in ("event_violations","objective_reconstruction_errors","conflicts","oracle_mismatches","run_errors","missing_witnesses","c0_mismatches")})
if __name__=="__main__":
    main()

