"""Six single-core lanes, warmed backends, one killable child per timed endpoint."""
import collections
import datetime
import gzip
import hashlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import random
import resource
import signal
import sys
import time
import traceback

from native import ROOT, v2, v3, run_native, core, verify
from frozen_inputs import canonical, sha
from baselines import run, warm_backend
from topology import diagnose, graph_sets
from certificates import certificate
from weapons import run as odd_cuts

NATIVE={'USN-Opt':'full','USN-Opt-v2':'v2','-bidir_branch':'-bidir'}
CLOCK=time.perf_counter
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def treewidth_lower(k):
    # Each contraction yields a graph minor. Its minimum degree lower-bounds treewidth.
    adj={i:set(v) for i,v in enumerate(graph_sets(k))}
    lower=0
    while adj:
        a=min(adj,key=lambda v:(len(adj[v]),v))
        nbr=adj[a];lower=max(lower,len(nbr))
        if nbr:
            b=min(nbr,key=lambda v:(len(adj[v]&nbr),v))
            for v in nbr-{b}:adj[v].discard(a);adj[v].add(b);adj[b].add(v)
            adj[b].discard(a)
        del adj[a]
    return lower

def selector_comparison(raw,spec,method,module=v3):
    begin=CLOCK();eng=module.Engine(raw);started=CLOCK()
    if method=='R_full':
        sel,_=eng.selector();elapsed=CLOCK()-started;primary=eng.stats()
        matched=format(sum(1<<i for i in sel),'x')==spec['selector_ref']
        legal=verify(raw,sel,require_acyclic=False)
    else:
        from query_study import HornClosure
        ids=raw['candidates'];rng=random.Random(spec['seed']^0xB4D1)
        pools=[set(ids),set(ids)-set(rng.sample(ids,2)),{v for v in ids if rng.random()<.82}]
        compile_started=CLOCK();rules,primary=eng.compile();elapsed=CLOCK()-compile_started
        closure=HornClosure(ids,rules);all_ids=set(ids)
        subsets=[sorted(all_ids-set(closure.close(all_ids-s)[0])) for s in pools]
        matched=sha(canonical(subsets))==spec['selector_ref']
        legal=all(set(selected)==eng.selector(pool)[0] and verify(raw,selected,require_acyclic=False)
                  for pool,selected in zip(pools,subsets))
    return dict(status='MATCH' if matched and legal else 'MISMATCH',audit=legal,matched=matched,prep_s=started-begin,primary_s=elapsed,stats=primary)

def endpoint(j,spec,data,stage=lambda name: None):
    if j['suite'].startswith('c3'):
        from dichotomy import evaluate
        return evaluate(j,spec,data,stage)
    method=j['method'];raw=data['raw'];weights=data.get('weights')
    if isinstance(weights,dict):weights={int(i):w for i,w in weights.items()}
    if method in ('MaxFlow-2Approx','LP-Cycle') and spec['family']=='overlap_cycle':
        return dict(status='INAPPLICABLE_NONUNARY',scope='predeclared nonunary family')
    if j['suite']=='e1paired':return selector_comparison(raw,spec,j['task'],v3 if method=='USN-Opt' else v2)
    if j['suite']=='e1':return selector_comparison(raw,spec,method)
    if method=='Kernel-certificate':
        k=dict(input=j['case'],**core(raw))
        topo=diagnose(k)
        topo.update(tw_lower=treewidth_lower(k))
        cert=certificate(k)
        return dict(status='CERTIFICATE',topology=topo,certificate=cert)
    if method=='USN-Opt-core-incumbent':
        from frontier_replay import run as replay
        return replay(raw,j['cap'])
    if method=='CP-SAT-OddCuts':return odd_cuts(raw,j['cap'])
    name=NATIVE.get(method,method)
    if method in NATIVE or method[0] in ('+','-'):
        return run_native(raw,name,j['cap'],weights)
    r=run(raw,method,weights,time_limit=j['cap'],seed=spec['seed'])
    return dict(status=r['status'],witness=r['selected'],objective=r['objective'],audit=r['audit'],
                stats=r['stats'],elapsed=r['total_seconds'],prep_s=r.get('preparation_seconds'),
                audit_s=r.get('audit_seconds'),exclusion=r.get('exclusion'))

def child(send,job,spec,data):
    try:
        os.setsid()
        start=CLOCK();cpu=time.process_time()
        send.send(('ready',start,utc()))
        from campaign import evaluate
        try:
            result=evaluate(job,spec,data,lambda name: send.send(('phase',(name,CLOCK()-start))))
        except TimeoutError:
            result=dict(status='TIMEOUT', audit=None)
        elapsed=CLOCK()-start
        result.update(wall_s=elapsed,cpu_s=time.process_time()-cpu,rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      threads=len(os.listdir('/proc/self/task')),finished=utc())
        send.send(('done',result))
    except Exception:
        send.send(('error',traceback.format_exc()))
    finally:send.close()

def one(job,spec,data,core_id):
    ctx=mp.get_context('fork');read,send=ctx.Pipe(False)
    proc=ctx.Process(target=child,args=(send,job,spec,data));proc.start();send.close()
    start=CLOCK();stamp=utc();samples=[];phases=[]
    try:
        if not read.poll(30):raise RuntimeError('child initialization exceeded 30s')
        tag,start,stamp=read.recv()
        assert tag=='ready'
        # Parent enforces the registered wall cap. Native/library soft deadlines can exit earlier.
        while True:
            remain=start+job['cap']-CLOCK()
            if remain<=0 or read.poll(min(remain,1.0)):
                if not read.poll(0):
                    result=dict(status='TIMEOUT',termination='wall_watchdog',wall_s=job['cap'],audit=None)
                    os.killpg(proc.pid,signal.SIGKILL);break
                tag,payload=read.recv()
                if tag=='phase':
                    phases.append(payload);continue
                if tag=='error':raise RuntimeError(payload)
                result=payload
                if result['wall_s']>job['cap']:result.update(status='TIMEOUT',termination='over_budget')
                break
            try:
                ss=Path(f'/proc/{proc.pid}/status').read_text().splitlines()
                samples.append(int(next(l for l in ss if l.startswith('Threads:')).split()[-1]))
            except (FileNotFoundError,StopIteration):pass
    except Exception:
        result=dict(status='ERROR',error=traceback.format_exc(),wall_s=CLOCK()-start)
    finally:
        if proc.is_alive() and 'result' in locals() and result.get('status')=='ERROR':proc.kill()
        _,status,usage=os.wait4(proc.pid,0);proc._popen.returncode=os.waitstatus_to_exitcode(status)
        read.close()
    result['process_tree_cpu_s']=usage.ru_utime+usage.ru_stime
    result.setdefault('cpu_s',usage.ru_utime+usage.ru_stime)
    result.setdefault('rss_kib',usage.ru_maxrss)
    if phases:result['phases']=phases
    result['sampled_threads']=max(samples+[result.get('threads',1)])
    result.update(core=core_id,nice=os.nice(0),started=stamp,finished=result.get('finished',utc()))
    return result

def main(planfile,lane,core_id):
    assert os.sched_getaffinity(0)=={core_id} and os.nice(0)==10
    for m in ('Legacy-Core','CP-SAT-Conflict','Z3-Rank','LP-Approx'):warm_backend(m)
    if planfile.stem=='preregister_e1paired':
        import query_study
    if planfile.stem=='preregister_c3':
        import dichotomy, methods
    import z3
    z3.set_param('parallel.enable',False);z3.set_param('smt.threads',1);z3.set_param('sat.threads',1)
    plan=json.loads(planfile.read_bytes());out=ROOT/'journal';out.mkdir(exist_ok=True)
    log=out/f'{planfile.stem}-{lane}.jsonl'
    done={json.loads(l)['job_id'] for l in log.open()} if log.exists() else set()
    if planfile.stem=='preregister_c3':
        assignment=json.loads((ROOT/'c3_lane_assignment.json').read_bytes())
        assert assignment['preregistration_sha256']==sha(planfile.read_bytes())
        lane_for=lambda key:assignment['cases'][key]
    else:
        lane_for=lambda key:int(sha(key.encode())[:12],16)%6
    jobs=[j for j in plan['jobs'] if lane_for(j['case'])==lane and j['job_id'] not in done]
    for j in jobs:
        spec=plan['cases'][j['case']]
        if j['suite'].startswith('c3'):
            from dichotomy import materialize
            data=materialize(spec)
        else:
            blob=gzip.decompress((ROOT/'inputs'/(j['case']+'.json.gz')).read_bytes())
            assert sha(blob)==spec['sha256'];data=json.loads(blob)
        res=one(j,spec,data,core_id)
        rec=dict(**j,input_sha256=spec['sha256'],**res)
        with log.open('a') as f:
            f.write(json.dumps(rec,separators=(',',':'))+'\n');f.flush()
        if res['status']=='ERROR':print(j,res['error'],flush=True)
if __name__=='__main__':main(Path(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]))
