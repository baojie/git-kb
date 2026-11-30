---
id: index-and-worktree
type: storage
topic: DATA
genes: [GIT-DATA-007]
label: "Index extensions, safe checkout, and multiple worktrees"
description: "[[refs-and-index]] covers the basic format of the index; this chapter covers how it grows capabilities such as cache-tree, split index, untracked cache, fsmonitor, and sparse through an extension mechanism where 'a capital first letter means ignorable', how checkout computes the new index in memory first and checks all local changes before touching the working tree only after confirming nothing is lost, and how multiple worktrees share a repository without stepping on each other."
---
The index (staging area) is the buffer layer between the working tree and the object database (see [[refs-and-index]]). It raises two follow-on problems: first, how the index itself keeps gaining features without breaking old versions; second, how the dangerous operation of "switching the working tree from state A to state B" (checkout, reset, and writing a merge to disk) avoids losing the user's uncommitted changes. Git's answers are, respectively: **extension chunks with a "must understand" flag**, and **unpack-trees' compute-then-write**: build the resulting index in memory first, check item by item whether the working tree has changes that would be overwritten, and only after everything passes start deleting and writing files. Multiple worktrees (`git worktree`) add one more layer on top of these two: the mutual exclusion that "the same branch cannot be checked out in two worktrees at once".

## The problem it solves

The index format has kept gaining things over more than a decade: caching tree object IDs for fast commits, recording the state before a merge conflict is resolved so it can be undone, caching the directory scan results for untracked files, connecting to a filesystem monitor, and supporting checking out only part of the directories. None of these additions may let an old version of Git misread a new index.

A checkout operation must modify both the index and the working tree, and the working tree may contain the user's uncommitted modifications and untracked files. Any overwrite is unrecoverable data loss. A checkout can also fail midway (permissions, a full disk, a filter error), and on failure it must not leave a working tree that is half new and half old.

## Code map

- Extension signatures: 8 four-byte signature constants, such as `TREE`, `REUC`, `link`, `UNTR`, `FSMN`, `sdir` ([`git@03b4152:read-cache.c#L69-L76`](https://github.com/git/git/blob/03b4152/read-cache.c#L69-L76)).
- Extension dispatch and the "capital first letter is ignorable" rule: `read_index_extension` ([`git@03b4152:read-cache.c#L1759-L1794`](https://github.com/git/git/blob/03b4152/read-cache.c#L1759-L1794)), and the provision in the format documentation ([`git@03b4152:Documentation/gitformat-index.adoc#L38-L47`](https://github.com/git/git/blob/03b4152/Documentation/gitformat-index.adoc#L38-L47)).
- Checkout core: `unpack_trees` ([`git@03b4152:unpack-trees.c#L1886-L2124`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L1886-L2124)); the result is placed in `o->internal.result` first, and at the end replaces the target index as a whole ([`git@03b4152:unpack-trees.c#L2079-L2103`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L2079-L2103)).
- Overwrite check: `verify_uptodate_1` uses stat comparison to decide whether there are local changes ([`git@03b4152:unpack-trees.c#L2224-L2270`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L2224-L2270)); user-facing error message templates ([`git@03b4152:unpack-trees.c#L119-L185`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L119-L185)).
- Writing the worktree: `check_updates` deletes first and writes after, supporting partial-clone prefetch and parallel checkout ([`git@03b4152:unpack-trees.c#L425-L512`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L425-L512)); the failure path does not call it ([`git@03b4152:unpack-trees.c#L2116-L2124`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L2116-L2124)).
- Multiple worktrees: on creation, write `locked` first so it cannot be pruned, then write `gitdir` and `commondir`, and finally create HEAD in the worktree's own ref storage ([`git@03b4152:builtin/worktree.c#L505-L566`](https://github.com/git/git/blob/03b4152/builtin/worktree.c#L505-L566)); refuse when the branch is checked out in another worktree ([`git@03b4152:branch.c#L881-L897`](https://github.com/git/git/blob/03b4152/branch.c#L881-L897)).

## Key design decisions

### 1. Extension chunks carry a "must understand" flag

**Approach**: After the main index body comes a series of extension chunks, each a 4-byte signature, a 32-bit length, and data. On read, a recognized signature goes to its own parser; an unrecognized signature, if its first letter is `A`-`Z`, prints "ignoring" and is skipped, and if it is lowercase, causes an error and a refusal to read ([`git@03b4152:read-cache.c#L1759-L1794`](https://github.com/git/git/blob/03b4152/read-cache.c#L1759-L1794)). The format documentation writes this rule as a contract ([`git@03b4152:Documentation/gitformat-index.adoc#L38-L47`](https://github.com/git/git/blob/03b4152/Documentation/gitformat-index.adoc#L38-L47)). Thus `TREE` (cached tree), `REUC` (state before conflict resolution), `UNTR` (untracked file cache), and `FSMN` (fsmonitor) are all optional uppercase signatures, while `link` (split index) and `sdir` (sparse index), which change the meaning of entries, are lowercase signatures that must be understood ([`git@03b4152:read-cache.c#L69-L76`](https://github.com/git/git/blob/03b4152/read-cache.c#L69-L76)).

**Why**: Most extensions are just caches, and an old version that ignores them at worst gets slower, not wrong; a few extensions change "what the entry list means" (split index distributes entries to another file, sparse index folds whole directories into one entry), and an old version that ignores them would misread the entire index. Using one byte to express both "what this is" and "whether it can be skipped when not understood" lets an old reader make the right decision without any extra knowledge.

**Cost**: Once a flag is assigned it cannot change, so an extension that later becomes "must understand" can only move to a new signature. When an old version ignores optional extensions and writes the index back, it drops them, and the next new version must rebuild them on read (acceptable for cache-type extensions).

### 2. Checkout computes the complete result in memory first

**Approach**: `unpack_trees` walks the current index and one to three target trees, calls a merge function for each path (single-tree, two-tree, or three-tree), and writes the result entries into a separate in-memory index `o->internal.result` ([`git@03b4152:unpack-trees.c#L1886-L1952`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L1886-L1952)). The whole process does not write the working tree. Only when all paths have been processed successfully does it call `check_updates` to update the working tree, and then replace the target index as a whole with the result index ([`git@03b4152:unpack-trees.c#L2079-L2103`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L2079-L2103)).

**Why**: This is the same principle as merge-ort's "merge in memory first, then write to disk" (see [[dag-and-merge]]). You know whether the operation can succeed before touching the working tree, and on failure you only need to discard the in-memory result.

**Cost**: Both the old and new indexes must be held in memory at once. Checkout memory overhead in a giant repository (millions of paths) is significant, which is one of the motivations for the sparse index folding directories into a single entry.

### 3. Any operation that might overwrite local changes is refused up front

**Approach**: For each path that will be modified or deleted, `verify_uptodate_1` compares stat information against the index; even if the entry carries an "assume unchanged" or "skip worktree" flag, it re-checks, because an error here would overwrite a file ([`git@03b4152:unpack-trees.c#L2224-L2270`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L2224-L2270)). A changed path does not error immediately; the changes are collected and finally listed all at once as "local changes to the following files would be overwritten" or "the following untracked working tree files would be overwritten" ([`git@03b4152:unpack-trees.c#L119-L185`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L119-L185)). The failure path jumps straight to cleanup and does not call `check_updates` ([`git@03b4152:unpack-trees.c#L2116-L2124`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L2116-L2124)).

**Why**: The most unforgivable error a version control system can make is losing the user's work. Better to make the user type `stash` once more than to overwrite silently. Listing all conflicting paths at once means the user only has to deal with one round.

**Cost**: The check depends on the accuracy of the stat cache (for the racy issue see [[refs-and-index]]). The conservative policy sometimes refuses operations that are actually harmless (for example, when the local change happens to be identical to the target content).

### 4. Writing the worktree: delete first, then write, parallelizable and prefetchable

**Approach**: `check_updates` first deletes all files and empty directories marked for deletion, then writes the files that need to be checked out one by one ([`git@03b4152:unpack-trees.c#L425-L512`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L425-L512)). When a promisor remote is configured, it batch-prefetches the missing objects before writing, avoiding one network request per file; when the number of worker threads is greater than 1, parallel checkout is enabled.

**Why**: Deleting first and writing after avoids path conflicts when a file becomes a directory or a directory becomes a file. Batch prefetch and parallel checkout are necessary optimizations for partial clone and large repositories (see [[partial-clone-promisor]]).

**Cost**: This step is not atomic. If it fails during writing (a full disk, a filter error), the working tree is left partially updated and the user must check out again or reset to repair it. Git's "atomicity" guarantee only extends to "before writing the working tree begins".

### 5. Multiple worktrees: shared repository, exclusive branch

**Approach**: `git worktree add` first writes a `locked` file under `worktrees/<name>/` so it is not removed by `worktree prune` during creation; then writes `gitdir` (pointing back at the worktree) and `commondir` with content `../..` (pointing at the shared repository); then sets up the new worktree's own ref storage and writes HEAD ([`git@03b4152:builtin/worktree.c#L505-L566`](https://github.com/git/git/blob/03b4152/builtin/worktree.c#L505-L566)). Before checking out a branch, `die_if_checked_out` walks all worktrees and refuses if the branch is already HEAD elsewhere ([`git@03b4152:branch.c#L881-L897`](https://github.com/git/git/blob/03b4152/branch.c#L881-L897)). If creation fails, atexit and the signal handlers clean up the half-made directory.

**Why**: Objects and most refs are shared, while HEAD and the index are private to each worktree (the sharing table is in [[repository-layout]]). If two worktrees check out the same branch at once, a commit on one side moves the branch that the other side's HEAD points at, while that side's index and working tree stay at the old commit, so the next commit silently reverts the other side's changes. The mutual exclusion check precludes this state at the root.

**Cost**: The exclusion is only checked inside Git commands, so a user who edits the HEAD file directly can bypass it. After a worktree directory is deleted by hand, dangling metadata is left and needs prune. The `locked` file serves both as a temporary "being created" lock and as the user's "do not clean up" marker, and this dual use adds to the cost of understanding.

## Reusable conclusions

- **Give extension chunks a "must understand" bit**: ignorable caches and meaning-changing extensions are distinguished by one mechanism. PNG's chunk naming also uses uppercase versus lowercase first letters to distinguish critical from ancillary chunks, only in the opposite direction from Git (an analogy outside this codebase).
- **For a dangerous state switch, compute the complete result in memory first, then check everything that would be destroyed, and act only once everything passes**, reporting all problems at once.
- **Make "do not overwrite user data" a final independent check**: even if an upstream optimization flag such as "assume unchanged" exists, re-check before a destructive operation.
- **Share the underlying store, own the "current pointer" exclusively**: multiple working copies can share storage, but the same mutable pointer can be "checked out" by only one copy.

**When not to copy this**:

- Scenarios where a state switch must be truly atomic (deploying to switch a live directory, a database migration) should not copy Git's "check first, then write files one by one"; instead use "write to a new directory and atomically swap a symbolic link" or transactional storage. Git's worktree-writing phase is not atomic.
- When the data is far larger than memory, "build the complete new state in memory first" is not feasible, and a streaming or chunked switch strategy is needed.
- In scenarios with a single user and no unsaved modifications (a build artifact directory), the overwrite check is unnecessary overhead.

**For ledger systems**: The "staging area" corresponds to a draft or a batch pending posting in a ledger: a group of changes is prepared in an intermediate state that can be revised repeatedly, then becomes an immutable record all at once. What can be copied is the two-phase way of updating: check all entries first, and start the actual change only when no item is rejected, avoiding a half-changed state. Note that the draft state exists only locally and only in one copy, outside the protection of immutable history; if lost, it is lost (see [[undo-safety-net]]); and each of several operators' drafts must be isolated from the others (see [[worktrees-shared-repo]]).

## Comparison with AOSA

- V2-006-048, V2-006-050, V2-006-051: AOSA describes the index as the staging area, and explains that `checkout` moves HEAD, fills the index, and refreshes the working directory in three steps. The source shows that between these three steps there is also an "overwrite check", and that updating the index and the working tree is done in two phases.
- At the time AOSA was written, there was no `git worktree`, sparse index, fsmonitor, or parallel checkout; all are post-book evolution, and the index extension mechanism let them be added without breaking old versions.

## Related chapters

- [[git-inspired-architecture]]: the index belongs to working state, and its cache extensions belong to the L3 derived layer; the corresponding pattern chapters are [[pattern-derived-indexes]] and [[pattern-format-as-contract]].
- [[refs-and-index]]: the basic index format, the stat cache, and the racy determination.
- [[merge-and-conflict-resolution]]: how conflicts are written into the index as stages.
- [[repository-layout]]: the division between worktree-private and shared files.
- [[partial-clone-promisor]]: batch prefetch during checkout.
- [[undo-safety-net]]: where the pre-overwrite check sits in the whole safety net.
