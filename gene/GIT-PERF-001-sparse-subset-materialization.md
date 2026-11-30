---
id: GIT-PERF-001
topic: PERF
checklist_row: 31
title: "Sparse subset materialization"
chapters: [sparse-checkout-and-cone, partial-clone-promisor]
description: "Open a controlled hole in the complete-copy assumption with a promisor and on-demand backfill, and materialize only a described subset locally by narrowing the description language to directory prefixes and collapsing the rest into subtree IDs."
born: 2026-11-30
---

## The design question

When a store grows past a point, no client needs all of it: most historical blobs and most directories will never be read. Downloading everything and listing everything makes every operation proportional to the whole universe. How do you let a client work with only a small subset, without breaking the object format, the IDs, or the assumptions of existing commands?

## Git's answer

The answer has two halves. Partial clone opens a controlled hole in "every copy is complete": a filter such as `blob:none`, `blob:limit`, or `tree:<depth>` skips objects at clone time, packs received from the promisor remote carry an empty `.promisor` marker, and the promised set is derived from references, so an object missing from a promisor pack is a legitimate absence rather than corruption. A read that misses backfills once at the bottom of the object database by starting a constrained `git fetch` child (negotiation off, `blob:none`, object IDs batched on standard input); commands that would recurse, such as `fsck` and `index-pack`, turn lazy fetch off and handle promised objects explicitly. Batch prefetch before checkout merges thousands of single backfills into one.

Sparse checkout handles local materialization. Cone mode restricts the subset description to directory prefixes starting with `/` and ending with `/`, placed in two hash sets, so membership is decided by hash lookups independent of pattern count instead of O(patterns times paths) matching. The sparse index then collapses each whole directory outside the cone into one entry that points at its tree object in `HEAD` and carries the skip-worktree bit, taking index operations from O(HEAD) to O(materialized).

## Evidence

- `git@03b4152:list-objects-filter-options.h#L10-L23` — the available filters for skipping objects at clone time.
- `git@03b4152:packfile.c#L2006-L2079` — the promised object set is derived from references inside promisor packs.
- `git@03b4152:odb.c#L588-L594` — a missing object triggers one backfill attempt at the bottom of the object read.
- `git@03b4152:dir.c#L798-L936` — cone mode accepts only directory prefixes and stores them in include and parent hash sets.
- `git@03b4152:Documentation/technical/sparse-index.adoc#L9-L42` — the design goal is to move index operations from O(HEAD) to O(materialized).
- `git@03b4152:sparse-index.c#L44-L55` — a collapsed directory entry points at a tree ID and is marked as skipping the working area.

## Cost

Partial clone turns some reads into network requests and makes fully offline work fail; backfill is a process start plus a round trip, and a failed backfill calls `die` directly. The promised set depends on the pack markers being correct, so a wrongly marked pack disguises corruption. The sparse index cannot collapse with unmerged entries, and any command that must examine files outside the cone expands first and is then slower than a full index. Cone mode cannot express selections such as one file type across directories.

## When not to

- In environments that must work fully offline or on an unstable network, partial clone turns reading history into unpredictable failures.
- A copy that must audit or back itself up completely (a mirror, an archive) must not be partial: missing objects are only promised and are lost if the promisor disappears.
- When the read pattern is unpredictable and nearly every operation touches many historical objects, lazy loading turns one download into countless small ones.
- When the subset must be selected by a non-hierarchical dimension such as content type, a directory prefix is not enough.

## Related genes

- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — a whole subtree is represented by one tree ID, which is what makes collapsing possible.
- [GIT-PERF-002](GIT-PERF-002-incremental-change-detection.md) — the same principle of making cost proportional to the scope of attention.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — the cache tree that makes collapsing safe is derived data.
- [GIT-DIST-001](GIT-DIST-001-replica-set-difference-sync.md) — backfill reuses the existing fetch channel instead of a second protocol.
