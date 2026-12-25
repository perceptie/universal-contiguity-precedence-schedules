"""Return a checkable native incumbent even when the public proof-only solve times out."""
import subprocess
from time import perf_counter
from native import ROOT, core, run_native

def run(raw,cap):
    start=perf_counter()
    k=core(raw)
    capture=perf_counter()-start
    # Charge both capture and lift to the public end-to-end budget. Reserve at least 3 seconds.
    seconds=max(0.,cap-capture-max(3.,2*capture))
    graph=f"{k['n']} {len(k['edges'])} {seconds}\n"+''.join(f"{a} {b}\n" for a,b in k['edges'])
    r=subprocess.run([str(ROOT/'frontier_replay')],input=graph,text=True,capture_output=True,check=True)
    head,w=r.stdout.splitlines()
    proved,lb,nodes=map(int,head.split());choice=list(map(int,w.split()))
    assert len(set(choice))==lb and all(not (a in choice and b in choice) for a,b in k['edges'])
    lifted=run_native(raw,'full',cap-(perf_counter()-start),mode=2,choice=choice)
    assert lifted['audit'] and lifted['objective']==lb+k['internal_offset']+k['projected_pairs']
    return dict(status='OPTIMAL' if proved else 'FEASIBLE',objective=lifted['objective'],witness=lifted['witness'],
                audit=True,stats=dict(search_nodes=nodes,core_lower=lb,search_budget_s=seconds,capture_s=capture),
                elapsed=perf_counter()-start)
