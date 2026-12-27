"""Deterministic mechanism families and byte-identified frozen E23 descriptions."""
from __future__ import annotations
import hashlib
import json
from random import Random

from usn_spatial_solver import Model, REFERENCE, prepare_model

SIZES = (10, 16, 24, 32, 40, 50)
FROZEN = REFERENCE / 'experiments/e23_causal_cost_probe/fixed_inputs.json'


def digest(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def block(i, w, h, stages):
    return dict(name=f'O{i}', width=w, height=h, entries=stages)


def e(i, phase=0):
    return (i, 'entry', phase)


def c(i):
    return (i, 'carry', 0)


def record(regime, model, **metadata):
    d = model.description()
    prepare_model(d)
    return dict(regime=regime, case_id=model.name, n=len(model.blocks),
                model_sha256=digest(d), metadata=metadata, model=d)


def shipyard(n, tight):
    # Resident 0 remains locked in the bay across staggered acknowledgement waves.
    # Object 1 opens the gate with its first entry and leaves after the final wave.
    waves = max(2, n//8)
    blocks = [block(0,2,3,1+2*waves), block(1,2,3,2)]
    edges = [(e(1), e(0,1)), (e(0,2*waves),e(1,1))]
    for j in range(1,2*waves):
        edges.append((e(0,j), e(0,j+1)))
    for i in range(2,n):
        wave = (i-2) % waves
        p,t = e(0,1+2*wave), e(0,2+2*wave)
        blocks.append(block(i,2+(i%3),2+(i%2),2))
        edges.extend([(e(i),e(i,1)), (p,e(i,1)), (e(i),t)])
    width = 7 if tight else 10
    m = Model(f'shipyard_n{n}_' + ('tight' if tight else 'roomy'), [(0,0,width,3)],
              blocks, edges, [(0,0)], [(0,0,0)])
    return record('R1',m,waves=waves,width=width,variant='tight' if tight else 'roomy')


def robot(n, tight):
    # Two occupied fixtures and two long coordination jobs. Successive transfers
    # share the same work envelope, but local unit inspections need no early output.
    blocks = [block(0,1,2,3),block(1,1,2,3),block(2,1,2,2),block(3,1,2,2)]
    edges = [(c(2),e(1,1))]
    for cell in range(2):
        g = 2+cell
        edges.extend([(e(g),e(cell,1)),(e(cell,1),e(cell,2)),(e(cell,2),e(g,1))])
    for i in range(4,n):
        cell = i % 2
        if i % 3 == 0:
            blocks.append(block(i,1,1,1))
            edges.append((e(cell,2),e(i)))
        else:
            blocks.append(block(i,2+(i%2),1+(i%2),2))
            edges.extend([(e(i),e(i,1)),(e(cell,1),e(i,1)),(e(i),e(cell,2))])
    w = 3 if tight else 5
    regions = [(0,0,w,2),(8,0,w,2)]
    m = Model(f'robot_n{n}_' + ('tight' if tight else 'roomy'),regions,blocks,
              edges,[(0,0),(1,0)],[(0,1,0),(1,9,0)])
    return record('R2',m,cells=2,bay_width=w,variant='tight' if tight else 'roomy')


def cycles(n, tight):
    # Within a k-way handoff all first entries precede every second entry.
    # Their distinct owners form a complete directed SCC, still an event DAG.
    shapes = [(2,1),(1,2),(3,2),(2,3),(3,1)]
    blocks = [block(i,w,h,2) for i,(w,h) in enumerate(shapes)]
    edges = [(e(i),e(j,1)) for group in ((0,1),(2,3,4)) for i in group for j in group]
    edges.extend((c(i),e(j)) for i in (0,1) for j in (2,3,4))
    for i in range(5,n):
        blocks.append(block(i, 1+i%3, 1+i%2, 1+(i%3==0)))
        parent = 2+(i%3) if i < 9 else i-4
        edges.append((c(parent),e(i)))
    w,h = (3,5) if tight else (5,3)
    m = Model(f'cycle_n{n}_{w}x{h}',[(0,0,w,h)],blocks,edges)
    return record('R3',m,core_scc_sizes=[2,3],width=w,height=h,variant=f'{w}x{h}')


def random_small(seed):
    rng = Random(seed)
    n = 2+seed%3
    blocks = [block(i,1+rng.randrange(2),1,1+rng.randrange(2)) for i in range(n)]
    regions = [(0,0,2+(seed%2),1)]
    if seed%3 == 0:
        regions.append((4,0,2,1))
    # Fix a planted topological word and sample only forward constraints.
    active = list(range(n))
    stages = [0]*n
    word = []
    while active:
        i = rng.choice(active)
        if stages[i] == blocks[i]['entries']:
            word.append(c(i)); active.remove(i)
        else:
            word.append(e(i,stages[i])); stages[i] += 1
    edges = [(a,b) for k,a in enumerate(word) for b in word[k+1:]
             if a[0] != b[0] and rng.random() < .30]
    m = Model(f'random_{seed}',regions,blocks,edges)
    state = m.initial
    # Use a reachable arbitrary partial state; some controls retain the empty prefix.
    for _ in range(seed % 5):
        choices = list(m.transitions(state))
        if not choices:
            break
        state, _ = rng.choice(choices)
    m.initial = state
    return record('audit',m,seed=seed,subtype='random')


def audit_cases():
    cases = [random_small(s) for s in range(7100,7132)]
    for k in (2,3):
        for width in (k-1,k):
            m = Model(f'audit_clique{k}_w{width}',[(0,0,width,1)],
                      [block(i,1,1,2) for i in range(k)],
                      [(e(i),e(j,1)) for i in range(k) for j in range(k)])
            cases.append(record('audit',m,subtype='scc',scc=k))
    # Complete non-normalizability: mutually overlapping required occupations,
    # without p< t on the singleton boundaries.
    m = Model('audit_no_singleton',[(0,0,2,1)],[block(0,1,1,2),block(1,1,1,2)],
              [(e(0),e(1,1)),(e(1),e(0,1))])
    cases.append(record('audit',m,subtype='noncontractible'))
    # Giant noncommensurate endpoints force the CP exact limb fallback; two
    # fixed occupied regions pin the free sliver on the right of the first.
    for feasible in (False,True):
        x = 2**84+7
        m = Model(f'audit_big_{int(feasible)}',[(-7,0,x,1),(2*x,0,1,1)],
                  [block(0,x-2,1,2), block(1,2 if feasible else 3,1,2),block(2,1,1,2)],
                  [(e(1),e(0,1)),(e(0,1),e(1,1)),(e(1),e(2,1))],
                  [(0,0),(2,0)],[(0,-7,0),(2,2*x,0)])
        cases.append(record('audit',m,subtype='large_coprime',expected='YES' if feasible else 'NO'))
    return cases


def pilot_cases():
    cases = [fn(n,tight) for fn in (shipyard,robot,cycles) for n in SIZES for tight in (False,True)]
    frozen = json.loads(FROZEN.read_text())
    assert len(frozen['rows']) == 96
    for row in frozen['rows']:
        d = row['model']
        if digest(d) != row['model_sha256']:
            raise AssertionError(row['case_id'])
        cases.append(dict(regime='R4',case_id=row['case_id'],n=len(d['blocks']),
                          model_sha256=row['model_sha256'],metadata=row['metadata'],model=d))
    return cases

