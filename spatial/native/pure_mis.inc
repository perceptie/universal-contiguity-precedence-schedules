// Unit-weight, clause-free residual only. Trail-based branch-and-reduce.
// Vertex deletion saves its active neighborhood for exact backtracking.
struct PureMIS {
    Model& m;
    Graph adj;
    Mask alive, best;
    struct Move {int tag,v,a,b;}; // deletion, added edge; witness keep or fold
    std::vector<Move> trail,lifts;
    std::vector<Word> livebits;
    mutable std::vector<Word> inside_mark,closed_mark;
    mutable Word epoch=0;
    mutable Ids scratch;
    int next(int previous) const {
        int at=previous+1,w=at/64;
        if(w>=int(livebits.size()))return n;
        Word word=livebits[w]&(~Word(0)<<(at%64));
        while(!word && ++w<int(livebits.size()))word=livebits[w];
        return word?64*w+std::countr_zero(word):n;
    }
    int n,base=0,inc=-1,live;
    PureMIS(Model& model,const Graph& graph):m(model),adj(graph),alive(graph.size(),1),
        best(graph.size()),livebits((graph.size()+63)/64,~Word(0)),
        inside_mark(graph.size()),closed_mark(graph.size()),n(graph.size()),live(n) {
        if(n%64)livebits.back()=(Word(1)<<(n%64))-1;
    }
    bool edge(int v,int w) const {return std::find(adj[v].begin(),adj[v].end(),w)!=adj[v].end();}
    void unlink(int v,int w) {
        auto it=std::find(adj[v].begin(),adj[v].end(),w);
        *it=adj[v].back();adj[v].pop_back();
    }
    void drop(int v) {
        for(int w:adj[v]) unlink(w,v);
        alive[v]=0;livebits[v/64]&=~(Word(1)<<(v%64));--live;trail.push_back({0,v,0,0});
    }
    void add(int v,int w) {
        adj[v].push_back(w);adj[w].push_back(v);trail.push_back({1,v,w,0});
    }
    void keep(int v) {
        auto ns=adj[v];drop(v);
        for(int w:ns) drop(w);
        ++base;lifts.push_back({0,v,0,0});
    }
    void undo(size_t t,size_t l,int b) {
        while(trail.size()>t) {
            auto [tag,v,a,unused]=trail.back();trail.pop_back();
            if(tag==0){alive[v]=1;livebits[v/64]|=Word(1)<<(v%64);++live;for(int w:adj[v])adj[w].push_back(v);}
            else {unlink(v,a);unlink(a,v);}
        }
        lifts.resize(l);base=b;
    }
    void accept(Mask candidate,int extra) {
        if(base+extra<=inc)return;
        for(auto it=lifts.rbegin();it!=lifts.rend();++it) {
            auto [tag,v,a,b]=*it;
            if(tag==0)candidate[v]=1;
            else {bool both=candidate[v];candidate[v]=!both;candidate[a]=candidate[b]=both;}
        }
        best=std::move(candidate);inc=base+extra;
    }
    void fold(int v) {
        int a=adj[v][0],b=adj[v][1];Ids links=adj[a];
        links.insert(links.end(),adj[b].begin(),adj[b].end());unique(links);
        drop(a);drop(b);
        for(int w:links)if(w!=v)add(v,w);
        ++base;lifts.push_back({1,v,a,b});++next_count[6];
    }
    // Return a certificate S whose one-private-neighbor extension becomes empty.
    bool unconfined(int v) const {
        ++epoch;
        auto &inside=inside_mark,&closed=closed_mark;
        auto& boundary=scratch;boundary.clear();
        inside[v]=closed[v]=epoch;
        auto extend=[&](int x){for(int w:adj[x])if(closed[w]!=epoch){closed[w]=epoch;boundary.push_back(w);}};
        extend(v);
        for(;;) {
            int extension=-1;
            for(int u:boundary)if(inside[u]!=epoch){
                int in=0,out=0,last=-1;
                for(int w:adj[u]) {in+=inside[w]==epoch;if(closed[w]!=epoch){++out;last=w;} if(in>1||out>1)break;}
                if(in!=1||out>1)continue;
                if(!out)return true;
                extension=last;
            }
            if(extension<0)return false;
            inside[extension]=closed[extension]=epoch;extend(extension);
        }
    }

#include "capture.inc"
    void reduce() {
        for(;;){
            bool changed=false;
            for(int v=next(-1);v<n;v=next(v)){
                if(adj[v].size()<=1){keep(v);changed=true;}
                else if(adj[v].size()==2){
                    if(edge(adj[v][0],adj[v][1]))keep(v);else if(!(reduction_mask&NoFold))fold(v);else continue;
                    changed=true;
                }
            }
            if(changed)continue;
            for(int v=next(-1);v<n && !changed;v=next(v)){
                for(int u:adj[v])if(adj[u].size()<=adj[v].size() &&
                    std::all_of(adj[u].begin(),adj[u].end(),[&](int a){return a==v||edge(v,a);})){
                    drop(v);++next_count[4];changed=true;break;
                }
            }
            if(changed)continue;
            for(int v=0;v<n;++v)if(!(reduction_mask&NoUnconfined) && alive[v] && unconfined(v)) {++extra_count[1];drop(v);changed=true;break;}

            if(!changed)return;
        }
    }
    int greedy_bound() const {
        // A matching partitions matched vertices into cliques of size two.
        // Greedily enlarge a matched edge to a triangle when possible.
        Mask used(n);
        int bound=0;
        for(int v=next(-1);v<n;v=next(v))if(!used[v]){
            ++bound;used[v]=1;
            int b=-1;
            for(int w:adj[v])if(!used[w]&&(b<0||adj[w].size()<adj[b].size()))b=w;
            if(b<0)continue;
            used[b]=1;
            for(int c:adj[b])if(!used[c]&&edge(v,c)){used[c]=1;break;}
        }
        return bound;
    }
    void seed(unsigned salt) {
        auto t=trail.size(),l=lifts.size();int b=base;
        while(live){
            int pick=-1;unsigned tie=0;
            for(int v=next(-1);v<n;v=next(v)){
                unsigned h=unsigned(v)*2654435761u+salt;
                h=(h^(h>>16))*2246822519u;
                if(pick<0 || adj[v].size()<adj[pick].size() || (adj[v].size()==adj[pick].size() && h>tie)){pick=v;tie=h;}
            }
            keep(pick);
        }
        accept(Mask(n),0);undo(t,l,b);
    }
#include "matching_bound.inc"
    void visit(int depth,int previous){
        ++m.st.nodes;++next_count[8];m.check_time();
        reduce();
        if(!live){accept(Mask(n),0);return;}
        if(!depth){for(unsigned k=0;k<24;++k)seed(k*15790321u);}
        if((reduction_mask&NoGate)||!depth||(depth%6==0&&live*3<=previous*2)){
            bool fixed=false;int oldbase=base;previous=live;
            int ub=matching_bound(fixed);
            if(!(reduction_mask&NoOdd) && oldbase+ub<=inc){++next_count[9];return;}
            if(fixed){visit(depth+1,previous);return;}
        }else ++next_count[7];
        if(core_mode){capture_or_lift();return;}
        if(base+greedy_bound()<=inc){++next_count[9];return;}
        int v=-1,quality=-1;
        for(int a=next(-1);a<n;a=next(a)){
            int outside=0;
            for(int w:adj[a])outside+=int(adj[w].size());
            int rank=int(adj[a].size())*2048-outside;
            if(v<0||rank>quality){v=a;quality=rank;}
        }
        Ids mirrors;Mask seen(n);seen[v]=1;for(int u:adj[v])seen[u]=1;
        if(!(reduction_mask&NoUnconfined))for(int a:adj[v])for(int u:adj[a])if(!seen[u]){
            seen[u]=1;Ids diff;
            for(int x:adj[v])if(!edge(x,u))diff.push_back(x);
            bool clique=true;for(int x:diff)for(int y:diff)if(x<y&&!edge(x,y))clique=false;
            if(clique)mirrors.push_back(u);
        }
        auto t=trail.size(),l=lifts.size();int b=base;
        keep(v);++m.st.branches;visit(depth+1,previous);undo(t,l,b);
        drop(v);extra_count[2]+=mirrors.size();for(int w:mirrors)drop(w);
        ++m.st.branches;visit(depth+1,previous);undo(t,l,b);
    }
};

