void capture_or_lift() {
        core_graph=Graph{};core_labels=Ids{};core_offset=base;
        Ids pos(n,-1);
        for(int v=next(-1);v<n;v=next(v)){pos[v]=int(core_labels.size());core_labels.push_back(v);}
        core_graph.resize(core_labels.size());
        for(int v:core_labels)for(int w:adj[v])core_graph[pos[v]].push_back(pos[w]);
        if(core_mode==1)throw std::runtime_error("core_capture");
        Mask choice(n);for(int v:core_choice){
            if(v<0||v>=int(core_labels.size()))throw std::runtime_error("core vertex id");
            int i=core_labels[v];if(choice[i])throw std::runtime_error("duplicate core vertex");
            choice[i]=1;
        }
        for(int v:core_labels)if(choice[v])for(int w:adj[v])if(choice[w])
            throw std::runtime_error("invalid core independent set");
        inc=-1;accept(choice,int(core_choice.size()));
    }

