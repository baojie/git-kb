---
id: GIT-STOR-002
topic: STOR
checklist_row: 15
title: "When a write counts as durable"
chapters: [durability-fsync]
description: "Split durability per component, offer semantic levels, make the flush strategy selectable, batch flushes behind one barrier, and become visible only after durable."
born: 2026-11-30
---

## The design question

A successful `write()` only means the bytes reached the page cache; a power cut can still lose them. Flushing every file is correct but orders of magnitude too slow for bulk work. Which writes must survive a crash, and how do you pay for durability only where it matters?

## Git's answer

Durability is a bitmap of seven components: loose objects, packs, pack metadata, commit-graph, index, refs, and object map. Users toggle components directly or pick semantic levels (`committed`, `added`, `all`) that mean "losing this much is acceptable". The flush method is separately selectable (`fsync`, `writeout-only`, `batch`), defaulting per platform. In batch mode, objects go to a temporary object directory, each gets only a writeback request, and at commit one temporary file receives a full hardware flush as a barrier before any object is renamed into place. Order is fixed: the referenced data becomes durable before the pointer that names it is updated.

## Evidence

- `git@03b4152:write-or-die.h#L12-L54` — the component bits and the aggregate levels, with the default level.
- `git@03b4152:write-or-die.h#L68-L79` — the three flush modes.
- `git@03b4152:object-file.c#L1259-L1297` — batch commit: one temporary file is flushed as a barrier, then the objects become visible.
- `git@03b4152:refs/files-backend.c#L2058-L2077` — a ref lockfile is flushed before it is closed and renamed.
- `git@03b4152:write-or-die.h#L34-L36` — the default level deliberately omits loose objects, trading crash safety for speed.

## Cost

The default is a performance choice for ordinary development and can lose the most recent work on an unclean shutdown; an audited ledger must raise it explicitly. `writeout-only` depends on filesystem and hardware behavior and may not be durable at all, so the effective guarantee of the platform default is hard to state. Batch mode currently covers only loose objects, and its safety argument rests on platform semantics.

## When not to

- A ledger where "confirmed" must mean "not lost": do not adopt the default level; enable the relevant components and only report success after durability is confirmed.
- Storage whose page-cache and writeback semantics are unknown (network filesystems): the batch trick is unreliable; use the storage's own transactions or replication.
- Data that can be rebuilt (caches, derived indexes): do not pay the flush cost.

## Related genes

- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — knowing which data is rebuildable is what makes per-component durability meaningful.
- [GIT-CONC-004](GIT-CONC-004-lockfile-atomic-update.md) — the atomic rename that durability ordering depends on.
- [GIT-STOR-001](GIT-STOR-001-deletion-and-gc.md) — the other half of storage lifecycle: reclaiming what is no longer reachable.
- [GIT-TEST-001](GIT-TEST-001-test-matrix-pinned-inputs.md) — the test suite turns fsync off, so durability needs dedicated tests.
