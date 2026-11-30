---
id: GIT-CONC-004
topic: CONC
checklist_row: 35
title: "Lockfile discipline for mutable files"
chapters: [lockfile-discipline]
description: "One update protocol for every mutable file: exclusive side-file creation as the mutex, write the draft into it, atomic rename to commit, delete to roll back, readers lock-free, no automatic lock breaking."
born: 2026-11-30
---

## The design question

Several processes may update the same file, and a later writer must not silently overwrite an earlier one. A crash halfway through must not leave a reader with half a file. Reads far outnumber writes, so readers should not be blocked. How do you get mutual exclusion and atomic update without a database or a daemon?

## Git's answer

Every mutable file follows one protocol. To modify `F`, create `F.lock` with exclusive create; success takes the lock, failure means someone else holds it. Write the new content into `F.lock` and rename it onto `F`: one step both publishes the new version and releases the lock. Giving up deletes the lockfile. Readers take no lock and see either the complete old or the complete new version. Uncommitted lockfiles are registered in one list and cleaned up on normal exit or a handled signal, but only if this process owns them. Retry uses quadratic backoff with random jitter, only for "already held", with a per-caller timeout. Git never breaks a lock automatically; with the optional PID file it only helps a human judge whether the lock is stale.

## Evidence

- `git@03b4152:lockfile.h#L4-L91` — the protocol, call order, and error-handling conventions in one place.
- `git@03b4152:tempfile.c#L135-L161` — locking is exclusive creation of `<filename>.lock` next to the target.
- `git@03b4152:tempfile.c#L335-L357` — commit is close then rename; failure deletes the temporary file.
- `git@03b4152:tempfile.c#L66-L98` — exit and signal handlers walk the active list and delete what this process created.
- `git@03b4152:lockfile.c#L192-L252` — retry policy with backoff, jitter, cap, and caller-chosen timeout.
- `git@03b4152:lockfile.c#L254-L300` — stale-lock hints from the optional PID file, stated with their uncertainty.

## Cost

Every modification rewrites the whole file, which is wrong for large, frequently updated files. The protocol assumes the filesystem implements exclusive creation and atomic rename correctly, which some network filesystems do not. Automatic lock breaking is impossible, so after a hard crash a human may have to delete a lock. The global active-file list and signal handling make the module awkward to turn into a reusable library.

## When not to

- Storage without exclusive create or atomic rename (some network filesystems, object storage): use the storage's conditional writes or leases.
- Large files with small changes: use an append log plus compaction instead of rewriting.
- Unattended services that must recover automatically: use leases and heartbeats, which need a reliable clock or coordination service.
- Several files must commit atomically: a single-file lock is not enough; add a transaction log or two-phase commit.

## Related genes

- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — the pointer layer this protocol serves.
- [GIT-CONC-001](GIT-CONC-001-ref-cas-conflict-detection.md) — read-then-write consistency needs a compare of the old value, not just the lock.
- [GIT-CONC-003](GIT-CONC-003-multi-session-shared-store.md) — how several working sessions share locked files.
- [GIT-STOR-002](GIT-STOR-002-durability-fsync.md) — when to flush before the rename.
- [GIT-TXN-001](GIT-TXN-001-resumable-multi-step-operations.md) — when an operation spans several locked steps.
