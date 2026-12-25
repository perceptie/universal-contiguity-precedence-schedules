// Saturating a release that introduces no surviving new owner preserves feasibility.
// State memoization is by released ideal; its forced-started set is uniquely determined.
#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <string>
#include <unordered_set>
#include <vector>

using Word = unsigned __int128;
using Clock = std::chrono::steady_clock;
using Point = Clock::time_point;
constexpr int MAX_OWNERS = 126;
static Word bit(int i) { return Word(1) << i; }
static int first(Word x) {
    auto lower = static_cast<uint64_t>(x);
    return lower ? std::countr_zero(lower) : 64 + std::countr_zero(static_cast<uint64_t>(x >> 64));
}
static Word read_word() {
    std::string value;
    std::cin >> value;
    Word x = 0;
    for (char digit : value) x = x * 10 + (digit - '0');
    return x;
}
static std::string decimal(Word x) {
    if (!x) return "0";
    std::string s;
    while (x) { s.push_back('0' + int(x % 10)); x /= 10; }
    return std::string(s.rbegin(),s.rend());
}
struct Hash {
    size_t operator()(Word x) const {
        auto high = static_cast<uint64_t>(x >> 64);
        return std::hash<uint64_t>{}(static_cast<uint64_t>(x) ^ (high * 11400714819323198485ull));
    }
};
enum Verdict { OVER, FIT, EXPIRED };
struct Search {
    int n;
    Word initial, capacity;
    std::array<Word,MAX_OWNERS> weight{}, need{}, previous{};
    std::unordered_set<Word,Hash> bad;
    std::vector<int> path;
    long long calls = 0;
    int nodes = 0;
    Point limit;
    Word total(Word owners) const {
        Word area = 0;
        while (owners) { area += weight[first(owners)]; owners &= owners-1; }
        return area;
    }
    Verdict dfs(Word subset,Word done,Word started) {
        if ((++nodes & 31)==0 && Clock::now() >= limit) return EXPIRED;
        Word alive = started & ~done;
        Word live_load = total(alive);
        if (live_load > capacity) return OVER;
        // Ready releases that add only themselves reduce all later occupancy.
        for (;;) {
            bool changed=false;
            for (Word pending=subset & ~done; pending; pending&=pending-1) {
                int i=first(pending);
                Word outside=need[i]&subset&~started;
                if ((previous[i]&subset&~done) || (outside&~bit(i))) continue;
                if (live_load + (outside ? weight[i] : 0) > capacity) continue;
                started |= bit(i);
                done |= bit(i);
                if (!outside) live_load-=weight[i];
                path.push_back(i);
                changed=true;
            }
            if (!changed) break;
        }
        if (done==subset) return FIT;
        if (bad.count(done)) return OVER;
        struct Option { Word occupancy; int owner; };
        std::array<Option,MAX_OWNERS> options;
        int count=0;
        for (Word pending=subset & ~done; pending; pending&=pending-1) {
            int i=first(pending);
            if (previous[i]&subset&~done) continue;
            Word extra=total(need[i]&subset&~started);
            if (live_load+extra<=capacity) options[count++]={live_load+extra-weight[i],i};
        }
        std::sort(options.begin(),options.begin()+count,[](auto a,auto b){
            return a.occupancy!=b.occupancy ? a.occupancy<b.occupancy : a.owner<b.owner;
        });
        size_t keep=path.size();
        for (int j=0;j<count;++j) {
            int i=options[j].owner;
            path.push_back(i);
            auto st=dfs(subset,done|bit(i),started|(need[i]&subset));
            if (st!=OVER) return st;
            path.resize(keep);
        }
        if (bad.size()<200000) bad.insert(done);
        return OVER;
    }
    Verdict test(Word subset, Word bound, Point stop, double slice) {
        ++calls; nodes=0; bad.clear(); path.clear(); capacity=bound;
        limit=std::min(stop,Clock::now()+std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(slice)));
        if (Clock::now()>=limit) return EXPIRED;
        return dfs(subset,0,initial&subset);
    }
};
int main(){
    Search s;
    double seconds;
    if (!(std::cin>>s.n>>seconds) || s.n<0 || s.n>MAX_OWNERS) return 2;
    Word cap=read_word();
    s.initial=read_word();
    for(int i=0;i<s.n;++i){s.weight[i]=read_word();s.need[i]=read_word();s.previous[i]=read_word();}
    auto stop=Clock::now()+std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(seconds));
    Word core=bit(s.n)-1;
    auto initial=s.test(core,cap,stop,std::max(0.08,seconds*0.41));
    if(initial!=OVER) {
        std::cout<<(initial==FIT?"RELAXED_FIT":"UNKNOWN");
        if(initial==FIT) for(int i:s.path) std::cout<<" "<<i;
        std::cout<<"\n";return 0;
    }
    for (int width : {16,8,4,2,1}) {
        for(int i=0;i<s.n;i+=width) {
            Word remove=((bit(width)-1)<<i)&core;
            if (!remove || core==remove) continue;
            if(s.test(core&~remove,cap,stop,0.065)==OVER)core&=~remove;
        }
    }
    // To claim minimality every surviving single deletion must have a feasible release word.
    for(Word todo=core;todo;todo&=todo-1) {
        Word v=todo&-todo;
        if(s.test(core&~v,cap,stop,0.15)!=FIT) {std::cout<<"UNKNOWN\n";return 0;}
    }
    Word low=cap+1,high=s.total(core);
    while(low<high){
        Word mid=low+(high-low)/2;
        auto st=s.test(core,mid,stop,0.25);
        if(st==EXPIRED){std::cout<<"UNKNOWN\n";return 0;}
        if(st==FIT)high=mid;else low=mid+1;
    }
    if(Clock::now()>stop){std::cout<<"UNKNOWN\n";return 0;}
    std::cout<<"NO "<<decimal(core)<<" "<<decimal(low)<<" "<<s.calls<<"\n";
}

