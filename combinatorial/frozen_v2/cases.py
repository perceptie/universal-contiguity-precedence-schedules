"""Deterministic raw DAGs. Synthetic stress families, not field data."""
from random import Random
from reference.instances import base, components, layered


def random_raw(u, seed):
    rng = Random(seed)
    own, entries, releases, arcs = [], [], [], []
    for i in range(u):
        es = []
        for _ in range(1+rng.randrange(3)):
            es.append(len(own)); own.append(i)
        c = len(own); releases.append(c); own.append(i); entries.append(es)
        arcs.extend((e,c) for e in es)
    own += [-1] * (seed%3)
    # A randomized Kahn order retains the designated entry-to-release ancestry.
    pending = set(range(len(own)))
    order = []
    while pending:
        choices = sorted(v for v in pending if v not in releases or
                         not (set(entries[releases.index(v)]) & pending))
        v = rng.choice(choices)
        pending.remove(v); order.append(v)
    rate = (.035,.10,.21,.32)[seed%4]
    for k,a in enumerate(order):
        arcs.extend((a,b) for b in order[k+1:] if rng.random() < rate)
    return dict(name=f"random_{u}_{seed}",family="random",seed=seed,candidates=list(range(u)),
                own=own,entries=entries,releases=releases,declared=sorted(set(arcs)))


def structured(u, family):
    case = base(f"{family}_{u}", family, [f"O{i}" for i in range(u)])
    edges = case["declared"]
    if family in ("sparse_pairs", "dense_scc", "coupled_chain"):
        width = 2 if family != "dense_scc" else min(8, u)
        for lo in range(0, u, width):
            block = range(lo,min(lo+width,u))
            edges.extend((3*a,3*b+1) for a in block for b in block if a != b)
            if family == "coupled_chain" and lo:
                edges.append((3*(lo-1)+2,3*lo))
    elif family == "overlap_cycle":
        # Attached ring of choices with shared terminal prerequisite and two
        # bodies per source. The final two owners form an attached owner 2-cycle.
        k = max(1,(u-3)//2)
        body = lambda j: 1+j
        term = lambda j: 1+k+j
        for j in range(k):
            i,t = body(j),term(j)
            edges.extend([(0,3*i), (1,3*i+1), (1,3*t+2), (3*i,3*t+1)])
            if k>1:
                edges.append((3*i,3*term((j+1)%k)+1))
        a,b = u-2,u-1
        edges.extend([(3*a,3*b+1),(3*b,3*a+1),(3*term(0)+2,3*a)])
        for x in range(1+2*k,u-2):
            edges.append((3*term(0)+2,3*x))
    else:
        raise ValueError(family)
    case["declared"] = sorted(set(edges))
    return case


def incidence_raw(u,seed):
    """Realize a seeded connected degree-near-four source graph without pre-solving it."""
    n = max(3,(u-1)//5)
    if (u-1-n)%2:
        n += 1
    m = (u-1-n)//2
    while m > n*(n-1)//2:
        n += 2
        m = (u-1-n)//2
    rng = Random(seed)
    source = {tuple(sorted((i,(i+1)%n))) for i in range(n)}
    while len(source) < m:
        source.add(tuple(sorted(rng.sample(range(n),2))))
    case = base(f"incidence_{u}_{seed}","connected_incidence",[f"O{i}" for i in range(u)])
    p, blocker = 3*u, u-1
    case["own"].extend([-1,-1])
    edges = case["declared"]
    edges.extend([(p,p+1),(3*blocker,p),(p,3*blocker+1)])
    edges.extend((p,3*i+1) for i in range(n))
    for k,(i,j) in enumerate(sorted(source)):
        a = n+2*k
        b = a+1
        edges.extend([(3*i,3*a),(3*j,3*b),(3*a,3*b+1),(3*b,3*a+1),
                      (p,3*a+1),(p,3*b+1)])
    case.update(declared=sorted(set(edges)),seed=seed,source_vertices=n,source_edges=sorted(source))
    return case


def audit_cases():
    for seed in range(150):
        yield random_raw(3+seed%4, 18100+seed)
    for family in ("sparse_pairs","dense_scc","coupled_chain","overlap_cycle"):
        for u in (5,6,7,8,20,40):
            yield structured(u,family)
    for h in (2,3,4):
        yield components(2,h)
    for blockers in (0,2):
        for seed in (71,82):
            yield layered(7,blockers,.31,seed)
    from incidence_instances import build_case
    for n,edges in [(2,[(0,1)]),(3,[(0,1),(1,2)]),(3,[(0,1),(1,2),(0,2)]),
                    (4,[(0,1),(2,3)]),(7,[(i,i+1) for i in range(6)])]:
        src = build_case(n,edges)
        yield {k:src[k] for k in ("name","family","own","entries","releases","candidates","declared")}
    # Sparse candidate IDs and noncandidate resident whose positive owner ID is
    # between candidates. A declared transitive edge and duplicates are retained.
    case = random_raw(3,19063)
    remap = {0:10,1:30,2:80,-1:20}
    case.update(name="sparse_candidate_ids",candidates=[10,30,80],
                own=[remap[v] for v in case["own"]],
                entries={remap[v]:e for v,e in enumerate(case["entries"])},
                releases={remap[v]:e for v,e in enumerate(case["releases"])})
    case["declared"] += case["declared"][:2]
    yield case
    for u in (49,54,59):
        yield incidence_raw(u,3100+u)

    # Fixed additional seeds keep the historical first 190 cases intact.
    for j in range(10):
        size = (20,26,33,38,45,51,58,65,73,80)[j]
        yield incidence_raw(size,67013+j)
    for j in range(10):
        size = (20,27,34,40,46,52,59,66,73,80)[j]
        seed = 69401+j
        rng = Random(seed)
        k = max(2,(size//2-3)//2)
        prefix = 2*k+3
        case = base(f"mixed_binary_{size}_{seed}", "mixed_binary", [f"O{i}" for i in range(size)])
        arcs = case["declared"]
        arcs.extend(structured(prefix,"overlap_cycle")["declared"])
        for i in range(k):
            for t in range(k):
                if rng.random()<.16:
                    arcs.append((3*(1+i),3*(1+k+t)+1))
        # Attach seeded cyclic groups at release-to-entry boundaries. Their
        # owners stay in the same weak component as the overlapping binary rows.
        start=prefix
        while start<size:
            width=min(size-start,rng.choice((2,3,4)))
            arcs.append((3*(1+k+rng.randrange(k))+2,3*start))
            for a in range(start,start+width):
                for b in range(start,start+width):
                    if a!=b:
                        arcs.append((3*a,3*b+1))
            start+=width
        case.update(declared=sorted(set(arcs)),seed=seed)
        yield case


def pilot_cases():
    for u in (100,300,600,1000):
        for family in ("sparse_pairs","dense_scc","coupled_chain","overlap_cycle"):
            yield structured(u,family)
        yield incidence_raw(u,3100+u)
