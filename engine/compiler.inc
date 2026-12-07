Graph weak_components(const Model& m,const Mask& s) {
    Graph groups; Mask seen(m.u);
    for(int i=0;i<m.u;++i) if(s[i] && !seen[i]) {
        groups.push_back({i}); seen[i]=1;
        auto& q=groups.back();
        for(size_t k=0;k<q.size();++k) {
            auto add=[&](const Ids& row) {
                for(int v:row) if(s[v] && !seen[v]) {seen[v]=1;q.push_back(v);}
            };
            add(m.adj[q[k]]);add(m.rev[q[k]]);
        }
    }
    return groups;
}
// A surviving pair can be premise-minimal for its head and still follow from
// other clauses. Drop an edge only if Horn forward chaining without it entails
// its head from its own premises. Sequential deletion preserves equivalence.
void remove_redundant(std::vector<Rule>& rules,int u) {
    Graph watch(u);
    Mask active(rules.size(),1);
    for(int k=0;k<int(rules.size());++k) {
        auto [b,a,c]=rules[k];
        if(a>=0) watch[a].push_back(k);
        if(c>=0) watch[c].push_back(k);
    }
    Ids marked(u,-1);
    for(int k=int(rules.size())-1;k>=0;--k) {
        auto [target,a,c]=rules[k];
        if(a<0) continue; // Global units do not occur in any active premise.
        Ids todo{a};marked[a]=k;
        if(c>=0) {todo.push_back(c);marked[c]=k;}
        for(size_t j=0;j<todo.size() && marked[target]!=k;++j)
            for(int e:watch[todo[j]]) if(e!=k && active[e]) {
                auto [b,x,y]=rules[e];
                if(marked[b]!=k && marked[x]==k && (y<0 || marked[y]==k)) {
                    marked[b]=k;todo.push_back(b);
                }
            }
        if(marked[target]==k) active[k]=0;
    }
    std::vector<Rule> kept;
    for(size_t k=0;k<rules.size();++k) if(active[k]) kept.push_back(rules[k]);
    rules.swap(kept);
}
void Model::compile() {
    rules.clear();
    Mask v(u,1); select(v);
    Graph singleton_missing(u),principal(u);
    for(int a=0;a<u;++a) {
        if(!v[a]) {rules.emplace_back(a,-1,-1); continue;}
        Mask survive=v; survive[a]=0; select(survive);
        for(int b=0;b<u;++b) if(v[b] && !survive[b]) {
            singleton_missing[a].push_back(b);
            if(b!=a) principal[b].push_back(a);
        }
    }
    bool exact=true;
    for(int b=0;b<u && exact;++b) if(v[b]) {
        Mask pool(u); pool[b]=1;
        for(int a:principal[b]) pool[a]=1;
        ++st.principal;
        exact=violations(pool,true,true).empty();
    }
    st.unary_exact=exact;
    // Minimum equivalent unary digraph of the implication preorder: one cycle
    // per nontrivial equivalence class and one arc per cover of the quotient.
    SCC sc(principal,v);
    const int nclass=int(sc.groups.size());
    std::vector<Bits> down(nclass,Bits(nclass));
    for(int g=0;g<nclass;++g) {
        auto& group=sc.groups[g]; std::sort(group.begin(),group.end());
        if(group.size()>1) for(size_t i=0;i<group.size();++i)
            rules.emplace_back(group[i],group[(i+1)%group.size()],-1);
        Ids targets;
        for(int x:principal[group.front()]) if(sc.id[x]!=g) targets.push_back(sc.id[x]);
        unique(targets);
        for(auto it=targets.rbegin();it!=targets.rend();++it) if(!down[g].has(*it)) {
            rules.emplace_back(group.front(),sc.groups[*it].front(),-1);
            down[g].put(*it);down[g].unite(down[*it]);
        }
    }
    if(exact) return;
    Ids component(u,-1);
    auto blocks=weak_components(*this,v);
    for(int g=0;g<int(blocks.size());++g) for(int x:blocks[g]) component[x]=g;
    SCC owner_scc(adj,v);
    int ng=int(owner_scc.groups.size());
    std::vector<Bits> reachable(ng,Bits(ng));
    for(int g=0;g<ng;++g) {
        reachable[g].put(g);
        for(int x:owner_scc.groups[g]) for(int y:adj[x]) if(v[y] && owner_scc.id[y]!=g)
            reachable[g].unite(reachable[owner_scc.id[y]]);
    }
    using Endpoint=std::pair<int,int>; // (fixed event, adjacent selected owner)
    std::vector<std::vector<Endpoint>> from(u),to(u);
    for(auto [p,t]:covers) {
        int x=own[p],y=own[t];
        if(x>=0 && y>=0 && x!=y && v[x] && v[y]) {
            from[x].emplace_back(p,y);
            to[y].emplace_back(t,x);
        }
    }
    std::vector<Bits> missing(u,Bits(u));
    for(int a=0;a<u;++a) for(int x:singleton_missing[a]) missing[a].put(x);
    for(int a=0;a<u;++a) if(v[a]) for(int c=a+1;c<u;++c) if(v[c]) {
        if((c & 255)==0) check_time();
        ++st.pairs;
        if(component[a]!=component[c]) {++st.filtered;continue;}
        auto inside=[&](int x){return v[x] && !missing[a].has(x) && !missing[c].has(x);};
        auto touches=[&](int side,int other) {
            bool enters=false,leaves=false;
            for(int x:singleton_missing[side]) if(!missing[other].has(x)) {
                if(!enters) for(int y:adj[x]) if(inside(y)) {enters=true;break;}
                if(!leaves) for(int y:rev[x]) if(inside(y)) {leaves=true;break;}
                if(enters && leaves) break;
            }
            return std::pair{enters,leaves};
        };
        auto [ai,ao]=touches(a,c);
        if(!ai && !ao) {++st.filtered;continue;}
        auto [ci,co]=touches(c,a);
        if(!(ai && co) && !(ci && ao)) {++st.filtered;continue;}
        // Every genuinely new failure is W4: W1 has no outside endpoint,
        // W2/W3 have one, and their paths survive in one of the two known
        // windows. Its two exclusive endpoints must meet reachable boundary
        // owners, and its incoming event must not precede its outgoing event.
        // Reachability in K_V is a safe superset of reachability in K_pool.
        auto possible=[&](int left,int right) {
            for(int x:singleton_missing[left]) if(!missing[right].has(x))
                for(auto [p,i]:from[x]) if(inside(i))
                    for(int y:singleton_missing[right]) if(!missing[left].has(y))
                        for(auto [t,j]:to[y]) if(inside(j) && !reach[p].has(t) &&
                            reachable[owner_scc.id[i]].has(owner_scc.id[j])) return true;
            return false;
        };
        if(!(ai && co && possible(a,c)) && !(ci && ao && possible(c,a))) {
            ++st.filtered;continue;
        }
        Mask pool(u);
        for(int x=0;x<u;++x) pool[x]=inside(x);
        ++st.pair_recog;
        if(violations(pool,true,true).empty()) continue;
        Mask result=pool;
        ++st.pair_select;select(result);
        for(int b=0;b<u;++b) if(pool[b] && !result[b]) rules.emplace_back(b,a,c);
    }
    remove_redundant(rules,u);
}

