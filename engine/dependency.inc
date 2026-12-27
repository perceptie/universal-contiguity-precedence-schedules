// Condition to the current decisions. Unary supports are mandatory in every extension.
void strengthen(Problem& p,Decisions& d) {
    for(;;) {
        Graph requires_(p.size());std::vector<Rule> rows;
        for(auto r:p.rules){Rule s;if(residual(r,d,s)){rows.push_back(s);
            auto [b,a,c]=s;if(b>=0&&a>=0&&c<0)requires_[b].push_back(a);}}
        p.rules=std::move(rows);
        Graph closure(p.size());Ids seen(p.size(),-1);
        for(int b=0;b<p.size();++b)if(d.free(b)){
            auto& l=closure[b];l.push_back(b);seen[b]=b;
            for(size_t k=0;k<l.size();++k)for(int a:requires_[l[k]])if(seen[a]!=b){seen[a]=b;l.push_back(a);}
        }
        auto clashes=[&](const Ids& a,const Ids& b) {
            for(int v:a)for(int w:b)if(std::binary_search(p.conflict[v].begin(),p.conflict[v].end(),w))return true;
            return false;
        };
        bool change=false;
        for(int b=0;b<p.size();++b)if(d.free(b)&&clashes(closure[b],closure[b])){
            d.excluded.put(b);++next_count[1];change=true;
        }
        for(auto& r:p.rules){
            auto [b,a,c]=r;
            if(b<0||!d.free(b))continue;
            if(a<0){d.excluded.put(b);++next_count[1];change=true;continue;}
            if(c<0)continue;
            bool x=d.excluded.has(a)||clashes(closure[b],closure[a]);
            bool y=d.excluded.has(c)||clashes(closure[b],closure[c]);
            if(x&&y){d.excluded.put(b);++next_count[1];change=true;}
            else if(x||y){r={b,x?c:a,-1};++next_count[0];change=true;}
        }
        if(!change)break;
    }
    p.unary=std::all_of(p.rules.begin(),p.rules.end(),[](Rule r){auto [b,a,c]=r;return b>=0&&c<0;});
}

