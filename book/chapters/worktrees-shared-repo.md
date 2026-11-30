---
id: worktrees-shared-repo
type: scale
topic: CONC
genes: [GIT-CONC-003]
label: "One repository, many working sessions: the shared and private boundary of worktrees"
description: "One repository can mount several working areas, each a parallel working session. Git uses a path table to specify item by item which things under `.git` are shared (objects, most refs, configuration, hooks) and which are private to each worktree (HEAD, the index (staging area), `refs/worktree`, temporary refs of bisect and rebase), and ref names themselves are shared or private by prefix; a branch can be checked out in only one worktree at a time; gc treats the HEAD and index of every worktree as roots of reachability; a worktree that no longer exists is cleaned up safely by \"lock marker + back-pointer file + three-month grace period\"; and per-worktree configuration requires a repository format extension first, together with moving settings that would break other worktrees."
---

"One copy of data, many parallel working sessions" is the shape of many systems: several long transactions open on one database, several analysts each running their own hypotheticals on one ledger, several experiment branches running at once on one model repository. The cheapest approach is to share the underlying data and keep only the little private state for each session. The hard part is the **boundary**: which state is shared and which is private, how shared state prevents two sessions from stepping on each other, and how a session that ended abnormally is cleaned up without deleting someone else's things. Git's worktree answers these questions concretely: a table listing shared and private paths item by item, a mutual-exclusion rule that "a branch can be occupied by only one session," treating every session's state as a root for garbage collection, and cleanup with a lock and a grace period.

## The problem it solves

- Working on several branches at once (fixing a bug, running a long test, reviewing someone else's changes) makes cloning a copy for each branch too wasteful, while switching back and forth interrupts work.
- Multiple worktrees share the object database and refs, but each worktree needs its own "current location" and index (staging area).
- Two worktrees must not check out and modify the same branch at the same time, or one commit will suddenly make the other worktree's state stale.
- If garbage collection looks only at shared refs, it deletes objects in another worktree's staging area that have not yet been committed.
- The directory a worktree lives in may be deleted outright, be on a removable disk, or be moved.
- Some configuration (for example sparse checkout, or whether the repository is bare) should apply to only one worktree.

## Code map

- Shared and private path table: lists item by item whether each path under `.git` belongs to the common directory (objects, refs, configuration, hooks, `packed-refs`, and so on are shared; `logs/HEAD`, `info/sparse-checkout`, `refs/bisect`, `refs/rewritten`, `refs/worktree`, and so on are private) ([`git@03b4152:path.c#L89-L124`](https://github.com/git/git/blob/03b4152/path.c#L89-L124)).
- Ownership of ref names: refs starting with `refs/worktree/`, `refs/bisect/`, or `refs/rewritten/` belong to each worktree ([`git@03b4152:refs.c#L880-L885`](https://github.com/git/git/blob/03b4152/refs.c#L880-L885)); the `worktrees/<name>/` and `main-worktree/` prefixes allow explicit access to another worktree's private refs ([`git@03b4152:refs.c#L944-L990`](https://github.com/git/git/blob/03b4152/refs.c#L944-L990)).
- Branch mutual exclusion: before checkout, check whether another worktree's HEAD points to this branch, and a worktree that is rebasing or bisecting that branch also counts as occupying it ([`git@03b4152:worktree.c#L500-L537`](https://github.com/git/git/blob/03b4152/worktree.c#L500-L537), [`git@03b4152:branch.c#L881-L897`](https://github.com/git/git/blob/03b4152/branch.c#L881-L897)).
- Roots of reachability: traverse every worktree's index ([`git@03b4152:revision.c#L1835-L1866`](https://github.com/git/git/blob/03b4152/revision.c#L1835-L1866)) and HEAD ([`git@03b4152:worktree.c#L602-L638`](https://github.com/git/git/blob/03b4152/worktree.c#L602-L638), [`git@03b4152:reachable.c#L318-L330`](https://github.com/git/git/blob/03b4152/reachable.c#L318-L330)).
- Cleanup: the lock reason file ([`git@03b4152:worktree.c#L305-L327`](https://github.com/git/git/blob/03b4152/worktree.c#L305-L327)); deciding whether a worktree record can be cleaned up: the directory is invalid, skip if locked, the back-pointer file is missing or invalid, the location the back-pointer names does not exist and the index's modification time is earlier than the grace period ([`git@03b4152:worktree.c#L937-L1030`](https://github.com/git/git/blob/03b4152/worktree.c#L937-L1030)); the default grace period is three months ([`git@03b4152:builtin/gc.c#L142-L144`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L142-L144)).
- Per-worktree configuration: enable the repository format extension `extensions.worktreeConfig` and move `core.bare` and `core.worktree` from the common configuration to the main worktree's private configuration ([`git@03b4152:worktree.c#L1043-L1103`](https://github.com/git/git/blob/03b4152/worktree.c#L1043-L1103)).

## Key design decisions

### 1. Use one table to specify shared and private item by item

**Approach**: `path.c` contains a table that marks, for each known path under `.git`, whether it belongs to the common directory, whether it is a directory, and whether it may be ignored as garbage: the object database, `refs`, `packed-refs`, configuration, hooks, `rr-cache`, and so on are shared; `logs/HEAD`, `info/sparse-checkout`, `refs/bisect`, `refs/rewritten`, `refs/worktree` and their logs are private to each worktree ([`git@03b4152:path.c#L89-L124`](https://github.com/git/git/blob/03b4152/path.c#L89-L124)). Paths not in the table (for example `HEAD` and `index`) are treated as private by default and placed in each worktree's own directory.

**Why**: the sharing boundary is the foundation of concurrency correctness and must be visible at a glance and maintained in one place. An explicit table makes "when a new kind of state file is added, who owns it" a question that must be answered, rather than something scattered across path concatenations everywhere. Defaulting to private is the safer choice: if a piece of state is mistakenly judged private, the worst case is that worktrees cannot see each other's; if it is mistakenly judged shared, two sessions overwrite each other.

**Cost**: the entries in the table must stay in sync with actual use; some directories are shared but individual subpaths within them are private (for example `logs` is shared while `logs/HEAD` is private), so readers must understand this "exception within sharing."

### 2. Ref names themselves carry ownership

**Approach**: refs starting with `refs/worktree/`, `refs/bisect/`, or `refs/rewritten/` belong to the current worktree ([`git@03b4152:refs.c#L880-L885`](https://github.com/git/git/blob/03b4152/refs.c#L880-L885)); the remaining refs are shared. To access another worktree's private refs, specify them explicitly with the `worktrees/<name>/...` or `main-worktree/...` prefix ([`git@03b4152:refs.c#L944-L990`](https://github.com/git/git/blob/03b4152/refs.c#L944-L990)).

**Why**: bisect marks and the temporary refs during an interactive rebase are meaningful only to the session that started them; if they were placed in shared space, two worktrees bisecting at the same time would interfere. Encoding ownership into the name prefix lets any code know where to read and write just by looking at the name, with no extra metadata; this is the same technique as partitioning by prefix in [[ref-namespaces-multitenancy]]. The explicit cross-worktree prefix ensures that "private" does not mean "invisible": tools can still look at someone else's state, but must say so explicitly.

**Cost**: the private ref prefixes are a fixed few, and a user-defined ref that should be private must be placed under `refs/worktree/`.

### 3. A branch can be occupied by only one session at a time

**Approach**: before checking out or creating a worktree, check whether another worktree's HEAD points to the same branch; a worktree in detached HEAD that is rebasing or bisecting that branch also counts as occupancy; on finding occupancy, report an error and give the occupier's path ([`git@03b4152:worktree.c#L500-L537`](https://github.com/git/git/blob/03b4152/worktree.c#L500-L537), [`git@03b4152:branch.c#L881-L897`](https://github.com/git/git/blob/03b4152/branch.c#L881-L897)).

**Why**: a branch is a shared mutable pointer (see [[pattern-immutable-core-mutable-pointers]]). If both worktrees treat it as their current branch, a commit in one worktree moves the pointer, and the other worktree's index and working area no longer correspond to its HEAD; the next commit then quietly erases the former's changes. Putting mutual exclusion at the "occupancy" level is simpler and more reliable than detecting conflicts on every commit. Counting "currently rebasing this branch" as occupancy is because rebase updates the branch at the end, and being checked out by someone else midway likewise goes wrong.

**Cost**: the same branch cannot be checked out in two places at once; when needed, one must use a detached HEAD or create another branch.

### 4. Every session's private state is a root of garbage collection

**Approach**: when computing reachable objects, traverse not only shared refs but also every worktree's HEAD ([`git@03b4152:worktree.c#L602-L638`](https://github.com/git/git/blob/03b4152/worktree.c#L602-L638), [`git@03b4152:reachable.c#L318-L330`](https://github.com/git/git/blob/03b4152/reachable.c#L318-L330)) and every worktree's index, adding the objects recorded in the index to the reachable set ([`git@03b4152:revision.c#L1835-L1866`](https://github.com/git/git/blob/03b4152/revision.c#L1835-L1866)).

**Why**: content that another worktree has already written into the object database from its staging area but not yet committed is referenced only by its index; a commit on a detached HEAD is referenced only by its HEAD. If collection looked only at the current worktree and shared refs, it would delete data another session is using. Collection over shared storage must be based on "the roots of all sessions"; this is the necessary extension of "delete only the unreachable" from [[gc-and-repack]] to the multi-session case.

**Cost**: every collection must read the index of every worktree; a repository with many stale worktrees collects more slowly and also retains objects that could have been deleted.

### 5. Cleaning up session records: lock, back-pointer, grace period

**Approach**: each linked worktree has a record under `worktrees/<name>/` in the common directory, where a `gitdir` file points back to the location of the worktree. When deciding whether a record can be cleaned up: if the record directory is invalid, clean it up; if a `locked` file exists, skip it (the lock file can carry a reason); if the back-pointer file is missing, incomplete, or empty, clean it up; only if the location the back-pointer names does not exist and the index file's modification time in the record is earlier than the grace period, clean it up ([`git@03b4152:worktree.c#L937-L1030`](https://github.com/git/git/blob/03b4152/worktree.c#L937-L1030), [`git@03b4152:worktree.c#L305-L327`](https://github.com/git/git/blob/03b4152/worktree.c#L305-L327)). The default grace period is three months ([`git@03b4152:builtin/gc.c#L142-L144`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L142-L144)).

**Why**: sessions may end abnormally: the directory is deleted outright, or is temporarily invisible on a removable disk or network share. Cleaning up based only on "the location does not exist" would mean discovering, when the disk is remounted, that the record has already been deleted. The lock marker lets the user explicitly declare "temporarily away, but do not clean up"; the grace period is based on last use (the index's modification time), leaving enough time for a temporarily invisible session; every cleanup comes with a reason, making later review easy.

**Cost**: a deleted worktree's record remains for up to three months, during which its HEAD and index are still treated as roots of reachability (see decision 4).

### 6. Per-session configuration requires an explicit format upgrade and moving dangerous settings

**Approach**: when enabling per-worktree configuration, first turn on `extensions.worktreeConfig` in the repository format; then check `core.bare=true` and `core.worktree` in the common configuration and move them to the main worktree's private configuration, because leaving these two settings in the common configuration would break all linked worktrees ([`git@03b4152:worktree.c#L1043-L1103`](https://github.com/git/git/blob/03b4152/worktree.c#L1043-L1103)).

**Why**: per-worktree configuration changes the semantics of "where configuration is read from," and an old version that does not understand it would ignore the private configuration and behave incorrectly, so it must be declared through a format extension (the required extension in [[pattern-format-as-contract]]). These two settings are moved because they originally describe "one particular worktree" yet have always lived in the common location; correcting them during the upgrade is safer than leaving the user to discover the problem. The comment also notes that `core.bare=false` stays where it is, because it may be there to cancel a `true` in the global configuration.

**Cost**: after enabling the extension, an old version of Git can no longer operate on this repository; the migration logic handles only the two known items, and other settings that "actually belong to a single worktree" still require the user's own judgment.

## Reusable conclusions

- **Specify the shared/private boundary centrally with one explicit table**, and require new state to be classified first; when unsure, default to private.
- **Encode ownership in the name** (a prefix), and provide an explicit way to access across sessions.
- **Allow only one session to occupy a shared mutable pointer at a time**, counting in-progress long operations as occupancy too.
- **Base collection over shared storage on the roots of all sessions**, including uncommitted staging state.
- **Cleaning up session records needs a lock marker, back-pointer validation, and a grace period based on last-use time**, with a reason attached to every cleanup.
- **Upgrade the format version first for any feature that changes the semantics of reading state**, and during the upgrade move misplaced settings to the correct level.

**When not to copy this**:

- When sessions need strong isolation (different tenants, different permissions), do not share the underlying storage; see [[ref-namespaces-multitenancy]].
- When there are an enormous number of sessions (thousands of short sessions), "collection must read the state of every session" becomes a bottleneck; give session state an explicit lifecycle, or put temporary state somewhere that does not participate in collection.
- In ledger scenarios, the results of several analysis sessions should not be written directly into shared pointers; complete them in private space and merge them through an admission process (see the quarantine in [[transport-protocol]]).

## Comparison with AOSA

- V2-006-068: AOSA describes the relationship among the working area, the index, and the repository. worktree generalizes that relationship from "one-to-one-to-one" to "one repository to many working areas and indexes," and specifies which parts are shared.
- When AOSA was written, `git worktree` did not yet exist (an outside-the-book perspective).

## Related chapters

- [[git-inspired-architecture]]: worktree is the multi-instantiation of the L3 working-state layer, with the L0 content layer and most of the L2 pointer layer shared.
- [[repository-layout]]: the overall layout of the `.git` directory and the common directory.
- [[refs-and-index]]: refs and the index; this chapter explains their ownership across multiple worktrees.
- [[gc-and-repack]]: roots of reachability and the grace period.
- [[resumable-operations-sequencer]]: why the in-progress state of a rebase belongs to a single worktree.
- [[config-system]]: configuration layering; per-worktree configuration is a new layer in it.
- [[bisect-debugging-as-query]]: `refs/bisect/` as a user of per-worktree private refs.
