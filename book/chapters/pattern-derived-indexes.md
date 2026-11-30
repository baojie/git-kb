---
id: pattern-derived-indexes
type: pattern
topic: ARCH
genes: [GIT-ARCH-002]
label: "Pattern: Disposable Derived Layer (Packing, Indexes, Caches, and gc)"
description: "The fact layer only cares about correctness; all performance is delegated to derived structures that can be deleted and rebuilt: packing compression, lookup indexes, reachability bitmaps, graph generations, and filesystem caches; every derived structure must have verification, a staleness test, and a slow path for when it is missing; reclamation relies on \"unreachable + grace period\"."
---
This is the L3 layer of [[git-inspired-architecture]]. The immutable fact layer (L0) and the pointer layer (L2) guarantee correctness, but a naive implementation is slow and space-hungry. Git's approach is to make every speedup a piece of **derived data**: it can be fully rebuilt from facts and pointers, and if it is broken, stale, or missing, the system is still correct, just slower. This boundary gives optimization enormous freedom: compression method, index format, and caching strategy can all evolve with the version without touching data identity. Instances in Git are spread across three chapters: [[packfile-and-delta]], [[refs-and-index]], and [[dag-and-merge]].

## The problem it solves

- Snapshot-style storage wastes space; how do you compress without changing a record's identity?
- Lookup by ID, reachability set operations, and ancestor tests all need indexes; what if an index and the facts get out of sync?
- A question like "has the working tree changed" is too slow to answer by full comparison every time, yet an incremental answer can be wrong.
- Immutable storage only grows; when and how do you reclaim space safely?

## Code map: Git's derived structures at a glance

| Derived structure | What it speeds up | Verification / staleness | When missing |
|---|---|---|---|
| packfile + delta | Space and transfer ([`git@03b4152:pack.h#L12-L23`](https://github.com/git/git/blob/03b4152/pack.h#L12-L23)) | The pack contains a checksum; delta chain depth has a cap ([`git@03b4152:builtin/pack-objects.c#L2584-L2603`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2584-L2603)) | Read loose objects |
| pack index | Look up an offset by OID: a 256-entry fanout plus binary search ([`git@03b4152:pack-write.c#L100-L122`](https://github.com/git/git/blob/03b4152/pack-write.c#L100-L122)) | Generated together with the pack | That pack cannot be used |
| delta base cache | Repeated decompression ([`git@03b4152:packfile.c#L1266-L1306`](https://github.com/git/git/blob/03b4152/packfile.c#L1266-L1306)) | LRU, capped at 96 MiB ([`git@03b4152:pack-objects.h#L12-L12`](https://github.com/git/git/blob/03b4152/pack-objects.h#L12-L12)) | Recompute level by level |
| commit-graph generations | Pruning ancestor queries ([`git@03b4152:Documentation/technical/commit-graph.adoc#L41-L82`](https://github.com/git/git/blob/03b4152/Documentation/technical/commit-graph.adoc#L41-L82)) | `GENERATION_NUMBER_INFINITY` means unknown ([`git@03b4152:commit.h#L12-L13`](https://github.com/git/git/blob/03b4152/commit.h#L12-L13)) | The slow algorithm without pruning ([`git@03b4152:commit-reach.c#L554-L565`](https://github.com/git/git/blob/03b4152/commit-reach.c#L554-L565)) |
| Reachability bitmap | Object set operations for fetch/clone ([`git@03b4152:pack-bitmap.h#L16-L24`](https://github.com/git/git/blob/03b4152/pack-bitmap.h#L16-L24)) | Requires a complete closure; only attached to the largest pack ([`git@03b4152:pack-bitmap.c#L38-L46`](https://github.com/git/git/blob/03b4152/pack-bitmap.c#L38-L46)) | Traverse the object graph |
| stat cache of the index (staging area) | Working tree change detection ([`git@03b4152:read-cache.c#L318-L360`](https://github.com/git/git/blob/03b4152/read-cache.c#L318-L360)) | Trailing checksum ([`git@03b4152:read-cache.c#L1728-L1757`](https://github.com/git/git/blob/03b4152/read-cache.c#L1728-L1757)); racy test ([`git@03b4152:read-cache.c#L362-L375`](https://github.com/git/git/blob/03b4152/read-cache.c#L362-L375)) | Read the file content and recompute the hash |
| cache-tree | Build a tree without scanning at commit time ([`git@03b4152:builtin/commit.c#L1938-L1942`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L1938-L1942)) | When a path changes in the index, every directory node from the root down to that path is marked invalid (its entry count is set to -1), and other subtrees are unaffected ([`git@03b4152:cache-tree.c#L112-L156`](https://github.com/git/git/blob/03b4152/cache-tree.c#L112-L156)) | Rebuild the tree |

## Key design decisions

### 1. Identity is determined by logical content; storage is determined by physical efficiency

An object in a pack may be stored as a delta against any object of the same type, but the ID is always the hash of the fully restored content (see [[pattern-content-addressed-store]]). The choice of delta base is entirely heuristic: sort by type, path-name suffix, and size, then try candidates in a sliding window ([`git@03b4152:builtin/pack-objects.c#L2654-L2685`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2654-L2685), [`git@03b4152:builtin/pack-objects.c#L2808-L2963`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2808-L2963)). The compression strategy can change without touching a single byte of history or refs.

### 2. Every derived structure must answer three questions: how to verify, when it goes stale, and what to do without it

Git's derived structures all carry their own checksum or signature header; all have explicit staleness conditions (the index's racy test is the finest example: if a file's mtime is not earlier than the index write time, you cannot trust stat alone; see [`git@03b4152:read-cache.c#L362-L375`](https://github.com/git/git/blob/03b4152/read-cache.c#L362-L375)); and all have a slow path for "missing or untrustworthy" ([`git@03b4152:commit-reach.c#L554-L565`](https://github.com/git/git/blob/03b4152/commit-reach.c#L554-L565)). Miss any one of these and the derived data silently becomes a "second copy of the facts", and no one knows which one to trust when something goes wrong.

### 3. Bounded costs: chain depth caps, cache caps, window caps

The longer a delta chain, the more space it saves and the slower the read, so chain depth is capped at 50 by default, and overly long chains are split when old deltas are reused ([`git@03b4152:builtin/pack-objects.c#L228-L230`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L228-L230), [`git@03b4152:builtin/pack-objects.c#L2584-L2603`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2584-L2603)); the decompression cache has a byte cap and evicts by LRU ([`git@03b4152:packfile.c#L1266-L1306`](https://github.com/git/git/blob/03b4152/packfile.c#L1266-L1306)); delta search only looks at candidates within the window. Every optimization sets an upper bound on its worst case.

### 4. Reclamation = unreachable + grace period, triggered by a cheap estimate

Delete only objects unreachable from any pointer (including pointer journals), and only after the grace period (two weeks by default, see [`git@03b4152:builtin/gc.c#L135-L145`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L135-L145)). The grace period works together with "refresh mtime when writing an existing object" ([`git@03b4152:odb.c#L992-L999`](https://github.com/git/git/blob/03b4152/odb.c#L992-L999)) to protect just-written objects that no pointer references yet from concurrent reclamation. When to trigger gc is estimated by sampling: count one bucket and multiply by 256 ([`git@03b4152:odb/source-loose.c#L547-L572`](https://github.com/git/git/blob/03b4152/odb/source-loose.c#L547-L572)), and act only once the threshold is crossed ([`git@03b4152:odb/source-files.c#L522-L546`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L522-L546)).

## Implementation recipe

Implement every derived structure against the same interface: a pure function `build` generates it from facts and pointers; `verify` checks the signature header and checksum; `stale` gives an explicit staleness decision; at query time, if any of the three fails, take the slow path. Reclamation is a separate flow that deletes only unreachable objects past the grace period. Here is the pseudocode (not Git source):

```
class Derived:
    def build(facts, pointers) -> artifact       # pure function, rerunnable at any time
    def verify(artifact) -> bool                 # signature header + checksum
    def stale(artifact, facts, pointers) -> bool # explicit staleness decision
    def query(q):
        a = load()
        if a is None or not verify(a) or stale(a, ...):
            return slow_path(q)                  # the always-available correct path
        return fast_path(a, q)

gc(now):
    live = reachable(all_pointers() + all_journals())
    for obj in all_objects():
        if obj not in live and obj.mtime < now - GRACE:
            delete(obj)
```

The key here is that the slow path must remain available and be covered by tests: once the slow path rots because "it is usually not taken", the derived layer becomes a de facto single point of failure.

## Tests and checks you must write

1. **Delete-and-rebuild test**: delete all derived files and run the full functional test suite; the result must match the run with derived files present (only slower is allowed).
2. **Fast/slow-path equivalence test**: for the same query, take the fast path and the slow path and compare results one by one; a randomized property test is best.
3. **Corruption-injection test**: truncate or flip a derived file; the system must recognize it and fall back to the slow path rather than return a wrong result.
4. **racy test**: modify a file twice within the same time granularity; change detection must catch the second modification.
5. **gc concurrency test**: write a new object while gc runs; the object must not be deleted before it is attached to a pointer.

## Reusable conclusions

- Suitable for: event-sourcing projections, a ledger's balances and reports, search indexes, a build system's incremental cache, and any "facts + read-optimized view" system.
- The derived-layer trio: verification, staleness decision, slow path.
- Set an upper bound on every optimization; reclaim with "unreachable + grace period", triggered by a sampled estimate.

**When not to copy this**:

- When rebuilding derived data is extremely expensive (for example a full index that takes days), "deletable at any time" holds only in theory, and in practice you must back it up and guarantee its consistency like facts.
- When space must be released or data must be deleted promptly and deterministically (compliant deletion), the "grace period + batch reclamation" model does not meet the requirement.
- For a system whose read/write ratio is close to 1:1, maintaining several derived structures may cost more in write amplification than it gains in read speed.

## Comparison with AOSA

- V2-006-062, V2-006-063, V2-006-065: AOSA explains that loose objects take space, that Git solves this with an indexed pack, and that gc packs things up. This chapter generalizes it into the general principle of a "derived layer".
- V2-006-066: AOSA records the defects and improvements of early pack index verification design, which is exactly a counterexample to "a derived structure must be able to verify itself".
- commit-graph, bitmap, and multi-pack index did not exist when AOSA was written; they are the continuation of this principle over the following decade.

## Related chapters

- [[git-inspired-architecture]]: where the L3 layer sits in the whole.
- [[packfile-and-delta]], [[refs-and-index]], [[dag-and-merge]]: the details of each derived structure in Git.
- [[pattern-content-addressed-store]]: why compression does not affect identity.
- [[pattern-causal-history-dag]]: how generations prune graph queries.
- [[multi-pack-index]]: a clean sample of a derived index: deletable, rebuildable, and only a performance loss when behind.
- Redis code-level dossier: [Pattern: Append-Only Log Plus Compaction](https://redis.memify.wiki/#/wiki/pattern-append-only-log-compaction) — the base-plus-increment form in AOF rewrite and RDB snapshots.

## See also in other codebases

- [SQLAlchemy: Query Loading Strategies](https://sqlalchemy.memify.wiki/#/wiki/query-loading-strategies) — SQLAlchemy chooses among derived loading shapes (joined, select-in, subquery) the way Git chooses among derived indexes, both rebuildable and both a performance-only choice.
- [LLVM: Pattern: Derived Facts Under an Explicit Invalidation Contract](https://llvm.memify.wiki/#/wiki/pattern-derived-facts-with-invalidation) — LLVM caches analyses and generated tables but attaches an explicit invalidation contract to each, the staleness discipline Git's derived indexes also need.
- [Kubernetes: Informers and the Local Cache](https://k8s.memify.wiki/#/wiki/informer-and-cache) — an informer keeps a derived local copy of server state, rebuilt from a list plus a watch, much as Git rebuilds pack indexes from immutable objects.
- [Kubernetes: Pattern: List-Watch and a Local Cache](https://k8s.memify.wiki/#/wiki/pattern-list-watch-local-cache) — the baseline-plus-cursor recipe for a derived read model, the same "rebuildable, never authoritative" stance as Git's indexes.

