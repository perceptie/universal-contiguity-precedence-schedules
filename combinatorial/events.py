"""Deterministic Probe 1 three-level raw events and size-matched unary controls."""
import gzip, hashlib, json, random
from pathlib import Path
from probe1 import System, build, sat_system, LOW, HIGH
ROOT=Path(__file__).resolve().parent
def formula(v,ratio,rep=0):
    m=int(v*ratio+.5);seed=314159+100003*v+71*int(100*ratio)+10000019*rep
    rng=random.Random(seed);seen=set();rows=[]
    while len(rows)<m:
        c=tuple(i*(1 if rng.randrange(2) else -1) for i in sorted(rng.sample(range(1,v+1),3)))
        if c not in seen:rows.append(c);seen.add(c)
    return rows,seed
def instance(v,rows,kind):
    base=sat_system(v,rows,1);groups=base.groups[1:-1]
    rules=list(base.rules)
    if kind=='signed-stress':
        # One fourth of clause heads require the complement of their first support.
        for j,clause in enumerate(rows):
            if j%4==0:
                first=min(clause,key=abs)
                rules.append(('lit'+str(-first),'H'+str(j),HIGH))
    if 'gated' in kind:rules += [('root',g[0],HIGH) for g in groups[1:]]
    if 'unary' in kind:
        rules=[(LOW,b,c) if a!=LOW and c!=HIGH else (a,b,c) for a,b,c in rules]
    s=System(groups,rules)
    own,names,rel,arcs,finished=build(s)
    live=[i for i in range(len(own)) if i not in finished]
    new={i:k for k,i in enumerate(live)};ids={x:i for i,x in enumerate(s.eligible)}
    owners=[ids.get(own[i],-1) for i in live];releases=[new[rel[x]] for x in s.eligible]
    entries=[[] for _ in ids]
    for i,owner in enumerate(owners):
        if owner>=0 and i!=releases[owner]:entries[owner].append(i)
    raw=dict(candidates=list(range(len(ids))),own=owners,entries=entries,releases=releases,
             declared=sorted((new[i],new[j]) for i,j in arcs if i in new and j in new))
    # This second representation is used only for the explicitly labelled search-only track.
    clauses=sorted({(ids[b1],ids.get(a,-1),ids.get(c,-1)) for a,b,c in rules
                    for b1 in s.groups[s.rank[b]]})
    clauses=[(b,c,-1) if a<0 else (b,a,c) for b,a,c in clauses]
    pairs=[(ids[g[0]],ids[g[1]]) for g in groups if len(g)==2]
    return raw,dict(clauses=clauses,pairs=pairs,root=ids['root'],u=len(ids),
                    names=list(ids),rank_groups=[[ids[o] for o in g] for g in groups])
def digest(raw):
    return hashlib.sha256(json.dumps(raw,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def sat_oracle(f):
    def dfs(cs):
        while cs:
            if any(not c for c in cs):return False
            unit=next((c[0] for c in cs if len(c)==1),None)
            if unit is None:break
            cs=[tuple(l for l in c if l!=-unit) for c in cs if unit not in c]
        if not cs:return True
        k=min(cs,key=len)[0]
        return dfs(cs+[(k,)]) or dfs(cs+[(-k,)])
    return dfs(list(f))

