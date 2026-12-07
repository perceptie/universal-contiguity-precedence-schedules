// Time-bounded search on the captured equal-weight residual with incumbent recovery.
#include "../engine/usn_core.cpp"
#include <iostream>
int main() {
    int n, m;
    double seconds;
    if (!(std::cin >> n >> m >> seconds) || n < 0 || m < 0 || seconds < 0) return 2;
    Graph graph(n);
    for (int i=0; i<m; ++i) {
        int a,b;
        if (!(std::cin >> a >> b) || a<0 || b<0 || a>=n || b>=n || a==b) return 2;
        graph[a].push_back(b);
        graph[b].push_back(a);
    }
    int own[2]={0,0}, releases[1]={1}, arc[2]={0,1};
    Model clock(2,1,own,releases,1,arc);
    usn_deadline(&clock,seconds);
    PureMIS solver(clock,graph);
    bool proved=true;
    try {
        solver.visit(0,0);
    } catch (const std::runtime_error& error) {
        if (std::string(error.what())!="time_limit") throw;
        proved=false;
    }
    if (solver.inc<0) return 3;
    std::cout << proved << ' ' << solver.inc << ' ' << clock.st.nodes << '\n';
    for (int v=0; v<n; ++v) if (solver.best[v]) std::cout << v << ' ';
    std::cout << '\n';
}
