---
id: refs-and-index
type: storage
topic: DATA
genes: [GIT-ARCH-001, GIT-CONC-001]
label: "Refs, HEAD, and the staging area"
description: "Git compresses all mutable state into two things: refs, which point at object IDs, and a flat index with a stat cache; the former is updated by a lockfile plus compare-and-swap, and the latter is the buffer layer between the working tree and the object database."
---
[[object-model]] makes objects immutable, but a repository always needs something that changes: which commit a branch currently points at, which branch HEAD is on, and which changes the next commit will include. Git compresses this mutable state into two places. One is **refs**: a mapping from name to object ID, where every update is a compare-and-swap of "only change to Y if the old value equals X". The other is the **index (staging area)**: a flat, path-sorted list that records which blob each path will use at the next commit, and caches the stat information of working-tree files so their contents need not be re-read every time.

## The problem it solves

Immutable objects can be copied and cached freely, but "the current state" must have a single authoritative location, and it must stay consistent when multiple processes operate at once: two `git fetch` runs updating the same remote-tracking branch at the same time, or a hook reading HEAD in the middle of a commit. AOSA describes the interaction of the three areas: the repository, the index, and the working directory, where `checkout` moves HEAD, fills the index, and refreshes the working directory (V2-006-047) (V2-006-050) (V2-006-051).

Another class of problems is performance. Re-hashing every file in the working tree on every `status` is unacceptable; but looking only at the modification time can miss a change that "was written twice within the same second". The index must be both a committable list and a trustworthy filesystem cache.

## Code map

- Ref backend abstraction: `struct ref_storage_be` is a function table including a transaction's prepare/finish/abort, iteration, reflog read and write, and so on, see [`git@03b4152:refs/refs-internal.h#L567-L605`](https://github.com/git/git/blob/03b4152/refs/refs-internal.h#L567-L605). There are currently three implementations: `files`, `packed`, and `reftable`.
- The `files` backend: parsing of loose ref files is at [`git@03b4152:refs/files-backend.c#L668-L698`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L668-L698), writing a symbolic ref at [`git@03b4152:refs/files-backend.c#L2177-L2193`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2177-L2193), committing the lockfile at [`git@03b4152:refs/files-backend.c#L1863-L1892`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1863-L1892), comparing the old value at [`git@03b4152:refs/files-backend.c#L2615-L2666`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2615-L2666), and writing the reflog at [`git@03b4152:refs/files-backend.c#L1986-L2006`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1986-L2006).
- Generic transaction entry point: `ref_transaction_prepare` fires a hook both before and after calling the backend, and rejects ref updates inside the isolation area, see [`git@03b4152:refs.c#L2702-L2730`](https://github.com/git/git/blob/03b4152/refs.c#L2702-L2730).
- Lockfile protocol: the comment in [`git@03b4152:lockfile.h#L4-L30`](https://github.com/git/git/blob/03b4152/lockfile.h#L4-L30) is the manual for the whole mechanism.
- index: the header and entry structures are at [`git@03b4152:read-cache-ll.h#L12-L37`](https://github.com/git/git/blob/03b4152/read-cache-ll.h#L12-L37), file validation at [`git@03b4152:read-cache.c#L1728-L1757`](https://github.com/git/git/blob/03b4152/read-cache.c#L1728-L1757), and the stat comparison and racy determination at [`git@03b4152:read-cache.c#L318-L375`](https://github.com/git/git/blob/03b4152/read-cache.c#L318-L375).

## Key design decisions

### 1. A ref is a small text file, and a symbolic ref adds one layer of indirection

**Approach**: In the `files` backend, the content of a ref file is either the hex form of an object ID or `ref: <another ref name>`. The parse function first recognizes the `ref:` prefix, records the target name, and sets `REF_ISSYMREF`; otherwise it parses the OID as hex, and marks it corrupt if non-whitespace characters follow ([`git@03b4152:refs/files-backend.c#L668-L698`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L668-L698)). Writing a symbolic ref is just `fprintf("ref: %s\n")` into the lockfile ([`git@03b4152:refs/files-backend.c#L2177-L2193`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2177-L2193)). Repository discovery also relies on this format to recognize HEAD: HEAD must be a symbolic ref into `refs/`, or a valid object ID (detached HEAD), see [`git@03b4152:setup.c#L350-L400`](https://github.com/git/git/blob/03b4152/setup.c#L350-L400).

**Why**: A branch is a pointer, not part of history, so creating a branch is writing a file of some forty bytes. HEAD points at a branch through a symbolic ref, so "switching branches" and "committing on the current branch" become two different writes: the former changes HEAD, the latter changes the ref HEAD points at.

**Cost**: Ref names map directly onto file paths, so they inherit filesystem constraints: on a case-insensitive filesystem `Foo` and `foo` collide, and `a` and `a/b` cannot both exist (one would be a file, the other a directory). With tens of thousands of refs, reading and writing them file by file is also slow. This is why `packed-refs` and later `reftable` appeared.

### 2. Lockfile plus compare-and-swap, and readers never block

**Approach**: To modify file `X`, first create `X.lock` with `O_CREAT|O_EXCL`, write the new content, then `rename` it onto `X`; when the process exits abnormally, the lockfile is cleaned up by atexit and the signal handlers. The comment states explicitly: the lock only blocks other writers, and a reader sees either the old content or the new content ([`git@03b4152:lockfile.h#L4-L30`](https://github.com/git/git/blob/03b4152/lockfile.h#L4-L30)). A ref update adds a layer of optimistic concurrency on top: the caller declares the old value it expects, and `check_old_oid` rejects the update when the actual value does not match; when the expectation is "does not exist" but the ref already exists, it reports `reference already exists` ([`git@03b4152:refs/files-backend.c#L2615-L2666`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2615-L2666)). Finally `commit_ref` commits the lockfile into place, first trying to remove an empty directory left at the target location ([`git@03b4152:refs/files-backend.c#L1863-L1892`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1863-L1892)).

**Why**: Most operations read far more often than they write, and the atomicity of `rename` makes the read path completely lock-free. Compare-and-swap ties "the state I read" to "the state I am about to write"; `push`'s rejection of non-fast-forwards and `fetch`'s concurrent updates are both built on this primitive.

**Cost**: The lock is exclusive and has no wait queue, so a conflicting party simply fails and the layer above decides whether to retry. If the process is killed with `kill -9` or the machine loses power, atexit does not run, and the leftover `.lock` must be deleted by hand. Atomic updates of multiple refs are only best-effort in the `files` backend: lock one by one, `rename` one by one, and a mid-way failure cannot be fully rolled back. This is one of the problems `reftable` aims to solve: reftable writes a transaction as one new table and atomically replaces the table list, so a multi-ref update within a single stack is atomic (see [[refs-reftable-transactions]]).

### 3. Make ref storage a replaceable backend

**Approach**: The upper layer sees only the `struct ref_storage_be` function table: `transaction_prepare`, `transaction_finish`, `iterator_begin`, `read_raw_ref`, the various reflog operations, and `fsck` ([`git@03b4152:refs/refs-internal.h#L567-L605`](https://github.com/git/git/blob/03b4152/refs/refs-internal.h#L567-L605)). The generic layer's `ref_transaction_prepare` handles sorting and deduplication, checks the isolation area, and fires the `reference-transaction` hook before calling the specific backend ([`git@03b4152:refs.c#L2702-L2730`](https://github.com/git/git/blob/03b4152/refs.c#L2702-L2730)).

**Why**: Loose files are simple and transparent, which suits small repositories; a large repository with tens of thousands of tags needs a compact sorted file. By lifting transaction semantics up and pushing the storage format down, the storage can be swapped without changing callers.

**Cost**: Semantic differences between backends can only be covered by tests; for example, case conflicts and file/directory conflicts do not exist in reftable, but are still checked to stay compatible with the `files` behavior. The abstraction layer also means the debugging convenience of "a ref is a file you can `cat`" no longer holds in general.

### 4. reflog: an append-only log of refs, private and local

**Approach**: Every ref change appends a line `old OID new OID committer info\tmessage` to `logs/<refname>` ([`git@03b4152:refs/files-backend.c#L1986-L2006`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1986-L2006)), and the file is opened with `O_APPEND` ([`git@03b4152:refs/files-backend.c#L1894-L1900`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1894-L1900)). By default a log is created automatically only for `refs/heads/`, `refs/remotes/`, `refs/notes/`, and `HEAD` ([`git@03b4152:refs.c#L1064-L1078`](https://github.com/git/git/blob/03b4152/refs.c#L1064-L1078)).

**Why**: A ref is a mutable pointer; once the pointer moves, the old value is lost, even though the old commit still exists in the object database. The reflog is the undo log for this layer of mutable state, letting the original commit be recovered after `reset --hard`, and making gc treat commits that ever appeared in the reflog as reachable.

**Cost**: The reflog is not transferred by push/fetch and is only valid locally; it also extends object lifetime, so maintenance tasks must periodically run `reflog expire --all` to age out old entries ([`git@03b4152:builtin/gc.c#L329-L335`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L329-L335)), after which gc reclaims objects that are no longer reachable (see [[packfile-and-delta]]).

### 5. The index: a committable list that is also a filesystem cache

**Approach**: The index file begins with the `DIRC` signature, a version number (2-4), and the entry count, and ends with a hash over all the preceding content ([`git@03b4152:read-cache-ll.h#L12-L20`](https://github.com/git/git/blob/03b4152/read-cache-ll.h#L12-L20), [`git@03b4152:read-cache.c#L1728-L1757`](https://github.com/git/git/blob/03b4152/read-cache.c#L1728-L1757)). Each entry stores stat data, mode, flags, OID, and path; two of the flag bits encode the merge stage (stage 0 means resolved, while 1/2/3 are the common ancestor, ours, and theirs), see [`git@03b4152:read-cache-ll.h#L22-L37`](https://github.com/git/git/blob/03b4152/read-cache-ll.h#L22-L37). To decide whether a working-tree file has changed, it first compares type, execute bit, and stat fields ([`git@03b4152:read-cache.c#L318-L360`](https://github.com/git/git/blob/03b4152/read-cache.c#L318-L360)). If a file's mtime is not earlier than the index's own write time, the entry is "racy" and the stat alone cannot be trusted ([`git@03b4152:read-cache.c#L362-L375`](https://github.com/git/git/blob/03b4152/read-cache.c#L362-L375)).

**Why**: Making "the content of the next commit" a complete list means `commit` only has to turn the index into a tree, without scanning the working tree. `git commit` uses the tree ID cached in the index (cache-tree) directly as the root tree of the new commit ([`git@03b4152:builtin/commit.c#L1938-L1942`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L1938-L1942)). The stat cache lets `status` only `lstat` rather than read files in a large repository. Merge conflicts are recorded directly in the index with stage bits, so the conflict itself becomes a queryable state that can be resolved one entry at a time (see [[dag-and-merge]]).

**Cost**: The index is read and written as a whole file, so at hundreds of thousands of paths every update rewrites all of it. Git added extensions such as split index, sparse index, and fsmonitor for this, at the price of rising complexity. The racy determination depends on filesystem timestamp precision, so a clock going backwards or unsynchronized times on a network filesystem can still cause a misjudgment. The cost at the user level is more visible: the intermediate concept of the "staging area" is one of the steepest parts of Git's learning curve.

## Reusable conclusions

- **Shrink mutable state as far as possible into "a pointer from name to immutable ID"**, and update it with compare-and-swap. Optimistic lock version numbers in databases and CAS writes in a configuration center are the same pattern.
- **Write a temporary file and then `rename`** is the cheapest atomic replacement on a single machine; combined with `O_EXCL` lockfile creation, you get both mutual exclusion and, after a crash, "either the old or the new".
- **Give a mutable pointer an append-only log**, and undo capability costs almost nothing.
- **Cache decisions must account for "a second modification within the same time granularity"**. Git's racy determination is a corner case any mtime-based incremental build system should borrow.

**When not to copy this**:

- When strong atomicity across multiple keys is needed, "one file per key, lock, then rename" is not enough: a mid-way failure leaves a partial update. Use storage with a journal or a single file (reftable, SQLite, and the like) instead.
- On network filesystems that do not guarantee `rename` atomicity or do not support `O_EXCL`, the lockfile protocol fails.
- When the state is large and updates are frequent, the index design of "rewrite the whole file" becomes a bottleneck and should be changed to an incrementally updatable structure.

**For ledger systems**: "Current balance" and "currently effective version" are the pointers here: an update must carry the expected old value and compare it inside an atomic operation, even across the network (see [[push-concurrency-control]]). Two things cannot be copied: the pointer's change log here is stored only locally, expires, and can be modified by anyone with permission, so it cannot serve as an audit log; a ledger needs an append-only, externally verifiable record of changes (see [[auditability-checklist]]). And a state already posted does not offer "move the pointer back" undo; corrections can only be appended (see [[undo-safety-net]]).

## Comparison with AOSA

- V2-006-045, V2-006-046, V2-006-047: AOSA lists the file types under `.git` and distinguishes the repository from the working directory. In v2.56.1, ref storage has been abstracted into replaceable backends, and "a ref is a file under `refs/`" holds only for the `files` backend.
- V2-006-048, V2-006-049: AOSA describes the index as the staging area between the working directory and the repository, by default a single file. The source shows it is also a stat cache and a conflict record.
- V2-006-051, V2-006-053, V2-006-054: AOSA demonstrates `checkout` moving HEAD, and the `master` ref not yet existing before the first commit. This corresponds to HEAD being a symbolic ref that can point at a ref that does not exist yet.

## Related chapters

- [[git-inspired-architecture]]: the architecture-pattern overview distilled from this chapter; the corresponding pattern chapter is [[pattern-immutable-core-mutable-pointers]].
- [[object-model]]: the immutable objects that refs point at.
- [[dag-and-merge]]: how the index's stage bits carry merge conflicts.
- [[hooks]]: at which step of a ref transaction the `reference-transaction` hook is attached.
- [[repository-layout]]: how multiple worktrees share refs but each have their own HEAD and index.
- [[sparse-checkout-and-cone]], [[fsmonitor-and-untracked-cache]]: sparse representation and incremental refresh of the index in large repositories.
- [[lockfile-discipline]]: the lockfile protocol that ref and index updates rely on.
- [[push-concurrency-control]]: how compare-and-swap extends to a push on the other side of the network.
- [[batch-interfaces-for-machines]]: a batch interface that exposes the prepare and commit of a ref transaction to callers.
