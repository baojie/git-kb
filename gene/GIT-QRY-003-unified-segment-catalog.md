---
id: GIT-QRY-003
topic: QRY
checklist_row: 49
title: "One catalog over many segments"
chapters: [multi-pack-index]
description: "Keep data segmented for cheap writes but merge only the catalogs into one ordered table, so lookup cost stops depending on the number of segments."
born: 2026-11-30
---

## The design question

A store that appends new segments instead of rewriting old ones writes cheaply, but every lookup then has to consult one catalog per segment, and confirming that a key is absent means reading all of them. Merging the segments into one would fix lookup but costs a full rewrite. Can lookup be made independent of how many segments the data sits in, without touching the data files?

## Git's answer

The multi-pack index is one file beside the packs that holds three things: the list of pack file names, one ordered table of every object ID in all registered packs, and for each object the pack number and offset that locate it. Lookup becomes a single binary search in that table instead of one search per pack. The data stays segmented: each pack keeps its own index, every per-pack index is left in place, and packs not registered in the multi-pack index still work through their own indexes, so the new file can be deleted or ignored without losing information. When the same object appears in several packs, the writer keeps exactly one entry by a deterministic rule, preferring the preferred pack and then the newest pack, so two runs produce the same catalog. A hit is treated as a hint: the code opens the referenced pack and revalidates it, returning a distinct "owner unavailable" result when another process repacked or deleted the pack after the index was loaded. When even a full catalog rewrite gets too expensive, the index becomes an append-only chain of layers with a chain file naming them in order.

## Evidence

- `git@03b4152:Documentation/technical/multi-pack-index.adoc#L1-L62` — the format description states that repacking a large repository into one pack is infeasible in space or time, which is the motivation for merging catalogs only.
- `git@03b4152:midx.c#L521-L531` — lookup is a binary search over the one ordered object-ID table rather than a search per pack.
- `git@03b4152:midx.c#L108-L234` — loading validates the signature, version, and required chunks before the catalog is trusted.
- `git@03b4152:midx-write.c#L205-L224` — duplicate entries are resolved deterministically by preferred pack, then newest modification time.
- `git@03b4152:midx.c#L592-L632` — a hit reopens the owning pack and reports "owner unavailable" when it is gone.
- `git@03b4152:midx.c#L383-L397` — the single-file form is read first and only its absence falls back to the layered chain.

## Cost

There is one more derived file that must be rewritten as segments come and go, and it does not help cross-segment delta compression or reclaim wasted space. Unregistered segments and a lagging catalog force lookup to consult the unified index and then the rest, so the benefit shrinks as the catalog falls behind. Every hit pays one extra pack-validity check, and the caller must handle a third result besides found and absent. The incremental chain cannot compact adjacent layers and costs one binary search per layer.

## When not to

- There are only a few segments: per-segment lookup is negligible and the unified catalog is just one more file to maintain.
- Segments are added and removed very frequently: the catalog is permanently stale, and a per-segment structure such as a Bloom filter pays better.
- Archive shards must each be independently verifiable and transferable: a unified catalog may only accelerate them, never be the sole entry point.

## Related genes

- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — the unified catalog is rebuildable derived data, which is what lets it be optional.
- [GIT-STOR-001](GIT-STOR-001-deletion-and-gc.md) — segment lifecycle and reclamation are what make the catalog go stale.
- [GIT-DATA-003](GIT-DATA-003-human-friendly-hash-ids.md) — unique abbreviated IDs need the same global view over all segments.
- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — a chunked header plus optional chunks lets the catalog grow without a version break.
