#!/usr/bin/env python3
"""Prove single-edge width thresholds separately from the recorded 30 s trials.

Expand release orders to primitive actions. Recheck the original event DAG,
positions, floor changes, and lower bounds independently of any solver.
"""
import argparse
from collections import Counter
from copy import deepcopy
import csv
from functools import cache
import hashlib
from itertools import combinations
import json
from pathlib import Path
import runpy

import verify_geometry
import verify_replay


def require(value, why):
    if not value:
        raise ValueError(why)


def bits(mask):
    while mask:
        z = mask & -mask
        yield z.bit_length()-1
        mask ^= z


def overlap(a, b):
    return all(a[k] < b[k]+b[k+2] and b[k] < a[k]+a[k+2] for k in range(2))


def change(model, row, delta):
    m = deepcopy(model)
    k = int(row["bay_index"])
    box = m["regions"][k]
    box[2] += delta
    require(box[2] > 0 and row["moved_edge"] in {"left", "right"}, "Edge")
    if row["moved_edge"] == "left":
        box[0] -= delta
    require(not any(overlap(a, b) for a, b in combinations(m["regions"], 2)), "Bays intersect")
    return m


def digest(model):
    return hashlib.sha256(json.dumps(model, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def past(model):
    initial = model["initial"]["done"]

    @cache
    def ancestors(e):
        direct = model["predecessor_masks"][e] & ~initial
        value = direct
        for p in bits(direct):
            value |= ancestors(p)
        return value

    return ancestors


def masks(model, owners):
    require(isinstance(owners, (list, tuple)) and owners and
            all(type(i) is int and 0 <= i < len(model["blocks"]) for i in owners),
            "Charged IDs must be valid integer owner indices")
    require(len(owners) == len(set(owners)), "Each owner can be charged only once")
    labels = model["tasks"]
    initial = model["initial"]["done"]
    residents = {i for i, _, _ in model["initial"]["active"]}
    jobs = [int(t.split(".")[0][1:]) for t in labels]
    rel = [labels.index(f"O{i}.carry") for i in owners]
    require(all(not initial >> c & 1 for c in rel), "Completed owner charged")
    pred, demand, dim = [], [], []
    ancestors = past(model)
    for i, c in zip(owners, rel):
        prev = ancestors(c)
        present = {i} | residents | {jobs[t] for t in bits(prev) if ".entry" in labels[t]}
        pred.append(sum(1 << k for k, e in enumerate(rel) if prev >> e & 1))
        demand.append(sum(1 << k for k, j in enumerate(owners) if j in present))
        b = model["blocks"][i]
        dim.append((b["width"], b["height"]))
    return pred, demand, dim


def expand(model, certificate, audit):
    """Construct the increasing union of ancestor ideals and audit the full execution."""
    order, positions = certificate["order"], certificate["positions"]
    labels = model["tasks"]
    owners = [i for i in range(len(model["blocks"]))
              if not model["initial"]["done"] >> labels.index(f"O{i}.carry") & 1]
    require(owners == list(range(len(owners))), "Certificates use consecutive IDs starting at zero")
    require(all(type(i) is int for i in order) and sorted(order) == list(owners), "Release order")
    require(len(positions) == len(order) and all(
        isinstance(p, list) and len(p) == 2 and all(type(v) is int for v in p)
        for p in positions), "Expected one integer coordinate pair per owner")
    locks = {i: [x, y] for i, x, y in model["initial"]["active"]}
    require(all(positions[i] == xy for i, xy in locks.items()), "Lock moved")
    pred, demand, dim = masks(model, owners)
    todo = (1 << len(order)) - 1
    admitted = 0
    rects = [tuple(xy) + wh for xy, wh in zip(positions, dim)]
    for j in order:
        require(not pred[j] & todo, "Release precedence")
        admitted |= demand[j]
        require(all(not overlap(rects[x], rects[y]) for x, y in combinations(bits(admitted & todo), 2)),
                "Conflict in a release bag")
        todo ^= 1 << j
    done = model["initial"]["done"]
    active, actions = set(locks), []

    def visit(t):
        nonlocal done
        if done >> t & 1:
            return
        for h in bits(model["predecessor_masks"][t]):
            visit(h)
        done |= 1 << t
        label = labels[t]
        i = int(label.split(".")[0][1:])
        loc = None
        if label.endswith(".carry"):
            active.remove(i)
        elif i not in active:
            loc = positions[i]
            active.add(i)
        actions.append({"task": label, "position": loc})

    for j in order:
        visit(labels.index(f"O{j}.carry"))
    require([a["task"] for a in actions if a["task"].endswith(".carry")] ==
            [f"O{i}.carry" for i in order], "Release order changed on expansion")
    return audit["audit_positive"](audit["prepare_model"](model), actions)


def repacking_test(dim, regions):
    """For the 23-owner projection, tabulate packable shape multisets.

    Add unit squares to fill all unused cells. In a tiling, the first empty
    cell in column order must be the lower left corner of its rectangle.
    A six-bit counter per shape suffices since total capacity is 34.
    """
    shapes = sorted(set(dim) | {(1, 1)})
    unit = {s: 1 << (6*k) for k, s in enumerate(shapes)}
    capacity = sum(w*h for _, _, w, h in regions)
    require(capacity == 34 and len(regions) == 2, "Repacking geometry")

    def profiles(width, height):
        @cache
        def cover(free):
            if not free:
                return {0}
            x, y = divmod(next(bits(free)), height)
            result = set()
            for w, h in shapes:
                if x+w > width or y+h > height:
                    continue
                piece = sum(((1 << h)-1) << (c*height+y) for c in range(x, x+w))
                if free & piece == piece:
                    result.update(unit[w, h]+rest for rest in cover(free ^ piece))
            return result
        return cover((1 << (width*height))-1)

    left, right = [profiles(w, h) for _, _, w, h in regions]
    paired = {a+b for a in left for b in right}

    @cache
    def fits(bag):
        remaining = capacity - sum(dim[j][0]*dim[j][1] for j in bits(bag))
        return remaining >= 0 and (remaining*unit[1, 1] +
                                   sum(unit[dim[j]] for j in bits(bag))) in paired
    return fits


def load_bound(model, owners, tall=False, bound=None):
    """All reachable ideals. Each retained arc passes every required load test."""
    pred, demand, dim = masks(model, owners)
    area_limit = sum(w*h for x, y, w, h in model["regions"])
    if bound is not None:
        area_limit = bound
    width_limit = sum(w for x, y, w, h in model["regions"])
    if tall:
        require(all(h < 4 for _, _, _, h in model["regions"]), "Tall-item inequality")
    full = (1 << len(owners))-1
    counts = Counter()

    @cache
    def load(mask):
        a = w = 0
        for j in bits(mask):
            x, y = dim[j]
            a += x*y
            if y == 2:
                w += x
        return a, w

    def test(live, j, remaining, mode):
        bag = (live | demand[j]) & remaining
        a, w = load(bag)
        if mode != "width" and a > area_limit:
            return "area", 0
        if mode != "area" and w > width_limit:
            return "width", 0
        return "pass", bag ^ (1 << j)

    layer, sizes = {full: 0}, [1]
    while layer and 0 not in layer:
        nxt = {}
        for rem, live in layer.items():
            for j in bits(rem):
                if pred[j] & rem:
                    continue
                outcome, future = test(live, j, rem, "both" if tall else "area")
                counts[outcome] += 1
                if outcome == "pass":
                    dest = rem ^ (1 << j)
                    require(nxt.setdefault(dest, future) == future, "History-dependent ideal")
        layer = nxt
        sizes.append(len(layer))
    require(not layer, "Claimed load obstruction is feasible")
    if not tall:
        return
    require((area_limit, width_limit) == (34, 14), "Combined capacity")
    require(sizes == [1, 6, 17, 40, 65, 83, 99, 95, 61, 40, 34, 13, 4, 1, 0], "Load layers")
    require(counts == {"area": 2665, "width": 6, "pass": 1808}, "Load arcs")

    fits = repacking_test(dim, model["regions"])

    @cache
    def possible(rem, live, mode):
        if not rem:
            return True
        choices = []
        for j in bits(rem):
            if pred[j] & rem:
                continue
            outcome, future = test(live, j, rem, mode)
            if outcome == "pass" and (mode != "repack" or fits(future | (1 << j))):
                choices.append((load(future)[0], j, future))
        return any(possible(rem ^ (1 << j), future, mode) for _, j, future in sorted(choices))

    require(all(possible(full, 0, mode) for mode in ("area", "width")), "Single load tests")
    # Fitting all bags implies passing both loads. Paths read only the
    # retained charges, while demand and precedence use the full event DAG.
    require(all(possible(full ^ (1 << j), 0, "repack") for j in bits(full)),
            "A single deletion failed the repacking test")
    print("23 owners, 4,479 arcs. Each load alone passes. Together they exclude release 14.")
    print("All 23 single deletions admit paths of separately packable sets.")


def concurrent(model, owners):
    """Check compulsory coexistence, then exhaust all static placements.

    Integer coordinates suffice. Fix the bays and a separating direction
    per pair in any packing. The resulting difference constraints with
    integer bounds and locks have an integral solution if feasible.
    """
    _, demand, dims = masks(model, owners)
    require(all(d == (1 << len(owners)) - 1 for d in demand), "No common bag proved")
    resident = {i: (x, y) for i, x, y in model["initial"]["active"]}
    options = []
    for j, (w, h) in zip(owners, dims):
        options.append([(x, y, w, h) for a, b, W, H in model["regions"]
                        for x in range(a, a+W-w+1) for y in range(b, b+H-h+1)
                        if j not in resident or (x, y) == resident[j]])
    options.sort(key=len)

    def fits(placed):
        if len(placed) == len(options):
            return True
        return any(fits(placed + [r]) for r in options[len(placed)]
                   if not any(overlap(r, s) for s in placed))

    require(not fits([]), "Claimed mandatory set fits")


# A signed threshold is a conjecture until both neighbouring certificates
# have been checked. The last handoff has a physical upper bound of +3.
CERTIFICATES = [
    ("shipyard_n60_tight", 1, "area", ()),
    ("shipyard_n100_tight", 1, "area", ()),
    ("e23_forced_co_residence_n6_r0_scale1", -5, "joint", (1, 3, 4)),
    ("e23_forced_co_residence_n12_r0_scale1", 3, "area", ()),
    ("e23_forced_co_residence_n12_r1_scale1", -6, "joint", (0, 1, 3, 5, 6, 8)),
    ("e23_fragmented_locked_n6_r0_scale1", 3, "joint", (0, 1, 3)),
    ("e23_fragmented_locked_n12_r0_scale1", 3, "joint", (0, 1, 10)),
    ("e23_fragmented_locked_n12_r1_scale1", 7, "joint", (0, 1, 2, 7, 8)),
    ("random_handoff_n40_s0", -2, "joint", (0, 1, 31)),
    ("random_handoff_n60_s0", 5, "area", ()),
    ("random_handoff_n80_s0", 1, "area", ()),
    ("random_handoff_n80_s1", 1, "repacking", (5, 7, 10, 12, 17, 20, 22, 24, 26, 57, 64, 66, 77)),
    ("random_handoff_n80_s2", 3, "two loads", (0, 5, 10, 14, 20, 21, 24, 25, 28, 31, 32, 34,
                                               40, 46, 51, 52, 57, 59, 65, 72, 73, 75, 79)),
    ("random_handoff_n80_s3", None, "area", ()),
]


def measure(model, order):
    """Expand a complete order and compute both maxima directly on primitive events."""
    names = model["tasks"]
    uncompleted = [j for j in range(len(model["blocks"]))
                   if not model["initial"]["done"] >> names.index(f"O{j}.carry") & 1]
    require(all(type(i) is int for i in order) and sorted(order) == uncompleted,
            "Scalar order must list each unfinished owner once")
    rel = {names.index(f"O{i}.carry"): i for i in uncompleted}
    dims = [(b["width"], b["height"]) for b in model["blocks"]]
    done = model["initial"]["done"]
    active = {i for i, _, _ in model["initial"]["active"]}
    attained = tall = 0
    sequence = []

    def play(t):
        nonlocal done, attained, tall
        if done >> t & 1:
            return
        for p in bits(model["predecessor_masks"][t]):
            play(p)
        i = int(names[t].split(".")[0][1:])
        if t in rel:
            attained = max(attained, sum(dims[j][0]*dims[j][1] for j in active))
            tall = max(tall, sum(dims[j][0] for j in active if dims[j][1] == 2))
            active.remove(i)
            sequence.append(i)
        else:
            active.add(i)
        done |= 1 << t

    for i in order:
        play(names.index(f"O{i}.carry"))
    require(sequence == order and not active and done == (1 << len(names))-1, "Scalar expansion")
    return attained, tall


def scalar(model, proof, edge, k):
    """Minimum scalar load from independent lower and upper certificates."""
    peak = proof["peak"]
    require(type(peak) is int and peak > 0, "Invalid scalar peak")
    load_bound(model, proof["lower"], bound=peak-1)
    require(peak == measure(model, proof["order"])[0], "Scalar peak")
    dims = [(b["width"], b["height"]) for b in model["blocks"]]
    other = sum(w*h for j, (_, _, w, h) in enumerate(model["regions"]) if j != k)
    x, y, w, h = model["regions"][k]
    # Keep every resident in its initial bay. A neighbouring bay can impose
    # an upper limit, which is checked separately for the last layout.
    minimum = max(1, (peak-other+h-1)//h)
    for i, u, v in model["initial"]["active"]:
        wi, hi = dims[i]
        if x <= u and u+wi <= x+w and y <= v and v+hi <= y+h:
            minimum = max(minimum, x+w-u if edge == "left" else u+wi-x)
    return peak, minimum


def reconstruct(root):
    folder = root / "supplementary/widths"
    spatial = root / "spatial"
    summary = json.loads((spatial / "audit_summary.json").read_bytes())
    checker = spatial / "frozen/reference/experiments/e13_completion_exact/audit_witnesses.py"
    require(hashlib.sha256(checker.read_bytes()).hexdigest() == summary["replay_module_sha256"],
            "Original checker changed")
    audit = runpy.run_path(str(checker))
    cases = verify_replay.models(spatial, summary)
    extra = json.loads((folder / "schedules.json").read_bytes())
    areas = json.loads((folder / "peaks.json").read_bytes())
    require(set(areas) == {k for k, *_ in CERTIFICATES}, "Scalar input list")
    with (spatial / "s4_capacity_sensitivity.csv").open(encoding="utf-8") as stream:
        grid = list(csv.DictReader(stream))
    require(len(grid) == len({r["case_id"] for r in grid}) == 84, "Width matrix")
    require(Counter(r["status"] for r in grid) == {"YES": 28, "UNKNOWN": 7, "NO": 49}, "Timed results")
    require({k for k, *_ in CERTIFICATES} == {r["base_id"] for r in grid}, "Width rows")
    checks, verified, answers = [], {}, Counter()
    for name, threshold, reason, owners in CERTIFICATES:
        base = cases[name]["model"]
        rows = {int(r["delta_width"]): r for r in grid if r["base_id"] == name}
        row = rows[0]
        k = int(row["bay_index"])
        # Horizontal integrality gives the same threshold for continuous motion
        # of this boundary. Check the assumptions behind rounding to a sub-bay.
        require(all(type(u) is int for box in base["regions"] for u in box)
                and all(type(b[c]) is int for b in base["blocks"] for c in ("width", "height"))
                and all(type(u) is int for lock in base["initial"]["active"] for u in lock),
                "Integer dimensions, bay edges and locks")
        largest_no = threshold-1 if threshold is not None else 3
        require(len(rows) == 6, "Width count")
        for delta, r in rows.items():
            m = change(base, row, delta)
            require(digest(m) == cases[r["case_id"]]["model_sha256"] == r["model_sha256"]
                    and r["moved_edge"] == row["moved_edge"] and int(r["bay_index"]) == k, "Grid identity")
            verdict = "YES" if delta > largest_no else "NO"
            require(r["status"] in (verdict, "UNKNOWN"), "Contradicts timed result")
            if r["status"] == "UNKNOWN":
                answers[verdict] += 1
                if verdict == "YES":
                    verified[r["case_id"]] = expand(m, extra[r["case_id"]], audit)
                else:
                    require(largest_no == delta, "Missing post hoc lower bound")
        lo = change(base, row, largest_no)
        audit["prepare_model"](lo)
        if reason == "area":
            r = rows[largest_no]
            require(r["zone"] == "AREA_DEFICIT", "Missing archived lower bound")
            owners = json.loads(r["core"])
            load_bound(lo, owners)
        elif reason == "joint":
            concurrent(lo, owners)
        elif reason == "repacking":
            require(owners == tuple(i for i in verify_geometry.SUBSET if i not in {52, 72}), "Subset")
            require(lo == base, "Area-tight geometry")
            verify_geometry.handoff(cases[name], check_minimality=False)
        elif reason == "two loads":
            load_bound(lo, owners, tall=True)
            order = areas[name]["order"]
            require(len(order) == 80 and order[25:33] == [59, 36, 13, 27, 49, 31, 47, 75],
                    "Expected eight consecutive releases")
            rotated = order[:25] + order[28:33] + order[25:28] + order[33:]
            require(measure(lo, order) == (34, 15) and measure(lo, rotated) == (35, 14),
                    "Check both full release orders for handoff 80/s2")
            print("Two 80-owner orders give area and height-two width peaks (34,15) and (35,14).")
        else:
            raise ValueError(reason)
        if threshold is None:
            require(k == 0 and row["moved_edge"] == "right" and
                    lo["regions"] == [[0, 0, 9, 2], [9, 0, 5, 3]], "Adjoining bay")
            actions, upper, threshold_text = "", "none", "none"
        else:
            hi = change(base, row, threshold)
            key = f"{name}__width{threshold:+d}"
            if key in extra:
                if key not in verified:
                    verified[key] = expand(hi, extra[key], audit)
                actions, upper = verified[key], "post hoc"
            else:
                rec = json.loads((spatial / rows[threshold]["raw_file"]).read_bytes())
                require(rec["case_id"] == key and rec["status"] == "YES" and
                        rec["model_sha256"] == digest(hi), "Archived schedule")
                actions, upper = audit["audit_positive"](audit["prepare_model"](hi), rec["witness"]), "timed"
            threshold_text = str(threshold)
        peak, minimum = scalar(base, areas[name], row["moved_edge"], k)
        require(threshold is None or hi["regions"][k][2] >= minimum, "Area bound")
        others = sum(w*h for j, (_, _, w, h) in enumerate(base["regions"]) if j != k)
        require(peak-others >= base["regions"][k][3], "A positive width must be at least one")
        checks.append(dict(base_id=name, bay=k, edge=row["moved_edge"], base_width=base["regions"][k][2],
                           peak=peak, area_width=minimum,
                           rejected_width=lo["regions"][k][2], reason=reason, charges=len(owners),
                           threshold=threshold_text, schedule=upper, actions=actions))
    require(set(verified) == set(extra) and len(verified) == 10, "Unused certificate")
    require(answers == {"YES": 6, "NO": 1}, "Seven post hoc decisions")
    grid_steps = sum(verified[r["case_id"]] for r in grid if r["case_id"] in verified)
    require(grid_steps == 1945 and sum(verified.values()) == 2273, "Additional step totals")
    formerly_open = [r for r in grid if r["case_id"] in verified]
    require(all(r["status"] == "UNKNOWN" and r["hard_timeout"] == "True" for r in formerly_open),
            "Originally unresolved settings")
    require(sum(["primal", "NO"] in json.loads(r["stage_outcomes"]) for r in formerly_open) == 4,
            "Restricted rejections followed by feasible schedules")
    finite = [r for r in checks if r["threshold"] != "none"]
    gaps = [r["base_width"]+int(r["threshold"])-r["area_width"] for r in finite]
    require(len(finite) == 13 and sum(int(r["threshold"]) > 0 for r in finite) == 10
            and sum(int(r["threshold"]) < 0 for r in finite) == 3, "Signs of width changes")
    require(gaps.count(0) == 5 and min(gaps) == 0 and max(gaps) == 6, "Width gaps")
    print(f"Six formerly undecided settings replayed in {grid_steps:,} steps. One is infeasible.")
    print(f"Checked {len(verified)} new schedules, {sum(verified.values()):,} original actions.")
    return checks


def main(root):
    if not __debug__:
        raise RuntimeError("Use Python without -O.")
    rows = reconstruct(root)
    with (root / "supplementary/widths/thresholds.csv").open(encoding="utf-8") as stream:
        record = list(csv.DictReader(stream))
    require(record == [{k: str(v) for k, v in r.items()} for r in rows], "Width summary changed")
    print("13 exact single-edge thresholds. One layout has no feasible change on the chosen edge.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    main(cli.parse_args().root)
