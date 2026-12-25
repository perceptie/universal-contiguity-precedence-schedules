"""Independently bound the optimum using a partition into disjoint matched paths and cycles."""
import json
from native import ROOT
from topology import graph_sets
def certificate(k):
    g=graph_sets(k);n=len(g);right=[-1]*n
    def aug(a,seen):
        for b in sorted(g[a]):
            if b in seen:continue
            seen.add(b)
            if right[b]<0 or aug(right[b],seen):right[b]=a;return True
        return False
    for a in range(n):aug(a,set())
    left=[-1]*n
    for b,a in enumerate(right):
        if a>=0:left[a]=b
    seen=set();parts=[]
    for a in [i for i in range(n) if right[i]<0]+list(range(n)):
        if a in seen:continue
        s=a;q=[]
        while s>=0 and s not in seen:seen.add(s);q.append(s);s=left[s]
        circle=s==a
        assert s==-1 or circle
        parts.append(dict(cycle=circle,nodes=q,ub=len(q)//2 if circle else (len(q)+1)//2))
    # A second pass verifies the entire upper-bound certificate without the matching.
    assert sorted(i for p in parts for i in p['nodes'])==list(range(n))
    for p in parts:
        q=p['nodes'];assert all(b in g[a] for a,b in zip(q,q[1:]))
        assert not p['cycle'] or q[0] in g[q[-1]]
    bound=sum(p['ub'] for p in parts)
    return dict(input=k['input'],core_upper=bound,original_upper=k['internal_offset']+k['projected_pairs']+bound,
                partition=parts)
def main():
    k=json.loads((ROOT/'results'/'topology.json').read_text())
    rows=[certificate(g) for g in k]
    (ROOT/'results'/'upper_certificates.json').write_text(json.dumps(rows))
    return rows
if __name__=='__main__':main()

