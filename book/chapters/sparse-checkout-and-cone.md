---
id: sparse-checkout-and-cone
type: scale
topic: PERF
genes: [GIT-EVOL-003, GIT-PERF-001]
label: "Materialize only part: sparse-checkout's cone mode and the sparse index"
description: "In a large repository, everyone cares about only a small part of the directories. sparse-checkout writes only some paths into the working area; cone mode narrows \"arbitrary gitignore-style patterns\" to \"directory prefixes,\" deciding membership with two hash sets and reducing O(pattern count × path count) matching to something independent of the pattern count; the sparse index then collapses whole directories outside the cone into one directory entry pointing at a tree object, taking index operations from O(HEAD) to O(materialized). Commands that are not yet adapted expand it automatically through a default-on \"needs a full index\" flag, adapting and turning it off one command at a time; when it meets hand-written patterns that do not conform to cone rules, it silently falls back to the full index."
---

Once the data grows past a certain point, "every client gets all the data" stops holding. [[partial-clone-promisor]] solves "objects need not all be downloaded"; this chapter solves the other half: **even when all the objects are present, not every path needs to be materialized into the working area or listed in the index (staging area)**. Git's sparse-checkout offers two architectural lessons that apply to any system that "processes only a subset of a universe": first, **narrow the description language of the subset** (arbitrary patterns → directory prefixes) in exchange for membership decided by hash sets and predictable performance; second, **collapse the part outside the subset into one entry that points at a content-addressed subtree**, so the size of local state is proportional to "the part I care about" and independent of the universe. The third lesson is engineering: when introducing a new data representation into a huge codebase, use a conservatively defaulted switch so that unadapted code automatically sees the old representation, and migrate one command at a time.

## The problem it solves

- The repository has millions of paths, and an individual developer works in only a few of the directories.
- Only some files are written into the working area, but the index still lists every path, so commands such as `status` and `add` take time proportional to the whole set.
- Describing the subset with arbitrary gitignore-style patterns requires "pattern count × path count" matching every time the working area is updated.
- Changing the index format affects a large amount of code that treats the index as a list of files and traverses it, and it cannot all be changed at once.
- An old version of Git must not misread an index in the new format.

## Code map

- Pattern recognition for cone mode: it accepts only directory patterns that start with `/`, end with `/`, and contain no `**` or wildcards, adding them to two hash sets, "recursive include" and "parent directories"; on encountering a nonconforming pattern it warns and turns cone matching off entirely ([`git@03b4152:dir.c#L798-L936`](https://github.com/git/git/blob/03b4152/dir.c#L798-L936)).
- Cone mode decision: if a path's parent directory is in the recursive set it is a recursive hit, if it is in the parent set it is a hit, and files directly under the root are always hits; in non-cone mode, each pattern is matched gitignore-style ([`git@03b4152:dir.c#L1482-L1555`](https://github.com/git/git/blob/03b4152/dir.c#L1482-L1555)).
- Problems with non-cone mode: O(N×M) matching, unquoted wildcards that get expanded by the shell and only surface later, confusion between include and exclude semantics, and so on ([`git@03b4152:Documentation/git-sparse-checkout.adoc#L247-L296`](https://github.com/git/git/blob/03b4152/Documentation/git-sparse-checkout.adoc#L247-L296)).
- Sparse index design: three scale dimensions — HEAD, materialized, and modified; the goal is to take index operations from O(HEAD) to O(materialized); a sparse directory entry references the tree object in HEAD and carries the `SKIP_WORKTREE` bit ([`git@03b4152:Documentation/technical/sparse-index.adoc#L9-L42`](https://github.com/git/git/blob/03b4152/Documentation/technical/sparse-index.adoc#L9-L42)); a required extension `sdir` stops old versions that do not understand it from operating on the index ([`git@03b4152:Documentation/technical/sparse-index.adoc#L76-L82`](https://github.com/git/git/blob/03b4152/Documentation/technical/sparse-index.adoc#L76-L82), [`git@03b4152:read-cache.c#L76-L76`](https://github.com/git/git/blob/03b4152/read-cache.c#L76-L76)).
- Collapsing: allowed only when both cone mode and `index.sparse` are enabled; collapsing is abandoned when there are unmerged entries or the cache tree cannot be updated ([`git@03b4152:sparse-index.c#L160-L266`](https://github.com/git/git/blob/03b4152/sparse-index.c#L160-L266)); the directory entry points at a tree object ID and is marked as skipping the working area ([`git@03b4152:sparse-index.c#L44-L55`](https://github.com/git/git/blob/03b4152/sparse-index.c#L44-L55)).
- Gradual adaptation: "commands need a full index" defaults to true ([`git@03b4152:repo-settings.c#L140-L140`](https://github.com/git/git/blob/03b4152/repo-settings.c#L140-L140)); after reading the index, if the flag is true it is expanded into a full index ([`git@03b4152:read-cache.c#L2350-L2353`](https://github.com/git/git/blob/03b4152/read-cache.c#L2350-L2353), [`git@03b4152:repository.c#L457-L460`](https://github.com/git/git/blob/03b4152/repository.c#L457-L460)); an adapted command sets it to false at its entry point ([`git@03b4152:builtin/add.c#L482-L482`](https://github.com/git/git/blob/03b4152/builtin/add.c#L482-L482), [`git@03b4152:builtin/apply.c#L40-L40`](https://github.com/git/git/blob/03b4152/builtin/apply.c#L40-L40)); the first unexpected expansion produces a one-time notice ([`git@03b4152:sparse-index.c#L370-L374`](https://github.com/git/git/blob/03b4152/sparse-index.c#L370-L374)).

## Key design decisions

### 1. Narrow the description language: the subset can be described only by directory prefix

**Approach**: in cone mode, the patterns in the sparse-checkout file can only be directories: starting with `/`, ending with `/`, and containing no `**` or other wildcards; each directory goes into the "recursive include" set, and its parent directories at each level go into the "parent directories" set ([`git@03b4152:dir.c#L798-L936`](https://github.com/git/git/blob/03b4152/dir.c#L798-L936)). Deciding a path then only requires checking whether its parent directory is in the recursive set or the parent set, and files directly under the root are always included ([`git@03b4152:dir.c#L1482-L1555`](https://github.com/git/git/blob/03b4152/dir.c#L1482-L1555)).

**Problems with arbitrary patterns**: the documentation lists the problems of arbitrary patterns: the various operations that update the working area need O(N×M) matching, where N is the pattern count and M is the number of paths in the index; an unquoted wildcard expanded by the shell has its error exposed only at the next branch switch; the "choose what to include" semantics are easily confused with gitignore's "choose what to exclude" ([`git@03b4152:Documentation/git-sparse-checkout.adoc#L247-L296`](https://github.com/git/git/blob/03b4152/Documentation/git-sparse-checkout.adoc#L247-L296)).

**Why**: expressiveness and performance are an explicit trade-off. Describing by directory prefix turns membership into a few hash lookups, independent of the number of patterns; moreover, the fact that "a whole directory is outside the cone" can be decided directly, which is the premise of the next decision (collapsing a whole directory into one entry). What users need to provide and see is only directory names, which also makes errors less likely.

**Cost**: it cannot express selections such as "only `*.c` under this directory"; files directly under a directory come along with the directory's parent, so the subset is slightly larger than the user wants.

### 2. Collapse the part outside the subset into one entry pointing at a subtree

**Approach**: in a sparse index, a whole directory outside the cone is no longer listed file by file, but appears as one directory entry: mode is directory, it points at the tree object ID of that directory in HEAD, and it carries the "skip the working area" bit ([`git@03b4152:sparse-index.c#L44-L55`](https://github.com/git/git/blob/03b4152/sparse-index.c#L44-L55)). The design document explains the goal with three scale dimensions: the number of paths in HEAD, the number of materialized paths, and the number of modified paths; when HEAD has millions of paths and only tens of thousands are materialized, `status` and `add` are dominated by O(HEAD) index parsing and rewriting, and the sparse index is meant to take them to O(materialized) ([`git@03b4152:Documentation/technical/sparse-index.adoc#L9-L42`](https://github.com/git/git/blob/03b4152/Documentation/technical/sparse-index.adoc#L9-L42)).

**Why**: content addressing lets "a whole subtree" be represented by one ID (see [[object-model]]); as long as the files inside do not need to be examined one by one, local state needs only that ID. When details are needed, the tree object is parsed and expanded. This is "subtree sharing" from [[pattern-content-addressed-store]] applied to local state: the size of local state is proportional to the scope of attention.

**Cost**: it cannot collapse when there are unmerged entries, and collapsing is abandoned when the cache tree cannot be updated ([`git@03b4152:sparse-index.c#L160-L266`](https://github.com/git/git/blob/03b4152/sparse-index.c#L160-L266)); any operation that needs to examine files outside the cone one by one must expand first, and is then slower than a full index.

### 3. Gradual introduction of the new representation: a conservatively defaulted "needs a full index" switch

**Approach**: "commands need a full index" in the repository settings defaults to true ([`git@03b4152:repo-settings.c#L140-L140`](https://github.com/git/git/blob/03b4152/repo-settings.c#L140-L140)). After reading the index, if this flag is true, all sparse directory entries are expanded into a full file list ([`git@03b4152:read-cache.c#L2350-L2353`](https://github.com/git/git/blob/03b4152/read-cache.c#L2350-L2353), [`git@03b4152:repository.c#L457-L460`](https://github.com/git/git/blob/03b4152/repository.c#L457-L460)). Only after a command has been reviewed and confirmed to handle sparse directory entries correctly does it set the flag to false at its entry point ([`git@03b4152:builtin/add.c#L482-L482`](https://github.com/git/git/blob/03b4152/builtin/add.c#L482-L482), [`git@03b4152:builtin/apply.c#L40-L40`](https://github.com/git/git/blob/03b4152/builtin/apply.c#L40-L40)). The design document admits that sparse directory entries violate the assumption in a large amount of code that "traversing the index only sees files," and plans four phases to make each place "sparse-aware" ([`git@03b4152:Documentation/technical/sparse-index.adoc#L43-L58`](https://github.com/git/git/blob/03b4152/Documentation/technical/sparse-index.adoc#L43-L58)).

**Why**: in a codebase with hundreds of index traversals, changing all callers at once is neither realistic nor safe. Defaulting to expansion guarantees correctness: unadapted code still sees the full list it is familiar with, only a little slower; adapt one command, flip one switch, and performance improvements land one by one. This is the same practice as "guarantee compatibility first, then switch gradually" in [[evolution-and-deprecation]], only applied to the data representation inside the code.

**Cost**: an unexpected expansion makes performance fall back or even get worse, so the first expansion produces a one-time notice reminding the user that this operation did not benefit from the sparse index ([`git@03b4152:sparse-index.c#L370-L374`](https://github.com/git/git/blob/03b4152/sparse-index.c#L370-L374)).

### 4. Old versions that do not know the new format must refuse, not misread

**Approach**: the sparse index is marked with a required index extension `sdir` ([`git@03b4152:read-cache.c#L76-L76`](https://github.com/git/git/blob/03b4152/read-cache.c#L76-L76)). The design document explains: this way an old version of Git that does not understand the sparse index refuses to operate on this index, while other tools that do not interact with the index can still operate on the repository ([`git@03b4152:Documentation/technical/sparse-index.adoc#L76-L82`](https://github.com/git/git/blob/03b4152/Documentation/technical/sparse-index.adoc#L76-L82)).

**Why**: if an old version treats a sparse directory entry as an ordinary entry, it may treat the whole directory as deleted, causing data loss. Format extensions fall into "optional" and "required" (see [[pattern-format-as-contract]]), and an extension that changes the semantics of existing entries must be required.

**Cost**: after enabling the sparse index, an old version of Git cannot work in the same working area.

### 5. Fall back quietly when the conditions do not hold, instead of reporting an error

**Approach**: when the user hand-edits the sparse-checkout file and writes patterns that do not conform to cone rules, the parsing stage warns and turns off cone matching ([`git@03b4152:dir.c#L798-L936`](https://github.com/git/git/blob/03b4152/dir.c#L798-L936)); the sparse index is then not allowed, the conversion is silently abandoned, and the index stays full ([`git@03b4152:sparse-index.c#L160-L266`](https://github.com/git/git/blob/03b4152/sparse-index.c#L160-L266)).

**Why**: the sparse index is only a performance optimization, and a command should not fail just because the premise of the optimization does not hold. Falling back to the full representation keeps functionality correct, merely without the speedup; the warning was already given when parsing patterns, so there is no need to report an error again.

**Cost**: users may run for a long time in a state of "thinking it is on while it is not actually in effect," noticing only from a one-time warning and from performance.

## Reusable conclusions

- **Narrow the description language for performance**: describe the subset by "hierarchical prefix," so membership can be decided with hash sets independently of the rule count; arbitrary patterns often buy O(rules × objects) cost and hard-to-find errors in exchange for expressiveness.
- **Analyze cost by scale dimension**: distinguish the universe, materialized, and modified magnitudes, aiming for common operations to be proportional to the smaller magnitude only.
- **Collapse the part you do not care about with a content-addressed subtree ID**, so local state is proportional to the scope of attention; expand only when details are needed.
- **When introducing a new internal representation, let all callers see the old representation by default**, review and enable one at a time; give a one-time notice on unexpected fallback.
- **A format extension that changes existing semantics must make old versions refuse**, not misread.
- **When the premise of a performance optimization does not hold, fall back silently to the correct but slower path.**

**When not to copy this**:

- When the subset needs to be selected by a non-hierarchical dimension such as content type or label (for example "all `*.proto` files"), a directory prefix is not enough; first reorganize how the data is organized along that dimension, or accept slower general matching.
- When the data is not large enough that "the universe and the scope of attention differ by orders of magnitude," the complexity that a sparse representation brings (expansion, collapsing, compatibility) is not worth it.
- When ledger auditing needs to see the whole universe, do not use a sparse representation on the audit copy; sparseness is suitable only for working copies.

## Comparison with AOSA

- When AOSA's Git chapter was written, sparse-checkout's cone mode and the sparse index did not yet exist (an outside-the-book perspective).
- V2-006-064: AOSA describes how tree objects represent directories and are shared. The sparse index exploits exactly this property — "one tree ID represents a whole directory" — to reduce the size of the local index from the universe to the scope of attention.

## Related chapters

- [[git-inspired-architecture]]: sparse checkout is the L3 working-state layer extended for scale.
- [[partial-clone-promisor]]: "need not have everything" at the object level; use it together with this chapter's "need not materialize everything" at the path level.
- [[refs-and-index]]: the basic structure of the index and the skip-worktree bit.
- [[pattern-derived-indexes]]: the cache tree as derived data is the premise of collapsing.
- [[pattern-format-as-contract]]: required and optional extensions.
- [[scalar-opinionated-defaults]]: the recommended configuration for large repositories enables cone mode and the sparse index by default.
