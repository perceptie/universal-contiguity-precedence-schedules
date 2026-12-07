#include <algorithm>
#include <bit>
#include <chrono>
#include <cstdint>
#include <functional>
#include <limits>
#include <memory>
#include <queue>
#include <set>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>

namespace {
using Ids = std::vector<int>;
using Graph = std::vector<Ids>;
using Word = std::uint64_t;
using Cost = std::int64_t;
using Rule = std::tuple<int,int,int>; // (head, first absent premise, second or -1)
using Mask = std::vector<unsigned char>;

#include "usn_options.inc"
struct Bits : std::vector<Word> {
    explicit Bits(int n=0) : std::vector<Word>((n+63)/64,0) {}
    void put(int i) { (*this)[i/64] |= Word(1) << (i%64); }
    bool has(int i) const { return ((*this)[i/64] >> (i%64)) & 1; }
    void unite(const Bits& rhs) {
        for (size_t w=0; w<size(); ++w) (*this)[w] |= rhs[w];
    }
    template<class F> bool difference(const Bits& good,F f) const {
        for (size_t w=0; w<size(); ++w)
            for (Word d=(*this)[w] & ~good[w]; d; d &= d-1)
                if (f(int(64*w+std::countr_zero(d)))) return true;
        return false;
    }
};
// Boundary targets are normally sparse. Store only nonempty 64-event words.
struct SparseBoundary {
    std::vector<std::pair<int,Word>> words;
    void add_sorted(int e) {
        int w=e/64;
        if(words.empty() || words.back().first!=w) words.emplace_back(w,0);
        words.back().second |= Word(1)<<(e%64);
    }
    template<class F> bool any(F f) const {
        for(auto [w,bits]:words) for(;bits;bits &= bits-1)
            if(f(64*w+std::countr_zero(bits))) return true;
        return false;
    }
};
void unique(Ids& row) {
    std::sort(row.begin(),row.end());
    row.erase(std::unique(row.begin(),row.end()),row.end());
}
Ids topo(const Graph& g) {
    Ids degree(g.size()), order;
    for (auto& row:g) for (int b:row) ++degree[b];
    for (int a=0;a<int(g.size());++a) if (!degree[a]) order.push_back(a);
    for (size_t k=0;k<order.size();++k)
        for (int b:g[order[k]]) if (!--degree[b]) order.push_back(b);
    if (order.size()!=g.size()) throw std::invalid_argument("cyclic declared event graph");
    return order;
}
// Tarjan emits sink components first. Reversing that order propagates incoming
// boundary events and reachable source owners along the condensation DAG.
struct SCC {
    Ids id;
    Graph groups;
    SCC(const Graph& g,const Mask& s):id(g.size(),-1) {
        Ids num(g.size(),-1), low(g.size()), stack;
        int tick=0;
        std::function<void(int)> visit=[&](int v) {
            low[v]=num[v]=tick++;
            stack.push_back(v);
            for (int w:g[v]) if(s[w]) {
                if (num[w]<0) { visit(w); low[v]=std::min(low[v],low[w]); }
                else if (id[w]<0) low[v]=std::min(low[v],num[w]);
            }
            if (low[v]!=num[v]) return;
            groups.emplace_back();
            int w;
            do {
                w=stack.back(); stack.pop_back();
                id[w]=int(groups.size())-1;
                groups.back().push_back(w);
            } while(w!=v);
        };
        for (int v=0;v<int(g.size());++v) if(s[v] && num[v]<0) visit(v);
    }
};
thread_local std::int64_t next_count[10]{};
struct Stats {
    // Counts are exported in this exact order in usn_opt.py.
    std::int64_t selector=0,passes=0,cuts=0,principal=0,pairs=0,filtered=0,
        pair_recog=0,pair_select=0,unary_exact=0,nodes=0,learned=0,propagated=0,
        bound_prunes=0,core_masks=0,components=0,branches=0,core_switches=0,
        flows=0,nt_kept=0,nt_excluded=0,nt_prunes=0,keep_forced=0,
        conflict_forced=0,dynamic_splits=0,dynamic_blocks=0,projected_pairs=0,
        clique_prunes=0,principal_probes=0,full_basis=0;
};
struct Model {
    int n,u;
    Ids own,release;
    Graph adj,rev,in_edges,out_edges,conflict;
    std::vector<Bits> reach,anc,entry_before;
    std::vector<std::pair<int,int>> covers;
    std::vector<Rule> rules, certificates;
    Stats st;
    double basis_seconds=0;
    std::chrono::steady_clock::time_point deadline=std::chrono::steady_clock::time_point::max();
    void check_time() const {
        if(deadline!=std::chrono::steady_clock::time_point::max() &&
           std::chrono::steady_clock::now()>=deadline) throw std::runtime_error("time_limit");
    }
    Model(int events,int owners,const int* o,const int* r,int m,const int* edges):
        n(events),u(owners),own(o,o+n),release(r,r+u),adj(u),rev(u),in_edges(u),
        out_edges(u),reach(n,Bits(n)),anc(n,Bits(n)),entry_before(n,Bits(u)) {
        Graph decl(n);
        for(int i=0;i<m;++i) decl[edges[2*i]].push_back(edges[2*i+1]);
        for(auto& row:decl) unique(row);
        Ids order=topo(decl),pos(n);
        for(int k=0;k<n;++k) pos[order[k]]=k;
        for(auto it=order.rbegin();it!=order.rend();++it) {
            int a=*it;
            std::sort(decl[a].begin(),decl[a].end(),[&](int x,int y){return pos[x]<pos[y];});
            for(int b:decl[a]) if(!reach[a].has(b)) {
                reach[a].put(b); reach[a].unite(reach[b]); covers.emplace_back(a,b);
                int x=own[a],y=own[b];
                if(x!=y) {
                    if(x>=0) out_edges[x].push_back(b);
                    if(y>=0) in_edges[y].push_back(a);
                    if(x>=0 && y>=0) {adj[x].push_back(y); rev[y].push_back(x);}
                }
            }
        }
        for(auto& row:adj) unique(row);
        for(auto& row:rev) unique(row);
        for(auto& row:in_edges) unique(row);
        for(auto& row:out_edges) unique(row);
        for(int a=0;a<n;++a) {
            int x=own[a];
            if(x>=0 && a!=release[x] && !reach[a].has(release[x]))
                throw std::invalid_argument("candidate entry does not precede release");
            for(size_t k=0;k<reach[a].size();++k)
                for(Word d=reach[a][k];d;d &= d-1) {
                    int b=int(64*k+std::countr_zero(d));
                    anc[b].put(a);
                    if(x>=0 && a!=release[x]) entry_before[b].put(x);
                }
        }
    }
    bool selected(const Mask& s,int v) const {return v>=0 && s[v];}
    Ids path(const Mask& s,int a,int b) const {
        if(a==b) return {a};
        Ids prev(u,-1),q{a}; prev[a]=a;
        for(size_t k=0;k<q.size() && prev[b]<0;++k)
            for(int w:adj[q[k]]) if(s[w] && prev[w]<0) {prev[w]=q[k]; q.push_back(w);}
        if(prev[b]<0) throw std::logic_error("witness path absent");
        Ids backwards{b};
        while(backwards.back()!=a) backwards.push_back(prev[backwards.back()]);
        return backwards; // terminal to source: first release in cone is the last carrier.
    }
    std::vector<Rule> violations(const Mask& s,bool single,bool condense) {
        check_time();
        ++st.passes;
        Ids id(u,-1); Graph groups;
        if(condense) { SCC sc(adj,s); id.swap(sc.id); groups.swap(sc.groups); }
        else for(int v=0;v<u;++v) if(s[v]) {id[v]=int(groups.size());groups.push_back({v});}
        const int count=int(groups.size());
        std::vector<Bits> src(count,Bits(u)),inc(count,Bits(n));
        Graph origins(n);
        std::vector<SparseBoundary> outs(u);
        for(int j=0;j<u;++j) if(s[j]) {
            src[id[j]].put(j);
            for(int p:in_edges[j]) if(!selected(s,own[p])) {
                origins[p].push_back(j); inc[id[j]].put(p);
            }
            for(int t:out_edges[j]) if(!selected(s,own[t])) outs[j].add_sorted(t);
        }
        if(condense) {
            for(int g=count-1;g>=0;--g) {
                Ids next;
                for(int v:groups[g]) for(int w:adj[v]) if(s[w] && id[w]!=g) next.push_back(id[w]);
                unique(next);
                for(int d:next) {src[d].unite(src[g]);inc[d].unite(inc[g]);}
            }
        } else {
            // Uncondensed control: traverse the selected quotient once per source.
            for(int i=0;i<u;++i) if(s[i]) {
                Ids todo{i}; Mask seen(u); seen[i]=1;
                for(size_t k=0;k<todo.size();++k) {
                    int j=todo[k];
                    src[id[j]].put(i);
                    for(int p:in_edges[i]) if(!selected(s,own[p])) inc[id[j]].put(p);
                    for(int w:adj[j]) if(s[w] && !seen[w]) {seen[w]=1;todo.push_back(w);}
                }
            }
        }
        std::vector<Rule> cuts;
        Mask killed(u);
        auto witness=[&](int i,int j,int p,int t) {
            int b=-1;
            for(int v:path(s,i,j)) {
                const int c=release[v];
                if(p<0 ? entry_before[c].has(i) : reach[p].has(c)) {b=v;break;}
            }
            if(b<0) throw std::logic_error("release carrier absent");
            if(!killed[b]) {
                killed[b]=1;
                int a=p<0 ? -1 : own[p], d=t<0 ? -1 : own[t];
                if(a<0 || (d>=0 && d<a)) std::swap(a,d);
                if(a==d) d=-1;
                cuts.emplace_back(b,a,d);
            }
            return single;
        };
        for(int j=0;j<u;++j) if(s[j]) {
            auto terminal=[&](int e,int t) {
                check_time();
                auto& sources=src[id[j]];
                if(sources.difference(entry_before[e],[&](int i){return witness(i,j,-1,t);})) return true;
                return inc[id[j]].difference(anc[e],[&](int p){
                    for(int i:origins[p]) if(sources.has(i) && witness(i,j,p,t)) return true;
                    return false;
                });
            };
            if(terminal(release[j],-1)) break;
            if(outs[j].any([&](int t){return terminal(t,t);})) break;
        }
        return cuts;
    }
    void select(Mask& s,bool single=false,bool condense=true,std::vector<Rule>* log=nullptr) {
        ++st.selector;
        while(true) {
            auto cuts=violations(s,single,condense);
            if(cuts.empty()) return;
            st.cuts+=cuts.size();
            for(auto [b,a,c]:cuts) s[b]=0;
            if(log) log->insert(log->end(),cuts.begin(),cuts.end());
        }
    }
    void compile();
    void build_conflicts() {
        if(int(conflict.size())==u) return;
        conflict.resize(u);
        for(int i=0;i<u;++i) {
            check_time();
            for(int j=i+1;j<u;++j)
                if(entry_before[release[i]].has(j) && entry_before[release[j]].has(i)) {
                    conflict[i].push_back(j); conflict[j].push_back(i);
                }
        }
    }
};
#include "compiler.inc"
#include "search.inc"
thread_local std::string last_error;
template<class F> int guarded(F f) {
    try {f();return 0;} catch(const std::exception& e) {last_error=e.what();return -1;}
}
} // namespace
extern "C" {
void usn_options(int mask,int mode,int count,const int* choice){
    reduction_mask=mask;core_mode=mode;core_choice.clear();if(count)core_choice.assign(choice,choice+count);
    core_graph.clear();core_labels.clear();std::fill_n(extra_count,5,0);}
int usn_root_core(int* pairs,int* meta){int size=0;
    meta[0]=int(core_labels.size());meta[1]=core_offset;
    for(int i=0;i<int(core_graph.size());++i)for(int j:core_graph[i])if(i<j){
        if(pairs){pairs[2*size]=i;pairs[2*size+1]=j;}++size;}return size;}
void usn_kernel_stats(std::int64_t* data){std::copy_n(extra_count,5,data);}
double usn_basis_seconds(Model* m){return m->basis_seconds;}
void usn_next_stats(std::int64_t* out){std::copy_n(next_count,10,out);}
const char* usn_error() {return last_error.c_str();}
Model* usn_new(int n,int u,const int* o,const int* r,int m,const int* edges) {
    try {return new Model(n,u,o,r,m,edges);}
    catch(const std::exception& e) {last_error=e.what();return nullptr;}
}
#define PROBE_V3 1
#include "compiled.inc"
void usn_free(Model* m) {delete m;}
void usn_deadline(Model* m,double seconds) {
    using namespace std::chrono;
    m->deadline=seconds<0 ? steady_clock::time_point::max() : steady_clock::now()+
        duration_cast<steady_clock::duration>(duration<double>(seconds));
}
int usn_select(Model* m,unsigned char* pool,int single,int condense) {
    return guarded([&]{m->st={};Mask s(pool,pool+m->u);m->certificates.clear();
        m->select(s,single,condense,&m->certificates);std::copy(s.begin(),s.end(),pool);});
}
int usn_recognize(Model* m,const unsigned char* pool,int condense) {
    int ok=0;
    if(guarded([&]{ok=m->violations(Mask(pool,pool+m->u),true,condense).empty();})<0) return -1;
    return ok;
}
int usn_compile(Model* m) {return guarded([&]{m->st={};m->compile();});}
int usn_solve(Model* m,const Cost* weights,int flags,unsigned char* pool) {
    return guarded([&]{std::fill_n(next_count,10,0);m->basis_seconds=0;m->st={};Search search(*m,weights,flags);
        Mask s=search.solve();std::copy(s.begin(),s.end(),pool);});
}
int usn_conflicts(Model* m,int* out) {
    int count=0;
    if(guarded([&]{m->build_conflicts();
        for(int a=0;a<m->u;++a) for(int b:m->conflict[a]) if(a<b) {
            if(out) {*out++=a;*out++=b;} ++count;
        }})<0) return -1;
    return count;
}
int usn_flow_approx(Model* m,const Cost* weights,unsigned char* out,Cost* twice_lb) {
    int status=0;
    if(guarded([&]{m->st={};status=flow_approx(*m,weights,out,*twice_lb);})<0) return -1;
    return status;
}
int usn_rules(Model* m,int certificates,int* out) {
    auto& rules=certificates ? m->certificates : m->rules;
    if(out) for(auto [b,a,c]:rules) {*out++=b;*out++=a;*out++=c;}
    return int(rules.size());
}
int usn_covers(Model* m,int* out) {
    if(out) for(auto [a,b]:m->covers) {*out++=a;*out++=b;}
    return int(m->covers.size());
}
void usn_reach(Model* m,Word* out) {
    for(auto& row:m->reach) out=std::copy(row.begin(),row.end(),out);
}
int usn_scc(Model* m,const unsigned char* pool,int* out) {
    return guarded([&]{SCC groups(m->adj,Mask(pool,pool+m->u));
        std::copy(groups.id.begin(),groups.id.end(),out);});
}
int usn_cycle(Model* m,const unsigned char* pool,int* out) {
    int count=0;
    if(guarded([&]{auto c=shortest_cycle(m->adj,Mask(pool,pool+m->u));count=int(c.size());
        std::copy(c.begin(),c.end(),out);})<0) return -1;
    return count;
}
void usn_stats(Model* m,std::int64_t* out) {
    auto& s=m->st;
    const std::int64_t values[]={s.selector,s.passes,s.cuts,s.principal,s.pairs,s.filtered,
        s.pair_recog,s.pair_select,s.unary_exact,s.nodes,s.learned,s.propagated,
        s.bound_prunes,s.core_masks,s.components,s.branches,s.core_switches,
        s.flows,s.nt_kept,s.nt_excluded,s.nt_prunes,s.keep_forced,s.conflict_forced,
        s.dynamic_splits,s.dynamic_blocks,s.projected_pairs,s.clique_prunes,
        s.principal_probes,s.full_basis};
    std::copy(std::begin(values),std::end(values),out);
}
}

