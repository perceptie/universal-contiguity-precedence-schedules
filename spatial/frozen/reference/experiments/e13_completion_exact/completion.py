"""Exact finite-grid completion models. No industrial decoder imports."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from time import perf_counter
from typing import NamedTuple


@dataclass(frozen=True)
class Block:
    name: str
    width: int
    height: int
    entries: int = 1


class State(NamedTuple):
    done: int
    # Sorted (block index, x, y); sizes come from immutable input.
    active: tuple[tuple[int, int, int], ...]


class LimitExceeded(Exception):
    pass


class Model:
    def __init__(self, name, regions, blocks, dependencies=(), initial_entries=(),
                 initial_active=(), initial_completed=()):
        self.name = name
        self.regions = tuple(tuple(r) for r in regions)  # x,y,width,height
        self.blocks = tuple(Block(**b) if isinstance(b, dict) else b for b in blocks)
        self.entries, self.carries, self.tasks = [], [], []
        for i, block in enumerate(self.blocks):
            indices = []
            for j in range(block.entries):
                indices.append(len(self.tasks))
                self.tasks.append((i, "entry", j))
            self.entries.append(tuple(indices))
            self.carries.append(len(self.tasks))
            self.tasks.append((i, "carry", 0))
        self.pred = [0] * len(self.tasks)
        for i, entries in enumerate(self.entries):
            for t in entries:
                self.pred[self.carries[i]] |= 1 << t
        for a, b in dependencies:
            self.pred[self.task(b)] |= 1 << self.task(a)
        self.full = (1 << len(self.tasks)) - 1
        done = 0
        for b, j in initial_entries:
            done |= 1 << self.entries[b][j]
        for b in initial_completed:
            done |= 1 << self.carries[b]
            for t in self.entries[b]:
                done |= 1 << t
        self.initial = State(done, tuple(sorted(tuple(p) for p in initial_active)))
        self._validate()

    def task(self, ref):
        b, kind, j = ref
        if type(b) is not int or not 0 <= b < len(self.blocks) or type(j) is not int:
            raise ValueError("invalid task reference")
        if kind == "entry":
            if not 0 <= j < self.blocks[b].entries:
                raise ValueError("invalid entry reference")
            return self.entries[b][j]
        if kind == "carry":
            if j != 0:
                raise ValueError("invalid carry reference")
            return self.carries[b]
        raise ValueError(ref)

    def task_name(self, t):
        b, kind, j = self.tasks[t]
        return f"{self.blocks[b].name}.{kind}" + (f"{j}" if kind == "entry" else "")

    def enabled(self, state, task):
        return not state.done & (1 << task) and self.pred[task] & state.done == self.pred[task]

    def placements(self, block, active):
        b = self.blocks[block]
        seen = set()
        for rx, ry, rw, rh in self.regions:
            for y in range(ry, ry + rh - b.height + 1):
                for x in range(rx, rx + rw - b.width + 1):
                    if (x, y) in seen:
                        continue
                    seen.add((x, y))
                    if all(not self.overlap(block, x, y, i, ax, ay) for i, ax, ay in active):
                        yield x, y

    def overlap(self, i, x, y, j, ax, ay):
        a, b = self.blocks[i], self.blocks[j]
        return (x < ax + b.width and ax < x + a.width and
                y < ay + b.height and ay < y + a.height)

    def execute(self, state, task, position=None):
        if not self.enabled(state, task):
            raise ValueError("disabled task")
        b, kind, _ = self.tasks[task]
        residents = {i for i, _, _ in state.active}
        active = state.active
        if kind == "carry":
            if b not in residents:
                raise ValueError("carry without occupancy")
            active = tuple(p for p in active if p[0] != b)
        elif b not in residents:
            if position is None or position not in set(self.placements(b, active)):
                raise ValueError("invalid activation placement")
            active = tuple(sorted((*active, (b, *position))))
        return State(state.done | (1 << task), active)

    def transitions(self, state, activation_only=False):
        residents = {i for i, _, _ in state.active}
        for t, (b, kind, _) in enumerate(self.tasks):
            if not self.enabled(state, t):
                continue
            if kind == "carry":
                if b in residents and not activation_only:
                    yield self.execute(state, t), (t, None)
            elif b in residents:
                if not activation_only:
                    yield self.execute(state, t), (t, None)
            else:
                for position in self.placements(b, state.active):
                    yield self.execute(state, t, position), (t, position)

    def saturate(self, state):
        actions = []
        while True:
            residents = {i for i, _, _ in state.active}
            selected = next((t for t, (b, kind, _) in enumerate(self.tasks)
                             if b in residents and self.enabled(state, t)), None)
            if selected is None:
                return state, actions
            state = self.execute(state, selected)
            actions.append((selected, None))

    def _validate(self):
        if not self.blocks or any(any(type(v) is not int for v in (b.width, b.height, b.entries))
                                  or b.width <= 0 or b.height <= 0 or b.entries < 1 for b in self.blocks):
            raise ValueError("invalid block")
        if not self.regions or any(len(r) != 4 or any(type(v) is not int for v in r)
                                   or r[2] <= 0 or r[3] <= 0 for r in self.regions):
            raise ValueError("invalid region")
        # Complete DAG validation, distinct from current enabled events.
        done = 0
        while done != self.full:
            enabled = [t for t in range(len(self.tasks)) if not done & (1 << t)
                       and self.pred[t] & done == self.pred[t]]
            if not enabled:
                raise ValueError("cyclic task graph")
            for t in enabled:
                done |= 1 << t
        if any(self.initial.done & (1 << t) and self.pred[t] & self.initial.done != self.pred[t]
               for t in range(len(self.tasks))):
            raise ValueError("initial completion is not predecessor closed")
        active_ids = [i for i, _, _ in self.initial.active]
        if len(active_ids) != len(set(active_ids)):
            raise ValueError("duplicate initial occupancy")
        for i, x, y in self.initial.active:
            if any(type(v) is not int for v in (i, x, y)) or not 0 <= i < len(self.blocks):
                raise ValueError("invalid finite-grid initial position")
            if not any(rx <= x and ry <= y and x + self.blocks[i].width <= rx + rw
                       and y + self.blocks[i].height <= ry + rh for rx, ry, rw, rh in self.regions):
                raise ValueError("initial occupancy outside region")
            if self.initial.done & (1 << self.carries[i]) or not any(
                    self.initial.done & (1 << t) for t in self.entries[i]):
                raise ValueError("inconsistent initial occupancy")
        for j, (i, x, y) in enumerate(self.initial.active):
            for k, ax, ay in self.initial.active[j + 1:]:
                if self.overlap(i, x, y, k, ax, ay):
                    raise ValueError("overlapping initial occupancy")
        for i, entries in enumerate(self.entries):
            has_entry = any(self.initial.done & (1 << t) for t in entries)
            completed = bool(self.initial.done & (1 << self.carries[i]))
            if has_entry and not completed and i not in active_ids:
                raise ValueError("initial partial block missing occupancy")

    def description(self):
        return {
            "name": self.name, "regions": self.regions,
            "blocks": [dict(name=b.name, width=b.width, height=b.height, entries=b.entries) for b in self.blocks],
            "tasks": [self.task_name(t) for t in range(len(self.tasks))],
            "predecessor_masks": self.pred,
            "initial": dict(done=self.initial.done, active=self.initial.active),
        }


def reconstruct(parents, terminal):
    chunks = []
    while parents[terminal] is not None:
        prev, actions = parents[terminal]
        chunks.append(actions)
        terminal = prev
    return [a for chunk in reversed(chunks) for a in chunk]


def exact_bfs(model, limit=200000):
    start = perf_counter()
    queue = deque([model.initial])
    parents = {model.initial: None}
    transitions = 0
    while queue:
        state = queue.popleft()
        if state.done == model.full:
            return result(model, True, len(parents), transitions, start, reconstruct(parents, state))
        for new, action in model.transitions(state):
            transitions += 1
            if new not in parents:
                parents[new] = (state, [action])
                queue.append(new)
                if len(parents) > limit:
                    return result(model, None, len(parents), transitions, start, [])
    return result(model, False, len(parents), transitions, start, [])


def saturated_search(model, limit=200000):
    start = perf_counter()
    root, initial_actions = model.saturate(model.initial)
    # Depth first, memoized dead states: a separate complete algorithm from BFS.
    dead, seen = set(), set()
    transitions = 0

    def visit(state):
        nonlocal transitions
        seen.add(state)
        if len(seen) > limit:
            raise LimitExceeded
        if state.done == model.full:
            return []
        if state in dead:
            return None
        successors = set()
        for new, action in model.transitions(state, activation_only=True):
            saturated, actions = model.saturate(new)
            transitions += 1
            if saturated in successors:
                continue
            successors.add(saturated)
            suffix = visit(saturated)
            if suffix is not None:
                return [action, *actions, *suffix]
        dead.add(state)
        return None

    try:
        actions = visit(root)
        return result(model, actions is not None, len(seen), transitions, start,
                      initial_actions + actions if actions is not None else [])
    except LimitExceeded:
        return result(model, None, len(seen), transitions, start, [])


def macro_completion(model):
    start = perf_counter()
    state = model.initial
    order, checks = [], 0
    while state.done != model.full:
        changed = False
        for b in range(len(model.blocks)):
            if state.done & (1 << model.carries[b]):
                continue
            tasks = (*model.entries[b], model.carries[b])
            own = sum(1 << t for t in tasks)
            external = 0
            for t in tasks:
                external |= model.pred[t] & ~own
            checks += 1
            if external & state.done != external:
                continue
            residents = {i for i, _, _ in state.active}
            position = None
            if b not in residents:
                position = next(model.placements(b, state.active), None)
                if position is None:
                    continue
            # Complete a block while respecting all of its internal events.
            pending = [t for t in tasks if not state.done & (1 << t)]
            while pending:
                t = next(t for t in pending if model.enabled(state, t))
                state = model.execute(state, t, position)
                position = None
                pending.remove(t)
            order.append(model.blocks[b].name)
            changed = True
        if not changed:
            break
    return {"complete": state.done == model.full, "order": order, "checks": checks,
            "remaining": [model.blocks[i].name for i in range(len(model.blocks))
                          if not state.done & (1 << model.carries[i])],
            "elapsed_seconds": perf_counter() - start}


def geometric_clauses(model, block):
    """Exact single-rectangle Fit DNF over subsets of initial locked blocks.

    Candidate coordinates refer to ALL initial obstacles, including ones later
    released. Release can invalidate the blocker but never its coordinate.
    Returns (blocker mask over initial block indices, lower-left anchor).
    """
    b = model.blocks[block]
    clauses = {}
    for rx, ry, rw, rh in model.regions:
        xs = {rx} | {x + model.blocks[i].width for i, x, y in model.initial.active}
        ys = {ry} | {y + model.blocks[i].height for i, x, y in model.initial.active}
        for x in sorted(xs):
            for y in sorted(ys):
                if not (rx <= x and ry <= y and x + b.width <= rx + rw and y + b.height <= ry + rh):
                    continue
                blockers = sum(1 << i for i, ax, ay in model.initial.active
                               if model.overlap(block, x, y, i, ax, ay))
                clauses.setdefault(blockers, (x, y))
    # Any strict superset is a redundant monotone clause.
    minimal = [mask for mask in clauses if not any(other != mask and other & mask == other
                                                 for other in clauses)]
    return [(mask, clauses[mask]) for mask in sorted(minimal)]


def symbolic_carry_closure(model):
    """Polynomial monotone safety baseline ONLY for cross-group carry edges.

    This checks the admissible abstraction explicitly, then completes blocks
    without committing any new geometry. It is a Banker/MPS specialization.
    """
    for t, pred in enumerate(model.pred):
        b, kind, _ = model.tasks[t]
        for p, (a, pkind, _) in enumerate(model.tasks):
            if pred & (1 << p) and a != b and not (kind == "carry" and pkind == "carry"):
                raise ValueError("outside carry-only contract")
    start = perf_counter()
    active_ids = {i for i, _, _ in model.initial.active}
    clauses = {i: geometric_clauses(model, i) for i in range(len(model.blocks)) if i not in active_ids}
    completed = {i for i, t in enumerate(model.carries) if model.initial.done & (1 << t)}
    released = sum(1 << i for i in completed)
    order = []
    while True:
        changed = False
        for b in range(len(model.blocks)):
            if b in completed:
                continue
            external = [a for a, c in enumerate(model.carries) if a != b and model.pred[model.carries[b]] & (1 << c)]
            if not all(a in completed for a in external):
                continue
            if b not in active_ids and not any(mask & released == mask for mask, _ in clauses[b]):
                continue
            completed.add(b)
            released |= 1 << b
            order.append(model.blocks[b].name)
            changed = True
        if not changed:
            return {"complete": len(completed) == len(model.blocks), "order": order,
                    "clause_count": sum(map(len, clauses.values())),
                    "remaining": [model.blocks[b].name for b in range(len(model.blocks)) if b not in completed],
                    "elapsed_seconds": perf_counter() - start}


def result(model, complete, states, transitions, start, actions):
    if complete:
        # Replays every action through a separately validated precondition path.
        state = model.initial
        for t, p in actions:
            state = model.execute(state, t, p)
        if state.done != model.full:
            raise AssertionError("incomplete claimed witness")
    return {"complete": complete, "states": states, "transitions": transitions,
            "elapsed_seconds": perf_counter() - start,
            "witness": [{"task": model.task_name(t), "position": p} for t, p in actions]}
