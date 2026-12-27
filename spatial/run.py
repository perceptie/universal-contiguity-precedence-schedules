"""Independent timed calls. Paired configurations of a given input/rep use one logical CPU."""
import collections
import fcntl
import hashlib
import itertools
import os
import platform
import random
import sys
from time import perf_counter
from bootstrap import ROOT, atomic, inputs
import z3
import ortools
from ortools.sat.python import cp_model
from bounded import bounded
from contact_projection_e2e import solve, audit_positive, prepare_model
from unified import run_case

CPUS = tuple(range(28,52))
SEED = 120126
STD = ('CP','Z3')


def all_jobs(cases):
    from sensitivity import variants
    groups = collections.defaultdict(list)
    rng = random.Random(SEED)
    for c in cases:
        rg = c['regime']
        def add(suite,rep,methods,backends,closures=(True,),case=c):
            configs = list(itertools.product(methods,backends,closures))
            groups[case['model_sha256'],rep].append((case,suite,rep,configs))
        if rg=='audit':
            add('control',0,['Full','TG','USN'],(*STD,'HiGHS-MILP'),(True,False))
        if not c['formal']:
            continue
        for rep in range(1 if rg=='R4' else 3):
            if rg in ('R1','R2','R3'):
                add('s1',rep,['Full','TG','USN'],(*STD,'HiGHS-MILP'))
            if rg in ('R4','R5') or c['n']!=80:
                add('s2',rep,['explicit','contact'],STD)
            if rg in ('R4','R5'):
                add('s3',rep,['Full','TG','USN-Full','USN-SubBlock','USN-PrimalDual'],STD)
                if rg=='R5' or c['metadata']['scale']==1:
                    add('s3',rep,['Full','USN-Full','USN-PrimalDual'],('HiGHS-MILP',))
        if rg=='R5' and c['n']==80:
            add('s4b',0,['Full','USN-Full','USN-SubBlock','USN-PrimalDual'],(*STD,'HiGHS-MILP'))
        for variant in variants(c):
            add('s4a',0,['USN-PrimalDual'],('CP',),case=variant)
    items=list(groups.values())
    rng.shuffle(items)
    def cost(block):
        return sum(len(cfg)*(180 if s=='s4b' else
                            max(1,(c['n']/12)**2) if c['regime']=='R5' else
                            max(1,(c['n']/50)**2) if c['regime'] in ('R1','R2','R3') else 0.4)
                   for c,s,r,cfg in block)
    load=[0]*len(CPUS)
    jobs=[]
    for block in sorted(items,key=cost,reverse=True):
        lane=min(range(len(CPUS)),key=load.__getitem__)
        load[lane]+=cost(block)
        merged={}
        for c,s,r,cfg in block:
            merged.setdefault((s,c['case_id']),[]).extend((c,s,r,m,b,cl) for m,b,cl in cfg)
        segments=list(merged.values())
        rng.shuffle(segments)
        for segment in segments:
            rng.shuffle(segment)
            jobs.extend((CPUS[lane],*v) for v in segment)
    return jobs


def run(c,method,be,closure,snap,cap):
    if method=='USN-Full':
        return run_case(c,'full',be,cap,snap)
    if method in ('USN-SubBlock','USN-PrimalDual'):
        if method=='USN-SubBlock':
            return run_case(c,'sub',be,cap,snap)
        from dual import screen
        begin=perf_counter()
        result=screen(c['model'],1.5)
        dual_s=perf_counter()-begin
        if result['status']=='NO':
            return dict(status='NO',audited=False,dual=result,dual_s=dual_s,seconds=dual_s)
        def snapshot(row):
            snap(dict(row,dual=result,dual_s=dual_s))
        row=run_case(c,'hybrid',be,cap-dual_s,snapshot)
        return dict(row,dual=result,dual_s=dual_s,seconds=perf_counter()-begin)
    solver_method=method if method in ('Full','TG') else 'USN'
    geometry='contact' if method=='contact' else 'explicit'
    return solve(c['model'],solver_method,be,cap,closure,0,snapshot=snap,selector='buffered',geometry=geometry)


def metadata(cpu,phase):
    return dict(cpu=cpu,nice=os.nice(0),affinity=list(os.sched_getaffinity(0)),
                hostname=platform.node(),python=sys.version,python_path=sys.executable,
                linux=platform.platform(),ortools=ortools.__version__,z3=z3.get_version_string(),
                clock='time.perf_counter',phase=phase,time_utc=__import__('datetime').datetime.now(
                    __import__('datetime').timezone.utc).isoformat(),loadavg=os.getloadavg(),
                env={k:os.environ.get(k) for k in ('PYTHONHASHSEED','PYTHONPATH','OMP_NUM_THREADS',
                    'OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')},
                seed=0,job_shuffle_seed=SEED,backend_threads=1,parallel_z3=False,
                native_sha256=hashlib.sha256((ROOT/'native/libusn_core.so').read_bytes()).hexdigest())


def main(cpu, phase):
    assert cpu in CPUS and os.sched_getaffinity(0)=={cpu} and os.nice(0)==10
    assert all(os.environ[k]=='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'))
    lock=(ROOT/f'logs/lane-{cpu}.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    z3.set_param('parallel.enable',False)
    z3.set_param('smt.threads',1)
    z3.get_version_string()
    cases=inputs()
    atomic(ROOT/f'logs/{phase}-{cpu}-start.json',metadata(cpu,phase))
    if phase=='matrix':
        assert (ROOT/'logs/control_gate.json').is_file()
    for lane,c,suite,rep,method,be,closure in all_jobs(cases):
        if lane!=cpu or ((phase=='control') != (suite=='control')):
            continue
        key=f"{c['case_id']}__{rep}__{method}__{be}__{int(closure)}"
        path=ROOT/'rows'/suite/(key+'.json')
        if path.exists():continue
        cap=180. if suite=='s4b' else 30.
        start=perf_counter()
        raw,expired=bounded(lambda snap:run(c,method,be,closure,snap,cap),cap)
        val=raw or {}
        if expired:
            val.update(status='UNKNOWN',seconds=cap,audited=False,reason='hard end-to-end deadline')
            for k in ('witness','audit_events'):val.pop(k,None)
        assert val['status'] in ('YES','NO','UNKNOWN') and val['seconds']<=cap+.001
        if val['status']=='YES':
            assert val['audited'] and val['audit_events']==audit_positive(prepare_model(c['model']),val['witness'])
        if suite=='control':
            assert val['status']==c['expected']
            if method=='USN':assert val['selected'] in c['oracle_maxima'][str(closure)]
        if c['known'] and val['status']!='UNKNOWN':assert val['status'] in c['known'],(key,val['status'],c['known'])
        atomic(path,dict(val,case_id=c['case_id'],model_sha256=c['model_sha256'],regime=c['regime'],n=c['n'],
            phase=phase,suite=suite,rep=rep,method=method,backend=be,closure=closure,seed=0,cpu=cpu,
            cap_s=cap,external_wall_s=perf_counter()-start,hard_timeout=expired))
    atomic(ROOT/f'logs/{phase}-{cpu}-finish.json',metadata(cpu,phase))


if __name__=='__main__':
    main(int(sys.argv[1]),sys.argv[2])

