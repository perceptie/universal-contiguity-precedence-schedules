int matching_bound(bool& fixed) {
        ++m.st.flows;
        Ids left(n,-1),right(n,-1),seen(n,-1);
        // Maximum matching in the bipartite double cover.
        std::function<bool(int,int)> augment=[&](int u,int tag){
            for(int v:adj[u])if(seen[v]!=tag){
                seen[v]=tag;
                if(right[v]<0||augment(right[v],tag)){right[v]=u;left[u]=v;return true;}
            }
            return false;
        };
        for(int u=0;u<n;++u)if(alive[u])augment(u,u);
        Mask lr(n),rr(n),visited(n);Ids queue;
        for(int u=0;u<n;++u)if(alive[u]&&left[u]<0){queue.push_back(u);lr[u]=1;}
        for(size_t k=0;k<queue.size();++k){
            int u=queue[k];
            for(int v:adj[u])if(left[u]!=v&&!rr[v]){
                rr[v]=1;
                if(right[v]>=0&&!lr[right[v]]){lr[right[v]]=1;queue.push_back(right[v]);}
            }
        }
        // The matching edges project to disjoint paths or cycles in G.
        int ub=0;
        if(!(reduction_mask&NoOdd))for(int pass=0;pass<2;++pass)for(int u=0;u<n;++u)
            if(alive[u]&&!visited[u]&&(pass||right[u]<0)){
                int len=0,v=u;
                while(v>=0&&!visited[v]){visited[v]=1;++len;v=left[v];}
                ub+=pass?len/2:(len+1)/2;
            }
        for(int u=0;u<n;++u)if(alive[u]&&lr[u]&&!rr[u]){keep(u);fixed=true;++m.st.nt_kept;}
        for(int u=0;u<n;++u)if(alive[u]&&!lr[u]&&rr[u]){drop(u);fixed=true;++m.st.nt_excluded;}
        return ub;
    }

