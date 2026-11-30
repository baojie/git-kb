---
id: evolution-history-query
type: practice
topic: QRY
genes: ["GIT-QRY-001", "GIT-QRY-002", "GIT-QRY-003", "GIT-QRY-004", "GIT-QRY-005", "GIT-VER-005"]
label: "Evolution of history query: walk, bisect, blame, rename, patch-id"
description: "Rename detection and the revision walker arrived early, blame and libified revwalk in 2006, patch-id in 2007, a bisect subsystem in 2009, ref-filter in 2015, and sparse-index cooperation in 2021. The evolution shows queries moving from command-specific code to shared engines, and heuristics becoming part of the contract."
---
Once history exists, the system has to answer questions about it: what changed, who touched this line, which commit introduced a bug, is this the same change after a rebase, which refs match a pattern. Git's answer evolved from command-specific code to shared query engines. The history of this part is mostly a history of libification and of learning to live with heuristics.

## The problem this part solves

A history query has to traverse a DAG, filter by path or commit, and present a result that a human or a script can use. The same traversal is needed by `log`, `rev-list`, `blame`, `bisect`, `describe`, and `for-each-ref`. The design problem is to build one traversal engine that can serve many queries, to keep the query semantics stable when the engine changes, and to make the cost acceptable on large histories.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-05-21 | [git@427dcb4bc](https://github.com/git/git/commit/427dcb4bc) | Diff overhaul with copy/rename detection groundwork. |
| 2006-02-21 | [git@cbfb73d73](https://github.com/git/git/commit/cbfb73d73) | `git-blame`: line attribution becomes a first-class query. |
| 2006-02-25 | [git@ae563542b](https://github.com/git/git/commit/ae563542b) | Revision walking is libified; the walker becomes a reusable engine. |
| 2007-04-09 | [git@5d23e133d](https://github.com/git/git/commit/5d23e133d) | Patch-id is factored out of cherry/format-patch: a stable change identity. |
| 2009-03-26 | [git@a2ad79ced](https://github.com/git/git/commit/a2ad79ced) | Bisect code moves into its own file: history search gets a subsystem. |
| 2015-06-14 | [git@c95b758587](https://github.com/git/git/commit/c95b758587) | `ref-filter` moves out of `for-each-ref`: one ref query engine for many commands. |
| 2021-06-29 | [git@1ba5f4513](https://github.com/git/git/commit/1ba5f4513) | Checkout stops expanding sparse indexes: queries cooperate with sparse-index. |

## Turning points

### Rename detection and the first queries (2005–2006)

Rename detection arrives with the diff overhaul in 2005. It is a heuristic: compare file contents and paths, and infer a rename when the similarity is high enough. Blame (2006) attributes each line to the commit that last changed it, and the revision walker is libified in the same year. The early design establishes a pattern: the query is computed at read time, not stored in the object.

### Patch-id and bisect (2007–2009)

Patch-id gives a change a stable identity independent of its base, so a rebased commit can be recognized as "the same change". Bisect turns "which commit introduced this bug?" into a binary search over history, with a good/bad predicate supplied by the user or a script. Both are queries that build on the walker: patch-id needs a diff, bisect needs a traversal order.

### ref-filter (2015)

`ref-filter` moves the formatting and filtering of refs out of `for-each-ref` into a shared engine, so `branch`, `tag`, and other commands can use the same query language. This is a libification move: the command becomes a thin wrapper over a reusable query engine. The cost is that the query language and its edge cases become a public contract.

### Sparse-index cooperation (2021)

Checkout stops expanding sparse indexes, which means queries that used to assume a fully materialized index must learn about sparse directory entries. This is a late example of a representation change rippling into the query layer: the query engine is not isolated from the storage representation.

## What the evolution teaches

- **Queries start as porcelain and become libraries.** Revwalk, bisect, blame, and ref-filter all moved from command-specific code to shared engines.
- **Heuristics are part of the contract.** Rename detection, blame, and patch-id are similarity-based; their thresholds and fallbacks change results, so they need documentation and tests, not just an algorithm.
- **Queries need indexes to stay fast.** Blame, reachability, and `--contains` increasingly depend on commit-graph, bitmaps, and generation numbers.
- **A query engine must respect storage modes.** Sparse-index forced checkout-related queries to stop assuming a fully materialized index.
- **A query result can be an identity.** Patch-id turns a diff into a name, which is what `range-diff` and cherry-pick detection need.

## Design lessons and boundaries

- **Do not build correctness-critical logic on a similarity heuristic without a fallback.** `--follow` follows one path and stops at a rename it cannot detect; blame and rename detection are best-effort.
- **Make the query language a documented contract.** Once scripts depend on `for-each-ref` formatting or `rev-list` ordering, changing it breaks users.
- **When not to libify:** a query used by one command and unlikely to be reused does not need a shared engine; the abstraction cost may exceed the benefit.
- **When not to trust bisect:** if versions cannot be reproduced independently or the problem is intermittent, a binary search over history gives an unreliable answer.

## Related chapters

- [[revision-walk-and-pathspec]] — the current traversal engine.
- [[rename-detection]] — the current rename heuristic.
- [[blame-line-attribution]] — the current line attribution.
- [[bisect-debugging-as-query]] — the current bisect workflow.
- [[patch-id-change-identity]] — the current change identity.
