"""Rebuild event orders and check archived selections and window certificates.

Run with Python 3.10+ and no optimization flag. May take several minutes.
This exercises feasibility of recorded witnesses, not optimality.
"""
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys


def require(condition, label):
    if not condition:
        raise ValueError(label)


def main(root):
    if not __debug__:
        raise RuntimeError("Regeneration requires active assertions")
    base = Path(root) / "combinatorial"
    sys.path[:0] = [str(base), str(Path(root) / "engine")]
    from verification import preprocess, verify
    from dichotomy import materialize
    from events import digest

    plan = json.loads((base / "preregister_anor.json").read_bytes())
    cases = plan["cases"]
    witnesses = defaultdict(Counter)
    certs = defaultdict(list)
    for f in sorted((base / "journal").glob("*.jsonl")):
        with f.open() as stream:
            for line in stream:
                rec = json.loads(line)
                w = rec.get("witness")
                if w is None:
                    continue
                key = rec["case"]
                require(rec["input_sha256"] == cases[key]["sha256"], key)
                require(len(w) == len(set(w)), "Duplicate owner")
                witnesses[key][tuple(sorted(w))] += 1
    for record in json.loads((base / "window_certificates.json").read_bytes()):
        certs[record["case"]].append(record)

    n = distinct = checked = formulas = 0
    for index, (key, spec) in enumerate(sorted(cases.items())):
        if index % 100 == 0:
            print(f"  Event verification: {index}/{len(cases)} registered cases scanned", flush=True)
        if "formula" in spec:
            raw, compiled = materialize(spec)
            require(digest(raw) == spec["sha256"], key + " event hash")
            require(digest(compiled) == spec["compiled_sha256"], key + " formula hash")
            formulas += 1
        elif key in witnesses or key in certs:
            blob = gzip.decompress((base / "inputs" / (key + ".json.gz")).read_bytes())
            require(hashlib.sha256(blob).hexdigest() == spec["sha256"], key)
            raw = json.loads(blob)["raw"]
        else:
            continue
        if key not in witnesses and key not in certs:
            continue
        data = preprocess(raw)
        for subset, frequency in witnesses[key].items():
            require(verify(raw, subset, prepared=data), key + " invalid event selection")
            n += frequency
            distinct += 1
        for rec in certs[key]:
            require(spec["sha256"] == rec["input_sha256"], key + " window hash")
            pool = set(raw["candidates"])
            pair = []
            for r in (rec["first"], rec["second"]):
                if set(r) == {"selected"}:
                    s = set(r["selected"])
                else:
                    require(set(r) == {"excluded"} and set(r["excluded"]) <= pool, key)
                    s = pool - set(r["excluded"])
                require(verify(raw, s, require_acyclic=rec["both_also_acyclic"], prepared=data),
                        key + " invalid window")
                pair.append(s)
            require(not verify(raw, pair[0] & pair[1], require_acyclic=False, prepared=data),
                    key + " intersection is a window")
            checked += 1
    print(f"Rebuilt {formulas} registered formula cases. Event verification: "
          f"{n} witnesses, {distinct} case-selection pairs, {checked} non-unarity certificates.")
    require((n, distinct, checked) == (11552, 3404, 250), "Audit counts differ")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parent)
