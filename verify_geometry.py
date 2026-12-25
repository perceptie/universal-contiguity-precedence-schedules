"""Independent, untimed proofs for the two split floors and the area-tight handoff.

Uses only the frozen event masks, rectangles and archived first placements.
No optimization package is required. The full positive replays are in
verify_replay.py. The scalar lower and upper bounds are in verify_area.py.
"""
import csv
import gzip
import hashlib
import json
from collections import Counter
from functools import lru_cache
from graphlib import TopologicalSorter
from pathlib import Path
import sys

SUBSET = (5, 7, 10, 12, 17, 20, 22, 24, 26, 52, 57, 64, 66, 72, 77)
A = ((1, 2), (2, 1), (2, 1), (2, 1), (2, 2), (3, 1), (3, 2))
B = ((1, 2), (2, 1), (2, 2), (2, 2), (3, 1), (3, 1), (3, 1))


C = ((2, 1), (2, 1), (2, 2), (3, 2), (3, 2))


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def bits(s):
    while s:
        bit = s & -s
        yield bit.bit_length() - 1
        s -= bit


def model_and_ancestors(case):
    m = case["model"]
    raw = json.dumps(m, sort_keys=True, separators=(",", ":")).encode()
    require(hashlib.sha256(raw).hexdigest() == case["model_sha256"], case["case_id"])
    labels = m["tasks"]
    parents = {name: {labels[p] for p in bits(mask)}
               for name, mask in zip(labels, m["predecessor_masks"])}
    require(len(parents) == len(labels) == len(m["predecessor_masks"]), "Event list")
    past = {}
    for v in TopologicalSorter(parents).static_order():
        past[v] = parents[v].union(*(past[p] for p in parents[v]))
    return m, past


def split(case, rows, spatial, n, i):
    m, past = model_and_ancestors(case)
    locks = m["initial"]["active"]
    require(m["regions"] == [[0, 0, 12, 8]] and locks == [[0, 3, 0], [1, 8, 0]], locks)
    b = m["blocks"]
    require([(b[j]["width"], b[j]["height"]) for j in (0, 1)] == [(1, 8)]*2, locks)
    entry = f"O{i}.entry0"
    require(all(entry in past[f"O{j}.carry"] for j in (0, 1)), "Both locks still needed")
    require(b[i]["width"] == 6 and b[i]["height"] == (3 if n == 6 else 1), entry)
    pair = {int(r["delta_width"]): r for r in rows if r["base_id"] == case["case_id"]}
    for dw in (2, 3):
        row = pair[dw]
        require(row["moved_edge"] == "right" and
                json.loads(row["regions"]) == [[0, 0, 12 + dw, 8]], "Moved edge")
        gaps = (3, 8 - 4, 12 + dw - 9)
        require((max(gaps) >= b[i]["width"]) == (dw == 3), gaps)
    yes = pair[3]
    path, = (spatial / "rows/s4a").glob(yes["case_id"] + "__*.json")
    record = json.loads(path.read_bytes())
    require(record["status"] == "YES" and record["audited"] and
            record["model_sha256"] == yes["model_sha256"], "Missing replay")
    placed, = (a for a in record["witness"] if a["position"] is not None
               and a["task"].startswith(f"O{i}."))
    require(placed["position"] == [9, 0], placed)
    print(f"Split {n}, O{i}: free widths (3,4,5) at 14; (3,4,6) at 15, placement (9,0)")


def handoff(case, check_minimality=True):
    m, past = model_and_ancestors(case)
    require(m["regions"] == [[0, 0, 6, 2], [9, 0, 3, 3]], "Bay sizes")
    require(not set(SUBSET).intersection(i for i, _, _ in m["initial"]["active"]), "Locks")
    dims, demands, predecessors = [], [], []
    for i in SUBSET:
        b = m["blocks"][i]
        dims.append((b["width"], b["height"]))
        prior = past[f"O{i}.carry"]
        predecessors.append(sum(1 << k for k, j in enumerate(SUBSET) if f"O{j}.carry" in prior))
        demands.append(sum(1 << k for k, j in enumerate(SUBSET)
                           if i == j or any(t.startswith(f"O{j}.entry") for t in prior)))

    @lru_cache(None)
    def options(w, h):
        # All integer translates in one bay, with no rotations.
        return [sum(1 << (x + 12*y) for x in range(a, a+w) for y in range(b, b+h))
                for x0, y0, W, H in m["regions"]
                for a in range(x0, x0+W-w+1) for b in range(y0, y0+H-h+1)]

    @lru_cache(None)
    def pack(shapes, used=0):
        if not shapes:
            return True
        return any(pack(shapes[1:], used | pos) for pos in options(*shapes[0]) if not used & pos)

    def reach(full):
        layer, counts, transitions, failures = {0: 0}, [1], [], Counter()
        while layer and full not in layer:
            nxt, stats = {}, Counter()
            for s, admitted in layer.items():
                for j in bits(full ^ s):
                    if predecessors[j] & full & ~s:
                        continue
                    need = admitted | (full & demands[j])
                    shapes = tuple(sorted(dims[k] for k in bits(need & ~s)))
                    if sum(w*h for w, h in shapes) > 21:
                        stats["area"] += 1
                    elif not pack(tuple(sorted(shapes, key=lambda v: -v[0]*v[1]))):
                        stats["shape"] += 1
                        failures[shapes] += 1
                    else:
                        stats["pass"] += 1
                        nxt[s | (1 << j)] = need
            layer = nxt
            counts.append(len(layer))
            transitions.append((stats["area"], stats["shape"], stats["pass"]))
        return bool(layer), counts, transitions, failures

    # Project the 15 rows of the area witness onto the 13 geometric rows.
    charged = sum(1 << k for k, owner in enumerate(SUBSET) if owner not in {52, 72})
    reached, counts, transitions, failures = reach(charged)
    require(not reached and counts == [1, 5, 5, 3, 0], counts)
    require(transitions == [(5, 0, 5), (34, 3, 9), (30, 6, 6), (24, 0, 0)], transitions)
    require(failures == {A: 7, B: 1, C: 1}, failures)
    print(f"Handoff 80/1: layers {counts}, transitions (area, shape, pass) {transitions}")
    print("13 charged owners, 93 area rejections, 9 non-packable transitions (7,1,1).")
    if check_minimality:
        for i in bits(charged):
            reached, *_ = reach(charged ^ (1 << i))
            require(reached, f"Proper subset still blocked without {SUBSET[i]}")
        print("All 13 single deletions reach the end when rearrangement is allowed at each step.")
    pack.cache_clear()
    return dims, predecessors, demands, counts, transitions


def main(root):
    spatial = Path(root) / "spatial"
    with gzip.open(spatial / "inputs.json.gz", "rt") as f:
        cases = {r["case_id"]: r for r in json.load(f)}
    with (spatial / "s4_capacity_sensitivity.csv").open() as f:
        rows = list(csv.DictReader(f))
    for n, i in ((6, 3), (12, 10)):
        split(cases[f"e23_fragmented_locked_n{n}_r0_scale1"], rows, spatial, n, i)
    return handoff(cases["random_handoff_n80_s1"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent)
