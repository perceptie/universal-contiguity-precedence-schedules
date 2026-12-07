import collections, gzip, json, subprocess
from pathlib import Path
from native import ROOT,core
def graph_sets(k):
    g=[set() for _ in range(k['n'])]
    for a,b in k['edges']:g[a].add(b);g[b].add(a)
    return g
def components(g):
    live=set(range(len(g)));sizes=[]
    while live:
        q=[live.pop()]
        for v in q:
            children=live&g[v];live-=children;q.extend(children)
        sizes.append(len(q))
    return sorted(sizes,reverse=True)
def girth(g):
    best=len(g)+1
    for r in range(len(g)):
        q=[r];d={r:0};parent={r:-1}
        for v in q:
            if 2*d[v]+1>=best+1:continue
            for w in g[v]:
                if w not in d:d[w]=d[v]+1;parent[w]=v;q.append(w)
                elif w!=parent[v]:best=min(best,d[v]+d[w]+1)
    return best if best<=len(g) else None
def treewidth_ub(g):
    graph={v:set(ns) for v,ns in enumerate(g)};width=0
    while graph:
        v=min(graph,key=lambda w:(len(graph[w]),w));ns=graph.pop(v);width=max(width,len(ns))
        for a in ns:graph[a].discard(v);graph[a].update(ns-{a})
    return width
def diagnose(k):
    g=graph_sets(k);data='%d %d\n'%(len(g),len(k['edges']))+''.join('%d %d\n'%tuple(e) for e in k['edges'])
    cuts=[]
    for line in subprocess.check_output([str(ROOT/'separators')],input=data,text=True).splitlines():
        left,right=line.split(':');ids=list(map(int,left.split()))[1:]
        cuts.append(dict(cut=ids,components=list(map(int,right.split()))))
    return dict(**k,degree=dict(collections.Counter(map(len,g))),components=components(g),
                mean_degree=2*len(k['edges'])/len(g),girth=girth(g),tw_upper=treewidth_ub(g),cuts=cuts)
def main():
    rows=[]
    for path in sorted((ROOT/'inputs').glob('*.gz')):
        if '-1000-' in path.name:continue
        raw=json.loads(gzip.decompress(path.read_bytes()))['raw']
        rows.append(dict(input=path.name,**diagnose(core(raw))))
    (ROOT/'results'/'topology.json').write_text(json.dumps(rows))
if __name__=='__main__':main()

