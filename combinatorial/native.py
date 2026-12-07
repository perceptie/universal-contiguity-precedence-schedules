"""Private ABI selector, ablations and root-kernel extraction."""
import ctypes as C
import importlib.util
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'frozen_v2'))
import usn_opt as v2
from verification import verify
spec=importlib.util.spec_from_file_location('probe_native_v3',ROOT.parent/'engine'/'usn_opt.py')
v3=importlib.util.module_from_spec(spec);spec.loader.exec_module(v3)
switches={'full':0,'-gated_nt':1,'-pure_kernel':2,'-odd_cycle_bound':4,'+unconfined_2nb':8,
          '-deg2_fold':16,'-dep_dom_twin':32,'-conflict_horn_fp':64,'-lazy_cache':0,'-bidir':0}
def options(name,mode=0,choice=()):
    data=(v3.I*len(choice))(*choice)
    v3.lib.usn_options(switches[name]^8,mode,len(choice),data)
def core(raw):
    options('full',1);e=v3.Engine(raw)
    try:e.solve()
    except ValueError as ex:
        if str(ex)!='core_capture':raise
    else:raise ValueError('solved before first branch')
    meta=(v3.I*2)();n=v3.lib.usn_root_core(None,meta);pairs=(v3.I*(2*n))()
    v3.lib.usn_root_core(pairs,meta)
    return dict(n=meta[0],internal_offset=meta[1],projected_pairs=e.stats()['projected_pairs'],
                edges=list(zip(pairs[::2],pairs[1::2])))
def counts(e,isv3):
    stats=e.stats()
    if isv3:
        a=(v3.L*10)();b=(v3.L*5)()
        v3.lib.usn_next_stats(a);v3.lib.usn_kernel_stats(b)
        stats.update(zip('strengthened impossible isolated simplicial dominated twin fold nt_gates pure_nodes pure_prunes'.split(),a))
        stats.update(zip(('funnels','unconfined','mirrors'),b))
    return stats
def run_native(raw,name,cap,weights=None,mode=0,choice=()):
    isv3=name!='v2';mod=v3 if isv3 else v2
    if isv3:options("full" if name=="-bidir" else name,mode,choice)
    begin=time.perf_counter();e=mod.Engine(raw);prep=time.perf_counter()-begin
    e.set_time_limit(max(0,cap-prep))
    try:
        sel,_=e.solve(weights,bidir_branch=name!="-bidir",lazy_cache=name!="-lazy_cache")
        solved=time.perf_counter();assert verify(raw,sel)
        elapsed=time.perf_counter()-begin
        return dict(status='OPTIMAL' if elapsed<=cap else 'TIMEOUT',witness=sorted(sel),objective=len(sel) if weights is None else sum(weights[v] for v in sel),audit=True,elapsed=elapsed,prep_s=prep,audit_s=time.perf_counter()-solved,stats=counts(e,isv3))
    except TimeoutError:
        return dict(status='TIMEOUT',witness=None,objective=None,audit=None,elapsed=time.perf_counter()-begin,prep_s=prep,stats=counts(e,isv3))

