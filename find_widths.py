#!/usr/bin/env python3
"""Optional post hoc search for the scalar and placement certificates in Table S23.

Reads the frozen width grid and model inputs. No stored order, position or
post hoc bound is used by the search. The original solver runs are untouched.
See verify_widths.py for independent checks, including the negative results.
"""
import argparse
from collections import defaultdict
import csv
from functools import cache
from itertools import combinations
import json
from pathlib import Path
import random
import runpy

from verify_widths import bits, change, expand, masks, require, scalar

ROOT = Path(__file__).resolve().parent
SPATIAL = ROOT / "spatial"

# The four extra widths outside the grid and the six feasible timeouts.
# These are the search queries, with seeds for the greedy tie perturbation.
# A seed of None requests a joint search on a release diagram.
# The three single-bay queries also use this method.
QUERIES = {
    "e23_forced_co_residence_n6_r0_scale1__width-5": None,
    "e23_forced_co_residence_n12_r1_scale1__width-6": None,
    "e23_fragmented_locked_n12_r1_scale1__width+7": None,
    "random_handoff_n60_s0__width+5": 3,
    "random_handoff_n80_s0__width+1": None,
    "random_handoff_n80_s0__width+2": 12,
    "random_handoff_n80_s1__width+1": 12,
    "random_handoff_n80_s1__width+2": 1,
    "random_handoff_n80_s1__width+3": 0,
    "random_handoff_n80_s2__width+3": 10,
}


class Releases:
    def __init__(self, model):
        done = model["initial"]["done"]
        self.model = model
        self.owners = [i for i in range(len(model["blocks"]))
                       if not done >> model["tasks"].index(f"O{i}.carry") & 1]
        self.pred, self.demand, self.dim = masks(model, self.owners)
        self.full = (1 << len(self.owners)) - 1
        self.area = [w*h for w, h in self.dim]
        active = [i for i, _, _ in model["initial"]["active"]]
        require(all(type(i) is int and i in self.owners for i in active)
                and len(active) == len(set(active)), "Invalid initial residents")
        self.initial = sum(1 << self.owners.index(i) for i in active)

    def weight(self, bag):
        return sum(self.area[i] for i in bits(bag))

    def moves(self, remaining, live, fits):
        for j in bits(remaining):
            if self.pred[j] & remaining:
                continue
            bag = (live | self.demand[j]) & remaining
            if not fits(bag):
                continue
            after = bag ^ (1 << j)
            yield j, after, bag

    def seek(self, fits, seed=0, subset=None):
        """Look for a path with a small surviving load after each release."""
        rng = random.Random(seed)
        seen = set()

        def walk(remaining, live):
            if not remaining:
                return ()
            if remaining in seen:
                return None
            seen.add(remaining)
            choices = []
            for j, after, bag in self.moves(remaining, live, fits):
                if not after & ~live:
                    # Try a move that adds no survivor immediately.
                    choices = [(0, j, after, bag)]
                    break
                priority = self.weight(after)
                if seed:
                    priority += rng.random() * (1 + seed % 7)
                choices.append((priority, j, after, bag))
            for _, j, after, bag in sorted(choices):
                tail = walk(remaining ^ (1 << j), after)
                if tail is not None:
                    return ((j, bag),) + tail
            return None

        start = self.full if subset is None else subset
        return walk(start, self.initial & start)

    def diagram(self, fits):
        """Keep paths to the empty remainder for a joint position search."""
        graph = {0: []}

        def walk(remaining, live):
            if remaining not in graph:
                choices = []
                for j, after, bag in self.moves(remaining, live, fits):
                    if not after & ~live:
                        choices = [(j, after, bag)]
                        break
                    choices.append((j, after, bag))
                graph[remaining] = [(j, bag) for j, after, bag in choices
                                    if walk(remaining ^ (1 << j), after)]
            return remaining == 0 or bool(graph[remaining])

        require(walk(self.full, self.initial), "No candidate path found")
        return graph


def find_peak(model, grid):
    system = Releases(model)
    # Reuse area lower bounds from the timed study only as starting points.
    # The final projection is checked afresh, with no pruning of ready choices.
    low = max([max(system.area)] + [int(r["area_peak"]) for r in grid if r["area_status"] == "NO"])
    for cap in range(low, sum(system.area)+1):
        path = system.seek(lambda bag: system.weight(bag) <= cap)
        if path:
            break
    require(path, "No scalar order")
    used = system.full

    def blocked(subset):
        return system.seek(lambda bag: system.weight(bag) < cap, subset=subset) is None

    for row in reversed(grid):
        if row["area_status"] == "NO" and int(row["area_peak"]) == cap:
            hint = json.loads(row["core"])
            require(isinstance(hint, list) and hint and
                    all(type(i) is int and i in system.owners for i in hint) and
                    len(hint) == len(set(hint)), "Invalid starting subset")
            subset = sum(1 << system.owners.index(i) for i in hint)
            if blocked(subset):
                used = subset
                break
    if used == system.full:
        for j in sorted(bits(used), key=lambda i: system.area[i]):
            if blocked(used ^ (1 << j)):
                used ^= 1 << j
    proof = dict(peak=cap, lower=[system.owners[i] for i in bits(used)],
                 order=[system.owners[i] for i, _ in path])
    scalar(model, proof, grid[0]["moved_edge"], int(grid[0]["bay_index"]))
    return proof


def shape(w, h):
    """Six handoff shapes, with a seven-bit count for each."""
    return 1 << (7 * (w-1 + 3*(h-1)))


@cache
def catalogue(width, height):
    """Multisets that fit one small handoff bay, ignoring initial locks."""
    @cache
    def fill(free):
        if not free:
            return {0}
        first = free & -free
        index = first.bit_length()-1
        y, x = divmod(index, width)
        possible = fill(free - first).copy()
        for h in range(1, min(2, height-y)+1):
            for w in range(1, min(3, width-x)+1):
                cells = sum(((1 << w)-1) << (index + k*width) for k in range(h))
                if cells & free == cells:
                    code = shape(w, h)
                    possible.update(code + rest for rest in fill(free ^ cells))
        return possible

    return fill((1 << (width*height))-1)


def handoff_filter(system):
    require(len(system.owners) < 128 and all(1 <= w <= 3 and 1 <= h <= 2 for w, h in system.dim),
            "Not a handoff model")
    left, right = [catalogue(w, h) for _, _, w, h in system.model["regions"]]
    options = {x+y for x in left for y in right}
    codes = [shape(w, h) for w, h in system.dim]

    @cache
    def fits(bag):
        return sum(codes[i] for i in bits(bag)) in options

    return fits


class Layout:
    """One fixed cell pattern for each unfinished workpiece."""
    def __init__(self, system):
        from ortools.sat.python import cp_model
        self.system = system
        self.cp_model = cp_model
        self.model = cp_model.CpModel()
        self.positions = []
        self.cells = []
        locks = {i: (x, y) for i, x, y in system.model["initial"]["active"]}
        for i, (w, h) in zip(system.owners, system.dim):
            positions = {}
            cells = defaultdict(list)
            for a, b, width, height in system.model["regions"]:
                for x in range(a, a+width-w+1):
                    for y in range(b, b+height-h+1):
                        if i in locks and locks[i] != (x, y):
                            continue
                        take = self.model.new_bool_var("")
                        positions[x, y] = take
                        for u in range(x, x+w):
                            for v in range(y, y+h):
                                cells[u, v].append(take)
            self.model.add_exactly_one(list(positions.values()))
            self.positions.append(positions)
            self.cells.append(cells)

    def fixed_path(self, path):
        maximal = []
        for bag in sorted({bag for j, bag in path}, key=lambda b: (-b.bit_count(), b)):
            if any(bag & larger == bag for larger in maximal):
                continue
            maximal.append(bag)
            cell = defaultdict(list)
            for i in bits(bag):
                for xy, variables in self.cells[i].items():
                    cell[xy].extend(variables)
            for variables in cell.values():
                self.model.add_at_most_one(variables)
        return lambda solver: [j for j, _ in path]

    def joint(self, graph):
        """On a chosen path activate every pair that must be kept apart.

        Factor out pairs common to every suffix of an ideal. On taking a
        branch, enforce only the additional pairs needed on that branch.
        """
        n = len(self.system.owners)
        m = self.model

        @cache
        def pairs(bag):
            return sum(1 << (n*j+i) for i, j in combinations(bits(bag), 2))

        @cache
        def common(remaining):
            if not remaining:
                return 0
            mask = -1
            for j, bag in graph[remaining]:
                mask &= pairs(bag) | common(remaining ^ (1 << j))
            return mask

        @cache
        def occupies(i, xy):
            literals = self.cells[i][xy]
            if len(literals) == 1:
                return literals[0]
            active = m.new_bool_var("")
            m.add(sum(literals) == active)
            return active

        @cache
        def separate(pair):
            j, i = divmod(pair, n)
            needed = m.new_bool_var("")
            for xy in sorted(self.cells[i].keys() & self.cells[j].keys()):
                m.add_bool_or([~needed, ~occupies(i, xy), ~occupies(j, xy)])
            return needed

        branches = {}

        @cache
        def path_from(remaining):
            if not remaining:
                return m.new_constant(1)
            arcs = graph[remaining]
            if len(arcs) == 1:
                return path_from(remaining ^ (1 << arcs[0][0]))
            use = m.new_bool_var("")
            outgoing = []
            for j, bag in arcs:
                child = remaining ^ (1 << j)
                take = m.new_bool_var("")
                outgoing.append(take)
                branches[remaining, j] = take
                new = (pairs(bag) | common(child)) & ~common(remaining)
                for pair in bits(new):
                    m.add_implication(take, separate(pair))
                m.add_implication(take, path_from(child))
            m.add_bool_or([~use] + outgoing)
            return use

        for pair in bits(common(self.system.full)):
            m.add(separate(pair) == 1)
        m.add(path_from(self.system.full) == 1)

        def recover(solver):
            remaining, order = self.system.full, []
            while remaining:
                arcs = graph[remaining]
                j = next(j for j, _ in arcs if len(arcs) == 1 or solver.value(branches[remaining, j]))
                remaining ^= 1 << j
                order.append(j)
            return order

        return recover

    def solve(self, recover):
        solver = self.cp_model.CpSolver()
        solver.parameters.num_workers = 1
        solver.parameters.random_seed = 0
        status = solver.solve(self.model)
        if status not in (self.cp_model.OPTIMAL, self.cp_model.FEASIBLE):
            return None
        positions = [list(next(p for p, take in choices.items() if solver.value(take)))
                     for choices in self.positions]
        order = [self.system.owners[j] for j in recover(solver)]
        return dict(order=order, positions=positions)


def find_schedule(model, handoff, seed):
    system = Releases(model)
    cap = sum(w*h for _, _, w, h in model["regions"])
    fits = handoff_filter(system) if handoff else lambda bag: system.weight(bag) <= cap
    layout = Layout(system)
    if seed is None:
        recover = layout.joint(system.diagram(fits))
    else:
        path = system.seek(fits, seed)
        require(path, "No candidate path found")
        recover = layout.fixed_path(path)
    proof = layout.solve(recover)
    require(proof is not None, "No schedule found on this search path")
    return proof


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("task", choices=["peaks", "schedules"])
    cli.add_argument("--only", help="process just one base or width query identifier")
    cli.add_argument("--output", type=Path, help="save the new witnesses to a new JSON file")
    args = cli.parse_args()
    if not __debug__:
        raise RuntimeError("Run Python without -O")
    if args.output and args.output.exists():
        cli.error("Choose a new output file")
    with (SPATIAL / "s4_capacity_sensitivity.csv").open(encoding="utf-8") as stream:
        grid = defaultdict(list)
        for row in csv.DictReader(stream):
            grid[row["base_id"]].append(row)
    queries = sorted(grid if args.task == "peaks" else QUERIES)
    if args.only:
        require(args.only in queries, "Unknown query")
        queries = [args.only]
    audit = runpy.run_path(str(SPATIAL / "frozen/reference/experiments/e13_completion_exact/audit_witnesses.py"))
    results = {}
    for key in queries:
        name, _, delta = key.partition("__width")
        source = SPATIAL / "checks/sensitivity" / (name + "__width+0.json")
        base = json.loads(source.read_bytes())["model"]
        if args.task == "peaks":
            proof = find_peak(base, grid[name])
            print(key, "peak", proof["peak"], "charged", len(proof["lower"]), flush=True)
        else:
            model = change(base, grid[name][0], int(delta))
            proof = find_schedule(model, name.startswith("random_handoff"), QUERIES[key])
            print(key, "replayed", expand(model, proof, audit), flush=True)
        results[key] = proof
    if args.output:
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(results, stream, sort_keys=True)
            stream.write("\n")


if __name__ == "__main__":
    main()
