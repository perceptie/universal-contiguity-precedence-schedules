#!/usr/bin/env python3
"""Reconstruct S21/S22 and check the three deletion lists and six layouts.

Run next to spatial/ or pass --root PATH_TO_ARTIFACT. Only the standard
library and spatial/inputs.json.gz are required. No solver or archived
verdict is used. A deletion removes a charge, never an event.
"""
import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path


INPUT_SHA = "70c58386dc8681aaadb2aad353658013dc95b5dd0d530a0b83b44c321e708ccd"
S21 = (2, 3, 6, 7, 12, 19, 25, 31, 41, 47, 48, 49, 52, 65, 68)
S22 = (5, 7, 10, 12, 17, 20, 22, 24, 26, 52, 57, 64, 66, 72, 77)
STEPS = (6, 12, 9, 1, 5, 11, 10, 8, 4, 7, 3, 2, 13, 14, 15)
M13 = tuple(i for i in S22 if i not in (52, 72))
LISTS = (
    (7, 20, 24, 12, 22, 26, 5, 10, 17, 57, 64, 66, 77),
    (7, 64, 20, 5, 10, 17, 12, 22, 24, 26, 57, 66, 77),
    (7, 20, 77, 12, 26, 10, 5, 17, 22, 24, 57, 64, 66),
)
SIZE = dict(p=(1, 2), q=(2, 1), r=(2, 2), s=(3, 1), t=(3, 2))
# Wide bay: lower-left corners, in letter order. Square bay: vertical stacks.
WIDE = {
    "tpr": [(0, 0), (3, 0), (4, 0)],
    "tpqq": [(0, 0), (3, 0), (4, 0), (4, 1)],
    "rsqq": [(0, 0), (2, 0), (2, 1), (4, 1)],
    "prss": [(0, 0), (1, 0), (3, 0), (3, 1)],
}
LAYOUTS = (("tpr", "sqq"), ("tpqq", "ts"), ("tpqq", "ss"),
           ("rsqq", "ts"), ("prss", "tq"), ("prss", "sqq"))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def load_cases(root):
    blob = (root / "spatial/inputs.json.gz").read_bytes()
    check(hashlib.sha256(blob).hexdigest() == INPUT_SHA, "Unexpected input archive")
    rows = json.loads(gzip.decompress(blob))
    for seed in (0, 1):
        name = "random_handoff_n80_s" + str(seed)
        record, = [r for r in rows if r["case_id"] == name]
        model = record["model"]
        check(model["name"] == name and len(model["blocks"]) == 80, name)
        yield model


def indices(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def reconstruct(model, owners):
    """Full residual transitive closure, then projection in printed bit order."""
    labels = model["tasks"]
    done = model["initial"]["done"]
    active = {i for i, x, y in model["initial"]["active"]}
    pred = model["predecessor_masks"]
    check(len(pred) == len(labels) == len(set(labels)), "Inconsistent tasks")
    check(all(pred[e] & ~done == 0 for e in indices(done)), "Invalid initial ideal")
    check(all(0 <= m < (1 << len(labels)) for m in pred), "Invalid predecessor")
    past = [0 if done >> e & 1 else m & ~done for e, m in enumerate(pred)]
    for v in range(len(labels)):
        for e, old in enumerate(past):
            if old >> v & 1:
                past[e] |= past[v]
    check(all(not (m >> e & 1) for e, m in enumerate(past)), "Residual cycle")

    release, entries, sizes = {}, {}, {}
    for i, block in enumerate(model["blocks"]):
        name = "O" + str(i)
        check(block["name"] == name, "Owner numbering")
        release[i] = labels.index(name + ".carry")
        entries[i] = sum(1 << labels.index(f"{name}.entry{h}")
                         for h in range(block["entries"]))
        sizes[i] = (block["width"], block["height"])
        check(not (done >> release[i] & 1), "Unexpected finished owner")
        check(bool(done & entries[i]) == (i in active), "Resident mismatch")
        check(entries[i] & ~(past[release[i]] | done) == 0, "Entry after release")
    check(active.isdisjoint(owners), "Expected unstarted table owners")
    before, demand = {}, {}
    for j in owners:
        prior = past[release[j]]
        before[j] = {i for i in owners if prior >> release[i] & 1}
        demand[j] = {i for i in owners if entries[i] & prior} | {j}
    return before, demand, sizes


def bits(subset, order):
    return sum(1 << h for h, i in enumerate(order) if i in subset)


def replay(order, masks):
    """Rebuild the admission union from the retained prefix at every step."""
    before, demand, _ = masks
    kept = set(order)
    released = set()
    check(len(kept) == len(order), "Repeated release")
    for j in order:
        check((before[j] & kept) <= released, f"Premature release of {j}")
        admitted = set().union(*(demand[k] for k in released | {j}))
        yield (admitted & kept) - released
        released.add(j)


def scalar(order, masks):
    """Minimum peak on each ideal, in increasing mask order."""
    before, demand, sizes = masks
    c = [bits(before[i], order) for i in order]
    d = [bits(demand[i], order) for i in order]
    area = [sizes[i][0] * sizes[i][1] for i in order]
    n = 1 << len(order)
    loads = [0] * n
    admitted = [0] * n
    for t in range(1, n):
        low = t & -t
        j = low.bit_length() - 1
        loads[t] = loads[t ^ low] + area[j]
        admitted[t] = admitted[t ^ low] | d[j]
    peak = {0: 0}
    for t in range(n):
        if t not in peak:
            continue
        for j in indices((n - 1) ^ t):
            if c[j] & ~t:
                continue
            u = t | (1 << j)
            candidate = max(peak[t], loads[admitted[u] & ~t])
            peak[u] = min(peak.get(u, candidate), candidate)
    return len(peak), peak[n - 1]


def fits(word, points, bay):
    check(len(points) == len(word), "Missing corner")
    occupied = set()
    for letter, (x, y) in zip(word, points):
        w, h = SIZE[letter]
        check(0 <= x <= bay[0] - w and 0 <= y <= bay[1] - h, f"Outside: {word}")
        cells = {(a, b) for a in range(x, x + w) for b in range(y, y + h)}
        check(cells.isdisjoint(occupied), f"Overlap: {word}")
        occupied.update(cells)


def shape_counts(letters):
    counts = Counter(letters)
    return tuple(counts[k] for k in "pqrst")


def covers(big, small):
    return all(a >= b for a, b in zip(big, small))


def verify_deletions(masks, bays):
    letter = {size: k for k, size in SIZE.items()}
    layouts = set()
    for wide, square in LAYOUTS:
        fits(wide, WIDE[wide], bays[0])
        y = 0
        stack = []
        for k in square:
            stack.append((0, y))
            y += SIZE[k][1]
        fits(square, stack, bays[1])
        layouts.add(shape_counts(wide + square))

    seen = Counter()
    for omit in M13:
        group = 0 if omit == 22 else 1 if omit in (5, 64) else 2
        word = LISTS[group]
        check(sorted(word) == list(M13), "Invalid deletion template")
        order = [i for i in word if i != omit]
        for step, live in enumerate(replay(order, masks), 1):
            counts = shape_counts(letter[masks[2][i]] for i in live)
            check(any(covers(big, counts) for big in layouts),
                  f"Uncovered shapes after deleting {omit}, step {step}")
            seen[counts] += 1
    maximal = {a for a in seen if not any(b != a and covers(b, a) for b in seen)}
    check(maximal == layouts and len(layouts) == 6, "Incorrect maximal layouts")
    check((sum(seen.values()), len(seen)) == (156, 37), "Incorrect step counts")
    return seen


def main(root):
    zero, one = load_cases(root)
    a = reconstruct(zero, S21)
    b = reconstruct(one, S22)
    check(zero["regions"] == [[0, 0, 4, 3], [9, 0, 3, 2]], "S21 bays")
    check(one["regions"] == [[0, 0, 6, 2], [9, 0, 3, 3]], "S22 bays")
    check(scalar(S21, a) == (13824, 19), "S21 peak")
    check(sorted(STEPS) == list(range(1, 16)), "S21 steps")
    word = [i for step, i in sorted(zip(STEPS, S21))]
    loads = [sum(a[2][i][0] * a[2][i][1] for i in live) for live in replay(word, a)]
    check(loads == [5, 15, 14, 17, 14, 19, 17, 18, 19, 17, 17, 15, 11, 5, 2],
          "S21 witness loads")
    deleted = [scalar([i for i in S21 if i != j], a)[1] for j in S21]
    check(deleted == [17, 15, 17, 17, 16, 17, 16, 17, 14, 17, 16, 16, 16, 17, 17],
          "S21 single deletions")
    print("S21: 13824 ideals, peak 19, single-deletion peaks", deleted)
    check(scalar(S22, b) == (7680, 21), "S22 peak")
    check(scalar(M13, b) == (2560, 20), "13-owner peak")
    print("S22: 7680 ideals, peak 21. Without 52 and 72: 2560 ideals, peak 20.")
    seen = verify_deletions(b, [r[2:] for r in one["regions"]])
    print(f"13 deletions, {sum(seen.values())} steps, {len(seen)} multisets, "
          "6 maximal layouts verified. This checks positive witnesses only for repacking.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    main(parser.parse_args().root)
