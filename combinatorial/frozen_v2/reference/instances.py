"""Generate declared, labeled remaining event DAGs and fixed query pools."""
import random


def base(name, family, names):
    count = len(names)
    return dict(name=name, family=family, owner_names=names, candidates=list(range(count)),
                own=[owner for owner in range(count) for _ in range(3)],
                entries=[[3*i, 3*i+1] for i in range(count)],
                releases=[3*i+2 for i in range(count)],
                declared=[(3*i+j, 3*i+j+1) for i in range(count) for j in (0, 1)])


def layered(u, blockers, probability, seed, family="scale"):
    assert (u-1-blockers) % 2 == 0
    k = (u-1-blockers)//2
    name = f"{family}_u{u}_b{blockers}_p{round(100*probability):02d}_s{seed}"
    names = ["P"] + [f"I{i}" for i in range(k)] + [f"T{i}" for i in range(k)]
    names += [f"Z{i}" for i in range(blockers)]
    case = base(name, family, names)
    rng = random.Random(seed)
    arcs = case["declared"]
    for j in range(k):
        i0 = 3*(1+j)
        t0 = 3*(1+k+j)
        arcs.extend([(0,i0), (1,i0+1), (1,t0+2), (i0,t0+1)])
        for l in range(k):
            if l != j and rng.random() < probability:
                arcs.append((i0,3*(1+k+l)+1))
    if blockers:
        p = 3*u
        case["own"].extend([-1,-1])
        arcs.append((p,p+1))
        for z in range(u-blockers,u):
            arcs.extend([(0,3*z), (3*z,p), (p,3*z+1)])
    query_seed = 43000+seed+u
    rng = random.Random(query_seed)
    query_probabilities = [0.02,0.10,0.30]*2
    case.update(declared=sorted(set(arcs)), seed=seed, query_seed=query_seed,
                probability=probability, blockers=blockers, layer_width=k,
                query_probabilities=query_probabilities,
                queries=[[v for v in range(u) if rng.random()<p] for p in query_probabilities])
    return case


def components(count, size):
    names = ["P"] + [f"G{g}_{j}" for g in range(count) for j in range(size)]
    case = base(f"scc_c{count}_h{size}", "scc", names)
    arcs = case["declared"]
    for g in range(count):
        group = list(range(1+g*size,1+(g+1)*size))
        a, b = 3*group[0], 3*group[1]
        arcs.extend([(0,a),(1,a+1),(1,b+2)])
        arcs.extend((3*i,3*j+1) for i in group for j in group if i!=j)
    case.update(declared=sorted(set(arcs)), component_count=count, component_size=size)
    return case


def all_cases():
    for u in (161,337):
        for blockers in (0,u//8):
            for probability in (0.02,0.20):
                for seed in (11271,11272):
                    yield layered(u,blockers,probability,seed)
    for c,h in [(c,h) for c in (1,2,3) for h in (2,3,4)]+[(4,4)]:
        yield components(c,h)
    for blockers in (0,2):
        for probability in (0.02,0.20):
            yield layered(11,blockers,probability,11271,"literal_scale")
