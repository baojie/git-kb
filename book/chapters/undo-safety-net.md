---
id: undo-safety-net
type: query
topic: RELY
genes: [GIT-RELY-001]
label: "The safety net: why almost everything in Git can be recovered"
description: "Git has no undo button, but it has a safety net made of several layers: objects are immutable and are deleted only when unreachable and past a grace period; every move of a branch pointer leaves the old value in the reflog, and reflog entries are themselves garbage-collection roots; operations that move HEAD a long way first save the old position in ORIG_HEAD; uncommitted work can be stored as ordinary commit objects (stash); operations that would overwrite uncommitted changes or untracked files check file by file and refuse before touching anything; leaving commits that no branch points to gives a warning and the command to recover them; a truly unrecoverable deletion requires an explicit force; fsck can list and export unreferenced objects; and the chapter is clear about what it does not protect, namely content that never entered the object database."
---
A system that lets you rewrite history, reset branches, and discard changes — how does it let users dare to use those features? Git's answer is not to provide a general undo but to make **most operations structurally non-destructive**, and then to block the few that really do destroy information. This safety net is not a single feature but a direct corollary of [[pattern-immutable-core-mutable-pointers]] plus a few supplementary rules: content is immutable, so rewriting only points a pointer at new objects; the old objects are still there, and as long as you remember their names you can get them back; so the only remaining problems are remember the name and do not collect too early. This chapter looks at these layers separately. For a ledger system it answers whether, after an operator makes a mistake, the system can be restored to before the mistake.

## The problem it solves

- Rebase, amend, and reset make a batch of commits disappear from a branch, and the user may regret it immediately.
- A branch is deleted by mistake, or overwritten by a force push.
- When switching branches or merging, the working tree has uncommitted changes, or untracked files that happen to have the same name as a file to be written.
- You want to set aside your current changes for a while to do something else.
- You made a few commits in a detached state and then switched away.
- Some operations (cleaning untracked files, hard reset) really do destroy content that has not yet entered the object database.
- The safety net cannot keep everything forever, or the repository would only grow.

## Code map

- Log of pointer moves: which refs record a reflog by default (branches, remote-tracking branches, notes, `HEAD`) ([`git@03b4152:refs.c#L1064-L1078`](https://github.com/git/git/blob/03b4152/refs.c#L1064-L1078)); expiry rules: delete past the total expiry, delete past the shorter expiry if already unreachable from the current tip ([`git@03b4152:reflog.c#L370-L402`](https://github.com/git/git/blob/03b4152/reflog.c#L370-L402)); the defaults of 90 days and 30 days ([`git@03b4152:Documentation/config/gc.adoc#L115-L131`](https://github.com/git/git/blob/03b4152/Documentation/config/gc.adoc#L115-L131)).
- reflog entries are gc roots ([`git@03b4152:reachable.c#L326-L332`](https://github.com/git/git/blob/03b4152/reachable.c#L326-L332)); the grace period for unreachable objects is in [[gc-and-repack]].
- Before moving `HEAD` a long way, save the old position to `ORIG_HEAD` ([`git@03b4152:reset.c#L43-L58`](https://github.com/git/git/blob/03b4152/reset.c#L43-L58)).
- stash: store the index (staging area) and the working tree each as a commit, the working-tree commit having `HEAD`, the index commit (and optionally an untracked-files commit) as parents; register it on `refs/stash` and force a reflog for it ([`git@03b4152:builtin/stash.c#L1556-L1626`](https://github.com/git/git/blob/03b4152/builtin/stash.c#L1556-L1626), [`git@03b4152:builtin/stash.c#L1142-L1145`](https://github.com/git/git/blob/03b4152/builtin/stash.c#L1142-L1145)).
- Checks before acting: refuse a file to be overwritten if it differs from the index (staging area) ([`git@03b4152:unpack-trees.c#L2224-L2270`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L2224-L2270)); the corresponding error kinds: would be overwritten, not up to date, would lose untracked files ([`git@03b4152:unpack-trees.c#L42-L50`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L42-L50)).
- Warning and recovery hint when leaving a commit that no branch points to ([`git@03b4152:builtin/checkout.c#L1072-L1123`](https://github.com/git/git/blob/03b4152/builtin/checkout.c#L1072-L1123)).
- Destroying untracked files requires an explicit force ([`git@03b4152:builtin/clean.c#L956-L957`](https://github.com/git/git/blob/03b4152/builtin/clean.c#L956-L957)).
- Recovering unreferenced objects: list the dangling starting points and export them to `lost-found` ([`git@03b4152:builtin/fsck.c#L269-L339`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L269-L339)).

## Key design decisions

### 1. Rewriting does not destroy the old record, it just stops pointing at it

**Approach**: Rebase, amend, and reset do not modify existing commit objects; they create new objects and move branch pointers. The old objects stay in the object database as unreachable objects, and are collected only after the grace period (see [[gc-and-repack]]).

**Why**: This is not a feature designed for undo but a natural consequence of content addressing plus immutable objects (see [[pattern-content-addressed-store]]): an object's name is determined by its content and cannot be changed in place. So any rewrite history operation automatically leaves a complete old version behind, and undoing it only needs moving the pointer back. The rest of the safety net's layers all solve where to find the old object's name and when can it really be deleted.

**Cost**: The repository accumulates data the user thought was discarded, including accidentally committed large files and sensitive content; really deleting it is then hard (see the compliant-deletion item in [[auditability-checklist]]).

### 2. Every pointer move leaves the old value, and the log itself keeps the old objects alive

**Approach**: Branches, remote-tracking branches, notes refs, and `HEAD` have the reflog on by default ([`git@03b4152:refs.c#L1064-L1078`](https://github.com/git/git/blob/03b4152/refs.c#L1064-L1078)), and each update appends old value, new value, who, when, why. When computing reachability for collection, objects appearing in the reflog are also treated as roots ([`git@03b4152:reachable.c#L326-L332`](https://github.com/git/git/blob/03b4152/reachable.c#L326-L332)). reflog expiry has two tiers: after 90 days, delete unconditionally; after 30 days, delete early if the commit the entry points to is no longer reachable from the branch's current position ([`git@03b4152:reflog.c#L370-L402`](https://github.com/git/git/blob/03b4152/reflog.c#L370-L402), [`git@03b4152:Documentation/config/gc.adoc#L115-L131`](https://github.com/git/git/blob/03b4152/Documentation/config/gc.adoc#L115-L131)).

**Why**: Immutable objects only solve that the old data still exists; the reflog solves what the old data is called: the user need not remember a forty-character hash, only say where this branch was yesterday or HEAD three steps ago. Making reflog entries serve as gc roots ties two things together: as long as the log still has it, the object is not deleted. The two-tier expiry is a fine compromise: old positions still in the current history are cheap (the objects would be kept anyway), so keep more of them; old positions that have really been rewritten are the ones that take space, so keep fewer, but 30 days is still enough to notice most mistakes.

**Cost**: The reflog is local only and does not travel with push or clone; unless configured explicitly, a bare repository does not record a reflog ([`git@03b4152:refs/files-backend.c#L1920-L1921`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1920-L1921)), so a branch overwritten by a force push may not be recoverable on the server. After expiry it is really gone. The reflog can be modified directly by anyone with permission and must not be used as audit evidence (see [[auditability-checklist]]).

### 3. Dangerous operations leave a road sign back first

**Approach**: Operations that move `HEAD` a long way (reset, merge, rebase) write the original position into `ORIG_HEAD` before acting ([`git@03b4152:reset.c#L43-L58`](https://github.com/git/git/blob/03b4152/reset.c#L43-L58)). This update itself also carries a reflog message.

**Why**: The reflog can recover any old position, but the user has to count how many steps back by themselves. For the most common regret scenario (wanting to go back right after a merge or rebase), a fixed-name road sign lets the recovery command be written into documentation and hints. The cost is just writing one ref.

**Cost**: There is only one slot, and the next dangerous operation overwrites it; it records only the position of `HEAD`, not the state of the working tree and staging area.

### 4. Uncommitted work can also become ordinary objects

**Approach**: stash writes the current index (staging area) as a tree and makes it a commit (parent `HEAD`), then makes the working-tree state another commit with `HEAD` and the index commit as parents; when untracked files are included there is one more parent ([`git@03b4152:builtin/stash.c#L1556-L1626`](https://github.com/git/git/blob/03b4152/builtin/stash.c#L1556-L1626)). The result is registered on `refs/stash`, and a reflog is forcibly created for it; the stack formed by repeated stashes is in fact the reflog of this ref ([`git@03b4152:builtin/stash.c#L1142-L1145`](https://github.com/git/git/blob/03b4152/builtin/stash.c#L1142-L1145)).

**Why**: Uncommitted changes are the safety net's biggest gap, because they are not yet in the object database. stash does not invent a new storage format; it expresses a snapshot of the working tree as existing commit objects, using the shape of a merge commit to record both its relation to `HEAD` and to the index (staging area). That way it immediately enjoys all the properties of the object database: immutable, comparable, restorable onto another base with the existing merge machinery, and protected by the gc rules. Using the reflog as the stack also saves building another kind of list structure.

**Cost**: stash depends on the reflog, so it also expires and does not travel with push; expressing working-tree state as commit objects makes its shape unintuitive, and it looks strange when viewed with the ordinary history-viewing commands.

### 5. Operations that would destroy unsaved content check file by file before acting

**Approach**: When switching branches, merging, or resetting, the engine that updates the working tree first checks each file that is to be rewritten or deleted: if the file in the working tree differs from what the index (staging area) records (there are uncommitted changes), mark this path as rejected ([`git@03b4152:unpack-trees.c#L2224-L2270`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L2224-L2270)); if a file to be created would overwrite an untracked file, reject it too. Errors are split into several kinds: would be overwritten, not up to date, would lose untracked files in the directory ([`git@03b4152:unpack-trees.c#L42-L50`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L42-L50)). Only after every path has been checked and nothing is rejected does the actual change begin.

**Why**: The first four layers protect things that have already entered the object database; uncommitted modifications and untracked files in the working tree exist in only one copy, and once overwritten there is nowhere to find them. So here a completely different strategy is used: not leave a way back but do not let it happen. Checking everything before acting avoids the middle state of found the conflict after half the change was made (compare [[index-and-worktree]]). All rejected paths are collected and reported together, so the user can deal with them in one go.

**Cost**: An operation fails as a whole because of an insignificant local modification, and the user must commit, stash, or explicitly discard first; when a force is explicitly requested, this layer is skipped.

### 6. A truly unrecoverable deletion requires an explicit force, and leaving unnamed commits warns

**Approach**: The command that deletes untracked files refuses to run by default unless given a force option, interactive mode, or dry-run mode ([`git@03b4152:builtin/clean.c#L956-L957`](https://github.com/git/git/blob/03b4152/builtin/clean.c#L956-L957)). When switching away from a commit that no branch points to, Git computes how many commits would become unreferenced as a result, prints their summaries, and gives the command to create a branch for them ([`git@03b4152:builtin/checkout.c#L1072-L1123`](https://github.com/git/git/blob/03b4152/builtin/checkout.c#L1072-L1123)).

**Why**: Where the safety net has holes there must be guardrails. Untracked files never entered the object database, and deleting them is one of the few truly irreversible operations in Git, so by default the user must state it one more time, and a dry-run mode shows what would be deleted first. Leaving unnamed commits is another case: the data is still there and still in the reflog, but an ordinary user does not know how to find it, so telling the user the name and the recovery command at the moment it is about to become hard to find is far more effective than teaching them to dig through the reflog afterwards.

**Cost**: A force option, used for long enough, becomes typed out of habit, and the guardrail's effect fades; hints like these are noise in scripted use, so they can be turned off by configuration (see the hint mechanism in [[error-handling-conventions]]).

### 7. The last layer: find the unreferenced objects

**Approach**: While checking connectivity, fsck lists unreachable objects that nothing points to as dangling objects: the source comment explains that such starting points are usually discarded commits, such as a mistakenly deleted branch, and are the first place to start looking. With the right option they can be exported to the `lost-found` directory, with file contents written out directly and commits written out by ID ([`git@03b4152:builtin/fsck.c#L269-L339`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L269-L339)).

**Why**: When the reflog has no record either (for example the log disappeared when the ref was deleted, or the object is file content that was `add`ed to the staging area and then replaced), the object itself may still be within the grace period. Listing only the starting points rather than every unreachable object narrows thousands of candidates down to usually just a few, so a person can actually look at them one by one.

**Cost**: This is manual archaeology, with no names and no context, identifiable only by content; objects past the collection grace period are not among them.

## Reusable conclusions

- **Make modification structurally non-destructive**: immutable records plus mutable pointers, so rewriting is only a pointer move and undo is only moving the pointer back.
- **Log every move of a pointer, and let the log entries keep the data they point to alive**; tier the retention period by whether it is still in the current history.
- **Write a fixed-name road sign before a dangerous operation**, so the most common recovery needs no log lookups.
- **Express an unsaved work state in an existing record type**, and it automatically gets all the protection.
- **Use guardrails for what cannot be protected**: check everything and refuse before acting; irreversible deletion needs an explicit force by default, and offers a dry-run mode.
- **At the moment data is about to become hard to find, tell the user its name and how to recover it.**
- **Keep a last resort**: something that can list the starting points of unreferenced but not yet collected data.
- **Say clearly what the safety net does not protect**: content that never entered storage, content past its retention period, and content that exists only in a local log and not on the other side.

**When not to copy this**:

- A ledger should not offer move the pointer back undo: a correction must be an appended reversal record, with both the original record and the correction kept in the official history (see [[notes-and-replace]] and [[auditability-checklist]]). The approach in this chapter suits an operator's working tree and draft state, not records already posted.
- Data with a compliant-deletion requirement must not go into storage that cannot be cleaned up; the safety net directly conflicts with the right to be forgotten.
- State shared by many people on a server must not rely on each person's local log for recovery; it needs the server's own ref-change log and protection rules (deny force push, protect branches).
- When the volume of data within the retention period is large (large files rewritten frequently), the grace period and logs significantly increase storage, and the retention period must be shortened or large files moved out.

## Comparison with AOSA

- V2-006-061: AOSA treats the integrity SHA provides as a means against content corruption. This chapter shows that the same immutable objects also provide another kind of safety: protection against the user's own mistakes.
- V2-006-087: AOSA mentions that Git is unfriendly to new users. The warning when leaving unnamed commits, and the refusal and hints before overwriting, are the project's remedies on the side of tell the user before the mistake.

## Related chapters

- [[git-inspired-architecture]]: the safety net is a direct product of the division between the immutable L0 content layer and the mutable L2 pointer layer; the corresponding pattern chapter is [[pattern-immutable-core-mutable-pointers]].
- [[refs-and-index]]: the reflog format and ref updates.
- [[gc-and-repack]]: the grace period for unreachable objects and the gc roots.
- [[index-and-worktree]]: the two-phase process of updating the working tree and the rejection rules.
- [[resumable-operations-sequencer]]: aborting and resuming multi-step operations, and automatic stash.
- [[worktrees-shared-repo]]: with several worktrees, each `HEAD` and index are likewise gc roots.
- [[error-handling-conventions]]: the hint mechanism and suggestions that can be turned off.
- [[auditability-checklist]]: why the reflog is not an audit log, and the gap in compliant deletion.
