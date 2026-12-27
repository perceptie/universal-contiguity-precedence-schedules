"""Raw fixed-event API. All public owner IDs refer to the supplied declaration."""
import ctypes as ct
from fractions import Fraction
from functools import reduce
from math import gcd, lcm
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
lib = ct.CDLL(str(ROOT / ("libusn_core.dylib" if sys.platform == "darwin" else "libusn_core.so")))
I, B, W, L = ct.c_int, ct.c_ubyte, ct.c_uint64, ct.c_int64
IP, BP, WP, LP = map(ct.POINTER, (I, B, W, L))
P = ct.c_void_p
for name, args, result in (
    ("error", [], ct.c_char_p), ("new", [I, I, IP, IP, I, IP], P),
    ("free", [P], None), ("deadline", [P,ct.c_double], None),
    ("select", [P, BP, I, I], I), ("recognize", [P, BP, I], I),
    ("compile", [P], I), ("solve", [P, LP, I, BP], I), ("rules", [P, I, IP], I),
    ("covers", [P, IP], I), ("reach", [P, WP], None), ("scc", [P, BP, IP], I),
    ("conflicts", [P, IP], I), ("flow_approx", [P, LP, BP, LP], I),
    ("cycle", [P, BP, IP], I), ("stats", [P, LP], None),
):
    fn = getattr(lib, "usn_" + name)
    fn.argtypes, fn.restype = args, result

STAT_NAMES = ("selector_calls passes cuts principal_tests pairs pairs_filtered pair_recognitions "
              "pair_selectors unary_exact nodes learned propagated bound_prunes core_masks "
              "components branches core_switches flows nt_kept nt_excluded nt_prunes keep_forced "
              "conflict_forced dynamic_splits dynamic_blocks projected_pairs clique_prunes "
              "principal_probes full_basis").split()


def checked(code):
    if code < 0:
        message = lib.usn_error().decode()
        if message == "time_limit":
            raise TimeoutError(message)
        raise ValueError(message)
    return code


def indexed(table, key):
    if isinstance(table, dict):
        return table[key] if key in table else table[str(key)]
    return table[key]


def integer_weights(owners, weights):
    """Decimal/rational input is scaled exactly, with a common positive unit."""
    if weights is None:
        return [1] * len(owners), Fraction(1)
    if isinstance(weights, dict):
        values = [indexed(weights, v) for v in owners]
        if len(weights) != len(owners):
            raise ValueError("expected exactly one weight per candidate")
    else:
        values = list(weights)
    fs = [Fraction(str(v)) for v in values]
    if len(fs) != len(owners) or any(v < 0 for v in fs):
        raise ValueError("expected one finite nonnegative weight per candidate")
    scale = lcm(*(v.denominator for v in fs))
    ints = [int(v * scale) for v in fs]
    unit = reduce(gcd, ints, 0) or 1
    ints = [v // unit for v in ints]
    if sum(ints) >= 1 << 62:
        raise ValueError("exact normalized objective exceeds shared int64 model range")
    return ints, Fraction(unit, scale)


class Engine:
    def __init__(self, raw):
        self._handle = None
        self._expired = False
        self._raw = raw
        ids = raw.get("candidates")
        if ids is None:
            entries = raw["entries"]
            ids = list(map(int, entries)) if isinstance(entries, dict) else range(len(entries))
        self.ids = tuple(sorted(ids))
        self.index = {v: k for k, v in enumerate(self.ids)}
        self.u = len(self.ids)
        if len(self.index) != self.u:
            raise ValueError("duplicate candidate")
        own = raw["own"]
        self.n = len(own)
        mapped = [self.index.get(v, -1) for v in own]
        events = [set() for _ in self.ids]
        for e, k in enumerate(mapped):
            if k >= 0:
                events[k].add(e)
        releases = []
        for k, v in enumerate(self.ids):
            release = indexed(raw["releases"], v)
            entries = set(indexed(raw["entries"], v))
            if not entries or release in entries or events[k] != entries | {release}:
                raise ValueError("invalid candidate entry/release ownership")
            releases.append(release)
        flat = []
        for a, b in raw["declared"]:
            if not (0 <= a < self.n and 0 <= b < self.n):
                raise ValueError("event edge endpoint out of range")
            flat.extend((a, b))
        self._handle = lib.usn_new(self.n, self.u, (I*self.n)(*mapped), (I*self.u)(*releases),
                                  len(flat)//2, (I*len(flat))(*flat))
        if not self._handle:
            raise ValueError(lib.usn_error().decode())

    def __del__(self):
        if getattr(self, "_handle", None):
            lib.usn_free(self._handle)

    @property
    def handle(self):
        if self._expired:
            raise TimeoutError("set a new time limit before retrying an expired model")
        return self._handle

    def _checked(self, code):
        try:
            return checked(code)
        except TimeoutError:
            self._expired = True
            raise

    def basis_seconds(self):
        fn = lib.usn_basis_seconds
        fn.argtypes, fn.restype = [P], ct.c_double
        return fn(self._handle)

    def _mask(self, selected):
        mask = (B*self.u)()
        for v in self.ids if selected is None else selected:
            mask[self.index[v]] = 1
        return mask

    def _set(self, mask):
        return frozenset(v for v, on in zip(self.ids, mask) if on)

    def set_time_limit(self, seconds=None):
        if self._expired:
            fresh = type(self)(self._raw)
            self._handle, fresh._handle = fresh._handle, self._handle
            self._expired = False
        lib.usn_deadline(self.handle,-1 if seconds is None else max(0.,seconds))

    def _rules(self, certificates):
        n = lib.usn_rules(self.handle, certificates, None)
        data = (I*(3*n))()
        lib.usn_rules(self.handle, certificates, data)
        return [(tuple(self.ids[k] for k in (a, c) if k >= 0), self.ids[b])
                for b, a, c in zip(data[::3], data[1::3], data[2::3])]

    def stats(self):
        data = (L*len(STAT_NAMES))()
        lib.usn_stats(self._handle, data)
        return dict(zip(STAT_NAMES, data))

    def selector(self, allowed=None, *, single_cut=False, condense=True):
        pool = self._mask(allowed)
        self._checked(lib.usn_select(self.handle, pool, single_cut, condense))
        return self._set(pool), self._rules(True)

    def recognize(self, selected, *, condense=True):
        """Return True iff all W1-W4 obligations hold."""
        return bool(self._checked(lib.usn_recognize(self.handle, self._mask(selected), condense)))

    def compile(self):
        self._checked(lib.usn_compile(self.handle))
        return self._rules(False), self.stats()

    def covers(self):
        n = lib.usn_covers(self.handle, None)
        data = (I*(2*n))()
        lib.usn_covers(self.handle, data)
        return list(zip(data[::2], data[1::2]))

    def reach(self):
        words = (self.n+63)//64
        data = (W*(self.n*words))()
        lib.usn_reach(self.handle, data)
        return [sum(int(data[i*words+j]) << (64*j) for j in range(words)) for i in range(self.n)]

    def sccs(self, selected=None):
        labels = (I*self.u)()
        self._checked(lib.usn_scc(self.handle, self._mask(selected), labels))
        out = {}
        for v, g in zip(self.ids, labels):
            if g >= 0:
                out.setdefault(g, []).append(v)
        return list(out.values())

    def shortest_cycle(self, selected=None):
        out = (I*self.u)()
        n = self._checked(lib.usn_cycle(self.handle, self._mask(selected), out))
        return [self.ids[k] for k in out[:n]]

    def conflicts(self):
        n = self._checked(lib.usn_conflicts(self.handle, None))
        data = (I*(2*n))()
        self._checked(lib.usn_conflicts(self.handle, data))
        return [(self.ids[a], self.ids[b]) for a,b in zip(data[::2], data[1::2])]

    def flow_relaxation(self, weights=None):
        """Return twice each exclusion label and the normalized, doubled LP value."""
        values, _ = integer_weights(self.ids, weights)
        out, bound = (B*self.u)(), L()
        code = self._checked(lib.usn_flow_approx(self.handle, (L*self.u)(*values), out, ct.byref(bound)))
        return (None, None) if code else (dict(zip(self.ids,out)), bound.value)

    def solve(self, weights=None, *, lazy_cache=True, cycle_lb=True, multi_cut=True,
              scc_condense=True, core_switch=True, bidir_branch=True, nt_kernel=True, dyn_decomp=True,
              structural_reduce=True):
        vals, unit = integer_weights(self.ids, weights)
        flags = sum(int(bool(on)) << k for k, on in enumerate(
            (lazy_cache, cycle_lb, multi_cut, scc_condense, core_switch, bidir_branch, nt_kernel, dyn_decomp, structural_reduce)))
        out = (B*self.u)()
        self._checked(lib.usn_solve(self.handle, (L*self.u)(*vals), flags, out))
        return self._set(out), self.stats()


def solve(raw, weights=None, *, time_limit=60., seed=1701, h=None, **switches):
    """Return a verified exact raw-event optimum with timing and objective fields."""
    from time import perf_counter
    from verification import verify
    start = perf_counter()
    engine = Engine(raw)
    prepared = perf_counter()
    if time_limit is not None:
        engine.set_time_limit(max(0., time_limit - (prepared - start)))
    try:
        selected, stats = engine.solve(weights, **switches)
    except TimeoutError:
        return dict(method="USN-Opt", status="TIMEOUT", selected=None, objective=None,
                    audit=None, total_seconds=perf_counter()-start, stats=engine.stats())
    checking = perf_counter()
    if not verify(raw, selected):
        raise ValueError("event verification failed")
    values, unit = integer_weights(engine.ids, weights)
    score = sum(w for owner,w in zip(engine.ids,values) if owner in selected)*unit
    exclusion = sum(values)*unit-score
    def display(value):
        return int(value) if value.denominator == 1 else str(value)
    elapsed = perf_counter()-start
    return dict(method="USN-Opt",status="OPTIMAL" if time_limit is None or elapsed<=time_limit else "TIMEOUT",
                selected=sorted(selected), cardinality=len(selected), objective=display(score),
                exclusion=display(exclusion), audit=True, preparation_seconds=prepared-start,
                audit_seconds=perf_counter()-checking, total_seconds=elapsed, stats=stats)


def R_fast(raw, allowed=None, *, single_cut=False, condense=True):
    return Engine(raw).selector(allowed, single_cut=single_cut, condense=condense)


def Compile_fast(raw):
    return Engine(raw).compile()
