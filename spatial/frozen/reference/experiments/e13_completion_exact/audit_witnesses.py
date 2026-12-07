"""Independent positive-certificate audit for the E13 serialized event model.

Uses only the standard library.  It neither imports the search implementation
nor certifies negative search outcomes or continuous/industrial feasibility.
"""
from __future__ import annotations

import argparse
from collections import Counter, deque
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform


class InvalidCertificate(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise InvalidCertificate(message)


def integer(value):
    return type(value) is int


def sequence(value, length=None):
    return isinstance(value, (list, tuple)) and (length is None or len(value) == length)


def rect_is_inside(rect, region):
    x, y, width, height = rect
    left, bottom, region_width, region_height = region
    return (left <= x and bottom <= y and
            x + width <= left + region_width and y + height <= bottom + region_height)


def rects_intersect(a, b):
    # Strict interior intersection: equality of boundaries is allowed.
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return max(ax, bx) < min(ax + aw, bx + bw) and max(ay, by) < min(ay + ah, by + bh)


def check_geometry(occupancy, blocks, regions):
    rectangles = {}
    for block, position in occupancy.items():
        require(integer(block) and 0 <= block < len(blocks), "invalid active block index")
        require(sequence(position, 2) and all(integer(v) for v in position), "off-grid active position")
        rectangle = (*position, blocks[block]["width"], blocks[block]["height"])
        require(any(rect_is_inside(rectangle, region) for region in regions),
                f"block {block} not contained in a region")
        rectangles[block] = rectangle
    ids = list(rectangles)
    for k, block in enumerate(ids):
        for other in ids[k + 1:]:
            require(not rects_intersect(rectangles[block], rectangles[other]),
                    f"intersecting footprints: {block}, {other}")


def prepare_model(description):
    require(isinstance(description, dict), "model description must be an object")
    regions = description["regions"]
    blocks = description["blocks"]
    require(sequence(regions) and all(sequence(r, 4) and all(integer(v) for v in r)
                                    and r[2] > 0 and r[3] > 0 for r in regions),
            "invalid integer regions")
    require(sequence(blocks) and len(blocks) > 0, "invalid block list")
    names, metadata, entries, carries, expected_tasks = set(), [], [], [], []
    for b, block in enumerate(blocks):
        require(isinstance(block, dict), f"invalid block {b}")
        name = block.get("name")
        require(isinstance(name, str) and name not in names, "missing/duplicate block name")
        names.add(name)
        require(all(integer(block.get(key)) and block[key] > 0
                    for key in ("width", "height", "entries")), f"invalid block dimensions/count {b}")
        block_entries = []
        for stage in range(block["entries"]):
            block_entries.append(len(metadata))
            metadata.append((b, "entry"))
            expected_tasks.append(f"{name}.entry{stage}")
        entries.append(tuple(block_entries))
        carries.append(len(metadata))
        metadata.append((b, "carry"))
        expected_tasks.append(f"{name}.carry")
    require(description["tasks"] == expected_tasks, "task list differs from block event definitions")
    require(len(set(expected_tasks)) == len(expected_tasks), "duplicate task identifier")
    n = len(metadata)
    all_mask = (1 << n) - 1
    masks = description["predecessor_masks"]
    require(sequence(masks, n) and all(integer(m) and 0 <= m <= all_mask for m in masks),
            "invalid predecessor mask")
    predecessors = [frozenset(p for p in range(n) if mask & (1 << p)) for mask in masks]
    for b, carry in enumerate(carries):
        require(set(entries[b]) <= predecessors[carry], f"carry {b} omits own entry prerequisite")

    # An independent Kahn queue validates the entire graph, including tasks
    # which are already completed in the supplied initial state.
    children = [[] for _ in metadata]
    indegree = [len(pred) for pred in predecessors]
    for task, pred in enumerate(predecessors):
        for p in pred:
            children[p].append(task)
    queue = deque(t for t, count in enumerate(indegree) if count == 0)
    removed = 0
    while queue:
        task = queue.popleft()
        removed += 1
        for child in children[task]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    require(removed == n, "cyclic event DAG")

    initial = description["initial"]
    require(isinstance(initial, dict), "invalid initial state")
    done_mask = initial["done"]
    require(integer(done_mask) and 0 <= done_mask <= all_mask, "invalid initial done mask")
    done = {t for t in range(n) if done_mask & (1 << t)}
    for t in done:
        require(predecessors[t] <= done, f"initial prefix omits predecessor of {expected_tasks[t]}")
    require(sequence(initial["active"]), "invalid initial active list")
    occupancy = {}
    for item in initial["active"]:
        require(sequence(item, 3) and all(integer(v) for v in item), "invalid integer initial footprint")
        b, x, y = item
        require(0 <= b < len(blocks) and b not in occupancy, "duplicate/invalid initial active block")
        occupancy[b] = (x, y)
    check_geometry(occupancy, blocks, regions)
    for b in range(len(blocks)):
        started = bool(done.intersection(entries[b]))
        carried = carries[b] in done
        require((b in occupancy) == (started and not carried), f"inconsistent initial residency for block {b}")
        if carried:
            require(set(entries[b]) <= done, f"initial carried block {b} has incomplete entries")
    return {"regions": regions, "blocks": blocks, "metadata": metadata,
            "tasks": expected_tasks, "lookup": {name: t for t, name in enumerate(expected_tasks)},
            "predecessors": predecessors, "entries": entries, "carries": carries,
            "done": done, "occupancy": occupancy}


def audit_positive(prepared, witness):
    require(sequence(witness), "witness is not an action list")
    done = set(prepared["done"])
    occupancy = dict(prepared["occupancy"])
    for step, action in enumerate(witness):
        try:
            require(isinstance(action, dict), "action must be an object")
            name = action.get("task")
            require(isinstance(name, str) and name in prepared["lookup"], "unknown event")
            t = prepared["lookup"][name]
            require(t not in done, "event executed twice/already completed")
            require(prepared["predecessors"][t] <= done, "unfinished predecessor")
            b, kind = prepared["metadata"][t]
            require("position" in action, "missing position field")
            position = action["position"]
            if kind == "entry":
                require(prepared["carries"][b] not in done, "entry after own carry")
                if b in occupancy:
                    require(position is None, "resident entry must preserve its locked footprint")
                else:
                    require(not done.intersection(prepared["entries"][b]), "started block lost its footprint")
                    require(sequence(position, 2) and all(integer(v) for v in position),
                            "activation needs integer coordinates")
                    occupancy[b] = tuple(position)
            else:
                require(position is None, "carry must not specify a new footprint")
                require(b in occupancy, "carry without an active footprint")
                require(set(prepared["entries"][b]) <= done, "carry before all own entry events")
                del occupancy[b]
            done.add(t)
            check_geometry(occupancy, prepared["blocks"], prepared["regions"])
        except (InvalidCertificate, KeyError, TypeError) as exc:
            raise InvalidCertificate(f"step {step}: {exc}") from exc
    require(done == set(range(len(prepared["metadata"]))), "witness leaves unfinished events")
    require(not occupancy, "completed witness leaves active footprints")
    return len(witness)


def audit_file(input_path, output_path):
    raw = input_path.read_bytes()
    document = json.loads(raw)
    rows, issues, model_passed, positive_count, positive_passed = [], [], 0, 0, 0
    categories = ("fixed", "partition", "carry_only", "staged")
    outcomes = {engine: Counter() for engine in ("full_bfs", "saturated")}
    action_count = 0
    for category in categories:
        for index, row in enumerate(document[category]):
            name = row.get("model", {}).get("name", "<unnamed>")
            identifier = {"category": category, "index": index, "name": name}
            rows.append(identifier)
            try:
                prepared = prepare_model(row["model"])
                model_passed += 1
            except (InvalidCertificate, KeyError, TypeError, IndexError) as exc:
                prepared = None
                issues.append({**identifier, "scope": "input_model", "error": str(exc)})
            for engine in outcomes:
                record = row.get(engine)
                if not isinstance(record, dict):
                    issues.append({**identifier, "scope": engine, "error": "missing search record"})
                    continue
                if "complete" not in record:
                    issues.append({**identifier, "scope": engine, "error": "missing completion decision"})
                    continue
                decision = record.get("complete")
                if decision is True:
                    positive_count += 1
                    outcomes[engine]["positive_declared"] += 1
                    try:
                        require(prepared is not None, "input model validation failed")
                        action_count += audit_positive(prepared, record["witness"])
                        positive_passed += 1
                        outcomes[engine]["positive_verified"] += 1
                    except (InvalidCertificate, KeyError, TypeError, IndexError) as exc:
                        outcomes[engine]["positive_failed"] += 1
                        issues.append({**identifier, "scope": engine, "error": str(exc)})
                elif decision is False:
                    outcomes[engine]["negative_not_certified"] += 1
                elif decision is None:
                    outcomes[engine]["incomplete_not_certified"] += 1
                else:
                    issues.append({**identifier, "scope": engine, "error": "invalid completion decision"})
    declared_cases = document.get("aggregate", {}).get("case_count")
    if declared_cases != len(rows):
        issues.append({"scope": "file", "error": "aggregate case count differs from serialized inputs"})
    report = {
        "audit": "e13-independent-positive-witness-audit-v1",
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_file": input_path.name,
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "checker_file": Path(__file__).name,
        "checker_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "contract": document.get("contract"),
        "seed": document.get("seed"),
        "environment": {"python": platform.python_version(), "platform": platform.platform()},
        "input_count": len(rows),
        "input_dags_and_initial_states_verified": model_passed,
        "successful_witness_count": positive_count,
        "successful_witnesses_verified": positive_passed,
        "successful_witnesses_failed": positive_count - positive_passed,
        "verified_action_count": action_count,
        "per_search": {engine: dict(counts) for engine, counts in outcomes.items()},
        "anomaly_count": len(issues),
        "anomalies": issues,
        "all_requested_positive_checks_passed": len(issues) == 0,
        "scope": "Serialized finite-grid event DAGs, initial states and positive event/placement witnesses only.",
        "not_certified": ["negative completion outcomes", "search completeness",
                          "continuous-coordinate feasibility", "industrial execution constraints",
                          "mathematical theorems or novelty"],
    }
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in
                      ("input_count", "input_dags_and_initial_states_verified", "successful_witness_count",
                       "successful_witnesses_verified", "anomaly_count", "all_requested_positive_checks_passed")},
                     ensure_ascii=False))
    return 0 if not issues else 1


if __name__ == "__main__":
    directory = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=directory / "results" / "confirmation_20261004.json")
    parser.add_argument("--output", type=Path, default=directory / "results" / "witness_audit.json")
    arguments = parser.parse_args()
    raise SystemExit(audit_file(arguments.input, arguments.output))
