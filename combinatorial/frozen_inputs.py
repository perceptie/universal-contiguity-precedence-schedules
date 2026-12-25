"""Frozen combinatorial event-family and deterministic seed definitions."""
import itertools,random,hashlib,json
from cases import incidence_raw, structured
from reference.instances import base
def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def raw_instance(family, u, seed, c=0, h=0, p=0):
    rng = random.Random(seed)
    case = base("", family, list(range(u)))
    arcs = case["declared"]

    def clique(group):
        arcs.extend((3*i, 3*j+1) for i in group for j in group if i != j)

    if family == "connected_incidence":
        case = incidence_raw(u, seed)
    elif family == "overlap_cycle":
        case = structured(u, family)
        k = (u-3)//2
        for j in range(k):
            if rng.random() < .45:
                case["declared"].append((3*(1+j), 3*(1+k+rng.randrange(k))+1))
    elif family == "sparse_pairs":
        owners = list(range(u))
        rng.shuffle(owners)
        for i in range(0, u-1, 2):
            if rng.random() < .87:
                clique(owners[i:i+2])
    elif family == "dense_scc":
        start = 0
        while start < u:
            width = rng.randint(4, 8)
            clique(range(start, min(u, start+width)))
            start += width
    elif family == "coupled_chain":
        for i in range(0, u-1, 2):
            clique((i, i+1))
            if i:
                a, b = i-2+rng.randrange(2), i+rng.randrange(2)
                arcs.append((3*a+2, 3*b))
                if rng.random() < .25:
                    arcs.append((3*(2*i-3-a)+2, 3*b))
    elif family in ("shared_pressure", "layered_cycles"):
        # Repeated resident boundaries create global W4 blockers. Release-to-entry
        # bridges between successive layers preserve the event DAG.
        start, previous = 0, None
        while start < u:
            width = min(u-start, rng.randint(5, 11))
            group = list(range(start, start+width))
            if family == "layered_cycles":
                for i in range(0, len(group)-1, 2):
                    clique(group[i:i+2])
            blockers = rng.sample(group, max(1, width//(3 if family == "shared_pressure" else 5)))
            resident = len(case["own"])
            case["own"].append(-1)
            for v in blockers:
                arcs.extend(((3*v, resident), (resident, 3*v+1)))
            if family == "shared_pressure":
                for v in group:
                    if v not in blockers:
                        arcs.append((resident, 3*v+1))
            if previous is not None:
                arcs.append((3*previous+2, 3*rng.choice(group)))
            previous = rng.choice(group)
            start += width
    elif family in ("phase_ch", "phase_density"):
        owners = list(range(u))
        rng.shuffle(owners)
        for j in range(c):
            group = owners[j*h:(j+1)*h]
            clique(group)
        back = owners[c*h:]
        if family == "phase_ch":
            for a, b in zip(back, back[1:]):
                if rng.random() < .38:
                    arcs.append((3*a+2, 3*b))
        else:
            # p is incidence probability in fixed 4-owner background blocks.
            # A resident two-sided boundary is also present with Bernoulli(p).
            for j in range(0, len(back), 4):
                g = back[j:j+4]
                for a, b in itertools.combinations(g, 2):
                    if rng.random() < p:
                        arcs.extend(((3*a, 3*b+1), (3*b, 3*a+1)))
                if rng.random() < p:
                    a = rng.choice(g)
                    r = len(case["own"])
                    case["own"].append(-1)
                    arcs.extend(((3*a, r), (r, 3*a+1)))
    else:
        raise ValueError(family)
    return {k: (sorted(set(map(tuple, case[k]))) if k == "declared" else case[k])
            for k in ("own", "entries", "releases", "declared", "candidates")}


def seed_for(family, u, idx, c, h, p):
    return int(sha(canonical(["JOCO-W4-v1", family, u, idx, c, h, p]))[:8], 16) % 2147483647


