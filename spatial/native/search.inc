Ids shortest_cycle(const Graph& adj,const Mask& s) {
    int n=int(s.size());
    for(int v=0;v<n;++v) if(s[v]) for(int w:adj[v]) if(w>v && s[w] &&
        std::binary_search(adj[w].begin(),adj[w].end(),v)) return {v,w};
    SCC sc(adj,s);
    Ids best;
    for(auto& group:sc.groups) if(group.size()>2) for(int root:group) {
        Ids prev(n,-1),dist(n,-1),q{root};dist[root]=0;
        for(size_t k=0;k<q.size();++k) {
            int v=q[k];
            if(!best.empty() && dist[v]+1>=int(best.size())) continue;
            for(int w:adj[v]) if(sc.id[w]==sc.id[root]) {
                if(w==root) {
                    best.clear();
                    for(int x=v;x>=0;x=prev[x]) best.push_back(x);
                    std::reverse(best.begin(),best.end());
                    if(best.size()==3) return best;
                    break;
                }
                if(dist[w]<0) {prev[w]=v;dist[w]=dist[v]+1;q.push_back(w);}
            }
        }
    }
    return best;
}

// Each successful principal probe grows {v} using globally valid unary
// certificates. Its final window is contained in any model keeping v.
// By union closure these witnesses certify the entire unary representation.
bool principal_basis(Model& m,const Mask& viable,std::vector<Rule>& basis,bool condensed) {
    std::set<Rule> rules;
    for(int v=0;v<m.u;++v) if(viable[v]) {
        Mask pool(m.u); pool[v]=1;
        for(;;) {
            ++m.st.principal_probes;
            auto cuts=m.violations(pool,true,condensed);
            if(cuts.empty()) break;
            int a=std::get<1>(cuts.front());
            if(a<0 || std::get<2>(cuts.front())>=0) return false;
            rules.insert(cuts.front());
            pool[a]=1;
        }
    }
    basis.assign(rules.begin(),rules.end());
    return true;
}

struct Dinic {
    struct Arc {int to,back;Cost cap;};
    std::vector<std::vector<Arc>> arcs;
    Ids level,cursor;
    explicit Dinic(int n):arcs(n),level(n),cursor(n) {}
    void edge(int a,int b,Cost cap) {
        int i=int(arcs[a].size()),j=int(arcs[b].size());
        arcs[a].push_back({b,j,cap}); arcs[b].push_back({a,i,0});
    }
    bool levels(int s,int t) {
        std::fill(level.begin(),level.end(),-1);
        Ids q{s}; level[s]=0;
        for(size_t k=0;k<q.size();++k) for(auto& e:arcs[q[k]])
            if(e.cap && level[e.to]<0) {level[e.to]=level[q[k]]+1;q.push_back(e.to);}
        return level[t]>=0;
    }
    Cost push(int v,int t,Cost cap) {
        if(v==t) return cap;
        for(int& i=cursor[v];i<int(arcs[v].size());++i) {
            auto& e=arcs[v][i];
            if(!e.cap || level[e.to]!=level[v]+1) continue;
            Cost f=push(e.to,t,std::min(cap,e.cap));
            if(f) {e.cap-=f;arcs[e.to][e.back].cap+=f;return f;}
        }
        return 0;
    }
    Cost flow(Model& m,int s,int t) {
        Cost total=0;
        while(levels(s,t)) {
            m.check_time();
            std::fill(cursor.begin(),cursor.end(),0);
            while(Cost f=push(s,t,std::numeric_limits<Cost>::max())) total+=f;
        }
        return total; // level>=0 is the source side of the final residual cut.
    }
};
struct Decisions {
    Bits excluded,kept;
    explicit Decisions(int n):excluded(n),kept(n) {}
    bool free(int v) const {return !excluded.has(v) && !kept.has(v);}
};
struct Problem {
    std::vector<Cost> w;
    Graph conflict,cover;
    std::vector<Rule> rules;
    bool unary;
    explicit Problem(int n,bool certified):w(n),conflict(n),cover(n),unary(certified) {}
    int size() const {return int(w.size());}
    void pair(int a,int b) {conflict[a].push_back(b);conflict[b].push_back(a);}
    Cost value(const Mask& s) const {
        Cost x=0;for(int i=0;i<size();++i) if(s[i]) x+=w[i];return x;
    }
};
Problem make_problem(Model& m,const Mask& viable,const Cost* weight,bool probe,bool condense) {
    struct BasisTimer {
        double& total;
        std::chrono::steady_clock::time_point start=std::chrono::steady_clock::now();
        ~BasisTimer(){total+=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();}
    } timer{m.basis_seconds};
    std::vector<Rule> rules;
    bool unary=probe && principal_basis(m,viable,rules,condense);
    if(!unary) {++m.st.full_basis;m.compile();rules=m.rules;unary=m.st.unary_exact;}
    m.st.unary_exact=unary;
    Problem p(m.u,unary);
    std::copy(weight,weight+m.u,p.w.begin());
    p.conflict=m.conflict;
    p.cover=m.adj;
    p.rules=std::move(rules);
    return p;
}
struct Cut {Cost twice;Ids label;};
Cut nt_cut(Model& m,const Problem& p,const Decisions& d) {
    ++m.st.flows;
    Ids id(p.size(),-1); int n=0;Cost total=0;
    for(int i=0;i<p.size();++i) if(d.free(i)) {id[i]=n++;total+=p.w[i];}
    const int s=2*n,t=s+1;
    Dinic g(t+1);
    const Cost inf=total+1; // placing all vertices on the source side costs total.
    for(int i=0;i<p.size();++i) if(d.free(i)) {
        int k=id[i];g.edge(k,t,p.w[i]);g.edge(s,k+n,p.w[i]);
        for(int j:p.conflict[i]) if(d.free(j)) g.edge(k+n,id[j],inf);
    }
    for(auto [b,a,c]:p.rules) if(a>=0 && b>=0 && d.free(b)) {
        // Conditioned binary rules with one missing body become valid unary rows.
        if(c>=0 && d.excluded.has(a)) std::swap(a,c);
        if(d.free(a) && (c<0 || d.excluded.has(c))) {
            g.edge(id[a],id[b],inf);g.edge(id[b]+n,id[a]+n,inf);
        }
    }
    Cut cut{g.flow(m,s,t),Ids(p.size(),-1)};
    for(int i=0;i<p.size();++i) if(d.free(i))
        cut.label[i]=int(g.level[id[i]]>=0)+int(g.level[id[i]+n]<0);
    return cut;
}
// Rules use selected variables: b => a or c. Empty bodies forbid b.
bool propagate(Model& m,const Problem& p,Decisions& d) {
    bool changed=true;
    while(changed) {
        changed=false;
        auto put=[&](int v,bool keep) {
            Bits& target=keep?d.kept:d.excluded;
            if(!target.has(v)) {target.put(v);changed=true;if(keep) ++m.st.keep_forced;}
            return !(keep?d.excluded:d.kept).has(v);
        };
        for(int v=0;v<p.size();++v) if(d.kept.has(v)) {
            if(d.excluded.has(v)) return false;
            for(int w:p.conflict[v]) {
                if(d.free(w)) ++m.st.conflict_forced;
                if(!put(w,false)) return false;
            }
        }
        for(auto [b,a,c]:p.rules) if(b<0 || !d.excluded.has(b)) {
            bool ax=a<0 || d.excluded.has(a),cx=c<0 || d.excluded.has(c);
            if(ax && cx) {if(b<0 || !put(b,false)) return false;}
            else if(b<0 || d.kept.has(b)) {
                if(ax && !put(c,true)) return false;
                if(cx && !put(a,true)) return false;
            }
        }
    }
    return true;
}
// Greedily partition the possible vertices into conflict cliques. Each clique
// contributes at most its heaviest vertex. The candidate need not be a window.
std::pair<Cost,Mask> clique_bound(const Problem& p,const Decisions& d) {
    Mask used(p.size()),candidate(p.size()); Cost upper=0;
    for(int i=0;i<p.size();++i) {
        if(d.excluded.has(i) || used[i]) continue;
        Ids group{i}; used[i]=1; int top=i;
        for(int j:p.conflict[i]) if(j>i && !used[j] && !d.excluded.has(j)) {
            const auto& row=p.conflict[j];
            if(std::all_of(group.begin()+1,group.end(),[&](int v){
                return std::binary_search(row.begin(),row.end(),v);})) {
                group.push_back(j);used[j]=1;if(p.w[j]>p.w[top]) top=j;
            }
        }
        upper+=p.w[top];candidate[top]=1;
    }
    return {upper,std::move(candidate)};
}
bool satisfies(const Problem& p,const Mask& pick) {
    for(auto [b,a,c]:p.rules)
        if((b<0 || pick[b]) && (a<0 || !pick[a]) && (c<0 || !pick[c])) return false;
    for(int i=0;i<p.size();++i) if(pick[i]) for(int j:p.conflict[i]) if(pick[j]) return false;
    return true;
}
int flow_approx(Model& m,const Cost* w,unsigned char* out,Cost& twice_lb) {
    m.build_conflicts();
    Mask viable(m.u,1);m.select(viable);
    Problem p=make_problem(m,viable,w,true,true);
    if(!p.unary) return 1;
    Decisions d(m.u);
    for(int i=0;i<m.u;++i) if(!viable[i]) d.excluded.put(i);
    auto cut=nt_cut(m,p,d);twice_lb=cut.twice;
    for(int i=0;i<m.u;++i) {
        out[i]=viable[i] ? static_cast<unsigned char>(cut.label[i]) : 2;
        if(!viable[i]) twice_lb+=2*w[i];
    }
    return 0;
}

struct UnionFind {
    Ids parent;
    explicit UnionFind(int n):parent(n) {for(int i=0;i<n;++i) parent[i]=i;}
    int root(int v) {while(v!=parent[v]) {parent[v]=parent[parent[v]];v=parent[v];}return v;}
    void join(int a,int b) {int x=root(a),y=root(b);if(x!=y) parent[x]=y;}
};
// Return just the active clause after conditioning. -1 as head means true,
// which preserves the two free alternatives of a previously kept head.
bool residual(Rule rule,const Decisions& d,Rule& out) {
    auto [b,a,c]=rule;
    if((b>=0 && d.excluded.has(b)) || (a>=0 && d.kept.has(a)) ||
       (c>=0 && d.kept.has(c))) return false;
    if(b>=0 && d.kept.has(b)) b=-1;
    if(a>=0 && d.excluded.has(a)) a=-1;
    if(c>=0 && d.excluded.has(c)) c=-1;
    if(a<0) std::swap(a,c);
    out={b,a,c};return true;
}
Graph independent_blocks(const Problem& p,const Decisions& d) {
    UnionFind uf(p.size());
    for(int v=0;v<p.size();++v) if(d.free(v)) {
        for(int w:p.conflict[v]) if(d.free(w)) uf.join(v,w);
        for(int w:p.cover[v]) if(d.free(w)) uf.join(v,w);
    }
    Rule r;
    for(auto rule:p.rules) if(residual(rule,d,r)) {
        auto [b,a,c]=r;
        if(b>=0 && a>=0) uf.join(b,a);
        if(a>=0 && c>=0) uf.join(a,c);
    }
    Graph blocks;Ids id(p.size(),-1);
    for(int v=0;v<p.size();++v) if(d.free(v)) {
        int k=uf.root(v);
        if(id[k]<0) {id[k]=int(blocks.size());blocks.emplace_back();}
        blocks[id[k]].push_back(v);
    }
    return blocks;
}
Problem restrict_problem(const Problem& p,const Decisions& d,const Ids& vertices) {
    Problem q(int(vertices.size()),p.unary);Ids id(p.size(),-1);
    for(int i=0;i<q.size();++i) {id[vertices[i]]=i;q.w[i]=p.w[vertices[i]];}
    for(int i=0;i<q.size();++i) {
        int v=vertices[i];
        for(int w:p.conflict[v]) if(id[w]>=0) q.conflict[i].push_back(id[w]);
        for(int w:p.cover[v]) if(id[w]>=0) q.cover[i].push_back(id[w]);
    }
    Rule r;
    for(auto rule:p.rules) if(residual(rule,d,r)) {
        auto [b,a,c]=r;
        int witness=a>=0?a:b;
        if(witness>=0 && id[witness]>=0)
            q.rules.emplace_back(b<0?-1:id[b],a<0?-1:id[a],c<0?-1:id[c]);
    }
    return q;
}
struct PairLift {int a,b,needs_a,needs_b;};
// Private equal-weight endpoints that only serve as positive prerequisites
// can always contribute one endpoint. Eliminate both and connect the two
// consumers: choosing both consumers would require conflicting endpoints.
// Inspect the actual rows and edges, independent of instance names or metadata.
std::vector<PairLift> private_pairs(const Problem& p,const Decisions& d) {
    if(!p.unary) return {};
    Ids consumer(p.size(),-1);Mask head(p.size());
    for(auto rule:p.rules) {
        Rule r;
        if(!residual(rule,d,r)) continue;
        auto [b,a,c]=r;
        if(b<0 || a<0 || c>=0) return {};
        head[b]=1;
        if(consumer[a]==-1) consumer[a]=b;
        else if(consumer[a]!=b) consumer[a]=-2;
    }
    Ids mate(p.size(),-1);
    for(int v=0;v<p.size();++v) if(d.free(v) && !head[v] && consumer[v]!=-2)
        for(int w:p.conflict[v]) if(d.free(w)) {
            if(mate[v]>=0) {mate[v]=-1;break;}
            mate[v]=w;
        }
    std::vector<PairLift> pairs;
    for(int v=0;v<p.size();++v) if(mate[v]>v && mate[mate[v]]==v && p.w[v]==p.w[mate[v]])
        pairs.push_back({v,mate[v],consumer[v],consumer[mate[v]]});
    return pairs;
}
struct Result {Cost score=-1;Mask chosen;};
#include "dependency.inc"
#include "pure_mis.inc"
struct Reduce {
    Model& m;bool nt,dynamic,bidir,packing,structural;
    int depth=0,last_nt=0;
#include "mixed_reduce.inc"
    void improve(Result& best,Cost value,Mask selected) {
        if(value>best.score) best={value,std::move(selected)};
    }
    bool project(const Problem& p,const Decisions& d,Result& best) {
        auto pairs=private_pairs(p,d);
        if(pairs.empty()) return false;
        m.st.projected_pairs+=pairs.size();
        Mask removed(p.size()),chosen(p.size());
        for(auto e:pairs) {removed[e.a]=removed[e.b]=1;}
        Ids vertices,id(p.size(),-1);
        for(int i=0;i<p.size();++i) {
            chosen[i]=d.kept.has(i);
            if(d.free(i) && !removed[i]) {id[i]=int(vertices.size());vertices.push_back(i);}
        }
        Problem q(int(vertices.size()),true);
        for(int i=0;i<q.size();++i) {
            int v=vertices[i];q.w[i]=p.w[v];
            for(int w:p.conflict[v]) if(id[w]>=0) q.conflict[i].push_back(id[w]);
            for(int w:p.cover[v]) if(id[w]>=0) q.cover[i].push_back(id[w]);
        }
        Rule r;
        for(auto rule:p.rules) if(residual(rule,d,r)) {
            auto [b,a,c]=r;
            if(b<0 || a<0 || c>=0) throw std::logic_error("unexpected unary residual");
            if(!removed[a]) q.rules.emplace_back(id[b],id[a],-1);
        }
        for(auto e:pairs) if(e.needs_a>=0 && e.needs_b>=0) {
            int a=id[e.needs_a],b=id[e.needs_b];
            if(a==b) q.rules.emplace_back(a,-1,-1);
            else q.pair(a,b);
        }
        for(auto& row:q.conflict) unique(row);
        Result part; explore(q,Decisions(q.size()),part);
        if(part.score>=0) {
            for(size_t i=0;i<vertices.size();++i) chosen[vertices[i]]=part.chosen[i];
            for(auto e:pairs) chosen[(e.needs_b>=0 && chosen[e.needs_b])?e.b:e.a]=1;
            const Cost score=p.value(chosen);improve(best,score,std::move(chosen));
        }
        return true;
    }
    bool reduce_independent(const Problem& p,Decisions d,Result& best) {
        Mask involved(p.size());
        for(auto r:p.rules){Rule s;if(residual(r,d,s)){auto [h,x,y]=s;
            if(h>=0)involved[h]=1;
            if(x>=0)involved[x]=1;
            if(y>=0)involved[y]=1;}}
        int pivot=-1,a=-1,b=-1; bool changed=false;
        for(int v=0;v<p.size();++v) if(d.free(v)) {
            Ids neighbors;
            for(int w:p.conflict[v]) if(d.free(w)) neighbors.push_back(w);
            if(neighbors.size()>2 || involved[v] || std::any_of(neighbors.begin(),neighbors.end(),[&](int x){return involved[x];}))continue;
            bool adjacent=neighbors.size()==2 && std::binary_search(p.conflict[neighbors[0]].begin(),
                p.conflict[neighbors[0]].end(),neighbors[1]);
            if((neighbors.size()<2 || adjacent) &&
               std::all_of(neighbors.begin(),neighbors.end(),[&](int w){return p.w[v]>=p.w[w];})) {
                // At most one neighbor can be chosen; replace it by v at no loss.
                d.kept.put(v);
                for(int w:neighbors) d.excluded.put(w);
                changed=true;
            } else if(!(reduction_mask&NoFold) && neighbors.size()==2 && !adjacent && p.w[v]==p.w[neighbors[0]] &&
                      p.w[v]==p.w[neighbors[1]] && pivot<0) {
                pivot=v;a=neighbors[0];b=neighbors[1];
            }
        }
        if(changed) {explore(p,std::move(d),best);return true;}
        if(pivot<0) return false;
        // For two nonadjacent equal-weight neighbors, an optimum picks either
        // the center alone or both neighbors. A folded vertex represents the latter.
        Ids original,id(p.size(),-1);
        for(int v=0;v<p.size();++v) if(d.free(v) && v!=a && v!=b && v!=pivot) {
            id[v]=int(original.size());original.push_back(v);
        }
        int z=int(original.size());Problem q(z+1,true);q.w[z]=p.w[pivot];
        id[a]=id[b]=id[pivot]=z;
        for(int v=0;v<p.size();++v) if(d.free(v)) {
            if(id[v]!=z) q.w[id[v]]=p.w[v];
            for(int w:p.conflict[v]) if(v<w && d.free(w) && id[v]!=id[w]) q.pair(id[v],id[w]);
            for(int w:p.cover[v]) if(d.free(w) && id[v]!=id[w]) q.cover[id[v]].push_back(id[w]);
        }
        for(auto& row:q.conflict) unique(row);
        for(auto r:p.rules){Rule s;if(residual(r,d,s)){auto [h,x,y]=s;
            q.rules.emplace_back(h<0?-1:id[h],x<0?-1:id[x],y<0?-1:id[y]);}}
        q.unary=p.unary;
        ++next_count[6];
        Result part;explore(q,Decisions(q.size()),part);if(part.score<0)return true;
        Mask chosen(p.size());
        for(int v=0;v<p.size();++v) chosen[v]=d.kept.has(v);
        for(int i=0;i<z;++i) chosen[original[i]]=part.chosen[i];
        if(part.chosen[z]) chosen[a]=chosen[b]=1;else chosen[pivot]=1;
        Cost score=p.value(chosen);improve(best,score,std::move(chosen));return true;
    }
    void explore(const Problem& p,Decisions d,Result& best) {
        ++m.st.nodes;m.check_time();
        struct Scope {int& x;int old;~Scope(){x=old;}} gd{depth,depth},gn{last_nt,last_nt};
        ++depth;
        if(!propagate(m,p,d)) return;
        if(structural && !p.rules.empty() && p.unary && project(p,d,best)) return;
        if(!(reduction_mask&NoPure) && structural && p.rules.empty() && p.size() && std::all_of(p.w.begin(),p.w.end(),[&](Cost w){return w==p.w[0];})){
            Ids ids;
            for(int i=0;i<p.size();++i)if(d.free(i))ids.push_back(i);
            Problem sub=restrict_problem(p,d,ids);
            PureMIS solver(m,sub.conflict);solver.visit(0,0);
            Mask chosen(p.size());for(int i=0;i<p.size();++i)chosen[i]=d.kept.has(i);
            for(size_t i=0;i<ids.size();++i)chosen[ids[i]]=solver.best[i];
            Cost score=p.value(chosen);improve(best,score,std::move(chosen));return;
        }
        if(structural && !p.rules.empty() && mixed_reduce(p,d,best))return;
        for(;;) {
            Cost possible=0;
            for(int v=0;v<p.size();++v) if(!d.excluded.has(v)) possible+=p.w[v];
            if(possible<=best.score) return;
            auto [upper,pick]=clique_bound(p,d);
            // The candidate picks a representative per clique. Its independent
            // feasibility (including all other conflict edges) is checked.
            if(satisfies(p,pick)) {
                improve(best,upper,std::move(pick));
                if(packing || upper==possible) return;
            }
            if(packing && upper<=best.score) {++m.st.clique_prunes;return;}
            int live=0;for(int i=0;i<p.size();++i)live+=d.free(i);
            if(!nt || (!(reduction_mask&NoGate) && last_nt && (depth%6!=1 || live*3>last_nt*2))){++next_count[7];break;}
            last_nt=live;
            auto cut=nt_cut(m,p,d);
            if(possible-(cut.twice+1)/2<=best.score) {++m.st.nt_prunes;return;}
            if(!p.unary) break;
            bool fixed=false;
            Mask rounded(p.size());
            for(int v=0;v<p.size();++v) {
                rounded[v]=d.kept.has(v) || cut.label[v]==0;
                if(cut.label[v]==0) {d.kept.put(v);fixed=true;++m.st.nt_kept;}
                if(cut.label[v]==2) {d.excluded.put(v);fixed=true;++m.st.nt_excluded;}
            }
            Cost rounded_score=p.value(rounded);
            improve(best,rounded_score,std::move(rounded));
            if(!fixed) break;
            if(!propagate(m,p,d)) throw std::logic_error("infeasible persistence labels");
        }
        if(dynamic) {
            auto blocks=independent_blocks(p,d);
            if(blocks.size()>1) {
                ++m.st.dynamic_splits;m.st.dynamic_blocks+=blocks.size();
                Mask chosen(p.size());
                for(int i=0;i<p.size();++i) chosen[i]=d.kept.has(i);
                for(const auto& block:blocks) {
                    auto q=restrict_problem(p,d,block);Result part;
                    explore(q,Decisions(q.size()),part);if(part.score<0) return;
                    for(size_t i=0;i<block.size();++i) chosen[block[i]]=part.chosen[i];
                }
                Cost score=p.value(chosen);improve(best,score,std::move(chosen));return;
            }
        }
        if(structural && p.unary && project(p,d,best)) return;
        if(structural && reduce_independent(p,d,best)) return;
        Ids degree(p.size()),influence(p.size());
        for(auto [b,a,c]:p.rules) if(b>=0 && d.free(b)) {
            if(a>=0 && d.free(a)) {++influence[b];++influence[a];}
            if(c>=0 && d.free(c)) {++influence[b];++influence[c];}
        }
        int point=-1,priority=-1;
        for(int v=0;v<p.size();++v) if(d.free(v)) {
            for(int w:p.conflict[v]) degree[v]+=d.free(w);
            int rank=2*degree[v]+3*influence[v];
            if(rank>priority) {priority=rank;point=v;}
        }
        Mask all(p.size());
        for(int i=0;i<p.size();++i) all[i]=!d.excluded.has(i);
        if(satisfies(p,all)) {Cost score=p.value(all);improve(best,score,std::move(all));return;}
        if(point<0) return;
        if(bidir) {
            Decisions keep=d; keep.kept.put(point);++m.st.branches;explore(p,std::move(keep),best);
            d.excluded.put(point);++m.st.branches;explore(p,std::move(d),best);
        } else {
            // Propagation closed all windows on the maximal possible pool.
            // Any remaining conflict requires excluding at least one endpoint.
            for(int a=0;a<p.size();++a) if(d.free(a)) for(int b:p.conflict[a]) if(d.free(b)) {
                Decisions left=d;left.excluded.put(a);++m.st.branches;explore(p,std::move(left),best);
                d.excluded.put(b);++m.st.branches;explore(p,std::move(d),best);return;
            }
            throw std::logic_error("closed pool has neither a model nor a conflict");
        }
    }
};
struct Search {
    Model& m;
    std::vector<Cost> weight;
    bool lazy,bound,multi,condense,core,bidir,nt,dynamic,structural;
    std::set<Rule> known;
    std::vector<std::vector<std::pair<int,int>>> watch; // missing key -> (other,head)
    Cost best=-1;
    Mask winner;
    Search(Model& m,const Cost* weights,int flags):m(m),weight(weights,weights+m.u),
        lazy(flags&1),bound(flags&2),multi(flags&4),condense(flags&8),core(flags&16),
        bidir(flags&32),nt(flags&64),dynamic(flags&128),structural(flags&256),watch(m.u) {}
    Cost value(const Mask& s) const {
        Cost total=0; for(int i=0;i<m.u;++i) if(s[i]) total+=weight[i]; return total;
    }
    void learn(const std::vector<Rule>& log) {
        if(!lazy) return;
        for(auto rule:log) if(known.insert(rule).second) {
            ++m.st.learned;
            auto [b,a,c]=rule;
            // Units learned at the root are absent in all descendants. A newly
            // learned unit cannot have had its head present in a window parent.
            if(a>=0) watch[a].emplace_back(c,b);
            if(c>=0) watch[c].emplace_back(a,b);
        }
    }
    bool close(Mask& s,Ids changed,Cost cutoff=-1) {
        if(lazy) for(size_t k=0;k<changed.size();++k)
            for(auto [other,b]:watch[changed[k]]) if(s[b] && (other<0 || !s[other])) {
                s[b]=0;changed.push_back(b);++m.st.propagated;
            }
        if(cutoff>=0 && value(s)<=cutoff) return false;
        std::vector<Rule> log;
        m.select(s,!multi,condense,lazy ? &log : nullptr);learn(log);
        return true;
    }
    void accept(const Mask& s,Cost score) {
        if(score>best) {best=score;winner=s;}
    }
    void enumerate(const Mask& s,const Graph& cyclic,bool pairs) {
        ++m.st.core_switches;
        Ids vertices;
        for(auto& g:cyclic) vertices.insert(vertices.end(),g.begin(),g.end());
        int n=int(vertices.size());
        std::vector<Word> in(n);
        for(int j=0;j<n;++j) for(int i=0;i<n;++i)
            if(std::binary_search(m.adj[vertices[i]].begin(),m.adj[vertices[i]].end(),vertices[j]))
                in[j] |= Word(1)<<i;
        int dimensions=pairs ? int(cyclic.size()) : n;
        Cost full=value(s);
        for(Word choice=0;choice<(Word(1)<<dimensions);++choice) {
            if((choice&255)==0) m.check_time();
            ++m.st.core_masks;
            Word keep=0;
            if(pairs) for(int k=0;k<dimensions;++k) keep |= Word(1)<<(2*k+((choice>>k)&1));
            else keep=((Word(1)<<n)-1)^choice;
            Cost upper=full;
            Ids del;
            for(int k=0;k<n;++k) if(!(keep & (Word(1)<<k))) {
                upper-=weight[vertices[k]];del.push_back(vertices[k]);
            }
            if(upper<=best) continue;
            Word rem=keep;
            if(!pairs) while(rem) {
                Word ready=0;
                for(Word t=rem;t;t &= t-1) {
                    int k=std::countr_zero(t); if(!(in[k]&rem)) ready |= Word(1)<<k;
                }
                if(!ready) break;
                rem &= ~ready;
            }
            if(!pairs && rem) continue;
            Mask pool=s;
            for(int v:del) pool[v]=0;
            if(close(pool,std::move(del),best)) accept(pool,value(pool));
        }
    }
    void explore(const Mask& s) {
        ++m.st.nodes;
        Cost score=value(s);
        if(score<=best) return;
        Ids cycle=shortest_cycle(m.adj,s);
        if(cycle.empty()) {accept(s,score);return;}
        if(bound) {
            Mask unpacked=s;
            Cost upper=score;
            for(Ids c=cycle;!c.empty();c=shortest_cycle(m.adj,unpacked)) {
                Cost cheapest=std::numeric_limits<Cost>::max();
                for(int v:c) {cheapest=std::min(cheapest,weight[v]);unpacked[v]=0;}
                upper-=cheapest;
                if(upper<=best) {++m.st.bound_prunes;return;}
            }
        }
        if(core) {
            SCC sc(m.adj,s); Graph cyclic;int k=0;bool pairs=true;
            for(auto& g:sc.groups) if(g.size()>1) {
                k+=int(g.size());pairs &= g.size()==2;cyclic.push_back(std::move(g));
            }
            if(k<=16 || (pairs && cyclic.size()<=16)) {enumerate(s,cyclic,pairs);return;}
        }
        std::vector<std::pair<Cost,Mask>> children;
        for(int v:cycle) if(score-weight[v]>best) {
            Mask child=s;child[v]=0;
            if(!close(child,{v},best)) continue;
            Cost left=value(child);
            if(left>best) children.emplace_back(left,std::move(child));
        }
        std::stable_sort(children.begin(),children.end(),[](auto& a,auto& b){return a.first>b.first;});
        for(auto& [upper,child]:children) if(upper>best) {++m.st.branches;explore(child);}
    }
    Mask solve() {
        Mask viable(m.u,1);close(viable,{});
        if(bidir || nt || dynamic || structural) {
            m.build_conflicts();
            // Test a cheap certificate before compiling: any partition into
            // disjoint cliques bounds all feasible selections, on mixed windows too.
            Problem relaxation(m.u,false);relaxation.w=weight;relaxation.conflict=m.conflict;
            Decisions d(m.u);
            int active_ends=0;
            for(int i=0;i<m.u;++i) {
                if(!viable[i]) d.excluded.put(i);
                else if(std::any_of(m.conflict[i].begin(),m.conflict[i].end(),
                                    [&](int j){return viable[j];})) ++active_ends;
            }
            if(active_ends==0) return viable;
            if(bound) {
                auto [upper,choice]=clique_bound(relaxation,d);
                m.select(choice,!multi,condense);
                if(value(choice)==upper && satisfies(relaxation,choice)) {
                    ++m.st.clique_prunes;return choice;
                }
            }
            // One conflict has exactly two exclusions. Selection closes each
            // endpoint without enumerating a binary rule basis for the whole pool.
            if(core && active_ends==2) {
                ++m.st.core_switches;
                for(int x=0;x<m.u;++x) if(viable[x] &&
                    std::any_of(m.conflict[x].begin(),m.conflict[x].end(),[&](int j){return viable[j];})) {
                    Mask branch=viable;branch[x]=0;close(branch,{x});++m.st.core_masks;
                    accept(branch,value(branch));
                }
                return winner;
            }
            auto p=make_problem(m,viable,weight.data(),lazy,condense);
            if(!(reduction_mask&NoStrength))strengthen(p,d);
            Reduce search{m,nt,dynamic,bidir,bound,structural};Result optimum;
            search.explore(p,d,optimum);
            if(optimum.score<0) throw std::logic_error("missing feasible solution");
            return optimum.chosen;
        }
        if(shortest_cycle(m.adj,viable).empty()) return viable;
        Mask answer(m.u);
        auto blocks=weak_components(m,viable); m.st.components=blocks.size();
        for(auto& block:blocks) {
            Mask s(m.u);
            for(int v:block) s[v]=1;
            if(shortest_cycle(m.adj,s).empty()) {for(int v:block) answer[v]=1;continue;}
            // Quickly construct a feasible incumbent and often close the packing gap.
            Mask seed=s;
            while(true) {
                auto cycle=shortest_cycle(m.adj,seed);
                if(cycle.empty()) break;
                int v=*std::min_element(cycle.begin(),cycle.end(),[&](int a,int b){
                    return weight[a]<weight[b];});
                seed[v]=0;close(seed,{v});
            }
            best=value(seed);winner=seed;explore(s);
            for(int v:block) answer[v]=winner[v];
        }
        return answer;
    }
};
