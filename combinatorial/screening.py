"""Historical E1 algorithms with the fresh engine as their only native implementation."""
import itertools
import math
import random
from time import perf_counter
from native import v3, verify
from frozen_inputs import canonical, sha
from query_study import HornClosure


def full_compile(engine):
    ids = set(engine.ids)
    rules = []
    passes = calls = 0
    for width in (0, 1, 2):
        for premise in itertools.combinations(engine.ids, width):
            allowed = ids.difference(premise)
            chosen, _ = engine.selector(allowed)
            stats = engine.stats()
            passes += stats["passes"]
            calls += stats["selector_calls"]
            rules.extend((premise, b) for b in sorted(allowed - chosen))
    active = set(rules)
    for premise, head in reversed(rules):
        if any((q, head) in active for w in range(len(premise)) for q in itertools.combinations(premise, w)):
            active.remove((premise, head))
    for rule in sorted(active, reverse=True):
        active.remove(rule)
        premise, head = rule
        if head not in HornClosure(engine.ids, sorted(active)).close(premise)[0]:
            active.add(rule)
    return sorted(active), dict(passes=passes, selector_calls=calls, pairs_filtered=0)


def run(raw, method, seed, reference):
    start = perf_counter()
    engine = v3.Engine(raw)
    ready = perf_counter()
    if method.startswith("R_"):
        selected, removed = engine.selector(single_cut=method.endswith("single"), condense=method in ("R_SCC_single", "R_full"))
        end = perf_counter()
        stats = engine.stats()
        assert len(removed) == engine.u - len(selected)
        assert verify(raw, selected, require_acyclic=False)
        fields = dict(selected_mask_hex=format(sum(1 << i for i in selected), "x"), cuts=stats["cuts"])
        status = "WINDOW"
    else:
        rules, stats = full_compile(engine) if method == "Full-Compile" else engine.compile()
        end = perf_counter()
        ids = raw["candidates"]
        rng = random.Random(seed ^ 0xB4D1)
        pools = [set(ids), set(ids)-set(rng.sample(ids, 2)), {i for i in ids if rng.random()<.82}]
        basis = HornClosure(ids, rules)
        selections = []
        for pool in pools:
            chosen = set(ids) - set(basis.close(set(ids)-pool)[0])
            assert chosen == engine.selector(pool)[0] and verify(raw, chosen, require_acyclic=False)
            selections.append(sorted(chosen))
        fields = dict(query_digest=sha(canonical(selections)), viable_pairs=math.comb(len(selections[0]),2),
                      boundary_filtered_pairs=stats["pairs_filtered"], irredundant_rules=len(rules),
                      recognition_calls=stats["passes"], selector_calls=stats["selector_calls"])
        status = "COMPILED"
    diff = {k: [reference[k], v] for k, v in fields.items() if str(v) != reference[k]}
    return dict(status=status, matched=not diff, differences=diff, audit=True, prep_s=ready-start,
                primary_s=end-ready, audit_s=perf_counter()-end, stats=stats, **fields)

