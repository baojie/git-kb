---
id: GIT-ARCH-002
topic: ARCH
checklist_row: 8
title: "The disposable derived layer"
chapters: [pattern-derived-indexes, commit-graph-reachability, packfile-and-delta]
description: "Keep facts correct and put every speedup in a structure that can be verified, declared stale, and rebuilt, with a slow path available when it is missing or corrupt."
born: 2026-11-30
---

## The design question

Correct storage needs immutable facts and a few pointers, but that design is slow and space-hungry. Compression, lookup indexes, reachability summaries, and filesystem caches all improve it, yet each is a second copy of something the facts already say. If you cannot tell facts from speedups, you either pay durability for a cache or lose a fact in a compaction. Which data may be lost?

## Git's answer

Everything that exists only for speed is derived: packfile and delta, pack index, delta-base LRU cache, commit-graph generations, reachability bitmap, the index stat cache, and cache-tree. Identity stays a hash of the fully restored content, so the compression strategy can change without touching a single name. Each derived structure answers three questions: how to verify (a signature or checksum header), when it is stale (an explicit test, such as the index's racy check when a file mtime is not earlier than the index write time), and what to do without it (a slow path that walks the facts).

commit-graph is the fullest example: a chunked file with the `CGPH` signature, parent edges stored as in-graph sequence numbers with an extra-edges chunk for octopus merges, and incremental layers chained by a `BASE` hash and merged by the 2x rule. Costs are bounded: delta chains cap at depth 50, the delta-base cache is an LRU capped at 96 MiB, delta search uses a fixed window. Reclamation is "unreachable from any pointer plus past a grace period", triggered by a sampled estimate rather than an exact count.

## Evidence

- `git@03b4152:pack-write.c#L100-L122` — the pack index is a fanout table plus lookup structures, generated with the pack.
- `git@03b4152:commit-graph.c#L44-L62` — the `CGPH` signature and the chunk IDs that let features join as new chunks.
- `git@03b4152:commit-graph.c#L925-L978` — parent edges are sequence numbers, with an extra-edges chunk for multi-parent commits.
- `git@03b4152:builtin/pack-objects.c#L2584-L2603` — overlong delta chains are split when old deltas are reused, capping read amplification.
- `git@03b4152:commit-reach.c#L554-L565` — when generations are unknown, the code falls back to the slower algorithm that does not prune.
- `git@03b4152:read-cache.c#L362-L375` — the racy test marks an entry whose stat cannot be trusted.

## Cost

Rebuilding can be expensive enough that "deletable at any time" is only theoretical, so in practice the derived file must be backed up and kept consistent like a fact. Sequence numbers in commit-graph are valid only within one graph, so rewriting it invalidates every edge. Every reader must handle every combination of a missing chunk, and the test matrix grows with each chunk. A derived file that ships without verification, staleness, or a slow path silently becomes a second source of truth. Delta selection is heuristic, not optimal, and the grace period delays reclamation and conflicts with compliant deletion.

## When not to

- Rebuilding takes days: treat the derived structure as a fact and guarantee its consistency instead of assuming it can be thrown away.
- Data must be deleted promptly and provably: "unreachable plus grace period" does not meet the requirement.
- The read/write ratio is close to 1:1: maintaining several derived structures costs more in write amplification than it saves in reads.
- The graph is only a few thousand nodes: direct traversal is fast, and invalidation logic is not worth it.

## Related genes

- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — identity over restored content is what lets storage layout change freely.
- [GIT-STOR-001](GIT-STOR-001-deletion-and-gc.md) — reclamation is the destructive half of the derived layer.
- [GIT-QRY-003](GIT-QRY-003-unified-segment-catalog.md) — a catalog spanning many segments is one more derived index with the same contract.
- [GIT-STOR-002](GIT-STOR-002-durability-fsync.md) — per-component durability only makes sense once you know which data is rebuildable.
