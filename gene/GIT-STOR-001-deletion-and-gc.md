---
id: GIT-STOR-001
topic: STOR
checklist_row: 11
title: "Deletion and garbage collection"
chapters: [gc-and-repack]
description: "Delete only what is unreachable from every pointer and past a grace period, keep per-object timestamps in a cruft pack, reorganize by a geometric rule, and schedule the work through a task table."
born: 2026-11-30
---

## The design question

Immutable content-addressed storage has no delete-in-place, and deleting too eagerly races with a writer that is about to reference an object. Deleting nothing exhausts the disk and the inode table. How is deletion done so it is both safe under concurrency and cheap on a large repository, and what does "deleted" actually guarantee?

## Git's answer

Reclamation means "unreachable from every pointer, including the pointer journal, and older than a grace period", with `prune_expire` two weeks by default. To avoid a full repack each time, geometric repacking sorts participating packs by object count and merges only the segment that violates the 2x ratio, keeping the pack count and the rewrite count logarithmic. Packs that must not be touched are separated first: `.keep` packs and cruft packs are skipped, and promisor packs form their own group so their marker is not lost in a merge.

Unreachable objects cannot simply be packed together, because refreshing one pack's mtime would extend every object's life. Instead they go into a cruft pack with a per-object timestamp in a separate `.mtimes` file, which gives packed compression and per-object expiry at once. Concurrent gc runs exclude each other with `gc.pid`, whose content is "pid hostname"; a lock within 12 hours from another host makes the new gc exit. All of this is expressed as a task table (prefetch, loose-objects, incremental-repack, geometric-repack, gc, commit-graph, pack-refs, reflog-expire, worktree-prune, rerere-gc) crossed with a policy table that says whether each task runs hourly, daily, or weekly.

## Evidence

- `git@03b4152:repack-geometry.c#L113-L189` — only the segment that violates the geometric ratio is merged.
- `git@03b4152:builtin/gc.c#L135-L145` — the default prune expiry is two weeks, and worktrees three months.
- `git@03b4152:Documentation/gitformat-pack.adoc#L611-L700` — why unreachable objects need a cruft pack and a timestamp per object.
- `git@03b4152:pack-mtimes.h#L1-L24` — the `.mtimes` file records one timestamp per object in the cruft pack.
- `git@03b4152:builtin/gc.c#L419-L484` — `gc.pid` holds pid and hostname, and a valid lock within 12 hours stops a second gc.
- `git@03b4152:builtin/gc.c#L1290-L1341` — background work is a table of tasks with foreground and background functions.

## Cost

The grace period means mistakenly deleted data can be recovered within two weeks, but sensitive data that must really disappear also waits that long, and every clone must run gc. Geometric repacking controls pack count, not delta quality: similarity across the large packs at the heavy end is not exploited. Weighting by object count rather than bytes can misjudge a repository with a few huge blobs. The pid-plus-hostname lock is a heuristic lease that misjudges pid reuse or a crashed remote host. Two layers of configuration make it hard to predict what will actually run, and the cruft pack adds a kind every pack-handling path must recognize.

## When not to

- Deletion must be prompt and provable, such as compliance removal or a leaked key: a grace period plus batch reclamation is not enough, and a forced-deletion path must rewrite every reference in history.
- A single writer with little data: geometric repacking and cruft packs are complexity that periodic full compaction does not need.
- Hostnames are unreliable or reused, as in containers and autoscaling groups: use a real distributed lease instead of the pid-plus-hostname file.
- Records formally entered in a ledger have no unreachable state: there is nothing legitimate for this reclamation to collect.

## Related genes

- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — reclamation is the destructive edge of the fact and derived-layer boundary.
- [GIT-STOR-002](GIT-STOR-002-durability-fsync.md) — crash safety and reclamation are the two halves of storage lifecycle.
- [GIT-RELY-001](GIT-RELY-001-undo-safety-net.md) — the grace period together with the pointer journal is what makes mistakes recoverable.
- [GIT-CONC-005](GIT-CONC-005-background-maintenance-scheduling.md) — who triggers this maintenance and how it is scheduled.
