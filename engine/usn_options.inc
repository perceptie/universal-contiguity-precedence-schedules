enum ReductionMask { NoGate=1, NoPure=2, NoOdd=4, NoUnconfined=8,
                 NoFold=16, NoDepDom=32, NoStrength=64 };
thread_local int reduction_mask=NoUnconfined;
thread_local int core_mode=0; // 1 captures first unbranched residual, 2 lifts a supplied solution
thread_local Graph core_graph;
thread_local Ids core_labels,core_choice;
thread_local int core_offset=0;
thread_local std::int64_t extra_count[5]{};

