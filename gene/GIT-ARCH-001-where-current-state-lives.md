---
id: GIT-ARCH-001
topic: ARCH
checklist_row: 4
title: "Where the current state lives"
chapters: [refs-and-index, pattern-immutable-core-mutable-pointers]
description: "Keep mutable state down to a few pointers from names to immutable IDs, update them with compare-and-swap, and journal every move."
born: 2026-11-30
---

## The design question

A versioned system has to answer "what is the current version" while its facts never change. If the current version is copied into every record, switching versions is a mass rewrite that cannot be atomic. Where should the mutable part live, and how large should it be?

## Git's answer

The only mutable things in Git are refs and the index. A branch is a pointer file holding one object ID, sometimes symbolic (`ref: refs/heads/...`). "Switch state" is therefore an O(1) pointer write; branches, tags, and rollback are nearly free. Every pointer move is a compare-and-swap that declares the expected old value and is rejected on mismatch, and every successful move appends one journal line recording old value, new value, actor, and reason. Readers are lock-free: the new value is written to a lockfile and renamed onto the real name, so a reader sees either the complete old value or the complete new value.

## Evidence

- `git@03b4152:refs/files-backend.c#L668-L698` — a ref file holds one OID or a symbolic `ref: <another pointer>`.
- `git@03b4152:refs/files-backend.c#L2615-L2666` — the ref update rejects when the declared old value differs from the actual one.
- `git@03b4152:refs/files-backend.c#L1986-L2006` — each move appends one reflog line: old, new, committer, explanation.
- `git@03b4152:lockfile.h#L4-L30` — exclusive create plus atomic rename give readers an old-or-new view without a lock.
- `git@03b4152:refs/refs-internal.h#L567-L605` — pointer storage is a replaceable backend behind a function table.

## Cost

The pointer layer is the only place that needs concurrency control, so its implementation must be small and carefully tested; Git needed several backends (files, packed-refs, reftable) to scale it. A single-file-per-pointer design cannot commit several pointers atomically. The journal grows forever unless it is expired, and expiring it weakens the ability to undo old moves.

## When not to

- The state is a large amount of fine-grained mutable data updated constantly: writing a new immutable record and moving a pointer per change costs too much; use in-place updates and journal only where audit is required.
- Multi-pointer atomicity is required but storage can only replace one file at a time: use a single ordered file or a transactional store instead of one pointer per file.
- The filesystem does not provide atomic rename or exclusive create (some network filesystems): the lockfile protocol is not reliable.

## Related genes

- [GIT-CONC-001](GIT-CONC-001-ref-cas-conflict-detection.md) — the compare-and-swap primitive that makes concurrent pointer moves safe.
- [GIT-CONC-004](GIT-CONC-004-lockfile-atomic-update.md) — the one update protocol behind every mutable file.
- [GIT-RELY-001](GIT-RELY-001-undo-safety-net.md) — the journal and old records are what make mistakes recoverable.
- [GIT-VER-001](GIT-VER-001-history-dag.md) — the immutable facts the pointers select among.
