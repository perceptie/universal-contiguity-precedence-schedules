"""Match combinatorial registrations, journals and publications, using only the standard library.

This audits recorded outcomes and their transcription. It does not solve the instances,
regenerate the C3 event orders or establish feasibility of stored witnesses.
"""
import argparse
import csv
import gzip
import hashlib
import json
from collections import defaultdict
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


def check_frontier(base, expected):
    intervals = defaultdict(list)
    for row in read(base / "c1_frontier.json"):
        key = row["job_id"]
        require(row == expected.pop(key, None), f"Frontier export mismatch for {key}")
        if row["suite"] == "frontier_five":
            intervals[row["seed"], row["cap"]].append(row)
    require(not expected and len(intervals) == 6, "Incomplete frontier results")
    for group, rows in sorted(intervals.items()):
        require(len(rows) == len({r["method"] for r in rows}) == 5, f"Methods for {group}")
        lower = max(r["objective"] for r in rows if r.get("objective") is not None)
        upper = min(r["upper"] for r in rows if r.get("upper") is not None)
        require(lower <= upper, f"Inconsistent frontier bounds for {group}")
        print(f"Five methods, seed {group[0]}, {group[1]} s: [{lower:g}, {upper:g}]")


def main(root):
    base = Path(root) / "combinatorial"
    records, refs, witnesses = load_records(base)
    audit = read(base / "audit_summary.json")
    require(witnesses == audit["event_witnesses"] == 11552, "Witness count")
    check_c0(base, records["c0"], refs, audit)
    for suite in ("audit210", "audit246"):
        check_history(records.pop(suite), audit["historical"][suite])
    for name, suites in EXPORTS.items():
        check_csv(base / name, {k: r for s in suites for k, r in records.pop(s).items()})
    check_frontier(base, {**records.pop("frontier"), **records.pop("frontier_five")})
    require(not records, "Unaccounted journal suites")
    print("Matched 13,416 jobs in 27 journals to registration and six CSV files, "
          "frontier results and historical audits.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    main(parser.parse_args().root)
