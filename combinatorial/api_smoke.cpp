#include "../engine/usn_opt.h"
#include <cassert>
#include <iostream>
int main() {
    const int owners[]={0,0,1,1}, releases[]={1,3};
    const int edges[]={0,1,2,3,0,3,2,1};
    usn_model* model=usn_new(4,2,owners,releases,4,edges);
    assert(model);
    usn_deadline(model,10);
    unsigned char selected[2]={};
    const int64_t weights[]={2,3};
    assert(usn_solve(model,weights,USN_DEFAULT_SEARCH,selected)==0);
    assert(!selected[0] && selected[1]);
    assert(usn_recognize(model,selected,1)==1);
    const int pairs[]={0,1};
    assert(usn_compiled(model,0,nullptr,1,pairs,1,0,1,selected)==0);
    assert(selected[0] && !selected[1]);
    usn_free(model);
    std::cout << "raw weighted and compiled root ABI checks passed\n";
}
