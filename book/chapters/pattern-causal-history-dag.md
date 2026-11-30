---
id: pattern-causal-history-dag
type: pattern
topic: ARCH
genes: [GIT-VER-001]
label: "Pattern: Causal History DAG and Compute-Then-Apply Merging"
description: "Express \"who is based on whom\" with parent pointers inside immutable records, so history is a DAG; merging first finds common ancestors on the graph, then does a three-way comparison, computes the whole result in memory before applying it at once; a monotonic \"generation\" prunes graph queries."
---
This is the L1 layer of [[git-inspired-architecture]]. A multi-replica system has no global clock, so "who came first" can only be expressed through causality: each new record states which old records it is based on. These parent pointers live inside immutable records (see [[pattern-content-addressed-store]]), so history becomes a verifiable directed acyclic graph. Merging, rollback, and auditing "which changes this result contains" all become queries on the graph. For Git's implementation details, see [[dag-and-merge]].

## The problem it solves

- After multiple replicas write independently, how do you know where they forked?
- After a merge, how do you avoid re-applying the same change at the next merge?
- When the graph is large (millions of nodes), how do you answer "is A an ancestor of B" quickly?
- A merge can fail or conflict; how do you ensure a failure leaves no half-finished product?

## Code map: how Git does it

| Design point | Git's implementation |
|---|---|
| Parent pointers written in the record | A commit writes `tree` then `parent` in order ([`git@03b4152:commit.c#L1677-L1698`](https://github.com/git/git/blob/03b4152/commit.c#L1677-L1698)), read line by line when parsing ([`git@03b4152:commit.c#L538-L577`](https://github.com/git/git/blob/03b4152/commit.c#L538-L577)) |
| Common ancestors | Two-color marking plus a priority-queue traversal ([`git@03b4152:commit-reach.c#L17-L20`](https://github.com/git/git/blob/03b4152/commit-reach.c#L17-L20), [`git@03b4152:commit-reach.c#L214-L268`](https://github.com/git/git/blob/03b4152/commit-reach.c#L214-L268)) |
| Pruning redundant candidates | `remove_redundant` ([`git@03b4152:commit-reach.c#L544-L565`](https://github.com/git/git/blob/03b4152/commit-reach.c#L544-L565)) |
| Monotonic generation | Topological level / corrected commit date ([`git@03b4152:Documentation/technical/commit-graph.adoc#L41-L82`](https://github.com/git/git/blob/03b4152/Documentation/technical/commit-graph.adoc#L41-L82)) |
| Multiple common ancestors | Recursively synthesize a virtual ancestor ([`git@03b4152:merge-ort.c#L5313-L5401`](https://github.com/git/git/blob/03b4152/merge-ort.c#L5313-L5401)) |
| Short-circuit by ID | Three-way entries compare mode and OID first ([`git@03b4152:merge-ort.c#L1284-L1294`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1284-L1294), [`git@03b4152:merge-ort.c#L1353-L1400`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1353-L1400)) |
| Compute then apply | `merge_incore_*` does not touch the working tree; only `merge_switch_to_result` writes to disk ([`git@03b4152:merge-ort.h#L113-L134`](https://github.com/git/git/blob/03b4152/merge-ort.h#L113-L134)) |
| Conflict as state | the index (staging area) records conflicts with stage 1/2/3 ([`git@03b4152:read-cache-ll.h#L34-L37`](https://github.com/git/git/blob/03b4152/read-cache-ll.h#L34-L37)) |

## Key design decisions

### 1. Put causality in the immutable record, not in a table beside it

The parent pointer is part of the record's content, so it takes part in the hash: change any historical record and its ID and all its descendants' IDs change. This makes history **tamper-evident**, and lets "do two replicas have the same stretch of history" be answered by comparing head IDs alone. A merge record has multiple parent pointers, so the merge relation is a first-class citizen and does not have to be guessed from the commit message or external metadata (V2-006-023).

### 2. "Find common ancestors" is one multi-color traversal

Paint the two ends with different colors and propagate along parent pointers; a node carrying both colors is a common ancestor, and its ancestors are marked "obsolete" and dropped from the candidate set ([`git@03b4152:commit-reach.c#L214-L268`](https://github.com/git/git/blob/03b4152/commit-reach.c#L214-L268)). This is far cheaper than two full traversals followed by an intersection. In the implementation the marks sit directly in the nodes' bit fields, at the cost that the marks must be cleaned up after traversal and the code is not reentrant (see "the prices paid afterward" in [[git-inspired-architecture]]).

### 3. Prune with a monotonic "generation", do not trust the wall clock

The wall clock is wrong sometimes and goes backward, so a traversal ordered by time may go the wrong way. A generation is a monotonic order: a child's generation is always greater than its parent's, so a node with a smaller generation cannot have a node with a larger generation as its ancestor ([`git@03b4152:Documentation/technical/commit-graph.adoc#L41-L82`](https://github.com/git/git/blob/03b4152/Documentation/technical/commit-graph.adoc#L41-L82)). Git stores generations in a rebuildable derived file (see [[pattern-derived-indexes]]) and, when it is missing, falls back to a slower path that does not depend on generations ([`git@03b4152:commit-reach.c#L554-L563`](https://github.com/git/git/blob/03b4152/commit-reach.c#L554-L563)).

### 4. With multiple common ancestors, merge the ancestors first

After a criss-cross merge there may be several equally good common ancestors. Git does not pick one at random; it recursively merges them into a virtual ancestor and then does the final merge against it ([`git@03b4152:merge-ort.c#L5313-L5401`](https://github.com/git/git/blob/03b4152/merge-ort.c#L5313-L5401)). The general form of this decision is: **the merge base should be as close as possible to the state the two sides actually share**, otherwise conflicts already resolved reappear.

### 5. Compute the merge in memory first, then apply it once

`merge_incore_*` produces only the result tree and the conflict list, and the comment states explicitly that the working tree and the index (staging area) are unaffected ([`git@03b4152:merge-ort.h#L113-L134`](https://github.com/git/git/blob/03b4152/merge-ort.h#L113-L134)). A server can compute a merge without a working tree ([`git@03b4152:builtin/merge-tree.c#L468-L490`](https://github.com/git/git/blob/03b4152/builtin/merge-tree.c#L468-L490)); a run of successive merges (rebase) writes to disk only once at the end. The conflict itself is also state: the index (staging area) records the three versions of every conflicted path with stage bits ([`git@03b4152:read-cache-ll.h#L34-L37`](https://github.com/git/git/blob/03b4152/read-cache-ll.h#L34-L37)), so the user can resolve them one by one and tools can query them.

## Implementation recipe

```
record = { parents: [oid...], payload_root: oid, author, time, message }
oid    = put("record", record)                 # see the content-addressing pattern

merge(ours, theirs):
    bases = merge_bases(ours, theirs)          # multi-color traversal + generation pruning
    base  = bases[0] if len(bases) == 1 else fold(merge, bases)   # virtual ancestor
    result, conflicts = three_way(base.root, ours.root, theirs.root)  # pure function
    if conflicts: return Pending(result, conflicts)   # a conflict is queryable state
    new = put("record", {parents: [ours, theirs], payload_root: result, ...})
    return new                                # the caller moves the pointer with CAS
```

The core rule of three-way merging can be written as a table: all three the same take any; both sides the same take either; one side unchanged take the other; otherwise enter domain merging or report a conflict ([`git@03b4152:merge-ort.c#L1353-L1400`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1353-L1400)). Domain merging (text by line, JSON by key, tables by primary key) is a replaceable strategy.

## Tests and checks you must write

1. **DAG invariant**: any record's parents must already exist; no record may be its own ancestor (because the ID is determined by content, normal writes cannot form a cycle, but forged data must still be defended against).
2. **Merge-base test**: construct four graphs — linear, forked, criss-cross merge, and no common ancestor (empty base) — and check the merge base result.
3. **Merge commutativity**: `merge(a, b)` and `merge(b, a)` should produce the same result tree (the direction of conflict markers may differ).
4. **No-side-effect test**: when merge computation fails or conflicts, persistent state (pointers, working tree) must be exactly as it was before the call.
5. **Clock-skew test**: deliberately construct records with backward timestamps; reachability query results must not change.

## Reusable conclusions

- Suitable for: multi-replica collaborative editing, offline-first applications, branch review of configuration and infrastructure, branch experiments on datasets.
- A "merge" is an ordinary record with multiple parent pointers; reachability answers "which changes are already included".
- Prune graph queries with a monotonic generation; merge computes before applying; a conflict is queryable state.

**When not to copy this**:

- For systems that need a **total order** — ledgers, trading, inventory — a DAG gives only a partial order; an orderer (single primary, consensus protocol) must decide the final order, and the DAG can only express the causality of "proposals".
- In scenarios where operations are commutative and need real-time concurrency (collaborative text editing, counters), CRDTs or operational transformation give a better experience than "periodic three-way merging".
- For a system with a single writer that never forks, a linked list (each record points to the previous one) is enough; no merge base algorithm is needed.

## Comparison with AOSA

- V2-006-021, V2-006-023, V2-006-024: AOSA compares linear history with DAG history, showing that Git commits can have zero to many parents and support recording most merge history.
- V2-006-068, V2-006-073, V2-006-074: AOSA uses the Subversion example to show the problems of linear history under repeated merging, and also admits that "which commits belong to which branch" is still hard to determine in a DAG. This chapter writes that limitation into "when not to copy this".

## Related chapters

- [[git-inspired-architecture]]: where the L1 layer sits in the whole.
- [[dag-and-merge]]: Git's concrete implementation and its costs.
- [[pattern-content-addressed-store]]: why parent pointers are tamper-evident.
- [[pattern-immutable-core-mutable-pointers]]: how a merge result takes effect through CAS.
- [[pattern-derived-indexes]]: where generations are stored and what to do when they expire.

## See also in other codebases

- [PyTorch: Pattern: Record-by-Run Graph, Traverse by Dependency](https://pytorch.memify.wiki/#/wiki/pattern-define-by-run-graph) — autograd records immutable edges as operations execute, the same causal-graph shape Git builds from parent pointers, minus content addressing.

