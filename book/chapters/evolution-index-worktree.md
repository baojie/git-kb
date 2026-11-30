---
id: evolution-index-worktree
type: practice
topic: STOR
genes: ["GIT-DATA-006", "GIT-DATA-007", "GIT-PERF-001", "GIT-PERF-002", "GIT-CONC-003", "GIT-DATA-003"]
label: "Evolution of the index, working tree, and sparse checkout"
description: "The index began as the staging area in 2005 and accumulated caches: split index, untracked cache, fsmonitor, and sparse-index. Sparse checkout moved from a general pattern file to a builtin, then to cone mode, then to a sparse index; non-cone mode was deprecated. The evolution is a case study in performance features that each add a validity protocol."
---
The index is the buffer between the immutable object store and the mutable working tree. It records what is staged, what is checked out, and what is unchanged, so that `status`, `diff`, `commit`, and `checkout` do not have to rescan everything. Over twenty years the index stayed a staging area, but the caches around it multiplied. The working tree also multiplied: `git worktree` turned one repository into many checkouts. The history of this part is mostly the history of cache validity.

## The problem this part solves

A versioned system needs a fast answer to "what changed?" without reading every file and every object. It also needs to materialize only part of the tree when the repository is huge. Both goals are cache problems: the system stores a summary and then has to decide when the summary is stale. The design problem is to add caches without letting a stale cache produce a wrong answer.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-04-07 | [git@e83c516331](https://github.com/git/git/commit/e83c516331) | The index is born with the initial revision: a staging area between worktree and objects. |
| 2009-08-20 | [git@9e1afb167](https://github.com/git/git/commit/9e1afb167) | Sparse checkout: a pattern file can limit the materialized worktree. |
| 2014-06-13 | [git@5fc2fc8fa](https://github.com/git/git/commit/5fc2fc8fa) | Split-index mode: share unchanged index entries across writes. |
| 2015-03-08 | [git@0dcb8d7fe](https://github.com/git/git/commit/0dcb8d7fe) | Untracked cache: remember directory and `.gitignore` state to speed up status. |
| 2015-07-06 | [git@fc56361f5](https://github.com/git/git/commit/fc56361f5) | `git worktree add`: one repository, many working trees. |
| 2017-09-22 | [git@883e248b8](https://github.com/git/git/commit/883e248b8) | fsmonitor: ask the filesystem which paths changed instead of scanning all of them. |
| 2019-11-21 | [git@94c0956b6](https://github.com/git/git/commit/94c0956b6) | Sparse checkout becomes a builtin with `list/init/set`. |
| 2019-11-21 | [git@879321eb0](https://github.com/git/git/commit/879321eb0) | Cone mode: restrict sparse patterns to directory cones, making the common case cheap. |
| 2021-03-30 | [git@3964fc2aa](https://github.com/git/git/commit/3964fc2aa) | Sparse-index: the index itself can omit out-of-cone directories. |
| 2022-04-22 | [git@a8defed07c](https://github.com/git/git/commit/a8defed07c) | Non-cone mode is marked deprecated; the general mechanism gives way to the tractable subset. |
| 2026-04-15 | [git@ce48de8b2](https://github.com/git/git/commit/ce48de8b2) | A native Linux fsmonitor listener; platform coverage catches up years later. |

## Turning points

### The staging area and the first sparse checkout (2005–2009)

The index starts as a list of entries with path, mode, object ID, and stat data. It is both a staging area and a cache: the stat data lets `status` avoid reading file contents. Sparse checkout arrives in 2009 as a pattern file in `.git/info/sparse-checkout`; it limits which paths are materialized but does not change the index representation. The first version is general and slow: arbitrary patterns require walking the whole tree and evaluating each path.

### Caches for status and index writes (2014–2017)

Three caches arrive in this period. Split-index shares unchanged entries between index writes, reducing the cost of writing a large index. The untracked cache remembers directory and `.gitignore` state so that `status` does not rescan every directory. fsmonitor asks an external filesystem monitor which paths changed, so `status` can skip even the stat calls. Each cache has a validity protocol: a generation number, a token, or a set of invalidation rules. Each protocol is a new source of subtle bugs.

### Worktrees split the private state (2015)

`git worktree add` creates a second working tree that shares the object store and most refs but has its own index, `HEAD`, and per-worktree refs. The design has an explicit shared/private table; the private state lives under `.git/worktrees/<name>/`. This is a namespace and ownership change, not just a checkout feature: every command that assumed one index or one `HEAD` has to learn about the table.

### Sparse checkout becomes a product (2019)

The 2009 mechanism becomes a builtin with `list`, `init`, and `set`. Cone mode restricts the patterns to directory prefixes, which makes the common case cheap and the implementation tractable. The general non-cone mode is marked deprecated in 2022. The sequence is a reusable product move: take a general mechanism, find the subset that covers most users, optimize that subset, and deprecate the general path rather than pretending both are equally supported.

### Sparse-index changes the representation (2021)

Sparse-index lets the index itself omit entire directories outside the cone, instead of listing every file and marking it skip-worktree. This is a representation change, not just a faster algorithm: every consumer of the index must handle a directory entry that stands for a missing subtree. Checkout, `ls-files`, `rm`, and `diff` all needed changes, and the feature arrived with a guard that keeps a full index until the caller opts in.

## What the evolution teaches

- **Every performance feature adds a validity protocol.** Split index, untracked cache, fsmonitor, and sparse-index each answer "when is this cache stale?", and each answer is a new source of bugs.
- **General mechanism first, tractable subset second.** Sparse checkout's arbitrary patterns were too hard to optimize; cone mode made the common case fast, and non-cone was deprecated.
- **Index format extensions are additive.** The base index format stays readable; new capabilities arrive as extensions and optional files.
- **Multi-worktree changes ownership.** After 2015, "the index" and "the worktree" are per-worktree, while objects and most refs are shared.
- **A representation change is larger than an algorithm change.** Sparse-index touched every index consumer; it is not a drop-in optimization.

## Design lessons and boundaries

- **Write the invalidation rule before the cache.** A cache without a stated validity condition is a correctness bug waiting for a filesystem that behaves differently.
- **Make caches optional and detectable.** A missing or untrusted cache should fall back to a full scan, not produce a wrong answer.
- **Constrain the general case to make the common case fast.** Cone mode is a deliberate restriction; a system that refuses to restrict its pattern language pays for it in every operation.
- **When not to copy sparse-index:** a repository that fits in memory and checks out quickly does not need a sparse index; the extra representation is a maintenance cost.
- **When not to trust fsmonitor:** network filesystems and containers may not deliver change events; the monitor must be validated and bypassed.

## Related chapters

- [[index-and-worktree]] — the current index format, checkout safety, and worktrees.
- [[sparse-checkout-and-cone]] — the cone mode and sparse-index mechanisms.
- [[fsmonitor-and-untracked-cache]] — the change-detection caches.
- [[worktrees-shared-repo]] — the shared/private boundary.
- [[evolution-pack-gc]] — the other large cache family, on the storage side.
