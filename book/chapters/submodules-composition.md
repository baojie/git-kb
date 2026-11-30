---
id: submodules-composition
type: history
topic: ARCH
genes: [GIT-ARCH-003]
label: "Submodules: composing repositories and pinning versions"
description: "A submodule turns 'reference a specific commit of another repository' into a special tree entry (a gitlink, mode 160000): the parent repository only pins the commit ID, does not own the other side's objects, and traversal and packing skip it; metadata such as name, path, and URL lives in the versioned .gitmodules, is cached by blob ID, can be read for any historical commit, and is copied into local config at initialization for the user to override; a submodule's git directory is kept under the parent's modules/; recursive fetch pulls only submodules whose record changed; merging submodule pointers accepts only fast-forward."
---
A large system is often composed of several independently evolving parts: a product depends on several libraries, one ledger references a state of another ledger, a set of configuration references a version of a schema definition. Git's submodule is an industrial implementation of "**one versioned system referencing the exact state of another versioned system**". At its core is a single decision: put a special entry in the parent repository's tree whose content is the ID of a commit in the sub-repository. All the rest of the design exists to answer the questions this decision raises: where metadata lives, who manages the other side's objects, how to synchronize, how to merge, and how to prevent an embedded repository from harming the host.

## The problem it solves

- The parent project needs to know precisely which state of the sub-project it depends on, and this dependency itself must have history: each past parent commit corresponds to some past sub-state.
- The sub-project is an independent repository with its own history and its own remotes; the parent repository should not copy all its objects.
- The sub-project's location (URL) changes: mirrors, intranet addresses, the user's own fork.
- When pulling parent updates, only sub-projects whose record changed need pulling; otherwise many submodules would make every fetch slow.
- Two branches each updated the submodule pointer; which one to choose when merging?
- Submodule configuration comes from repository content and is untrusted input (see [[path-and-input-security]]).

## Code map

- gitlink: mode `0160000`, which maps to commit in object type inference ([`git@03b4152:object.h#L115-L131`](https://github.com/git/git/blob/03b4152/object.h#L115-L131)); object traversal skips a gitlink directly ([`git@03b4152:list-objects.c#L134-L135`](https://github.com/git/git/blob/03b4152/list-objects.c#L134-L135)); when comparing the index, a gitlink only checks whether it is a directory and its HEAD ([`git@03b4152:read-cache.c#L340-L346`](https://github.com/git/git/blob/03b4152/read-cache.c#L340-L346)).
- Submodule metadata: `struct submodule` contains the path, name, URL, recursion policy, branch, update policy, and "which `.gitmodules` blob it came from" ([`git@03b4152:submodule-config.h#L34-L45`](https://github.com/git/git/blob/03b4152/submodule-config.h#L34-L45)).
- Reading by history: first find the `.gitmodules` blob ID from the specified commit, look up the cache by blob ID, and on a miss read and parse the blob ([`git@03b4152:submodule-config.c#L694-L750`](https://github.com/git/git/blob/03b4152/submodule-config.c#L694-L750)).
- Local override: at initialization, copy from `.gitmodules` only when there is no URL in the local config ([`git@03b4152:builtin/submodule--helper.c#L607-L620`](https://github.com/git/git/blob/03b4152/builtin/submodule--helper.c#L607-L620)).
- Submodule git directory: by default placed under the parent repository's `modules/<name>`, with a check that it does not nest inside another submodule's git directory ([`git@03b4152:submodule.c#L2737-L2773`](https://github.com/git/git/blob/03b4152/submodule.c#L2737-L2773)).
- On-demand recursive fetch: compute which submodules' records changed among the parent commits newly fetched, and drop those whose corresponding commits already exist locally ([`git@03b4152:submodule.c#L1297-L1346`](https://github.com/git/git/blob/03b4152/submodule.c#L1297-L1346)); `on-demand` mode pulls only these ([`git@03b4152:submodule.c#L1537-L1553`](https://github.com/git/git/blob/03b4152/submodule.c#L1537-L1553)).
- Submodule merge: check ancestry among the common ancestor, ours, and theirs; if one side contains the other, fast-forward, otherwise report a conflict ([`git@03b4152:merge-ort.c#L1937-L1975`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1937-L1975)), and the detailed conflict types for submodules are in [[merge-and-conflict-resolution]].
- Name and URL safety checks: submodule names must not contain `..`, and URLs and paths must not look like command-line options ([`git@03b4152:submodule-config.c#L215-L238`](https://github.com/git/git/blob/03b4152/submodule-config.c#L215-L238), [`git@03b4152:fsck.c#L1152-L1182`](https://github.com/git/git/blob/03b4152/fsck.c#L1152-L1182)).

## Key design decisions

### 1. A dependency is an entry in the tree: pin the ID only, do not own objects

**Approach**: A gitlink is a special mode (`0160000`, which the comment says "is exactly S_IFDIR + S_IFLNK" and never occurs on a normal filesystem), and object type inference treats it as a commit ([`git@03b4152:object.h#L115-L131`](https://github.com/git/git/blob/03b4152/object.h#L115-L131)). This entry in the tree stores only the ID of a commit in the sub-repository. When the parent repository traverses objects (packing, transfer, connectivity checks), it skips a gitlink directly and does not look for that commit ([`git@03b4152:list-objects.c#L134-L135`](https://github.com/git/git/blob/03b4152/list-objects.c#L134-L135)). When comparing the working tree, the index only checks whether there is a directory there and what the sub-repository currently points to ([`git@03b4152:read-cache.c#L340-L346`](https://github.com/git/git/blob/03b4152/read-cache.c#L340-L346)).

**Why**: The dependency thus becomes part of the parent repository's content: it participates in the parent commit's hash (see [[object-model]]), has a full history, and can be diffed, bisected, and signed. At the same time, the sub-repository's objects are managed by the sub-repository itself; the parent need not store, transfer, or validate them, and the two sides can gc and be hosted independently.

**Cost**: A gitlink in the parent may point to a commit that does not exist (or has not been pushed) in the sub-repository, and the parent cannot detect this "dangling dependency" itself. After cloning the parent, the submodule's content must be obtained separately.

### 2. Metadata is versioned, read by history, and locally overridable

**Approach**: A submodule's name, path, URL, branch, and update policy are written in the repository's `.gitmodules` file, and the parsed result remembers which `.gitmodules` blob it came from ([`git@03b4152:submodule-config.h#L34-L45`](https://github.com/git/git/blob/03b4152/submodule-config.h#L34-L45)). When reading the submodule config of a historical commit, first find that commit's `.gitmodules` blob ID and use this ID as the cache key; the same blob is parsed only once ([`git@03b4152:submodule-config.c#L694-L750`](https://github.com/git/git/blob/03b4152/submodule-config.c#L694-L750)). When initializing a submodule, only if the local `.git/config` does not yet have `submodule.<name>.url` is the URL from `.gitmodules` copied over ([`git@03b4152:builtin/submodule--helper.c#L607-L620`](https://github.com/git/git/blob/03b4152/builtin/submodule--helper.c#L607-L620)).

**Why**: A submodule's "name" and "path" are separate; the path can change over history (directory renames) while the name stays the same, so the submodule's git directory and local config can be found stably by name. Caching by blob ID is a free benefit of content addressing: historical commits whose config is unchanged share the same parse result. The project provides a default URL, and the user can change it in local config to a mirror or their own fork without modifying repository content.

**Cost**: The same setting exists in two places (`.gitmodules` and local config); after upstream changes the URL, the old value already copied locally does not update automatically, and the user must run a sync command.

### 3. The submodule's repository lives inside the parent; the working tree holds only a pointer

**Approach**: A submodule's git directory is by default placed under the parent repository's `modules/<name>`, and the `.git` in the submodule's working tree is a gitfile pointing there (for the gitfile mechanism see [[repository-layout]]). After enabling the new repository format extension, the location can also be specified by the `submodule.<name>.gitdir` config; either way, it is validated that this directory does not nest inside another submodule's git directory, and use is refused otherwise ([`git@03b4152:submodule.c#L2737-L2773`](https://github.com/git/git/blob/03b4152/submodule.c#L2737-L2773)).

**Why**: If the submodule's history were placed in its working directory, then switching to a parent branch that does not contain the submodule would delete the working directory, and the submodule's local history and unpushed commits would be lost. Keeping the repository centrally inside the parent lets the working tree be deleted and recreated at any time. The nesting check prevents a carefully crafted submodule name from causing one submodule's data to be written into another submodule's repository.

**Cost**: The submodule's data is hidden in the parent's `.git`, hard for the unfamiliar to find; when the parent is moved by hand, the path in the gitfile may break.

### 4. Recursive fetch: pull only submodules whose record changed

**Approach**: After the parent fetches, `calculate_changed_submodule_paths` computes "which submodules' gitlinks changed among the newly obtained parent commits"; if the local submodule already has these commits, it is removed from the list to pull ([`git@03b4152:submodule.c#L1297-L1346`](https://github.com/git/git/blob/03b4152/submodule.c#L1297-L1346)). In the default `on-demand` mode, fetch is run only for the remaining submodules; `yes` mode pulls all, `no` mode pulls none ([`git@03b4152:submodule.c#L1537-L1553`](https://github.com/git/git/blob/03b4152/submodule.c#L1537-L1553)). Submodule fetches run through a parallel process pool (see [[parallelism-model]]).

**Why**: In projects with many submodules, the vast majority of fetches do not involve submodule changes; querying every submodule's remote one by one is expensive. The parent's history already records exactly "which sub-commits are needed", and driving submodule synchronization with this information touches submodule remotes only when necessary.

**Cost**: On-demand mode guarantees only that commits recorded by the parent are pulled; other new commits on the submodule remote are not pulled, so the submodule remote state the user sees may be stale.

### 5. Merging submodule pointers: accept only fast-forward

**Approach**: If both sides changed the same submodule pointer during a merge, merge-ort opens the submodule repository and checks the ancestry relationship between the common ancestor and the two sides: if one side's commit is an ancestor of the other's, fast-forward to the newer one and print "Fast-forwarding submodule"; otherwise it does not attempt to merge inside the submodule but reports a submodule conflict, possibly offering a candidate resolution commit ([`git@03b4152:merge-ort.c#L1937-L1975`](https://github.com/git/git/blob/03b4152/merge-ort.c#L1937-L1975)). Cases such as the submodule not existing, no common ancestor, and unavailable history each have dedicated conflict types (see [[merge-and-conflict-resolution]]).

**Why**: The submodule pointer represents "the exact version of the dependency", and automatically creating a new merge commit in the sub-project would amount to publishing, on the user's behalf, a dependency version that was never tested. Fast-forward is the only case that needs no new commit and loses no side's changes, so only this one is handled automatically.

**Cost**: When two branches each advance the submodule to different forked commits, one must manually merge, commit, and then update the parent's pointer inside the submodule; the process is cumbersome.

## Reusable conclusions

- **Represent a cross-system dependency with "the other side's immutable ID", and version it as part of your own content**; do not own the other side's data, only pin it.
- **Separate the dependency's metadata (location, policy) from the dependency itself**: the metadata is versioned with the project to provide defaults, and local config can override it.
- **Separate name from path**, with the name as a stable identifier and the path allowed to change over history.
- **Cache parse results by content ID**, so the same config in history is parsed only once.
- **Keep the dependency's data centrally inside the host, with only a pointer in the working tree**, so deleting the working tree does not lose data.
- **Drive dependency synchronization from the host's history**: pull only dependencies whose record changed.
- **Automatically handle only fast-forward when merging dependency versions**, leaving forks to humans.

**When not to copy this**:

- When a dependency needs to be modified frequently together with the host (same team, same review, same release), the submodule's two-step commit flow is painful, and a monorepo or package manager is more suitable.
- When the dependency's version selection needs a semantic range ("any patch version above 1.2"), pinning a single commit ID is too rigid; use a package manager with version resolution.
- When the number of dependencies is huge and the nesting is deep, the cost of recursive synchronization and recursive checkout rises sharply.

## Comparison with AOSA

- V2-006-026: AOSA explains that file history is linked all the way to the commit through the directory structure. A gitlink extends this chain one more step: a tree entry can link to a commit in another repository.
- V2-006-082: AOSA judges that Git's "face" is the repository format and the protocol. Submodules are exactly the composition of "one repository format referencing another repository format".
- AOSA does not discuss submodules; on-demand recursive fetch, submodule fast-forward merge, and configurable submodule git directories are all post-book evolution.

## Related chapters

- [[git-inspired-architecture]]: submodules are the composition mechanism between L1 history layers; the corresponding pattern chapters are [[pattern-causal-history-dag]] and [[pattern-content-addressed-store]].
- [[repository-layout]]: gitfile and commondir.
- [[merge-and-conflict-resolution]]: the detailed conflict types for submodules.
- [[path-and-input-security]]: `.gitmodules` as untrusted input.
- [[parallelism-model]]: the parallel process pool for submodule fetch.
