import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT/sub) for sub in ('native', 'frozen', 'method')]


def inputs():
    cases = json.load(gzip.open(ROOT/'inputs.json.gz'))
    for case in cases:
        blob = json.dumps(case['model'], sort_keys=True, separators=(',', ':')).encode()
        assert hashlib.sha256(blob).hexdigest() == case['model_sha256']
    return cases


def atomic(path, obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, separators=(',', ':'),sort_keys=True)+'\n')
    tmp.replace(path)

