"""Finite semantic audit and paired cost diagnostic for batched recognition.

Run from any directory with --output pointing to a result directory.  The
complete six-event domains use the preserved E30 direct implementation as an
independent implementation reference.  Random cases include outside residents,
parallel entries, release-source covers and cyclic owner quotients.
"""

import argparse
from collections import Counter
import csv
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import platform
import random
import statistics
import sys
import time
import tracemalloc

from batched_window import FixedEventPoset


ROOT = Path(__file__).resolve().parents[2]
REFERENCE = next((p for p in (
    ROOT / "experiments/e30_jco_extension/window_family_audit.py",
    ROOT / "submission/source_package/Online_Resource_1/experiments/e30_jco_extension/window_family_audit.py",
) if p.is_file()), None)


def closure_and_covers(n, edges):
    """Canonical representation, independent of the recognition algorithms."""
    reach = [0] * n
    for a, b in edges:
        reach[a] |= 1 << b
    for k in range(n):
        for a in range(n):
            if (reach[a] >> k) & 1:
                reach[a] |= reach[k]
    if any((reach[a] >> a) & 1 for a in range(n)):
        raise ValueError("event input has a cycle")
    covers = []
    ancestors = [0] * n
    for a, row in enumerate(reach):
        for b in range(n):
            if (row >> b) & 1:
                ancestors[b] |= 1 << a
    for a in range(n):
        for b in range(n):
            if (reach[a] >> b) & 1 and not (reach[a] & ancestors[b]):
                covers.append([a, b])
    return reach, covers


def generate_random(u, entries_per_owner=2, residents=1, edge_probability=0.08, seed=0):
    """Random event DAG; no rejection on selected-owner cycles or W outcomes.

    Random Kahn order preserves each entry-before-release constraint.  Other
    directed edges follow that order.  Residents have one remaining release
    event, no selectable entries.  Canonical covers are recomputed from ancestry.
    This is a controlled synthetic generator, not an industrial distribution.
    """
    rng = random.Random(seed)
    own, entries, releases, edges = [], [], [], []
    for i in range(u):
        size = (entries_per_owner if isinstance(entries_per_owner, int)
                else entries_per_owner[i])
        es = list(range(len(own), len(own) + size))
        c = len(own) + size
        own.extend([i] * (size + 1))
        entries.append(es)
        releases.append(c)
        edges.extend((e, c) for e in es)
    for i in range(u, u + residents):
        own.append(i)
    n = len(own)
    required = {c: set(es) for es, c in zip(entries, releases)}
    remaining, used, order = set(range(n)), set(), []
    while remaining:
        eligible = sorted(e for e in remaining if required.get(e, set()) <= used)
        e = rng.choice(eligible)
        remaining.remove(e)
        used.add(e)
        order.append(e)
    for a_idx, a in enumerate(order):
        for b in order[a_idx + 1:]:
            if rng.random() < edge_probability:
                edges.append((a, b))
    reach, covers = closure_and_covers(n, edges)
    return {"reach": reach, "covers": covers, "own": own,
            "entries": entries, "releases": releases,
            "candidates": list(range(u))}


def load_reference():
    if REFERENCE is None:
        raise FileNotFoundError("preserved E30 window_family_audit.py is absent from the project/artifact")
    spec = importlib.util.spec_from_file_location("preserved_direct_windows", REFERENCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def all_sets(candidates):
    candidates = sorted(candidates)
    return [frozenset(candidates[k] for k in range(len(candidates)) if (mask >> k) & 1)
            for mask in range(1 << len(candidates))]


def check_instance(data, reference, counts):
    model = FixedEventPoset(**data)
    pools = all_sets(model.candidates)
    windows = [s for s in pools if reference.w_family(
        model.reach, model.covers, model.own, model.entries, model.releases, s)]
    window_lookup = set(windows)
    counts["instances"] += 1
    counts["resident_instances"] += int(any(o not in model.candidates for o in model.own))
    counts["owner_cyclic_instances"] += int(model.owner_cycle(model.candidates) is not None)
    counts["release_source_instances"] += int(any(
        a in model.releases.values() and model.own[a] != model.own[b] for a, b in model.covers))
    for s in pools:
        counts["pools"] += 1
        cert = model.recognize(s)
        direct = model.recognize(s, "direct")
        if (cert is None) != (s in window_lookup) or cert != direct:
            raise AssertionError({"kind": "recognition", "S": sorted(s), "data": data,
                                  "batched": cert, "direct": direct})
        if cert is not None:
            counts["certificates"] += 1
            counts["kind_" + cert["kind"]] += 1
            counts["same_outside_endpoint_failures"] += int(
                cert["kind"] == "W4" and cert["p"] == cert["t"])
            b, P = cert["b"], set(cert["P"])
            if any(b in t and not P & t for t in windows):
                raise AssertionError({"kind": "global_certificate", "data": data, "certificate": cert})
            if not P <= model.candidates or P & s or len(P) > 2:
                raise AssertionError({"kind": "endpoint_owners", "certificate": cert})
        result, chain = model.selector(s)
        expected = frozenset().union(*(t for t in windows if t <= s))
        counts["selector_queries"] += 1
        counts["selector_deletions"] += len(chain)
        if result != expected:
            raise AssertionError({"kind": "selector", "data": data, "A": sorted(s),
                                  "expected": sorted(expected), "actual": sorted(result)})
    return counts


def audit(output, random_count=200, complete=True):
    reference = load_reference()
    report = {"status": "RUNNING", "domains": [], "random_inputs": "batched_random_inputs.jsonl"}
    if complete:
        for sizes in ((2, 2), (1, 1, 1)):
            start = time.perf_counter()
            own, entries, releases, posets = reference.generate(sizes)
            counts = Counter()
            for reach in sorted(posets):
                data = {"reach": reach, "covers": reference.covers_size(reach), "own": own,
                        "entries": entries, "releases": releases,
                        "candidates": list(range(len(entries)))}
                check_instance(data, reference, counts)
            row = {"domain": "all six-event posets", "entry_counts": sizes,
                   **dict(counts), "seconds": time.perf_counter() - start}
            report["domains"].append(row)
            print(json.dumps(row), flush=True)
    counts = Counter()
    start = time.perf_counter()
    with (output / report["random_inputs"]).open("w") as stream:
        for k in range(random_count):
            u = 3 + k % 4
            params = {"u": u, "entries_per_owner": [1 + (k + i) % 3 for i in range(u)],
                      "residents": k % 3, "edge_probability": (0.04, 0.12, 0.3)[k % 3],
                      "seed": 2026101000 + k}
            data = generate_random(**params)
            stream.write(json.dumps({"parameters": params, "input": data}) + "\n")
            check_instance(data, reference, counts)
    report["domains"].append({"domain": "seeded variable-entry DAGs", **dict(counts),
                               "seconds": time.perf_counter() - start})
    report["status"] = "PASS"
    report["mismatches"] = 0
    report["scope"] = "Finite checks against preserved direct W conditions and exhaustive window unions; not a proof."
    report["python"] = sys.version
    report["platform"] = platform.platform()
    report["source_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in (Path(__file__), Path(__file__).with_name("batched_window.py"), REFERENCE)}
    (output / "batched_audit.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def timed(call, repeats=3):
    times, result = [], None
    for _ in range(repeats):
        start = time.perf_counter()
        result = call()
        times.append(time.perf_counter() - start)
    return result, times


def benchmark(output, repeats=3):
    """Matched inputs and obligation order; finite costs, not asymptotic fitting.

    Tracemalloc is measured in a SEPARATE untimed call.  Each reported total
    consists of the common fixed preprocessing plus selector time.  Canonical
    input generation time is excluded for both methods and explicitly recorded.
    """
    rows = []
    with (output / "batched_benchmark_inputs.jsonl").open("w") as inputs:
        for u, probability, seed_idx in itertools.product((20, 40, 80, 120), (0.01, 0.04, 0.12), range(3)):
            params = {"u": u, "entries_per_owner": 2, "residents": 1,
                      "edge_probability": probability, "seed": 2026102000 + 100 * u + 10 * seed_idx + round(probability * 100)}
            start = time.perf_counter()
            data = generate_random(**params)
            generation = time.perf_counter() - start
            encoded = json.dumps(data, sort_keys=True).encode()
            input_sha = hashlib.sha256(encoded).hexdigest()
            inputs.write(json.dumps({"parameters": params, "input": data, "sha256": input_sha}) + "\n")
            model, pre_times = timed(lambda: FixedEventPoset(**data), repeats)
            pair = {}
            # Alternate timing order deterministically to reduce order bias.
            methods = ("batched", "direct") if seed_idx % 2 else ("direct", "batched")
            for method in methods:
                (result, chain), times = timed(lambda: model.selector(model.candidates, method), repeats)
                tracemalloc.start()
                measured = model.selector(model.candidates, method)
                peak = tracemalloc.get_traced_memory()[1]
                tracemalloc.stop()
                assert measured == (result, chain)
                row = {"u": u, "n": model.n, "density_parameter": probability,
                       "seed": params["seed"], "input_sha256": input_sha,
                       "cover_edges": len(model.covers), "method": method,
                       "input_generation_seconds": generation,
                       "preprocessing_seconds": statistics.median(pre_times),
                       "selector_seconds": statistics.median(times),
                       "total_seconds": statistics.median(pre_times) + statistics.median(times),
                       "selector_peak_bytes": peak, "recognition_calls": len(chain) + 1,
                       "deletions": len(chain), "result_cardinality": len(result),
                       "input_owner_cyclic": model.owner_cycle(model.candidates) is not None,
                       "result_owner_cyclic": model.owner_cycle(result) is not None,
                       "preprocessing_repeats_seconds": pre_times, "selector_repeats_seconds": times}
                pair[method] = (result, chain)
                rows.append(row)
            if pair["batched"] != pair["direct"]:
                raise AssertionError("paired selector traces differ")
            print(json.dumps({"benchmark_u": u, "density": probability, "seed_idx": seed_idx,
                              "last_pair_seconds": [r["selector_seconds"] for r in rows[-2:]]}), flush=True)
    summary = {"status": "PASS", "instances": len(rows) // 2, "timing_repeats": repeats,
               "records": rows, "python": sys.version, "platform": platform.platform(),
               "scope": "Controlled synthetic paired diagnostic, not industrial performance or an asymptotic proof.",
               "timing_boundary": "Common preprocessing from fixed reach/covers plus selector; generator excluded; peak memory measured separately.",
               "stop_rule": "Every selector runs to W acceptance with at most u deletions; no timeouts or censored cases.",
               "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                    for p in (Path(__file__), Path(__file__).with_name("batched_window.py"))}}
    (output / "batched_benchmark.json").write_text(json.dumps(summary, indent=2) + "\n")
    scalar_fields = [k for k in rows[0] if not k.endswith("repeats_seconds")]
    with (output / "batched_benchmark.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, scalar_fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--skip-complete", action="store_true")
    parser.add_argument("--random-count", type=int, default=200)
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--benchmark-only", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if not args.benchmark_only:
        result = audit(args.output, args.random_count, not args.skip_complete)
        print(json.dumps({"audit_status": result["status"], "domains": result["domains"]}), flush=True)
    if args.benchmark or args.benchmark_only:
        result = benchmark(args.output)
        print(json.dumps({"benchmark_status": result["status"], "instances": result["instances"]}), flush=True)
