#ifndef USN_OPT_H
#define USN_OPT_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct usn_model usn_model;
enum usn_search_flag {
    USN_LAZY_CACHE=1, USN_CYCLE_LB=2, USN_MULTI_CUT=4, USN_SCC_CONDENSE=8,
    USN_CORE_SWITCH=16, USN_BIDIR_BRANCH=32, USN_NT_KERNEL=64,
    USN_DYNAMIC_DECOMPOSITION=128, USN_STRUCTURAL_REDUCE=256, USN_DEFAULT_SEARCH=511
};
enum usn_disabled_reduction {
    USN_NO_NT_GATE=1, USN_NO_PURE_KERNEL=2, USN_NO_ODD_BOUND=4,
    USN_NO_UNCONFINED_2NB=8, USN_NO_DEG2_FOLD=16, USN_NO_DEP_DOM_TWIN=32,
    USN_NO_CONFLICT_HORN_FP=64, USN_DEFAULT_DISABLED=USN_NO_UNCONFINED_2NB
};

/* Owners are dense 0..owners-1, or -1 for outside events. The declaration is
   a DAG. releases has one index per candidate. Edges are packed endpoint pairs.
   On failure, constructors return NULL and guarded functions return -1.
   usn_error returns the last error for the calling thread. After a native
   time_limit failure, free the interrupted handle and construct a fresh model
   before retrying. Counters can still be read before freeing the handle. */
const char *usn_error(void);
usn_model *usn_new(int events, int owners, const int *event_owner,
                   const int *releases, int edge_count, const int *edges);
void usn_free(usn_model *model);
void usn_deadline(usn_model *model, double remaining_seconds);
int usn_select(usn_model *model, unsigned char *pool, int single_cut, int condense);
int usn_recognize(usn_model *model, const unsigned char *pool, int condense);
int usn_compile(usn_model *model);
int usn_solve(usn_model *model, const int64_t *weights, int flags, unsigned char *selected);

/* The caller allocates one byte per owner for selected. Compiled rows are
   (head, support1, support2), with -1 for absent support. A kept head needs a
   kept support. root=-1 maximizes unit cardinality. Otherwise only root has
   positive weight. Values, support arity, graph endpoints, and buffer sizes
   must match the model. */
int usn_compiled(usn_model *model, int row_count, const int *rows, int edge_count,
                 const int *edges, int unary, int root, int bidirectional,
                 unsigned char *selected);
int usn_flow_approx(usn_model *model, const int64_t *weights, unsigned char *twice_labels,
                    int64_t *twice_lower_bound);

/* Query the row/pair count first with a NULL output, then allocate 3 or 2
   integers per result. Reachability uses events*ceil(events/64) words. */
int usn_rules(usn_model *model, int certificates, int *triples);
int usn_covers(usn_model *model, int *pairs);
int usn_conflicts(usn_model *model, int *pairs);
void usn_reach(usn_model *model, uint64_t *words);
int usn_scc(usn_model *model, const unsigned char *pool, int *labels);
int usn_cycle(usn_model *model, const unsigned char *pool, int *owner_ids);
void usn_stats(usn_model *model, int64_t *out29);
double usn_basis_seconds(usn_model *model);

/* Thread-local configuration and diagnostic counters. Mode 0 is regular solve,
   1 captures the first unbranched residual, and 2 lifts residual owner IDs. */
void usn_options(int disabled, int mode, int choice_count, const int *choice);
int usn_root_core(int *pairs, int *size_and_offset);
void usn_next_stats(int64_t *out10);
void usn_kernel_stats(int64_t *out5);

#ifdef __cplusplus
}
#endif
#endif
