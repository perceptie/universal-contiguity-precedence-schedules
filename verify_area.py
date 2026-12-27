#!/usr/bin/env python3
"""Verify both bounds on scalar peak area for the 80-owner handoff, seed 1.

Python 3.9+ standard library. No solver or geometry decisions are needed.
The lower bound charges only the listed owners, using full event ancestry.
The upper bound expands a recorded release order into individual events.
"""
import argparse
import gzip
import hashlib
import json
from graphlib import TopologicalSorter
from itertools import combinations
from pathlib import Path


CASE = "random_handoff_n80_s1"
SUBSET = (5, 7, 10, 12, 17, 20, 22, 24, 26, 52, 57, 64, 66, 72, 77)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_case(spatial):
    with gzip.open(spatial / "inputs.json.gz", "rt", encoding="utf-8") as stream:
        record, = (r for r in json.load(stream) if r["case_id"] == CASE)
    proof = json.loads((spatial / "checks" / "dual" / (CASE + ".json")).read_bytes())
    model = record["model"]
    serialized = json.dumps(model, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(serialized).hexdigest()
    require(proof["case_id"] == CASE and digest == record["model_sha256"] == proof["model_sha256"],
            "The input and the release certificate do not identify the same model")
    return model, proof["standalone"]


def lower_bound(events, releases, ancestors, residents, areas, subset=SUBSET):
    # Compute ancestry before projecting away the uncharged owners.
    before, admitted = {}, {}
    charged = frozenset(subset)
    for j in subset:
        past = ancestors[releases[j]]
        before[j] = {i for i in charged if releases[i] in past}
        entries = {events[e] for e in past if e != releases[events[e]]}
        admitted[j] = {j} | (charged & residents) | (charged & entries)

    # Enumerate subsets in size order. A valid transition removes a possible
    # last release, leaving an ideal already evaluated at the preceding level.
    peak = {frozenset(): 0}
    for size in range(1, len(subset) + 1):
        for group in combinations(subset, size):
            ideal = frozenset(group)
            if any(not before[i] <= ideal for i in group):
                continue
            active = set().union(*(admitted[i] for i in group)) - ideal
            carried = sum(areas[i] for i in active)
            peak[ideal] = min(max(peak[ideal - {j}], carried + areas[j])
                              for j in group if ideal - {j} in peak)
    return len(peak), peak[charged]


def upper_bound(word, order, ancestors, events, releases, residents, areas):
    # Replay each missing prerequisite in a topological order. A release
    # among those missing events would contradict the proposed release word.
    require(sorted(word) == sorted(releases), "Expected one release per owner")
    live, executed = set(residents), set()
    peak = sum(areas[i] for i in live)
    for owner in word:
        release = releases[owner]
        missing = ancestors[release] - executed
        for event in order:
            if event in missing:
                i = events[event]
                require(event != releases[i], "Release precedence violated")
                require(releases[i] not in executed, "Entry after release")
                live.add(i)
                executed.add(event)
        require(owner in live, "Release of an inactive owner")
        peak = max(peak, sum(areas[i] for i in live))
        live.remove(owner)
        executed.add(release)
    require(not live and executed == set(order), "Incomplete event replay")
    return peak


def main(root):
    model, proof = read_case(Path(root) / "spatial")
    events, releases, labels, areas = [], {}, [], {}
    for i, block in enumerate(model["blocks"]):
        areas[i] = block["width"] * block["height"]
        for k in range(block["entries"]):
            events.append(i)
            labels.append(f"O{i}.entry{k}")
        releases[i] = len(events)
        events.append(i)
        labels.append(f"O{i}.carry")
    masks = model["predecessor_masks"]
    require(len(areas) == 80 and len(events) == len(masks) and labels == model["tasks"],
            "Unexpected event indexing")
    initial = model["initial"]
    done = {i for i in range(len(events)) if initial["done"] >> i & 1}
    residents = {i for i, _, _ in initial["active"]}
    require(done.isdisjoint(releases.values()) and {events[e] for e in done} == residents,
            "Unexpected initial handoff state")
    preds = {}
    for event, mask in enumerate(masks):
        require(0 <= mask < 1 << len(events), "Invalid predecessor mask")
        direct = {i for i in range(len(events)) if mask >> i & 1}
        if event in done:
            require(direct <= done, "Initial events violate precedence")
        else:
            preds[event] = direct - done
    order = tuple(TopologicalSorter(preds).static_order())
    ancestors = {}
    for e in order:
        ancestors[e] = preds[e].union(*(ancestors[p] for p in preds[e]))

    count, lower = lower_bound(events, releases, ancestors, residents, areas)
    smaller = tuple(i for i in SUBSET if i not in {52, 72})
    values = lower_bound(events, releases, ancestors, residents, areas, smaller)
    require(values == (2560, 20), f"Unexpected result on the geometric subfamily {values}")
    print("Geometric subfamily: 13 owners, 2,560 release ideals, scalar peak 20.")
    upper = upper_bound(proof["release_order"], order, ancestors, events, releases, residents, areas)
    # Integer cell union for these two small rectangular bays.
    capacity = len({(x, y) for a, b, w, h in model["regions"]
                    for x in range(a, a + w) for y in range(b, b + h)})
    require((count, lower) == (7680, 21), f"Unexpected ideal count or bound {(count, lower)}")
    require(proof["status"] == "RELAXED_FIT" and proof["attained_peak"] == upper
            and proof["capacity"] == capacity and upper == lower == capacity,
            f"Inconsistent scalar bounds or capacity {(lower, upper, capacity)}")
    print(f"{CASE}: {len(SUBSET)} owners, {count:,} ideals, lower bound {lower}, "
          f"full release peak {upper}, capacity {capacity}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent,
                        help="Artifact directory containing spatial/")
    try:
        main(parser.parse_args().root)
    except (OSError, KeyError, ValueError) as exc:
        parser.exit(1, f"Verification failed: {exc}\n")
