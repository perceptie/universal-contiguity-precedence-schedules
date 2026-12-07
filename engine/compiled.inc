// Search-only comparison: identical declared gadget rows for all four backends.
int usn_compiled(Model* m,int nr,const int* rows,int ne,const int* edges,
                   int unary,int root,int use_bidir,unsigned char* out){
    return guarded([&]{
        m->st={};
#ifdef PROBE_V3
        std::fill_n(next_count,10,0);
#endif
        Problem p(m->u,unary);std::fill(p.w.begin(),p.w.end(),root<0?1:0);
        if(root>=0)p.w[root]=1;
        for(int i=0;i<nr;++i)p.rules.emplace_back(rows[3*i],rows[3*i+1],rows[3*i+2]);
        for(int i=0;i<ne;++i)p.pair(edges[2*i],edges[2*i+1]);
        for(auto& neighbors:p.conflict)unique(neighbors);
        Decisions d(m->u);
#ifdef PROBE_V3
        if(!(reduction_mask&NoStrength))strengthen(p,d);
#endif
        Reduce search{*m,true,true,bool(use_bidir),true,true};Result answer;search.explore(p,d,answer);
        if(answer.score<0 || !satisfies(p,answer.chosen))throw std::logic_error("invalid compiled solution");
        std::copy(answer.chosen.begin(),answer.chosen.end(),out);
    });
}

