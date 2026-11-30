---
id: GIT-CONC-001
topic: CONC
checklist_row: 5
title: "Detecting concurrent writes as conflicts"
chapters: [refs-and-index, refs-reftable-transactions, lockfile-discipline]
description: "Make every writer declare the old value it read, compare it inside an atomic update, and fail the loser explicitly instead of silently overwriting it."
born: 2026-11-30
---

## The design question

Two processes read the same current value and both write; without detection one update disappears silently. A global lock manager is not available to a plain file-backed tool, and a lock alone only excludes writers, it does not say whether the state read before the wait is still current. How are concurrent writes detected as conflicts?

## Git's answer

The ref layer adds optimistic concurrency on top of the lockfile: the caller declares the old object ID it expects, and `check_old_oid` rejects the update when the actual value differs, reporting "is at X but expected Y"; when the expectation is "does not exist" but the ref exists, it reports "reference already exists". The lockfile beneath is exclusive creation of `<name>.lock` followed by atomic rename, so readers never block and see either the complete old or the complete new version.

The reftable backend keeps the same contract: in the prepare phase it checks each old value with the same error messages, and its addition takes the `tables.list` lock and checks whether the stack has gone stale before writing. Retry is centralized: quadratic backoff with random jitter, retrying only "already held", with a per-caller timeout (100 ms for a loose ref, 1 s for packed-refs). Git never breaks a lock automatically; it only reports evidence about whether the holder is alive.

## Evidence

- `git@03b4152:refs/files-backend.c#L2615-L2666` — a ref update is rejected when the declared old value differs from the actual one.
- `git@03b4152:refs/reftable-backend.c#L1247-L1292` — the reftable prepare phase checks each old value with the same conflict messages.
- `git@03b4152:reftable/stack.c#L677-L719` — an addition takes the `tables.list` lock and checks whether the stack is stale.
- `git@03b4152:lockfile.h#L4-L30` — exclusive create plus atomic rename give a writer exclusion and a lock-free old-or-new read.
- `git@03b4152:lockfile.c#L192-L252` — retry policy: quadratic backoff, random jitter, and a caller-chosen timeout.
- `git@03b4152:refs.c#L992-L1005` — a loose ref lock defaults to a 100 millisecond wait.

## Cost

The lock has no wait queue, so a conflicting party simply fails and the layer above decides whether to retry. A `kill -9` or power loss leaves a `.lock` that a human must delete. Multi-ref atomicity is only best-effort in the files backend: lock one by one, rename one by one, with no full rollback on a mid-way failure. Retry is polling, so high contention causes needless wakeups, and the timeouts are empirical. Every writer must carry the expected old value; a call site that omits it loses the guarantee.

## When not to

- Storage does not provide exclusive create or atomic rename (some network filesystems, object storage): use the storage's conditional writes or leases.
- Write concurrency is very high and every writer contends for one list lock: partition the key space or use several lists.
- Last-writer-wins is genuinely acceptable and no update can be lost, such as a pure cache: the old-value comparison is overhead.
- An operation spans several independent files and must be all-or-nothing: a per-file compare-and-swap is not enough; add a transaction log or a single transactional store.

## Related genes

- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — the mutable pointer layer whose updates this primitive protects.
- [GIT-CONC-004](GIT-CONC-004-lockfile-atomic-update.md) — the single-file protocol beneath the compare.
- [GIT-DIST-002](GIT-DIST-002-push-cas-over-network.md) — the same conflict detection extended to the other side of the network.
- [GIT-TXN-001](GIT-TXN-001-resumable-multi-step-operations.md) — when a conflict-prone operation spans several steps that must not half-apply.
