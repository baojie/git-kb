---
id: GIT-MEM-001
topic: MEM
checklist_row: 59
title: "Side tables for runtime state"
chapters: [side-tables-commit-slab, revision-walk-and-pathspec]
description: "Keep one minimal instance per record, put each algorithm's temporary data in a lazily chunked side table subscripted by sequence number, and share a few flag bits under a written allocation table."
born: 2026-11-30
---

## The design question

Graph algorithms over millions of records need temporary per-record data: indegree, weight, a visited mark, a Bloom filter, a work item. Adding a field to the record for every algorithm makes each record pay for all of them, most of which are unused most of the time. Building a hash table per algorithm costs a second lookup and allocates eagerly. Where should temporary per-record runtime data live, and how long should it live?

## Git's answer

In memory Git keeps exactly one `struct` per object ID in a process-wide object pool: `lookup_object` searches the pool's hash table and `create_object` inserts on a miss, so pointer equality means ID equality and state exists in one copy. The table hashes the ID by taking its first bytes directly (`oidhash`) and moves a hit to the first probe position to exploit locality. `struct commit` keeps only what every algorithm needs: object header, date, parent list, root tree, and a sequence number assigned from a global counter at creation. An algorithm that needs more declares a side table with `define_commit_slab(name, type)`, which generates access, peek-without-allocate, init, and clear functions; the table is divided by commit sequence number into fixed-size chunks of about 512 KiB and allocates a chunk only when a commit in it is first touched. Author date and indegree, the commit message buffer, commit-graph position and generation, the Bloom filter, and blame suspects all live this way. A very few boolean states stay in the object's 29 flag bits, and `object.h` carries a table recording which source file owns which bits; the traversal engine uses those bits for `SEEN`, `UNINTERESTING`, `TREESAME`, `SHOWN`, and `BOUNDARY`, and clears them after use. Records of the same type are allocated in blocks by a per-type allocator to avoid generic `malloc` overhead.

## Evidence

- `git@03b4152:object.c#L92-L118` — `lookup_object` returns the single instance for an ID and moves a hit to the first probe position.
- `git@03b4152:hash.h#L488-L497` — `oidhash` uses the first bytes of the ID directly as the hash value.
- `git@03b4152:commit.h#L27-L39` — `struct commit` holds only the shared core plus a sequence number.
- `git@03b4152:alloc.c#L107-L122` — every new object receives a globally increasing sequence number.
- `git@03b4152:commit-slab-impl.h#L1-L80` — side tables allocate in chunks by sequence number and only on first use.
- `git@03b4152:object.h#L64-L90` — the header documents which source file occupies which flag bits.

## Cost

The object pool lives until process exit, so memory only grows in a long-running process, and it is process-level state that blocks library-ization and multithreading. Sequence numbers are process-global and not per repository, so several repositories share them. A side table has no automatic lifetime link to the object, so forgetting to clear it leaks, and macro-generated code is hard to debug. The flag allocation table is maintained by hand with no compiler check, has only 29 bits, and must be cleaned or the next algorithm sees dirty state. Direct hashing relies on IDs being uniformly random; deliberately constructed common prefixes degrade the table.

## When not to

- There are only a few thousand records: adding fields to the struct is simpler, and side tables plus a flag registry are over-engineering.
- The process is a long-running multithreaded service or hosts several repositories: global sequence numbers, a global pool, and shared flag bits all obstruct isolation; put this state in an explicitly passed context.
- The key is not a uniform hash (auto-increment IDs, user names): do not use the key's bytes directly as the hash value.
- Temporary state must outlive the algorithm or be shared across processes: a side table released with the algorithm is the wrong lifetime.

## Related genes

- [GIT-QRY-001](GIT-QRY-001-history-query-engine.md) — traversal uses flag bits and raises side tables when bits are not enough.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — runtime state is the in-memory face of the disposable derived layer.
- [GIT-CONC-002](GIT-CONC-002-process-first-parallelism.md) — process isolation is how Git sidesteps the global pool's concurrency limits.
- [GIT-PRAC-003](GIT-PRAC-003-compile-time-discipline.md) — the allocation and overflow macros these structures are built on.
