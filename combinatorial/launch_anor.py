"""Launch only the registered physical cores and retain host and build provenance."""
import collections
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import ortools
import z3

ROOT=Path(__file__).resolve().parent
JOURNAL=ROOT/"journal"
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def record(data):
    with (JOURNAL/"environment.jsonl").open("a") as f:
        f.write(json.dumps(dict(utc=now(),load=os.getloadavg(),**data))+"\n")
def main():
    JOURNAL.mkdir(exist_ok=True)
    guard=(JOURNAL/"active.lock").open("a")
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    cpus=list(range(24))
    assert set(cpus)==os.sched_getaffinity(0)
    cpu_file=JOURNAL/"lscpu.txt"
    cpu_file.write_text(subprocess.check_output(["lscpu"],text=True)+"\n"+subprocess.check_output(["lscpu","-e=cpu,core,socket,node"],text=True))
    topo={}
    for i in cpus:
        d=Path(f"/sys/devices/system/cpu/cpu{i}/topology")
        topo[i]={k:(d/k).read_text().strip() for k in ("physical_package_id","core_id","thread_siblings_list")}
        siblings=set(map(int,topo[i]["thread_siblings_list"].split(",")))
        assert topo[i]["physical_package_id"]=="0" and siblings.intersection(cpus)=={i}
    assert len({entry["core_id"] for entry in topo.values()})==len(cpus)
    assert ortools.__version__=="9.15.6755" and z3.get_version_string()=="4.15.3"
    threads=("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS","BLIS_NUM_THREADS")
    assert all(os.environ.get(k)=="1" for k in threads)
    record(dict(stage="start",topology=topo,host=platform.node(),system=platform.platform(),python=sys.version,executable=sys.executable,
                ortools=ortools.__version__,z3=z3.get_version_string(),z3_file=z3.__file__,highs="1.12.0 (755a8e02)",
                compiler=subprocess.check_output(["/usr/bin/g++","--version"],text=True).splitlines()[0],
                env={k:os.environ[k] for k in threads},plan_sha256=digest(ROOT/"preregister_anor.json"),
                binaries={str(p.relative_to(ROOT.parent)):digest(p) for p in [ROOT.parent/"engine/libusn_core.so",ROOT/"frozen_v2/libusn_core.so",ROOT/"frontier_replay"]},
                source_sha256={p.name:digest(p) for p in sorted(ROOT.glob("*.py"))}))
    procs=[]
    for core in cpus:
        with (JOURNAL/f"lane-{core:02d}.log").open("a") as log:
            procs.append(subprocess.Popen(["taskset","-c",str(core),sys.executable,"-B",str(ROOT/"campaign.py"),str(core)],stdout=log,stderr=log))
    while any(p.poll() is None for p in procs):
        time.sleep(30)
        record(dict(stage="running",active_lanes=[i for i,p in enumerate(procs) if p.poll() is None]))
    record(dict(stage="end",exit_codes=[p.returncode for p in procs]))
    assert all(p.returncode==0 for p in procs)
if __name__=="__main__":
    main()

