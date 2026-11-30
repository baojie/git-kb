---
id: evolution-derived-indexes
type: practice
topic: QRY
genes: ["GIT-ARCH-002", "GIT-QRY-001", "GIT-QRY-003", "GIT-PERF-002", "GIT-DATA-002"]
label: "Evolution of derived indexes and reachability accelerators"
description: "This part did not exist before 2013. Bitmaps arrived first, then commit-graph and multi-pack-index (2018), bloom filters (2020), corrected commit dates (2021), pseudo-merge bitmaps (2024), and incremental multi-pack-index chains (2024–2025). Every index is optional, versioned, and rebuildable; the evolution is the clearest example of a disposable derived layer."
---
Derived indexes are Git's answer to "the data is too large to answer this query from scratch". They store a summary of the pack, the commit graph, or the changed-path history, and they can be deleted and rebuilt. The part did not exist in 2005; it began with bitmaps in 2013 and has been growing since. The current code shows several independent indexes; the history shows how each one was added without changing the base data.

## The problem this part solves

A repository with millions of commits and objects cannot afford to walk the whole graph for every `fetch`, `log`, or reachability check. The system needs precomputed answers: which objects are reachable, which commits are ancestors, which paths changed in a commit, which packs contain an object. Each answer is a derived index, and each index must be invalidated when the underlying data changes. The design problem is to add these accelerators without making them the only copy of a fact.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2013-11-14 | [git@e1273106f](https://github.com/git/git/commit/e1273106f) | EWAH compressed bitmap implementation. |
| 2013-12-21 | [git@fff42755e](https://github.com/git/git/commit/fff42755e) | Pack bitmaps: reachability answers become a stored index. |
| 2018-04-02 | [git@08fd81c9b](https://github.com/git/git/commit/08fd81c9b) | Commit-graph write: commit metadata and generation numbers get a separate file. |
| 2018-07-12 | [git@a34077302](https://github.com/git/git/commit/a34077302) | Multi-pack-index write: one index over many packs. |
| 2020-03-30 | [git@f52207a45](https://github.com/git/git/commit/f52207a45) | Bloom filters for changed-path queries. |
| 2021-01-16 | [git@c1a09119f6](https://github.com/git/git/commit/c1a09119f6) | Corrected commit date (generation number v2) is implemented. |
| 2024-05-23 | [git@0d41b18317](https://github.com/git/git/commit/0d41b18317) | Pseudo-merge bitmaps: compress repeated merge traversals. |
| 2024-08-06 | [git@fcb2205b77](https://github.com/git/git/commit/fcb2205b77) | Incremental MIDX chains can be written. |
| 2025-03-20 | [git@27afc272c4](https://github.com/git/git/commit/27afc272c4) | Incremental MIDX bitmaps. |

## Turning points

### Bitmaps (2013)

Reachability bitmaps store, for a set of commits, a compressed bitmap of the objects reachable from them. A `fetch` or `rev-list` can answer many reachability questions by combining bitmaps instead of walking the graph. The implementation uses EWAH compression. The cost is that a bitmap is tied to a pack and must be regenerated when the pack changes; it is a cache, not a source of truth.

### Commit-graph and multi-pack-index (2018)

The commit-graph stores commit metadata, parent pointers, and generation numbers in a separate file, so a history walk does not have to parse every commit object. The multi-pack-index stores one index over many packs, so an object lookup does not have to consult every `.idx`. Both are derived, both are optional, and both have a format document. They arrive in the same year because the repository scale problem was the same: too many objects and packs for the old lookup paths.

### Bloom filters (2020)

Bloom filters answer "did this commit change this path?" without reading the commit's trees. They are stored in the commit-graph and used by `git log -- <path>` and `git blame`. The filter is probabilistic: a false positive means reading the commit, a false negative would be a correctness bug, so the implementation must guarantee no false negatives. This is a different contract from a bitmap: a bitmap is exact, a Bloom filter is one-sided.

### Generation number v2 (2021)

The first generation numbers were topological levels, which are correct but coarse. Corrected commit dates (generation number v2) give a tighter lower bound and make reachability queries faster. The change is a format change inside the commit-graph: the file carries a chunk version so a reader can tell which generation scheme it has. Old readers must either understand the new chunk or fall back to a full walk.

### Pseudo-merge and incremental MIDX (2024–2025)

Pseudo-merge bitmaps compress repeated merge traversals into a single bitmap, reducing the cost of reachability queries on merge-heavy histories. Incremental multi-pack-index chains let a new MIDX reference an older one instead of rewriting the whole index. Both are scale features: they make the derived layer grow incrementally instead of rebuilding it from scratch. Both also add format versions and compatibility rules.

## What the evolution teaches

- **Derived data must be optional, versioned, and rebuildable.** Every index here has a format document and a fallback path; a missing or stale index changes performance, not semantics.
- **Generations are a compatibility problem.** Topological levels (v1) were replaced by corrected commit dates (v2); the file format carries a chunk version so readers can tell which they have.
- **Indexes compose.** MIDX, bitmaps, commit-graph, and bloom filters are separate accelerators that can be present independently; incremental MIDX lets the composition grow without rewriting everything.
- **A derived index is a cache with a contract.** It must be invalidated when packs or commits change, and it must never be the only copy of a fact.
- **Different indexes have different error contracts.** A bitmap is exact; a Bloom filter may have false positives but must not have false negatives.

## Design lessons and boundaries

- **Add an index only when the query is measured to be hot.** The commit-graph and bloom filters arrived after history walks were a measured bottleneck, not before.
- **Make the index rebuildable from the base data.** If the index is the only place a fact lives, it is not derived data; it is a second source of truth.
- **Version the index format and carry a fallback.** An old reader should be able to ignore an unknown chunk or fall back to a full walk.
- **When not to add an index:** a small repository or a cold query does not benefit; the invalidation and testing cost is real.
- **When not to use a probabilistic index for correctness:** a Bloom filter is fine for "maybe changed"; it is not fine for "definitely unchanged" unless the no-false-negative property is guaranteed.

## Related chapters

- [[commit-graph-reachability]] — the current commit-graph and generation numbers.
- [[multi-pack-index]] — the current multi-pack index.
- [[packfile-and-delta]] — the pack and bitmap layer.
- [[pattern-derived-indexes]] — the reusable pattern.
- [[evolution-pack-gc]] — the storage side that these indexes accelerate.
