---
id: GIT-QRY-001
topic: QRY
checklist_row: 39
title: "One history query engine for every command"
chapters: [revision-walk-and-pathspec]
description: "Reduce every read of history to one shape, a starting set minus an exclusion set then filtered, execute it through a prepare/get-next iterator that streams or batches by the nature of the query, and mark sets with registered flag bits on objects."
born: 2026-11-30
---

## The design question

Many operations ask the same thing: which commits are reachable from these tips but not from those, optionally limited to some paths. Writing a traversal per command makes the semantics drift apart, but a single general engine accumulates options and hides sharp cost changes. Some queries can answer the first hit immediately, while "reachable from B and not A" cannot decide a commit until the exclusion set is fully known. The design question is how to describe a query as data and let one executor choose the strategy.

## Git's answer

The caller fills a revision structure with starting points, exclusion points, path limits, ordering, and filter switches, then calls a prepare function that turns the pending tips into a ready commit queue, applying limiting, topological sorting, and merge simplification as configured. After preparation, each call to the get-next function returns one commit until empty. The engine chooses among several modes: streaming when there is no exclusion point, limited when the full exclusion set must be computed first, and topological or no-walk variants otherwise.

Set membership is stored in flag bits on the in-memory object headers: `SEEN`, `UNINTERESTING`, `TREESAME`, `SHOWN`, `BOUNDARY`, and others, with a comment table in `object.h` assigning bit ownership across modules so two algorithms do not collide. The boundary of the exclusion set is an explicit approximation: processing by commit date, after hitting an excluded commit the code keeps looking a small margin (a named constant of five) past the point where the queue seems empty, to absorb clock skew in declared times. Path-limited traversal compares the tree under the paths against the parent and marks a commit `TREESAME` when nothing changed, so irrelevant commits are pruned rather than dropped. Path limiting itself is a small language of magic prefixes.

## Evidence

- `git@03b4152:revision.c#L4016-L4075` — the prepare stage builds the commit queue, applying limiting and sorting.
- `git@03b4152:revision.c#L4743-L4801` — the get-next function yields one commit per call.
- `git@03b4152:revision.h#L32-L39` — the traversal flags such as `SEEN`, `UNINTERESTING`, and `TREESAME`.
- `git@03b4152:object.h#L65-L90` — a comment table registering which module owns which flag bit.
- `git@03b4152:revision.c#L1303-L1328` — the margin constant that decides how far past an excluded commit the walk keeps looking.
- `git@03b4152:revision.c#L965-L1118` — path-limited traversal marks a commit `TREESAME` when its tree under the paths matches the parent.
- `git@03b4152:pathspec.h#L7-L13` — the magic prefixes that make path limiting a small language.

## Cost

The query structure has accumulated many fields and switches whose interactions are complex, so some combinations are pinned only by tests. Flags are process-level mutable state that must be cleared between traversals, which makes the engine hard to parallelize and hard to turn into a reusable library. Adding a seemingly harmless option such as one exclusion point can turn a streaming query into a full computation, a performance cliff opaque to users. The date-based boundary is a heuristic and can include commits that should be excluded when clock skew is severe. Merge simplification has several reasonable definitions with hard-to-understand semantics.

## When not to

- A server running several queries concurrently: do not keep traversal state in shared flags; give each query its own visited set.
- Audit queries that need reproducible, strictly correct results: do not use a boundary heuristic that depends on declared time; use a topological level or explicit sequence number.
- A system with few query kinds and small data: a general engine is not worth its complexity; write the dedicated traversal directly.

## Related genes

- [GIT-VER-001](GIT-VER-001-history-dag.md) — the causal graph whose reachability the engine computes.
- [GIT-QRY-002](GIT-QRY-002-bisect-as-history-search.md) — bisect reduces its candidate set to one call of this engine.
- [GIT-MEM-001](GIT-MEM-001-side-tables.md) — per-object side tables for when the fixed flag bits are not enough.
- [GIT-VER-007](GIT-VER-007-author-and-time-recording.md) — the declared commit time this engine orders by and compensates for.
