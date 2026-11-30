---
id: GIT-VER-001
topic: VER
checklist_row: 6
title: "History as a DAG"
chapters: [dag-and-merge, pattern-causal-history-dag]
description: "Record causality as parent pointers inside immutable records, so history is a verifiable DAG and questions about inclusion become reachability queries."
born: 2026-11-30
---

## The design question

Replicas have no shared clock, so a timestamp cannot say which of two writes came first, and a linear chain cannot express that two lines of development were both included. The temptation is to order records by time or by an assigned number, which reintroduces a center and lies under clock skew. Should history be a line, or a graph of causal references?

## Git's answer

Parent pointers live inside the record, so they take part in the hash and history is tamper-evident. A commit writes `tree`, then zero or more `parent` lines, then author and committer; a merge is simply a commit with several parents, and the parser loops over the parent lines. "Is this change already included" becomes a reachability question, and "do two replicas share this history" becomes a comparison of head IDs.

Common ancestors are found with one multi-color traversal: one side is painted `PARENT1`, the other `PARENT2`, a priority queue ordered by generation number and commit time propagates the colors, a node carrying both is a common ancestor, and its ancestors are marked `STALE` and dropped. `remove_redundant` then removes candidates that are ancestors of one another. Generation numbers come from the derived commit-graph: v1 is the topological level, v2 the corrected commit time, both monotonic so a smaller generation cannot be an ancestor of a larger one, which prunes traversal and answers many "no" queries directly.

## Evidence

- `git@03b4152:commit.c#L1677-L1698` — a commit writes `tree` and then its `parent` lines, so a merge is a record with multiple parents.
- `git@03b4152:commit.c#L538-L577` — parsing loops over consecutive `parent` lines, which is how the graph is rebuilt from bytes.
- `git@03b4152:commit-reach.c#L17-L20` — the four object flag bits used as traversal colors.
- `git@03b4152:commit-reach.c#L214-L268` — the paint traversal records common ancestors and marks their ancestors stale.
- `git@03b4152:commit-reach.c#L544-L565` — `remove_redundant` drops candidates that are ancestors of one another.
- `git@03b4152:Documentation/technical/commit-graph.adoc#L41-L82` — generation numbers are monotonic, so they safely prune ancestor queries.

## Cost

Reachability on millions of commits is expensive without derived data, and the generation numbers themselves live in a commit-graph that can be stale or missing, forcing fallback paths. The traversal colors are process-global flag bits that must be cleaned up, which makes the code non-reentrant. A DAG gives only a partial order: it proves that one record knows of another, but cannot order two records that do not know of each other. It also does not answer "which commits belong to which branch" without additional conventions.

## When not to

- History has no reliable parent relation, such as a backup system of independent snapshots: there is no graph to query.
- The system needs a total order, such as balances or inventory: a DAG supplies causality only, and an orderer must decide the final sequence.
- A single writer never forks: a linked list pointing at the previous record is enough, with no merge-base algorithm.
- Operations are commutative and concurrent editing is real-time: CRDTs or operational transformation fit better than periodic three-way merging.

## Related genes

- [GIT-VER-002](GIT-VER-002-merge-semantics.md) — a DAG makes merges explicit, and merge semantics decides what the multi-parent node means.
- [GIT-QRY-001](GIT-QRY-001-history-query-engine.md) — traversal over this graph is the query engine.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — generation numbers are a rebuildable index over the DAG.
- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — refs are the small mutable pointers that select heads in the graph.
