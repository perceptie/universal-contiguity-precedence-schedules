"""Create the complete Socket 0 plan and bind all methods and matched controls before timing."""
import collections
import csv
import gzip
import hashlib
import json
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEED = 6291701
HIGHS = "HiGHS-MILP"
C0 = {"R_noSCC_single", "R_SCC_single", "R_full", "Compile_fast", "Full-Compile"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def register(old_e1_inputs):
    rng = random.Random(SEED)
    c12, c3 = [json.loads((ROOT / f"preregister_{s}.json").read_bytes()) for s in ("c12", "c3")]
    cases = {**c12["cases"], **c3["cases"]}
    jobs = []
    def add(j, **changes):
        jobs.append({k: v for k, v in (j | changes).items() if k != "job_id"})
    for j in c12["jobs"]:
        suite, method = j["suite"], j["method"]
        fam = cases[j["case"]]["family"]
        if suite in ("e1", "topology", "frontier"):
            continue
        if suite == "weighted" and method == "CP-SAT-Conflict":
            continue
        if fam == "overlap_cycle" and method in ("LP-Cycle", "MaxFlow-2Approx"):
            continue
        add(j)
        if suite == "extreme" and method == "MaxFlow-2Approx":
            add(j, method="LP-Cycle")
        if suite != "ablation" and method == "USN-Opt":
            add(j, method=HIGHS)
    for j in c3["jobs"]:
        add(j)
        if j["method"] == "USN-Opt":
            add(j, method=HIGHS)
    for case in sorted({j["case"] for j in c12["jobs"] if j["suite"] == "frontier"}):
        for cap in (60, 180):
            for method in ("USN-Opt-core-incumbent", "CP-SAT-OddCuts", HIGHS, "Doubled-Graph Matching UB"):
                add(dict(suite="frontier", case=case, cap=cap, rep=1, method=method))
    refs = {}
    with (ROOT / "reference/e1_selector_compiler.csv").open() as f:
        for r in csv.DictReader(f):
            if r["method"] not in C0:
                continue
            key = r["case_id"]
            stats = json.loads(r["stats_json"])
            refs[r["job_id"]] = {k: r[k] for k in ("selected_mask_hex", "viable_pairs", "boundary_filtered_pairs", "irredundant_rules", "recognition_calls", "selector_calls", "cuts")}
            refs[r["job_id"]]["query_digest"] = stats.get("query_digest")
            cases.setdefault(key, dict(case=key, family=r["family"], seed=int(r["seed"]), u=int(r["u"]), sha256=r["input_sha256"]))
            dest = ROOT / "inputs" / (key + ".json.gz")
            if not dest.exists():
                shutil.copy2(old_e1_inputs / dest.name, dest)
            assert digest(gzip.decompress(dest.read_bytes())) == cases[key]["sha256"] == r["input_sha256"]
            add(dict(suite="c0", case=key, method=r["method"], cap=int(r["cap"]), rep=int(r["rep"]), historical_id=r["job_id"]))
    groups = collections.defaultdict(list)
    for j in jobs:
        spec = cases[j["case"]]
        key = (("formula", spec["v"], spec["ratio"], spec["seed"]) if j["suite"].startswith("c3") else ("case", j["case"]))
        groups[key].append(j)
    # Deterministic load balancing by problem size and wall allowance, without timing observations.
    def cost(group):
        return sum((j["cap"] if j["suite"]=="frontier" else 1 + (j["cap"] * min(1, cases[j["case"]]["u"]/1000) if j["suite"] in ("main","extreme","phase","ablation") else 3 if j["suite"].startswith("c3") else 0)) for j in group)
    lanes = [0.0] * 24
    blocks = []
    keys = list(groups)
    rng.shuffle(keys)
    for key in sorted(keys, key=lambda k: -cost(groups[k])):
        lane = min(range(24), key=lanes.__getitem__)
        lanes[lane] += cost(groups[key])
        group = groups[key]
        rng.shuffle(group)
        for j in group:
            j["core"] = lane
            j["job_id"] = digest(json.dumps(j,sort_keys=True).encode())[:24]
        blocks.append(group)
    rng.shuffle(blocks)
    jobs = [j for group in blocks for j in group]
    assert len(jobs) == len({j["job_id"] for j in jobs})
    out = dict(order_seed=SEED, cores=list(range(24)), cases=cases, jobs=jobs, c0_reference=refs,
               timing="Warmed backend. From raw declarations or supplied compiled rows through independent event audit. Parent wall watchdog. Each input, all repeats and methods share a singleton CPU. C3 twins share a CPU.",
               ablation="Median capped wall across three repeats per input. Exact two-sided signed ranks of absolute paired time differences, zeros removed, midranks for ties. Holm within eight options per family.")
    target=ROOT / "preregister_anor.json"
    payload=json.dumps(out,sort_keys=True,separators=(",",":")).encode()
    if target.exists():
        assert target.read_bytes()==payload
    else:
        target.write_bytes(payload)
    print(digest(payload), len(jobs), collections.Counter(j["suite"] for j in jobs))

if __name__=="__main__":
    register(Path(sys.argv[1]))

