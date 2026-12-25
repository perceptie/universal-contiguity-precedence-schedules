"""Shared bounded-rank/integer-coordinate IR and two independent translations."""
from __future__ import annotations

from functools import cache

# An affine endpoint is (base variable name or None, integral offset).
def const(n):
    return (None, n)


def offset(endpoint, n):
    return (endpoint[0], endpoint[1] + n)


class Formula:
    def __init__(self):
        self.bounds = {}
        self.clauses = []
        self.minima = []

    def var(self, name, lo, hi):
        if name in self.bounds or lo > hi:
            raise ValueError((name, lo, hi))
        self.bounds[name] = (lo, hi)
        return name, 0

    def bound(self, e, upper):
        return e[1] + (0 if e[0] is None else self.bounds[e[0]][upper])

    def le(self, a, b):
        if a[0] == b[0]:
            return a[1] <= b[1]
        if self.bound(a, 1) <= self.bound(b, 0):
            return True
        if self.bound(a, 0) > self.bound(b, 1):
            return False
        return a, b

    def require(self, *groups):
        """Require one conjunction of comparisons. Fold constant alternatives."""
        choices = []
        for group in groups:
            if False in group:
                continue
            g = tuple(dict.fromkeys(v for v in group if v is not True))
            if not g:
                return
            choices.append(g)
        self.clauses.append(tuple(dict.fromkeys(choices)))


def cp_solve(f, remaining, stats, seed):
    from ortools.sat.python import cp_model
    m = cp_model.CpModel()
    # Large, mutually coprime coordinates can survive lattice compression.
    # For those axes represent absolute endpoints by nonnegative base-B digits.
    # Comparisons propagate a borrow from low to high limbs, exactly.
    base = 1 << 15
    huge = {name[0] for name, (_, hi) in f.bounds.items()
            if name.startswith(('x', 'y')) and hi >= 1 << 46}
    for choices in f.clauses:
        for group in choices:
            for a, b in group:
                for v in (a, b):
                    if f.bound(v, 1) >= 1 << 46:
                        huge.update(e[0][0] for e in (a, b) if e[0] is not None)
    variables = {}
    digits = {}
    def big(name):
        return name is not None and name[0] in huge

    for name, (lo, hi) in f.bounds.items():
        if big(name):
            width = max(1, (hi.bit_length() + 14) // 15)
            digits[name] = [m.new_int_var(0, min(base - 1, hi >> (15*k)), f'{name}_{k}')
                            for k in range(width)]
        else:
            variables[name] = m.new_int_var(lo, hi, name)

    def native(e):
        return (0 if e[0] is None else variables[e[0]]) + e[1]

    @cache
    def limbs(e, width):
        name, add = e
        if name is None:
            return tuple((add >> (15*k)) % base for k in range(width))
        ds = digits[name] + [0] * (width - len(digits[name]))
        if add == 0:
            return tuple(ds)
        carry = 0
        out = []
        for k in range(width):
            val = m.new_int_var(0, base - 1, '')
            nxt = m.new_bool_var('')
            inc = (add >> (15*k)) % base
            m.add(ds[k] + inc + carry == val + base*nxt)
            carry = nxt
            out.append(val)
        m.add(carry == 0)
        return tuple(out)

    @cache
    def big_le(a, b):
        hi = max(f.bound(a, 1), f.bound(b, 1))
        width = max(1, (hi.bit_length() + 14) // 15)
        borrow = 0
        for left, right in zip(limbs(a, width), limbs(b, width)):
            nxt = m.new_bool_var('')
            m.add(left + borrow > right).only_enforce_if(nxt)
            m.add(left + borrow <= right).only_enforce_if(~nxt)
            borrow = nxt
        return ~borrow

    def enforce(a, b, guard=None):
        if big(a[0]) or big(b[0]):
            c = m.add_bool_or([big_le(a, b)])
        else:
            c = m.add(native(a) <= native(b))
        if guard is not None:
            c.only_enforce_if(guard)

    for name in digits:
        lo, hi = f.bounds[name]
        enforce(const(lo), (name, 0))
        enforce((name, 0), const(hi))
    for result, args in f.minima:
        m.add_min_equality(native(result), [native(a) for a in args])

    @cache
    def indicator(group):
        g = m.new_bool_var('')
        for a, b in group:
            enforce(a, b, g)
        return g

    for choices in f.clauses:
        if len(choices) == 1:
            for a, b in choices[0]:
                enforce(a, b)
        else:
            m.add_bool_or([indicator(group) for group in choices])
    stats.update(variables=len(m.proto.variables), constraints=len(m.proto.constraints),
                 limb_axes=sorted(huge))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = seed
    solver.parameters.max_time_in_seconds = remaining()
    status = solver.solve(m)
    if status == cp_model.INFEASIBLE:
        return 'NO', {}
    if status == cp_model.UNKNOWN:
        return 'UNKNOWN', {}
    if status not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        raise ValueError(m.validate() or solver.status_name(status))
    values = {n: solver.value(v) for n, v in variables.items()}
    values.update({n: sum(solver.value(d) << (15*k) for k, d in enumerate(ds))
                   for n, ds in digits.items()})
    return 'YES', values


def z3_solve(f, remaining, stats, seed):
    import z3
    s = z3.SolverFor('QF_LIA')
    s.set(random_seed=seed)
    var = {n: z3.Int(n) for n in f.bounds}
    constraints = []
    for n, (lo, hi) in f.bounds.items():
        constraints.extend([var[n] >= lo, var[n] <= hi])

    @cache
    def affine(e):
        if e[0] is None:
            return e[1]
        return var[e[0]] if not e[1] else var[e[0]] + e[1]

    @cache
    def atom(a, b):
        return affine(a) <= affine(b)

    def conj(items):
        return items[0] if len(items) == 1 else z3.And(*items)

    def disj(items):
        return items[0] if len(items) == 1 else z3.Or(*items)

    for result, args in f.minima:
        start = affine(result)
        constraints.extend(start <= affine(a) for a in args)
        constraints.append(disj([start == affine(a) for a in args]))
    for choices in f.clauses:
        if len(choices) == 1:
            constraints.extend(atom(*pair) for pair in choices[0])
        else:
            constraints.append(disj([conj([atom(*p) for p in g]) for g in choices]))
    s.add(*constraints)
    stats.update(variables=len(var), constraints=len(constraints))
    s.set(timeout=max(1, int(remaining() * 1000)))
    status = s.check()
    if status == z3.unsat:
        return 'NO', {}
    if status == z3.unknown:
        stats['unknown_reason'] = s.reason_unknown()
        return 'UNKNOWN', {}
    model = s.model()
    return 'YES', {n: model.eval(v, model_completion=True).as_long() for n, v in var.items()}

