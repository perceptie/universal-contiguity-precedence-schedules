bool mixed_reduce(const Problem& p,const Decisions& d,Result& best) {
        std::vector<Rule> rows;Graph pos(p.size()),head(p.size()),req(p.size());
        for(auto r:p.rules){Rule s;if(residual(r,d,s)){
            auto [b,a,c]=s;int k=int(rows.size());rows.push_back(s);
            if(b>=0)head[b].push_back(k);
            if(a>=0)pos[a].push_back(k);
            if(c>=0)pos[c].push_back(k);
            if(b>=0&&a>=0&&c<0)req[b].push_back(a);
        }}
        auto neighbors=[&](int v){Ids ns;for(int w:p.conflict[v])if(d.free(w))ns.push_back(w);return ns;};
        for(int u=0;u<p.size();++u)if(d.free(u)){
            Ids ns=neighbors(u);
            if(ns.empty()&&head[u].empty()){
                auto e=d;e.kept.put(u);++next_count[2];explore(p,std::move(e),best);return true;
            }
            bool clique=true;
            for(int x:ns)for(int y:ns)if(x<y&&!std::binary_search(p.conflict[x].begin(),p.conflict[x].end(),y))clique=false;
            bool simple=clique&&head[u].empty();
            for(int v:ns) {
                if(p.w[u]<p.w[v]){simple=false;continue;}
                Mask guaranteed(p.size());Ids q{v};guaranteed[v]=1;
                for(size_t k=0;k<q.size();++k)for(int a:req[q[k]])if(!guaranteed[a]){guaranteed[a]=1;q.push_back(a);}
                guaranteed[v]=0;guaranteed[u]=1;
                auto safe=[&](int k){auto [b,a,c]=rows[k];return b==v||(a>=0&&guaranteed[a])||(c>=0&&guaranteed[c]);};
                bool swap=std::all_of(head[u].begin(),head[u].end(),safe)&&std::all_of(pos[v].begin(),pos[v].end(),safe);
                if(!swap){simple=false;continue;}
                bool subset=std::all_of(ns.begin(),ns.end(),[&](int w){return w==v||
                       std::binary_search(p.conflict[v].begin(),p.conflict[v].end(),w);});
                if(subset && !(reduction_mask&NoDepDom)){auto e=d;e.excluded.put(v);++next_count[4];explore(p,std::move(e),best);return true;}
            }
            if(simple){auto e=d;e.kept.put(u);++next_count[3];explore(p,std::move(e),best);return true;}
        }
        if(reduction_mask&NoDepDom)return false;
        // Nonadjacent twins with equal active neighborhoods and equal outgoing obligations.
        for(int u=0;u<p.size();++u)if(d.free(u)){
            auto ns=neighbors(u);if(ns.empty())continue;
            auto signature=[&](int v){std::set<std::pair<int,int>> out;for(int k:head[v]){
                auto [b,a,c]=rows[k];out.insert(std::minmax(a,c));}return out;};
            for(int v:p.conflict[ns[0]])if(v>u&&d.free(v)&&neighbors(v)==ns&&signature(u)==signature(v)){
                Problem q=p;q.w[u]+=q.w[v];q.w[v]=0;
                q.rules.clear();
                for(auto [b,a,c]:rows){
                    if(b==v)b=u;
                    if(a==v)a=u;
                    if(c==v)c=u;
                    if(b>=0&&(b==a||b==c))continue;
                    if(a==c)c=-1;
                    q.rules.emplace_back(b,a,c);
                }
                auto e=d;e.excluded.put(v);Result part;++next_count[5];explore(q,e,part);
                if(part.score>=0){part.chosen[v]=part.chosen[u];improve(best,part.score,std::move(part.chosen));}
                return true;
            }
        }
        return false;
    }

