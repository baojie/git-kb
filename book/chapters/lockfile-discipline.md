---
id: lockfile-discipline
type: storage
topic: CONC
genes: [GIT-CONC-001, GIT-CONC-004]
label: "Lockfile discipline: one update protocol for all mutable files"
description: "Every mutable file in Git (the index (staging area), refs, packed-refs, configuration, ...) follows the same update protocol: create 'filename.lock' with O_CREAT|O_EXCL as the mutex, write the new content into the lockfile, rename it onto the real name to commit, delete the lockfile to roll back; readers take no lock and only ever see the old or the new version; all uncommitted lockfiles are registered in one linked list and automatically deleted when the process exits normally or is terminated by a signal, and only those created by this process are deleted; when a lock cannot be taken it retries with quadratic backoff and random jitter, and the timeout is decided by the caller; Git never breaks a stale lock automatically, and only uses an optional PID file to tell the user on error that the lock may be stale."
---
Many earlier chapters mention "write a temporary file, then atomically rename": the compare-and-swap of refs, index updates, writing configuration, and replacing the commit-graph. They all use the same small module. This chapter treats that protocol on its own, because it is the whole of Git's means of getting "atomic updates" and "writer exclusion" without a database or a daemon, and it is also the part that any system that stores state in ordinary files can copy as is. Its value is not some clever trick but **discipline**: across the whole project there is only one way to update a mutable file, and crash cleanup, retry, and error messages are all implemented in one place.

## The problem it solves

- Multiple processes may modify the same file at once, and a later writer must not silently overwrite an earlier one.
- If the process crashes or power is lost halfway through a write, readers must not see half a file.
- Reads far outnumber writes, so readers should not be blocked by a lock.
- A lock left behind after an abnormal exit must not block later comers forever, but must not be deleted by mistake either.
- When a lock cannot be taken, whether to fail immediately or wait a while has different reasonable answers for different files.
- When a user sees "unable to lock", they need to know whether someone really is using it or it is a leftover stale lock.

## Code map

- Protocol description: mutual exclusion and atomic updates, automatic cleanup, readers seeing only the old or the new version; the call order and error-handling conventions ([`git@03b4152:lockfile.h#L4-L91`](https://github.com/git/git/blob/03b4152/lockfile.h#L4-L91)).
- Locking: after resolving symbolic links, create `<filename>.lock` next to the target ([`git@03b4152:lockfile.c#L168-L190`](https://github.com/git/git/blob/03b4152/lockfile.c#L168-L190)); underneath, open with `O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC` and register it in the active temporary-file table ([`git@03b4152:tempfile.c#L135-L161`](https://github.com/git/git/blob/03b4152/tempfile.c#L135-L161)).
- Commit and rollback: commit is close then `rename` onto the real name, and on failure delete the temporary file ([`git@03b4152:tempfile.c#L335-L357`](https://github.com/git/git/blob/03b4152/tempfile.c#L335-L357), [`git@03b4152:lockfile.c#L352-L366`](https://github.com/git/git/blob/03b4152/lockfile.c#L352-L366)); rollback is deleting the lockfile ([`git@03b4152:lockfile.c#L368-L372`](https://github.com/git/git/blob/03b4152/lockfile.c#L368-L372)).
- Automatic cleanup: register `atexit` and the signal handlers on first activation; cleanup handles only entries owned by this process, and the signal-handling path uses only the async-signal-safe `unlink` ([`git@03b4152:tempfile.c#L66-L98`](https://github.com/git/git/blob/03b4152/tempfile.c#L66-L98), [`git@03b4152:tempfile.c#L112-L124`](https://github.com/git/git/blob/03b4152/tempfile.c#L112-L124)).
- Retry: quadratic backoff, plus or minus 25% random jitter, a backoff cap, a timeout of 0 means try once, -1 means wait forever; only "the lock is already held" is retried ([`git@03b4152:lockfile.c#L192-L252`](https://github.com/git/git/blob/03b4152/lockfile.c#L192-L252)). Each caller sets its own timeout: loose refs default to 100 milliseconds ([`git@03b4152:refs.c#L992-L1005`](https://github.com/git/git/blob/03b4152/refs.c#L992-L1005)), packed-refs defaults to 1 second ([`git@03b4152:refs/packed-backend.c#L1242-L1246`](https://github.com/git/git/blob/03b4152/refs/packed-backend.c#L1242-L1246)).
- Diagnosing a stale lock: the optional PID file ([`git@03b4152:lockfile.c#L112-L139`](https://github.com/git/git/blob/03b4152/lockfile.c#L112-L139)); on error it reads the PID and probes whether the process is alive, giving three hints respectively "may still be held", "the holder is gone", and "unknown" ([`git@03b4152:lockfile.c#L254-L300`](https://github.com/git/git/blob/03b4152/lockfile.c#L254-L300)).

## Key design decisions

### 1. The lockfile is at once the mutex and the draft of the new version

**Approach**: To modify `F`, first create `F.lock` with `O_CREAT|O_EXCL`; success means the lock is taken, and failure (the file already exists) means someone else holds the lock. The new content is written directly into `F.lock`, and after writing it is `rename`d onto `F`: this single step both "publishes the new version" and "releases the lock". Giving up on the change deletes `F.lock` ([`git@03b4152:lockfile.h#L4-L91`](https://github.com/git/git/blob/03b4152/lockfile.h#L4-L91), [`git@03b4152:tempfile.c#L135-L161`](https://github.com/git/git/blob/03b4152/tempfile.c#L135-L161), [`git@03b4152:tempfile.c#L335-L357`](https://github.com/git/git/blob/03b4152/tempfile.c#L335-L357)).

**Why**: Exclusive creation and rename are two atomic operations that filesystems commonly provide, and with them no extra lock service is needed. Combining "the lock" and "the content to be committed" into the same file eliminates the possibility of the two getting out of sync: there is no state of "the lock is held but the draft is lost" or "the draft is written but the lock was taken by someone else". Committing and unlocking are the same system call, with no window in between.

**Cost**: Every modification rewrites the whole file, which does not suit very large files updated locally and frequently (this is one reason [[refs-reftable-transactions]] introduced an append-based format); it depends on the filesystem correctly implementing exclusive creation and atomic rename, which does not hold on some network filesystems.

### 2. Readers take no lock and only ever see the old or the new version

**Approach**: A lockfile only blocks other writers; a reader opens the real file directly, and because rename is atomic, what it reads is either the complete old content or the complete new content ([`git@03b4152:lockfile.h#L4-L91`](https://github.com/git/git/blob/03b4152/lockfile.h#L4-L91)).

**Why**: Reads far outnumber writes, so making readers lock-free is the key to performance and simplicity. This is the plainest form of multi-version concurrency control: at any moment there is only one complete version under the real name, and the writer prepares the next version alongside it. It does not matter if the file is replaced while a reader is reading, since it holds a handle to the old file.

**Cost**: What a reader reads may be a version that is about to become stale; a caller that needs "read-then-write" consistency must take the lock before reading, or compare the old value at commit time (see the compare-and-swap of ref updates in [[refs-and-index]]). A read across multiple files has no consistent snapshot.

### 3. An uncommitted lock automatically rolls back when the process exits

**Approach**: Every active temporary file is registered in a global linked list. The first time one is created, the exit handler and handlers for common signals are registered; when the process exits normally, calls `die()`, or is terminated by a signal, it walks the list and closes and deletes every file not yet committed. Before deleting, it checks the owner process ID and cleans up only what this process created; the signal-handling path calls only `unlink` and prints no warnings ([`git@03b4152:tempfile.c#L66-L98`](https://github.com/git/git/blob/03b4152/tempfile.c#L66-L98), [`git@03b4152:tempfile.c#L112-L124`](https://github.com/git/git/blob/03b4152/tempfile.c#L112-L124)).

**Why**: If every caller had to remember to clean up locks on every error path, it would eventually be forgotten; centralizing it and hooking it to process exit means the vast majority of abnormal exits leave no stale lock. The owner process ID is checked because forked child processes inherit this linked list, and a child exiting must not delete a lock the parent is still using. A signal handler can do very little, so it takes a path that does the minimal amount of work.

**Cost**: When killed by `SIGKILL`, or after a power loss or kernel crash, there is no chance to clean up, and stale locks still appear (see decision 5); the global linked list and signal handling make this module not very friendly to being made into a library (see [[c-api-hygiene]]).

### 4. The retry policy is implemented centrally, and how long to wait is decided by the caller

**Approach**: The lock-taking function with a timeout retries when the lock is held: the wait grows quadratically (1, 4, 9, ... milliseconds, with a cap of about 1 second), each time multiplied by a random factor between 0.75 and 1.25; a timeout of 0 means try once, -1 means wait forever; it retries only when the error is "file already exists", and other errors fail immediately ([`git@03b4152:lockfile.c#L192-L252`](https://github.com/git/git/blob/03b4152/lockfile.c#L192-L252)). The timeout value is left to each caller: a loose ref lock waits 100 milliseconds by default ([`git@03b4152:refs.c#L992-L1005`](https://github.com/git/git/blob/03b4152/refs.c#L992-L1005)), and a packed-refs lock waits 1 second by default ([`git@03b4152:refs/packed-backend.c#L1242-L1246`](https://github.com/git/git/blob/03b4152/refs/packed-backend.c#L1242-L1246)).

**Why**: Different files hold their locks for different lengths of time. Updating a single ref is fleeting, and a short wait almost always succeeds; rewriting packed-refs is slower and needs more patience. The random jitter prevents several waiters from waking in sync and colliding again. Retrying only for "the lock is held" avoids dragging problems that will not go away on their own, such as permission errors or a full disk, into a long timeout.

**Cost**: The retry is polling rather than notification, so under high contention there are needless wakeups; the timeouts are empirical values, and a very busy server needs to raise them.

### 5. Never break a lock automatically, only help the user judge whether it is stale

**Approach**: Git never automatically deletes another party's lockfile. The error message when locking fails says there may be another process running, or there may be a leftover stale lock. With `core.lockfilePid` enabled, locking also writes a file beside it recording the process ID ([`git@03b4152:lockfile.c#L112-L139`](https://github.com/git/git/blob/03b4152/lockfile.c#L112-L139)); on error it reads that file and probes whether the process exists, hinting respectively "the lock may be held by process N (the process ID may have been reused)", "the holder process N is no longer running, the lock looks stale", or a generic hint when there is no information ([`git@03b4152:lockfile.c#L254-L300`](https://github.com/git/git/blob/03b4152/lockfile.c#L254-L300)).

**Why**: Deciding "whether the lock holder is still alive" cannot be done reliably in general: process IDs are reused, and the repository may be locked over a network filesystem by a process on another machine. If automatic lock breaking judges wrong even once, it lets two writers modify the same file at the same time, and the consequence is data corruption; the consequence of not breaking is only one failure and a hint. So the final decision is left to a person, while providing as much evidence as possible. The hint deliberately says "the process ID may have been reused" so the user does not take this clue as a definite conclusion.

**Cost**: After a crash the lockfile must be deleted by hand, which stalls unattended automation; the PID file is off by default.

### 6. There is only this one way to update mutable files across the whole project

**Approach**: The lockfile module itself is thin, and most of the logic is in the temporary-file module ([`git@03b4152:lockfile.h#L4-L91`](https://github.com/git/git/blob/03b4152/lockfile.h#L4-L91)); updates to the index, refs, configuration, packed-refs, and other mutable files all go through the same set of "hold, commit, rollback" functions.

**Why**: The correctness of concurrency and crash safety is hard to verify piece by piece. Converging it into one well-tested small module means the rest of the code only has to follow the call order "take the lock, write, commit or rollback", and review only has to confirm that nothing bypasses it to write the real file directly. When a new kind of state file is added, crash cleanup, retry, and error messages are already there.

**Cost**: In a few scenarios this protocol is not optimal (for example an append-only log), but it is still used for consistency, or a clear exception must be established separately.

## Reusable conclusions

- **Use "exclusively create a side file + atomic rename" to get writer exclusion and atomic updates**; the lock and the draft are the same file, and committing and unlocking are the same operation.
- **Readers take no lock** and see only a complete old or new version; when read-then-write consistency is needed, compare the old value at commit time.
- **Register uncommitted locks and roll them back automatically on process exit**, cleaning up only what this process created; the signal path does the minimum.
- **Implement retry centrally**: backoff plus jitter, retry only for "occupied", and the wait cap is decided by the caller according to how long the lock is held.
- **Do not break locks automatically**; provide holder information to help a person decide, and state the limits of that information.
- **Keep only one way to update mutable state in the whole system**, converging concurrency correctness into a small module.

**When not to copy this**:

- When state is stored on storage that does not guarantee exclusive creation or atomic rename (some network filesystems, object storage), use the storage's own conditional writes or lease mechanism instead.
- When the file is large and only a little changes each time, rewriting the whole file is too expensive, and an append log plus periodic compaction should be used (see [[refs-reftable-transactions]]).
- A service that is unattended and must recover automatically needs locks with leases and heartbeats, so that a stale lock can be safely judged expired; this requires a reliable clock or coordination service, beyond the capability of lockfiles.
- When an atomic transaction across multiple files is needed, a single-file lock is not enough; a transaction log or two-phase commit must be introduced (see the approach to ref transactions in [[refs-and-index]]).

**For ledger systems**: "There is only one way to update mutable state in the whole system", "readers see only a complete old or new version", and "a writer that exits normally or receives a catchable signal leaves the old version in place" are the basic requirements of a ledger's storage layer and can be used as acceptance criteria. State the crash case precisely: the atomic rename guarantees old-or-new visibility, but it does not roll anything back for the writer; `SIGKILL`, a kernel crash, or power loss leaves an uncommitted `.lock` behind, and cleanup is the operator's job. Two places fall short: one business operation often has to modify several records at once, where single-file atomicity is not enough and a transaction log is needed (see [[refs-reftable-transactions]]); a lockfile only solves "writer exclusion" and does not guarantee "written means durable", so when to flush before the rename must be decided separately (see [[durability-fsync]]).

## Comparison with AOSA

- The Git chapter of AOSA does not discuss lockfiles and atomic updates (a perspective outside this codebase).
- V2-006-061: AOSA credits content addressing with preventing content corruption. What this chapter adds is the anti-corruption means for the mutable part: immutable objects rely on hashes, and mutable files rely on lockfiles and atomic rename.

## Related chapters

- [[git-inspired-architecture]]: the lockfile is the common foundation of all mutable files in the L2 pointer layer and the L3 working-state layer; the corresponding pattern chapter is [[pattern-immutable-core-mutable-pointers]].
- [[refs-and-index]]: how ref and index updates are built on the lockfile.
- [[refs-reftable-transactions]]: an alternative to whole-file rewriting.
- [[durability-fsync]]: when to flush before the rename.
- [[worktrees-shared-repo]]: when multiple worktrees run in parallel, shared files are excluded by lockfiles.
- [[resumable-operations-sequencer]]: how an operation spanning multiple steps saves its progress outside the lock.
- [[c-api-hygiene]]: the effect of the global linked list and signal handling on making a library.
