"""Validate the public Linux interfaces and compute both relative checksum inventories."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
ENGINE=ROOT.parent/'engine'
def digest(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        return h.hexdigest()

def smoke():
    sys.path.insert(0,str(ENGINE))
    from usn_opt import Engine, solve
    from compiled import solve_compiled
    from solver_options import reductions
    raw=dict(candidates=[10,20],own=[10,10,20,20],entries={10:[0],20:[2]},
             releases={10:1,20:3},declared=[(0,1),(2,3),(0,3),(2,1)])
    assert solve(raw,{10:2,20:3})['objective']==3
    retry=Engine(raw)
    retry.set_time_limit(0)
    try:
        retry.conflicts()
    except TimeoutError:
        retry.set_time_limit(10)
    else:
        raise AssertionError('expected immediate deadline')
    assert retry.conflicts()==[(10,20)] and retry.solve({10:2,20:3})[0]=={20}
    with reductions(unconfined_2nb=True):
        with reductions(deg2_fold=False):assert len(Engine(raw).solve()[0])==1
    assert len(Engine(raw).solve()[0])==1
    assert solve_compiled(2,[],[(0,1)],root=1)[0]=={1}
    assert solve_compiled(2,[(1,())],[(0,1)],root=0)[0]=={0}
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        exe=Path(tmp)/'abi_smoke';env={**os.environ,'TMPDIR':tmp}
        subprocess.run(['g++','-std=c++20','-Wall','-Wextra','-Wpedantic','-O2',str(ROOT/'api_smoke.cpp'),
                        '-L'+str(ENGINE),'-lusn_core','-Wl,-rpath,'+str(ENGINE),'-o',str(exe)],check=True,env=env)
        msg=subprocess.check_output([str(exe)],text=True,env=env).strip()
    return dict(raw_weighted=True,post_timeout_reuse=True,scoped_switch_restore=True,compiled_cardinality_root=True,c_abi=msg)

def files():
    for d in (ENGINE,ROOT):
        for p in sorted(d.rglob('*')):
            if p.is_file() and '__pycache__' not in p.parts and p.name!='.DS_Store':yield p

def manifests():
    em=ENGINE/'SHA256SUMS';allm=ROOT/'SHA256SUMS'
    em.write_text(''.join(f'{digest(p)}  {p.relative_to(ENGINE)}\n' for p in files() if p.is_relative_to(ENGINE) and p!=em))
    paths=[p for p in files() if p!=allm]
    allm.write_text(''.join(f'{digest(p)}  {p.relative_to(ROOT.parent)}\n' for p in paths))
    return len(paths)
if __name__=='__main__':
    if '--verify' in sys.argv:
        expected={line[66:]:line[:64] for line in (ROOT/'SHA256SUMS').read_text().splitlines()}
        actual={str(p.relative_to(ROOT.parent)):digest(p) for p in files() if p!=ROOT/'SHA256SUMS'}
        assert expected==actual,(set(expected)^set(actual),[k for k in set(expected)&set(actual) if expected[k]!=actual[k]])
        print(f'{len(actual)} payload files, exact path and SHA-256 match; manifest {digest(ROOT/"SHA256SUMS")}')
    else:
        out=smoke()
        (ROOT/'public_api_audit.json').write_text(json.dumps(out,indent=2)+'\n')
        print(out,manifests())
