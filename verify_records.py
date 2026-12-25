"""Match combinatorial registrations, journals and publications, using only the standard library.

This audits recorded outcomes and their transcription. It does not solve the instances,
regenerate the C3 event orders or establish feasibility of stored witnesses.
"""
import argparse
import csv
import gzip
import hashlib
import json
from collections import defaultdict, Counter
from pathlib import Path


EXPORTS = {
    "c0_screening_compiler.csv": ("c0",),
    "c1_benchmark.csv": ("main", "extreme"),
    "c1_weighted.csv": ("weighted",),
    "c2_ablation.csv": ("ablation",),
    "c2_phase_grid.csv": ("phase",),
    "c3_dichotomy.csv": ("c3", "c3stress", "c3cross"),
}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def read(path):
    return json.loads(path.read_bytes())


def load_records(base):
    parent = base / "preregister_anor.json"
    plan, extra = read(parent), read(base / "preregister_frontier_five.json")
    cases = plan["cases"]
    require(hashlib.sha256(parent.read_bytes()).hexdigest() == extra["parent_sha256"],
            "Frontier registration has the wrong parent")
    require(all(cases[key] == spec for key, spec in extra["cases"].items()),
            "The two registrations describe different frontier inputs")
    jobs = plan["jobs"] + extra["jobs"]
    pending = {job["job_id"]: job for job in jobs}
    require(len(pending) == len(jobs) == 13416, "Missing or duplicate job in registration")
    require({j["case"] for j in jobs} == set(cases), "Unregistered or unused input")
    weights = {}
    for key, spec in cases.items():
        if "formula" in spec:
            continue
        blob = gzip.decompress((base / "inputs" / (key + ".json.gz")).read_bytes())
        require(hashlib.sha256(blob).hexdigest() == spec["sha256"], f"Input mismatch for {key}")
        weights[key] = json.loads(blob).get("weights")
    require(len(weights) == 613, "Wrong number of frozen input files")

    journals = sorted((base / "journal").glob("*.jsonl"))
    require(len(journals) == 27, "Expected 27 journal files")
    records = defaultdict(dict)
    witnesses = 0
    for path in journals:
        lane = int(path.stem.rsplit("-", 1)[1])
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                rec = json.loads(line)
                key = rec["job_id"]
                job = pending.pop(key, None)
                require(job is not None, f"Unregistered or repeated job {key}")
                require(all(rec[k] == v for k, v in job.items()) and rec["core"] == lane,
                        f"Job specification or lane mismatch for {key}")
                case, suite = rec["case"], rec["suite"]
                spec = cases[case]
                require(rec["input_sha256"] == spec["sha256"], f"Journal input digest for {key}")
                require(path.name.startswith("frontier-five-" if suite == "frontier_five" else "lane-"),
                        f"Wrong journal series for {key}")
                require(rec["status"] != "ERROR", f"Solver error for {key}")
                mask = rec.get("witness")
                if rec["status"] in ("OPTIMAL", "FEASIBLE", "APPROX"):
                    require(mask is not None, f"No witness for {key}")
                if mask is not None:
                    witnesses += 1
                    require(len(mask) == len(set(mask)) and rec.get("audit") is True,
                            f"Duplicate owner or missing audit for {key}")
                    if rec.get("task") in ("root", "nonempty"):
                        if spec["decision"] is not None and rec["status"] == "OPTIMAL":
                            require(rec["objective"] == int(spec["decision"]), f"Decision for {key}")
                        if rec["task"] == "nonempty":
                            require(rec["objective"] == int(bool(mask)), f"Nonemptiness for {key}")
                    else:
                        w = weights.get(case)
                        if isinstance(w, dict):
                            score = sum(w[str(i)] for i in mask)
                        elif isinstance(w, list):
                            score = sum(w[i] for i in mask)
                        else:
                            score = len(mask)
                        require(score == rec["objective"], f"Witness objective for {key}")
                    if rec["status"] == "OPTIMAL" and spec.get("expected") is not None:
                        require(rec["objective"] == spec["expected"], f"Reference optimum for {key}")
                row = {k: v for k, v in spec.items() if k not in ("formula", "sha256")}
                row.update(rec)
                records[suite][key] = row
    require(not pending, f"Missing {len(pending)} registered jobs")
    return records, plan["c0_reference"], witnesses


def csv_value(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, separators=(",", ":"))
    return "" if value is None else str(value)


def check_csv(path, expected):
    columns = set("suite case family u seed method rep cap status wall_s objective audit core input_sha256".split())
    for rec in expected.values():
        columns.update(rec)
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        require(set(reader.fieldnames) == columns and len(reader.fieldnames) == len(columns),
                f"Wrong columns in {path.name}")
        for row in reader:
            key = row["job_id"]
            rec = expected.pop(key, None)
            require(rec is not None and None not in row, f"Invalid or duplicate {key} in {path.name}")
            for field, value in row.items():
                require(csv_value(rec.get(field)) == value, f"{path.name} job {key} field {field}")
    require(not expected, f"Missing {len(expected)} rows in {path.name}")


def check_c0(base, records, reference, audit):
    with (base / "reference/e1_selector_compiler.csv").open(encoding="utf-8", newline="") as stream:
        old = {r["job_id"]: r for r in csv.DictReader(stream)}
    counters = 0
    for key, row in records.items():
        ref = reference[row["historical_id"]]
        require(row["matched"] and not row["differences"], f"C0 mismatch for {key}")
        for field, value in ref.items():
            if value not in (None, ""):
                require(str(row[field]) == value, f"C0 reference {key} field {field}")
        if row["method"] != "Full-Compile":
            stats = json.loads(old[row["historical_id"]]["stats_json"])
            for field in stats.keys() & row["stats"].keys():
                require(stats[field] == row["stats"][field], f"C0 counter {field} for {key}")
                counters += 1
    require(len(records) == audit["c0_matches"] == audit["c0_rows"] == 900, "C0 counts")
    require(counters == audit["c0_shared_native_counters_checked"], "Shared counter count")


def check_history(rows, ledger):
    inputs = defaultdict(dict)
    for row in rows.values():
        methods = inputs[row["case"]]
        require(row["method"] not in methods, f"Duplicate audit method on {row['case']}")
        methods[row["method"]] = [row["status"], row["objective"]]
    require(len(inputs) == ledger["inputs"] == len(ledger["ledger"]), "Historical audit size")
    for case in ledger["ledger"]:
        methods = inputs.pop(case["case"])
        require(methods == case["results"] and len(methods) == 3, f"Audit results for {case['case']}")
        require(case["matched"] and all(v == ["OPTIMAL", case["expected"]] for v in methods.values()),
                f"Historical optimum for {case['case']}")
    require(not inputs and ledger["matched"] == ledger["inputs"], "Incomplete historical comparison")


def incidence_residual(raw):
    """Independently reduce the three 3,000-owner incidence orders of Table S5.

    The generator uses three consecutive events per owner. The proper entry
    links into each private pair identify the two heads of one projected edge.
    The last job is the excluded boundary. This is not a general graph parser.
    """
    u = len(raw["candidates"])
    links = [(i // 3, j // 3) for i, j in raw["declared"]
             if i % 3 == j % 3 == 0 and i < 3 * (u - 1)]
    m = len(links) // 2
    n = u - 2 * m - 1
    heads = {j: i for i, j in links}
    require(len(links) == 2 * m and set(heads) == set(range(n, n + 2 * m)), "Pair indexing")
    adj = {v: set() for v in range(n)}
    for i in range(n, n + 2 * m, 2):
        a, b = heads[i], heads[i + 1]
        require(a != b and a not in adj[b], "Not a simple projected graph")
        adj[a].add(b)
        adj[b].add(a)
    require((n, m) == (599, 1200), "Unexpected projected size")
    credit = m

    def remove(v):
        for a in adj.pop(v):
            adj[a].remove(v)

    while True:
        changed = False
        for v in sorted(adj):
            if v not in adj or len(adj[v]) > 2:
                continue
            changed = True
            credit += 1
            if len(adj[v]) == 2:
                a, b = adj[v]
                if b not in adj[a]:
                    # Keep the old label of the centre for the proxy.
                    links = (adj[a] | adj[b]) - {v}
                    remove(a)
                    remove(b)
                    for other in links:
                        adj[v].add(other)
                        adj[other].add(v)
                    continue
            for w in list(adj[v]):
                remove(w)
            remove(v)
        if changed:
            continue
        # A neighbour with smaller closed neighbourhood dominates v.
        for v in sorted(adj):
            if any((adj[w] - {v}) <= adj[v] for w in adj[v]):
                remove(v)
                break
        else:
            break
    return adj, credit


def count_cuts(adj):
    """Enumerate each triangle and induced pentagon once, with smallest vertex first."""
    tri = five = 0
    for a, neighbors in adj.items():
        for b in neighbors:
            if b <= a:
                continue
            tri += sum(c > b for c in neighbors & adj[b])
            for c in adj[b] - neighbors:
                if c <= a:
                    continue
                for d in adj[c] - neighbors - adj[b]:
                    if d <= a:
                        continue
                    five += sum(e > b for e in (adj[d] & neighbors) - adj[b] - adj[c])
    return tri, five


def check_partition(row, adj, credit):
    ids = sorted(adj)
    cert, stats = row["certificate"], row["stats"]
    require((credit, len(ids), sum(map(len, adj.values())) // 2) ==
            (stats["offset"], stats["core_n"], stats["edges"]), "Incorrect graph or offset")
    parts = cert["partition"]
    require(sorted(i for part in parts for i in part["nodes"]) == list(range(len(ids))),
            "Incomplete or overlapping partition")
    value = 0
    for part in parts:
        vertices = [ids[i] for i in part["nodes"]]
        edges = list(zip(vertices, vertices[1:]))
        if part["cycle"]:
            edges.append((vertices[-1], vertices[0]))
        require(vertices and all(b in adj[a] for a, b in edges), "Missing path or cycle edge")
        bound = (len(vertices) + int(not part["cycle"])) // 2
        require(part["ub"] == bound, "Component bound")
        value += bound
    require(value == cert["core_upper"] and value + credit == cert["original_upper"] == row["upper"],
            "Invalid lifted bound")


def check_frontier(base, expected):
    graphs = {}
    bounds = cuts = 0
    intervals = defaultdict(list)
    for row in read(base / "c1_frontier.json"):
        case = row["case"]
        if case not in graphs:
            src = base / "inputs" / (case + ".json.gz")
            data = gzip.decompress(src.read_bytes())
            require(hashlib.sha256(data).hexdigest() == row["input_sha256"], "Incidence order digest")
            adj, credit = incidence_residual(json.loads(data)["raw"])
            graphs[case] = (adj, credit, count_cuts(adj))
        adj, credit, counts = graphs[case]
        if row["status"] == "CERTIFICATE":
            check_partition(row, adj, credit)
            bounds += 1
        stats = row.get("stats", {})
        if "triangles" in stats:
            require((stats["triangles"], stats["chordless_five"]) == counts, "Cut counts")
            cuts += 1
        if "core_lower" in stats:
            require(stats["core_lower"] + credit == row["objective"], "Incumbent offset")
        key = row["job_id"]
        require(row == expected.pop(key, None), f"Frontier export mismatch for {key}")
        if row["suite"] == "frontier_five":
            intervals[row["seed"], row["cap"]].append(row)
    require((len(graphs), bounds, cuts) == (3, 12, 24), "Not all residual graphs checked")
    print(f"Rebuilt {len(graphs)} pre-branch graphs, checked {bounds} partitions and {cuts} cut counts.")
    require(not expected and len(intervals) == 6, "Incomplete frontier results")
    for group, rows in sorted(intervals.items()):
        require(len(rows) == len({r["method"] for r in rows}) == 5, f"Methods for {group}")
        lower = max(r["objective"] for r in rows if r.get("objective") is not None)
        upper = min(r["upper"] for r in rows if r.get("upper") is not None)
        require(lower <= upper, f"Inconsistent frontier bounds for {group}")
        print(f"Five methods, seed {group[0]}, {group[1]} s: [{lower:g}, {upper:g}]")


def verify_unary_cases(cases, filename):
    """Closed-form check of the unary controls, independent of the solvers."""
    optimum = {}
    for key, spec in cases.items():
        if spec.get("kind") not in {"unary", "unary-gated"}:
            continue
        v = spec["v"]
        last = Counter()
        for clause in spec["formula"]:
            require(len(clause) == 3 and list(clause) == sorted(clause, key=abs),
                    "Unexpected literal order")
            last[clause[-1]] += 1
        all_true = all(not (last[i] and last[-i]) for i in range(1, v + 1))
        count = sum(max(last[i], last[-i]) for i in range(1, v + 1))
        optimum[key] = v + 2 * count + int(all_true), int(all_true)
    calls = Counter()
    with filename.open(newline="") as stream:
        for row in csv.DictReader(stream):
            key = row["case"]
            if key not in optimum:
                continue
            best, possible = optimum[key]
            task = row["task"]
            require(task in {"max", "root", "nonempty"}, "Unexpected task")
            require((task == "nonempty") == (cases[key]["kind"] == "unary-gated"),
                    "Unexpected gate")
            if row["status"] == "TIMEOUT":
                require(not row["objective"], "Timeout carries a value")
                calls["timeout"] += 1
                continue
            target = best if task == "max" else possible
            require(row["status"] == "OPTIMAL" and int(row["objective"]) == target,
                    key + " unary control")
            calls[task] += 1
    require(len(optimum) == 200 and not any(z for _, z in optimum.values()), "Unary case mix")
    require(calls == dict(max=960, root=960, nonempty=858, timeout=102), "Unary ledger")
    print(f"Unary controls: {len(optimum)} registered cases, {dict(calls)}")


def check_launch(base):
    # The archived launch hashes precede two documentation-only edits. The
    # body digests below are from the originals, omitting the first line.
    body = {
        "frozen_inputs.py": "a7fc79a012e927b84ed7eaeb28e27523aec5ca4eb1f32755535d14f2d37ef60f",
        "milp.py": "64286e9312a9887246b9b85cdc2a00f67441172d7302d68a4e2e922b2712edcd",
    }
    launch = read(base / "formal_anor_stats.json")["host"]["start"]["source_sha256"]
    require(len(launch) == 19 and set(body) <= set(launch), "Missing launch digest")
    for name, digest in launch.items():
        source = (base / name).read_bytes()
        if name in body:
            doc, source = source.split(b"\n", 1)
            require(doc.startswith(b'"""') and doc.endswith(b'"""'), "Expected a one-line docstring")
            digest = body[name]
        require(hashlib.sha256(source).hexdigest() == digest, f"Source differs: {name}")
    print("Launch provenance checked for 17 full files and 2 bodies after the opening docstring.")


def check_matched_c3(ledger):
    # Separate the intersection of the tracks from the larger compiled grid.
    cells, hashes = defaultdict(dict), {}
    with ledger.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row["suite"] != "c3":
                continue
            case = row["case"], row["kind"], row["task"]
            key = row["track"], row["method"]
            pair = row["input_sha256"], row["compiled_sha256"]
            require(all(pair) and hashes.setdefault(case, pair) == pair, "Mismatched C3 hashes")
            require(key not in cells[case] and float(row["cap"]) == 20, "C3 track or cap")
            require(row["status"] in {"OPTIMAL", "TIMEOUT"}, "Unknown C3 outcome")
            cells[case][key] = int(row["objective"]) if row["status"] == "OPTIMAL" else None
    counts = Counter()
    for (_, kind, task), group in cells.items():
        methods = {m for _, m in group}
        tracks = {t for t, _ in group}
        require(len(methods) == 6 and "compiled" in tracks and len(group) == len(tracks) * 6,
                "Unbalanced C3 group")
        answers = {v for v in group.values() if v is not None}
        require(len(answers) == 1, "Conflicting or absent C3 proofs")
        value = answers.pop()
        require(any(group["compiled", method] == value for method in methods), "No compiled proof")
        if "raw" not in tracks:
            continue
        if (kind, task) == ("plain", "max"):
            for key, result in group.items():
                counts[key] += result is not None
        elif task in {"root", "nonempty"}:
            counts[kind, "known", value] += 1
            if any(group["raw", m] == value for m in methods):
                counts[kind, "event", value] += 1
    for method in ("USN-Opt", "HiGHS-MILP", "CP-SAT-Conflict", "Z3-Rank"):
        require(counts["compiled", method] == 60, "Common compiled proofs")
        require(counts["raw", method] == (45 if method == "USN-Opt" else 46), "Common raw proofs")
    for kind in ("plain", "gated", "unary", "unary-gated"):
        observed = tuple(counts[kind, stage, v] for stage in ("known", "event") for v in (1, 0))
        expected = (0, 60, 0, 60) if kind.startswith("unary") else (44, 16, 38, 12)
        require(observed == expected, f"C3 truth composition differs for {kind}")
    print("Matched C3 track counts and decisions verified on the common inputs.")


def main(root):
    base = Path(root) / "combinatorial"
    check_launch(base)
    check_matched_c3(base / "c3_dichotomy.csv")
    records, refs, witnesses = load_records(base)
    audit = read(base / "audit_summary.json")
    require(witnesses == audit["event_witnesses"] == 11552, "Witness count")
    check_c0(base, records["c0"], refs, audit)
    for suite in ("audit210", "audit246"):
        check_history(records.pop(suite), audit["historical"][suite])
    for name, suites in EXPORTS.items():
        check_csv(base / name, {k: r for s in suites for k, r in records.pop(s).items()})
    verify_unary_cases(read(base / "preregister_anor.json")["cases"], base / "c3_dichotomy.csv")
    check_frontier(base, {**records.pop("frontier"), **records.pop("frontier_five")})
    require(not records, "Unaccounted journal suites")
    print("Matched 13,416 jobs in 27 journals to registration and six CSV files, "
          "frontier results and historical audits.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    main(parser.parse_args().root)
