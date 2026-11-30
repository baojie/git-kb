---
id: revision-walk-and-pathspec
type: query
topic: QRY
genes: [GIT-MEM-001, GIT-QRY-001]
label: "The history query engine: one traversal mechanism serving every command"
description: "'Reachable from these commits but not from those' is the common shape of almost every read operation in Git: log, the objects to send when packing, garbage collection, binary search, rebase. They all share one traversal engine: the caller fills a structure describing the query (starting points, exclusion points, path limits, ordering), the engine uses flags on objects for set operations, chooses 'streaming' or 'compute the whole set first and then output' as needed, and emits one commit at a time; the boundary of the exclusion set is decided by a date heuristic plus a small margin, a known approximation; when pruning history by path, commits that 'did not touch these paths' are marked TREESAME; path limiting itself is a small language with magic prefixes; flag bits are registered and allocated project-wide."
---
Writing an immutable history is only half the job; the other half is **querying**: which commits does this branch have that the mainline does not? Which objects must be sent to the other side? In which commits was this file changed? In Git these questions are all reduced to the same kind of query: given some starting points and some exclusion points, find the commits "reachable from the starting points but not from the exclusion points", then filter by path, time, author, and other conditions. [[dag-and-merge]] covers finding common ancestors, and [[commit-graph-reachability]] covers derived indexes that make traversal faster; this chapter covers the layer between them: **the general history traversal engine**. Its architectural lesson is to separate "describing a query" from "executing a query", letting more than twenty commands share one executor, and letting the executor choose streaming or batch by the nature of the query.

## The problem it solves

- Many commands must answer "commits that A has and B does not"; writing it once per command is repetitive and easily leads to inconsistent semantics.
- History may have millions of commits, and when only the first ten results are needed, it should not traverse the entire history first.
- Some queries cannot be answered in a streaming way: the complete exclusion set must be known first to determine which commits to output.
- "Only commits that changed certain paths" requires skipping unrelated commits during traversal while keeping the remaining commits connected into a comprehensible history.
- Traversal needs to mark objects (seen, excluded, output), and objects are memory structures shared across the whole process, so several algorithms may mark them at the same time.
- Path selection conditions include not only prefixes but also globbing, case-insensitivity, exclusion, and filtering by attribute.

## Code map

- Flags: `SEEN`, `UNINTERESTING`, `TREESAME`, `SHOWN`, `BOUNDARY`, `ADDED`, and so on used for traversal ([`git@03b4152:revision.h#L32-L39`](https://github.com/git/git/blob/03b4152/revision.h#L32-L39)); each object header has 29 flag bits ([`git@03b4152:object.h#L159-L164`](https://github.com/git/git/blob/03b4152/object.h#L159-L164)); the registry of which bits each module across the project occupies ([`git@03b4152:object.h#L65-L90`](https://github.com/git/git/blob/03b4152/object.h#L65-L90)).
- Two-step interface: the preparation stage turns the pending starting points into a commit queue, applying limiting, topological sorting, and merge simplification as needed ([`git@03b4152:revision.c#L4016-L4075`](https://github.com/git/git/blob/03b4152/revision.c#L4016-L4075)); afterwards each call takes out one commit ([`git@03b4152:revision.c#L4743-L4801`](https://github.com/git/git/blob/03b4152/revision.c#L4743-L4801)).
- Choice of traversal mode: five kinds, reflog, topo, limited, no-walk, and streaming ([`git@03b4152:revision.c#L4415-L4434`](https://github.com/git/git/blob/03b4152/revision.c#L4415-L4434)); the main loop for taking the next commit: in streaming mode, parents are put into a priority queue as commits are taken ([`git@03b4152:revision.c#L4436-L4510`](https://github.com/git/git/blob/03b4152/revision.c#L4436-L4510)).
- Limiting (compute the whole set first): process with a priority queue ordered by commit date, propagate the exclusion mark to parents, and after hitting an excluded commit use a "margin" to decide when to stop ([`git@03b4152:revision.c#L1446-L1522`](https://github.com/git/git/blob/03b4152/revision.c#L1446-L1522)); the margin is 5, and the judgment "is there still a commit worth continuing for" ([`git@03b4152:revision.c#L1303-L1328`](https://github.com/git/git/blob/03b4152/revision.c#L1303-L1328)).
- Pruning history by path: compare the tree under the limited paths against the parent, and mark `TREESAME` if identical ([`git@03b4152:revision.c#L965-L1118`](https://github.com/git/git/blob/03b4152/revision.c#L965-L1118)).
- Object traversal after commits: expand trees and file objects on top of the commit sequence ([`git@03b4152:list-objects.c#L377-L424`](https://github.com/git/git/blob/03b4152/list-objects.c#L377-L424)).
- Clearing flags ([`git@03b4152:revision.c#L3720-L3724`](https://github.com/git/git/blob/03b4152/revision.c#L3720-L3724), [`git@03b4152:object.c#L532-L541`](https://github.com/git/git/blob/03b4152/object.c#L532-L541)).
- Pathspec magic: from the repository top level, literal, glob, case-insensitive, exclude, by attribute ([`git@03b4152:pathspec.h#L7-L13`](https://github.com/git/git/blob/03b4152/pathspec.h#L7-L13), [`git@03b4152:pathspec.c#L105-L112`](https://github.com/git/git/blob/03b4152/pathspec.c#L105-L112)).

## Key design decisions

### 1. A query is a data structure, execution is a two-step interface

**Approach**: The caller first fills a structure describing the query (starting points, exclusion points, path limits, ordering, various filter switches), then calls the "prepare" function, after which it repeatedly calls the "get next" function, getting one commit each time until empty is returned ([`git@03b4152:revision.c#L4016-L4075`](https://github.com/git/git/blob/03b4152/revision.c#L4016-L4075), [`git@03b4152:revision.c#L4743-L4801`](https://github.com/git/git/blob/03b4152/revision.c#L4743-L4801)). In this repository's source tree, 29 source files call the prepare function: log, packing, reclamation, bisect, rebase, bundles, and others are among them (this number comes from a search of the source).

**Why**: Turning "what to query" into data means command-line parsing and each command's special needs are just filling fields into this structure; there is only one executor, so semantics are naturally consistent: the commits shown by `log A..B` and the commits sent when packing `A..B` are the same set. The iterator-style interface lets the caller stop at any time (only the first N) and lets output be streamed.

**Cost**: This query structure has accumulated a large number of fields and switches over time, their interactions are complex, and the behavior of some combinations can only be pinned down by tests.

### 2. Use flags on objects for set operations, and register bit ownership in one place

**Approach**: Each in-memory object header reserves 29 flag bits ([`git@03b4152:object.h#L159-L164`](https://github.com/git/git/blob/03b4152/object.h#L159-L164)). The traversal engine uses some of them to mean "seen", "uninteresting (in the exclusion set)", "unchanged relative to the parent", "already output", "boundary", and so on ([`git@03b4152:revision.h#L32-L39`](https://github.com/git/git/blob/03b4152/revision.h#L32-L39)). The exclusion set is computed by marking the exclusion points as uninteresting and then propagating this mark along parent pointers ([`git@03b4152:revision.c#L1446-L1522`](https://github.com/git/git/blob/03b4152/revision.c#L1446-L1522)). `object.h` has a summary table in comments listing which bits each source file occupies ([`git@03b4152:object.h#L65-L90`](https://github.com/git/git/blob/03b4152/object.h#L65-L90)). Flags must be cleared after use ([`git@03b4152:revision.c#L3720-L3724`](https://github.com/git/git/blob/03b4152/revision.c#L3720-L3724), [`git@03b4152:object.c#L532-L541`](https://github.com/git/git/blob/03b4152/object.c#L532-L541)).

**Why**: For set operations on a graph that may have millions of nodes, storing set membership directly on the nodes is the most economical approach: a membership test is just a bit test and needs no extra hash table. When the same commit is reached by multiple paths, the "seen" bit guarantees it is processed only once. Bits are a scarce shared resource, and several algorithms may mark the same batch of objects at the same time, so a summary table is needed to prevent two modules from using the same bit for different meanings.

**Cost**: Flags are process-level mutable state: two consecutive traversals in the same process must clear the previous flags first, and forgetting to clear them is a classic class of defect; it also makes traversal hard to parallelize and hard to library-ize (see [[c-api-hygiene]]). The number of bits is limited, and the registry is maintained by hand. When more per-object data is needed, a side table is used (see [[side-tables-commit-slab]]).

### 3. Stream when possible, batch only when the whole set is required

**Approach**: The engine chooses one of five modes by the nature of the query ([`git@03b4152:revision.c#L4415-L4434`](https://github.com/git/git/blob/03b4152/revision.c#L4415-L4434)). When there is no exclusion point and no topological order is required, it streams: maintain a priority queue ordered by commit date, take out a commit, put its parents into the queue, and return it immediately ([`git@03b4152:revision.c#L4436-L4510`](https://github.com/git/git/blob/03b4152/revision.c#L4436-L4510)). When there are exclusion points, it uses the "limited" mode: the complete result list is computed in the preparation stage, and afterwards it is just popped one by one ([`git@03b4152:revision.c#L4016-L4075`](https://github.com/git/git/blob/03b4152/revision.c#L4016-L4075)). When a topological order is required but limiting is not, it uses an incremental topological traversal.

**Why**: The benefit of streaming is that the latency of the first result is independent of the total history length; when viewing `log` in a pager, only the part needed on screen is computed. But "reachable from B and not from A" cannot be decided at the moment a commit is seen: whether it is excluded depends on whether the exclusion mark will propagate from another path, so the boundary must be found first. Letting the engine choose the strategy by the query means the caller need not know these differences, and the interface is always "get next".

**Cost**: The cost model behind the same interface is completely different, and adding a seemingly harmless option (for example one exclusion point) can turn a streaming query into a full computation; such performance cliffs are opaque to users.

### 4. The boundary of the exclusion set uses a date heuristic plus a margin, an explicitly stated approximation

**Approach**: The limiting stage processes from newest to oldest by commit date. When the taken commit is already "uninteresting", it checks whether the queue still has interesting commits; if not, it does not stop immediately but looks at a few more: the margin constant is 5, decremented for each uninteresting commit encountered, and restored whenever a newer or interesting commit is found ([`git@03b4152:revision.c#L1303-L1328`](https://github.com/git/git/blob/03b4152/revision.c#L1303-L1328), [`git@03b4152:revision.c#L1446-L1522`](https://github.com/git/git/blob/03b4152/revision.c#L1446-L1522)).

**Why**: Ordering by date assumes "a parent is never later than its child", but commit times are declared by the writer themselves (see [[ident-and-time-recording]]), and clock skew occasionally breaks this assumption: a commit that should be excluded is ordered later because of an anomalous date, and the exclusion mark has not yet reached it. Looking at a few more is a cheap defense against such skew. It is not a strictly correct algorithm but an engineering compromise that is "almost always right and fast"; truly eliminating this problem relies on a topological level that does not depend on the clock (see the generation numbers in [[commit-graph-reachability]]).

**Cost**: On histories with severe clock skew, the result may include commits that should have been excluded. This is a heuristic made explicit in the code with a named constant, not a hidden assumption.

### 5. Pruning history by path: mark the commits that "did not change"

**Approach**: With path limiting, the engine compares each commit with its parent on the trees under these paths: if identical, it is marked `TREESAME`, meaning the commit contributes nothing to the paths of interest; if a merge commit is identical to one parent, it continues along that parent and prunes the other parents ([`git@03b4152:revision.c#L965-L1118`](https://github.com/git/git/blob/03b4152/revision.c#L965-L1118)). The comparison can first use a Bloom filter of changed paths to quickly rule out (see [[commit-graph-reachability]]).

**Why**: When a user asks for "the history of this file", they want the commits that changed it and the chronological relationship among them. Tree objects are content-addressed; if two commits have the same tree ID under a directory, nothing under it changed, and the comparison is extremely cheap (see [[object-model]]). Marking irrelevant commits rather than discarding them lets later steps rewrite the parent-child relationships accordingly, so the remaining commits still form a graph.

**Cost**: Merge simplification has several reasonable definitions; "by default follow the parent that is identical" hides changes merged in on the other side, hence several other options controlling the degree of simplification, with rather hard-to-understand semantics.

### 6. Path limiting is a small language

**Approach**: Path limiting is not just prefix matching. It carries optional "magic" prefixes: from the repository top level instead of the current directory, literal matching, glob matching, ignore case, exclude, filter by attribute ([`git@03b4152:pathspec.h#L7-L13`](https://github.com/git/git/blob/03b4152/pathspec.h#L7-L13), [`git@03b4152:pathspec.c#L105-L112`](https://github.com/git/git/blob/03b4152/pathspec.c#L105-L112)). The parsed path limit is a structure shared by the traversal engine, diffs, staging, and elsewhere.

**Why**: "Which paths to operate on" is a parameter common to almost every command; making it a unified small language gives all commands the same expressive power and consistent behavior at once. Magic is marked with explicit prefixes, keeping ordinary paths in their simplest form and avoiding confusion with special characters in file names. Filtering by attribute turns the attributes in [[attributes-per-path-policy]] into queryable conditions.

**Cost**: The stronger the language, the slower and harder to optimize the matching ([[sparse-checkout-and-cone]] narrows the description language separately for sparse checkout for exactly this reason); not every command supports all magic.

## Reusable conclusions

- **Reduce the various needs of reading history to one query shape** (a starting set minus an exclusion set, then filtered), and make it a shared executor; the query itself is data.
- **Iterator interface, with the execution strategy chosen by the engine according to the query's nature**: stream when possible, batch only when the whole set must be known first; and let users know which options change the cost model.
- **Storing flags on nodes for set operations** is fast, but flags are shared mutable state: there must be a unified allocation registry and a clearing convention.
- **Heuristics that depend on untrusted fields (such as declared time) must be explicitly named**, and an alternative path that does not depend on them should be provided.
- **Content addressing makes judging "this part did not change" nearly free**, and pruning history by range can build on it.
- **Make "which objects to operate on" a small language shared across the system**, with extensions expressed as explicit prefixes.

**When not to copy this**:

- On a server that needs to execute several queries concurrently, do not put traversal state in flags on shared objects; give each query its own visited set (a bitmap or hash set).
- Audit queries on a ledger require strictly correct, reproducible results and must not use heuristic boundaries that depend on declared time; use a topological level or an explicit sequence number instead.
- When there are few kinds of queries and the data volume is small, the complexity of a general query engine is not worth it; writing a dedicated traversal directly is clearer.

## Comparison with AOSA

- V2-006-062, V2-006-063: AOSA explains that commits form a DAG through parent pointers. This chapter explains the general mechanism for "asking questions" on this graph, which AOSA does not expand on.
- V2-006-080: AOSA mentions Git's toolbox-style design. The traversal engine is the most reused tool among them: `rev-list` exposes it directly as a command for other commands and scripts to combine.

## Related chapters

- [[git-inspired-architecture]]: the traversal engine is the query layer above the L1 history layer; the corresponding pattern chapter is [[pattern-causal-history-dag]].
- [[dag-and-merge]]: also uses flag coloring to find common ancestors.
- [[commit-graph-reachability]]: how generation numbers and Bloom filters speed up this chapter's traversal and path comparison.
- [[side-tables-commit-slab]]: the per-object side table when flags are not enough.
- [[ident-and-time-recording]]: the commit time that traversal ordering depends on is a declared value.
- [[packfile-and-delta]], [[gc-and-repack]]: how packing and reclamation use the same traversal to find object sets.
- [[sparse-checkout-and-cone]]: a counterexample of narrowing the path description language for performance.
- [[plumbing-porcelain]]: `rev-list` exposes the traversal engine as a low-level command.
- [[bisect-debugging-as-query]]: an example of using this traversal engine to find the bisect candidate set.
- [[blame-line-attribution]]: a query that traces provenance line by line on top of traversal.
