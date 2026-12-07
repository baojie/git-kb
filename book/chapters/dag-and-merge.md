---
id: dag-and-merge
type: history
topic: VER
genes: [GIT-VER-001, GIT-VER-002]
label: "The commit DAG, merge bases, and ort merging"
description: "Git's history is a DAG of commits linked by parent pointers; a merge first finds common ancestors on the graph, recursively combines several ancestors into one virtual ancestor, then does a three-way tree merge in memory, and only at the end touches the working tree."
---
Distributed version control has no global clock, so history can only be a directed acyclic graph: commits are nodes, `parent` lines are edges (see [[object-model]]). Merging must answer two questions: where the two lines of development diverged, and what each changed after the divergence. Git's approach is first to find the "best common ancestor" (merge base) on the DAG with a colored traversal. When there are several best ancestors, first merge them recursively into one virtual ancestor, then do a three-way merge based on it. In v2.56.1 all of this is done by `merge-ort`, which computes the result tree in memory first and only then decides whether to write it into the index (staging area) and the working tree.

## The problem it solves

Linear history cannot reliably record "which commits this merge already contains", and when the same branch is merged repeatedly it is easy to apply changes twice or miss them (V2-006-068) (V2-006-072). A DAG makes a merge an explicit multi-parent node, and "is some commit already in the branch" becomes a reachability question (V2-006-073).

But the reachability question itself can be expensive: a repository like the Linux kernel has millions of commits, and a naive two-way traversal can walk all the way to the root. Three-way merging has its own difficulties: criss-cross merges produce several equally good common ancestors; renames make "the same file" have different paths in the three trees; and when a merge fails, the working tree must not be left in a mess.

## Code map

- Common ancestors: `commit-reach.c` colors commits with the four object flag bits `PARENT1`, `PARENT2`, `STALE`, `RESULT` ([`git@03b4152:commit-reach.c#L17-L20`](https://github.com/git/git/blob/03b4152/commit-reach.c#L17-L20)); the core traversal is `paint_down_to_common` ([`git@03b4152:commit-reach.c#L187-L277`](https://github.com/git/git/blob/03b4152/commit-reach.c#L187-L277)), and removing candidates that are ancestors of each other is done in `remove_redundant` ([`git@03b4152:commit-reach.c#L544-L565`](https://github.com/git/git/blob/03b4152/commit-reach.c#L544-L565)).
- Generation number: the two upper-bound constants in `commit.h` ([`git@03b4152:commit.h#L12-L13`](https://github.com/git/git/blob/03b4152/commit.h#L12-L13)), with the definition written in the design document [`git@03b4152:Documentation/technical/commit-graph.adoc#L41-L82`](https://github.com/git/git/blob/03b4152/Documentation/technical/commit-graph.adoc#L41-L82).
- Merge strategy: the file-header comment of `merge-ort.c` ([`git@03b4152:merge-ort.c#L1-L14`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1-L14)); the recursive virtual ancestor is in `merge_ort_internal` ([`git@03b4152:merge-ort.c#L5313-L5401`](https://github.com/git/git/blob/03b4152/merge-ort.c#L5313-L5401)); the three-way traversal callback is `collect_merge_info_callback` ([`git@03b4152:merge-ort.c#L1259-L1400`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1259-L1400)); merging file contents finally lands in `ll_merge` ([`git@03b4152:merge-ort.c#L2161-L2163`](https://github.com/git/git/blob/03b4152/merge-ort.c#L2161-L2163)).
- In-memory merge separated from writing to disk: the two interface groups `merge_incore_*` and `merge_switch_to_result` in `merge-ort.h` ([`git@03b4152:merge-ort.h#L113-L134`](https://github.com/git/git/blob/03b4152/merge-ort.h#L113-L134)).
- Entry points: `git merge` wires all three strategy names `recursive`, `subtree`, `ort` to ort ([`git@03b4152:builtin/merge.c#L800-L801`](https://github.com/git/git/blob/03b4152/builtin/merge.c#L800-L801)); the plumbing command `merge-tree` calls the in-memory merge interface directly ([`git@03b4152:builtin/merge-tree.c#L468-L490`](https://github.com/git/git/blob/03b4152/builtin/merge-tree.c#L468-L490)).

## Key design decisions

### 1. Find common ancestors on the DAG with a two-color paint using flag bits

**Approach**: Mark one side `PARENT1` and the other side (which may be several commits) `PARENT2`, and put them into a priority queue ordered by generation number and commit time. Take one commit at a time and pass its color to its parents. A commit that carries both colors is a common ancestor; record it in the result and mark it `RESULT`, and its ancestors are then marked `STALE`, meaning "already covered by a nearer common ancestor" and no longer a candidate ([`git@03b4152:commit-reach.c#L214-L268`](https://github.com/git/git/blob/03b4152/commit-reach.c#L214-L268)). If the queue is ordered by generation number and the caller wants only one result, it can exit early once the first is found ([`git@03b4152:commit-reach.c#L229-L240`](https://github.com/git/git/blob/03b4152/commit-reach.c#L229-L240)). Finally `remove_redundant` drops the candidates that are ancestors of one another ([`git@03b4152:commit-reach.c#L544-L565`](https://github.com/git/git/blob/03b4152/commit-reach.c#L544-L565)).

**Why**: The flag bits live directly in the flags field of `struct object` (see [[object-model]]), so no extra hash table is needed; wherever the traversal goes, it marks. Color propagation merges "walk from both ends and intersect" into a single traversal.

**Cost**: Flag bits are process-level global state and must be cleaned up when done (`clear_commit_marks`), or the next query reads dirty marks. This is also one of the reasons much of Git's internals is not reentrant and hard to turn into a library (see [[plumbing-porcelain]]).

### 2. Add a pruning condition to traversal with generation numbers

**Approach**: The commit-graph file pre-stores a generation number for each commit. v1 is the topological level (roots are 1, others are the maximum parent level plus 1); v2 is the corrected commit time (the larger of its own commit time and the maximum parent value plus 1) ([`git@03b4152:Documentation/technical/commit-graph.adoc#L41-L82`](https://github.com/git/git/blob/03b4152/Documentation/technical/commit-graph.adoc#L41-L82)). Both satisfy the same monotonicity property, but only for two commits whose generation numbers are finite and comparable: **an ancestor's generation number is never larger than its descendant's**. Equivalently, if `g(A) < g(B)`, then `B` cannot be an ancestor of `A`; the smaller number is the older side, not the newer one. Equality does not prove ancestry in either direction, and the saturated or unknown values (`GENERATION_NUMBER_V1_MAX`, `GENERATION_NUMBER_INFINITY`, `GENERATION_NUMBER_ZERO`) are not part of a strict order, so the comparison cannot be used for pruning. Concretely, for "is `A` an ancestor of `B`", with `N = g(A)`, a walk from `B` may stop only once every frontier commit has generation at most `N`; if no candidate has a finite value, `remove_redundant` falls back to the algorithm that does not use generation numbers ([`git@03b4152:commit-reach.c#L544-L563`](https://github.com/git/git/blob/03b4152/commit-reach.c#L544-L563)). The priority queue of `paint_down_to_common` orders first by generation number and then by commit time ([`git@03b4152:commit-reach.c#L199-L211`](https://github.com/git/git/blob/03b4152/commit-reach.c#L199-L211)).

**Why**: Raw commit time is unreliable; a machine with a wrong clock can create a commit "earlier than its parent", and a traversal ordered only by time will go the wrong way or too far. A generation number is an order guaranteed to be monotonic along parent edges, so the traversal can safely stop when every commit at the frontier has a generation number no larger than the target's. A number larger than the target's proves nothing is hidden below it; a number equal to or below it does not by itself prove ancestry, which is why the code keeps walking until the lower-bound condition holds.

**Cost**: Generation numbers require maintaining an extra commit-graph file, which is derived data outside the object database and may be stale or missing; the code is full of fallback paths for "no generation number" (`GENERATION_NUMBER_INFINITY`) ([`git@03b4152:commit.h#L12-L13`](https://github.com/git/git/blob/03b4152/commit.h#L12-L13)). The coexistence of v1 and v2 also means two sets of upper bounds and compatibility logic.

### 3. With several common ancestors, first merge them into one virtual ancestor

**Approach**: `merge_ort_internal` collects all merge bases, and if there are none it builds a virtual commit from the empty tree. When there are several, it merges them recursively pairwise in turn, wrapping each result as a virtual commit `merged tree` with the two as parents, recording the ancestor name as `merged common ancestors`; branch names inside the recursion are temporarily changed to `Temporary merge branch 1/2`. Only at the end does it do a single non-recursive three-way merge of the two branch heads against this synthesized ancestor ([`git@03b4152:merge-ort.c#L5313-L5401`](https://github.com/git/git/blob/03b4152/merge-ort.c#L5313-L5401)).

**Why**: After criss-cross merges there are several "equally good" common ancestors, and picking any one of them may reopen a conflict the other side had already resolved. Merging the ancestors first gives a base closer to what both sides really share. This is where the recursive strategy's name comes from, and ort keeps the same semantics ([`git@03b4152:merge-ort.c#L1-L14`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1-L14)).

**Cost**: The inner merges can themselves conflict; conflict markers are written verbatim into the virtual ancestor's files and then take part in the outer merge, and the nested conflict markers the user finally sees are hard to read. The recursion depth depends on the shape of history, and in the worst case the cost is unpredictable.

### 4. Resolve trivially by OID first, drill down only when necessary

**Approach**: The three-way traversal takes, for each path, the entries in the ancestor, our side and their side all at once ([`git@03b4152:merge-ort.c#L1259-L1270`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1259-L1270)), and compares mode and OID first: if all three are equal, take the ancestor version; if the two sides are the same, take either side; if one side is unchanged, take the other side ([`git@03b4152:merge-ort.c#L1284-L1294`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1284-L1294), [`git@03b4152:merge-ort.c#L1353-L1400`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1353-L1400)). A comment notes specifically that the last two apply only to files; directories cannot be short-circuited this way, because a directory may hide the source or target of a rename.

**Why**: Content addressing guarantees that the same OID means the same content (V2-006-027), so most paths need not have their content read. If a subtree is unchanged on both sides, one comparison skips the whole subtree.

**Cost**: Rename detection breaks this short-circuit: to know "the other side renamed `a.c` to `b.c`", the candidate files' contents must be read and compared. For this ort maintains deferred structures such as `possible_trivial_merges`, expanding a directory only when rename detection really needs it ([`git@03b4152:merge-ort.c#L91-L125`](https://github.com/git/git/blob/03b4152/merge-ort.c#L91-L125)), and the code complexity is considerable.

### 5. The merge is completed in memory; writing to disk is a separate step

**Approach**: `merge_incore_nonrecursive` and `merge_incore_recursive` produce only the result tree and conflict information, and the header comment states "working tree and index are untouched"; a separate `merge_switch_to_result` is responsible for writing the result into the index and the working tree ([`git@03b4152:merge-ort.h#L113-L134`](https://github.com/git/git/blob/03b4152/merge-ort.h#L113-L134)). Conflict paths are stored in the index as stage 1/2/3 (see [[refs-and-index]]).

**Why**: Whether the merge can complete cleanly is known before touching the working tree. `merge-tree` can compute the merge result directly in a bare repository or on the server side without a working tree ([`git@03b4152:builtin/merge-tree.c#L468-L490`](https://github.com/git/git/blob/03b4152/builtin/merge-tree.c#L468-L490)), and rebase and cherry-pick can also do several in-memory merges in a row and write the working tree only once at the end.

**Cost**: The whole result tree must be built in memory, so a merge in a very large repository takes considerable memory. The old recursive implementation has been deleted from the source tree, and `git merge -s recursive` actually runs ort ([`git@03b4152:builtin/merge.c#L800-L801`](https://github.com/git/git/blob/03b4152/builtin/merge.c#L800-L801)); scripts that depend on edge-case behavior of the old implementation may get different results.

## Reusable conclusions

- **To find "common ancestors" on a DAG, use multi-color marking plus one priority-queue traversal**; it is cheaper than two BFS runs that intersect, and the colors can go directly into a node's bit fields.
- **Precompute a monotonic "generation number" for a DAG**, and a "can X reach Y" query can be pruned, provided both endpoints have finite, comparable numbers; unknown or saturated values must fall back to a full walk. Dependency graphs of build systems, workflow engines and causal logs all apply.
- **For comparisons that can be short-circuited by content hash, short-circuit first and drill down as needed.**
- **Separate "computing the result" from "applying the result"**: first obtain the complete result and conflict list in memory, then write to disk in one go. On failure there is no half-finished state.

**When not to copy this**:

- When history has no reliable parent-child relation (for example a backup system with only snapshots and no genealogy), or when the merge semantics are not "three-way merge of text lines" (for example structured documents, binary assets, CRDT commutative operations), merge base plus three-way merge gives no meaningful result, and a domain-specific merger or operational transformation should be used instead.
- For configuration data that only needs "last writer wins", introducing a DAG and recursive merging is over-engineering; a versioned CAS is enough (see [[refs-and-index]]).
- Process-level bit flags suit one-shot command-line tools; in long-running services or multithreaded libraries the same trick becomes a hazard of concurrency and reentrancy.

**For ledger systems**: The parent-pointer chain gives causality, that is, a partial order: it can prove "this record knows of that record", but cannot answer "which of two records that do not know of each other came first". For a ledger to have a total order there must be a sequencer (a single primary node, a consensus protocol, or a server-side sequence number); it cannot be derived from the graph (see [[pattern-causal-history-dag]]). Two diverging ledgers also cannot be merged with a textual three-way merge: the merge rules are business rules (the balance may not go negative, the same entry may not be recorded twice), and domain logic should adjudicate them, handing conflicts to a human in structured form (see [[merge-and-conflict-resolution]]).

## Comparison with AOSA

- V2-006-023, V2-006-026: AOSA says a commit may have zero or more parents, and both history and content are stored as a DAG. This corresponds to `parse_commit_buffer` looping over the `parent` lines (see [[object-model]]).
- V2-006-068, V2-006-072, V2-006-073: AOSA uses the example of repeatedly merging Subversion branches to explain the problems of linear history and how a DAG handles them. The code-level answer is `paint_down_to_common` plus recursive merging of multiple ancestors.
- V2-006-074, V2-006-075: AOSA points out that it is hard to determine "which commits belong to which branch", and that cherry-pick can handle simple cases. A cherry-pick is essentially also an in-memory three-way merge: the cherry-picked commit's parent is the base, the cherry-picked commit is their side, and the current `HEAD` is our side; a revert swaps the base and their side ([`git@03b4152:sequencer.c#L2386-L2408`](https://github.com/git/git/blob/03b4152/sequencer.c#L2386-L2408)), then calls `merge_incore_nonrecursive` and `merge_switch_to_result` ([`git@03b4152:sequencer.c#L783-L793`](https://github.com/git/git/blob/03b4152/sequencer.c#L783-L793)).
- When AOSA was written, Git used the recursive strategy by default; in v2.56.1 ort has taken over completely, and the old implementation file no longer exists in the source tree.

## Related chapters

- [[git-inspired-architecture]]: overview of the architectural pattern drawn from this chapter; the corresponding pattern chapter is [[pattern-causal-history-dag]].
- [[object-model]]: parent pointers and the precondition for OID short-circuiting.
- [[refs-and-index]]: the stage representation of conflicts in the index.
- [[plumbing-porcelain]]: `merge-tree` exposes the in-memory merge as plumbing.
- [[packfile-and-delta]]: like the bitmap, commit-graph is a derived acceleration structure outside the object database.
- [[revision-walk-and-pathspec]]: the general history traversal engine and path limiting.
- [[side-tables-commit-slab]]: where the temporary data attached to commits during traversal is kept.
