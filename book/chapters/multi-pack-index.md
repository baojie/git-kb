---
id: multi-pack-index
type: storage
topic: QRY
genes: [GIT-QRY-003]
label: "Multi-pack index: merge the catalog, not the data"
description: "A large repository cannot afford to merge all packs into one, and once there are many packs, an object-ID lookup must flip through each pack's index; the multi-pack index writes a separate unified catalog spanning all packs without touching the data files: one ordered table of object IDs, each entry recording which pack it is in and where, so lookup is back to O(log N); it is purely derived data: every per-pack index is kept as is, deleting it loses no information, packs not registered in it keep working, a deterministic rule keeps one entry when the same object is in several packs, a hit still confirms the pack exists, and when writing a full index is too expensive it can become an append-only chain of indexes instead."
---
In [[packfile-and-delta]] each pack has its own index, and the geometric repacking of [[gc-and-repack]] deliberately keeps a repository with many packs for a long time instead of merging them into one. Together these create a new problem: **the data is split into many segments, each with its own catalog, and looking up an object means flipping through every catalog**. Log-structured merge trees, segmented search indexes, and time-sharded ledger archives have the same shape, and the common answer is a Bloom filter or periodic merging. Git's answer is more direct: since merging the data is too expensive, merge only the catalogs. The multi-pack index on this chapter is a clean sample of [[pattern-derived-indexes]]: it can be fully rebuilt from existing files, yet it lowers lookup cost from "proportional to the number of segments" to independent of the segment count.

## The problem it solves

- As the number of packs grows, looking up an object on average means checking several pack indexes, and confirming whether an abbreviated ID is unique requires checking every pack.
- Merging all packs into one would solve lookup, but the disk space and time required on a large repository are unacceptable.
- The new index must not become a new single point: the repository must keep working when it is corrupt or missing.
- Packs are constantly added and removed, so the index inevitably lags reality.
- The same object often exists in several packs at once; which copy should the unified catalog point to?
- At still larger scale, even "rewrite a unified index covering all packs" itself becomes too expensive.

## Code map

- Design document: motivation, contents (pack-name list, ordered object-ID table, the pack number and offset of each object), design details ([`git@03b4152:Documentation/technical/multi-pack-index.adoc#L1-L62`](https://github.com/git/git/blob/03b4152/Documentation/technical/multi-pack-index.adoc#L1-L62)).
- Loading and validation: check the signature and version, and read the pack names, fanout table, object-ID table and offset table by chunk, plus the optional large-offset and bitmap-related chunks ([`git@03b4152:midx.c#L108-L234`](https://github.com/git/git/blob/03b4152/midx.c#L108-L234)); the checksum ([`git@03b4152:midx.c#L757-L761`](https://github.com/git/git/blob/03b4152/midx.c#L757-L761)); full verification ([`git@03b4152:midx.c#L925-L1063`](https://github.com/git/git/blob/03b4152/midx.c#L925-L1063)).
- Lookup: binary search in the unified ordered table ([`git@03b4152:midx.c#L521-L531`](https://github.com/git/git/blob/03b4152/midx.c#L521-L531)); on a hit, open the corresponding pack and confirm it is still valid, otherwise report "owner unavailable" ([`git@03b4152:midx.c#L592-L632`](https://github.com/git/git/blob/03b4152/midx.c#L592-L632)).
- Choosing among duplicate objects: for the same object ID, the copy in the preferred pack comes first, then the pack with the newer modification time ([`git@03b4152:midx-write.c#L205-L224`](https://github.com/git/git/blob/03b4152/midx-write.c#L205-L224)).
- Switch: `core.multiPackIndex` is on by default ([`git@03b4152:repo-settings.c#L79-L79`](https://github.com/git/git/blob/03b4152/repo-settings.c#L79-L79)).
- Incremental form: read the single file first, and only if absent read the index chain ([`git@03b4152:midx.c#L383-L397`](https://github.com/git/git/blob/03b4152/midx.c#L383-L397)); the chain file lists each layer line by line ([`git@03b4152:midx.c#L255-L278`](https://github.com/git/git/blob/03b4152/midx.c#L255-L278), [`git@03b4152:midx.c#L364-L381`](https://github.com/git/git/blob/03b4152/midx.c#L364-L381)); the design notes, status and file layout ([`git@03b4152:Documentation/technical/multi-pack-index.adoc#L64-L165`](https://github.com/git/git/blob/03b4152/Documentation/technical/multi-pack-index.adoc#L64-L165)).

## Key design decisions

### 1. Merge only the catalogs, leave the data alone

**Approach**: The multi-pack index is one file in the pack directory, containing: a list of pack file names; one ordered table of the object IDs in all those packs; and for each object, which pack it is in and the offset within that pack. With it, no matter how many packs there are, lookup is a single binary search ([`git@03b4152:Documentation/technical/multi-pack-index.adoc#L1-L62`](https://github.com/git/git/blob/03b4152/Documentation/technical/multi-pack-index.adoc#L1-L62), [`git@03b4152:midx.c#L521-L531`](https://github.com/git/git/blob/03b4152/midx.c#L521-L531)). The document states the motivation plainly: for some large repositories, repacking into a single pack is infeasible because of storage space or time.

**Why**: Data files are large and catalogs are small. Merging the data means rewriting tens of GB; merging the catalogs only means reading each small index and writing a new one. The cost of lookup depends mainly on how the catalog is organized, not on how many files the data sits in; so decoupling "how many segments the data is split into" from "how many catalogs a lookup must flip through" gives single-segment lookup performance while keeping multi-segment data (convenient for incremental writes and for layered organization).

**Cost**: One more file that must be updated as packs come and go; it solves lookup, not cross-pack delta compression or wasted space, which still require repacking.

### 2. Purely derived data: the original indexes stay as they are

**Approach**: The design details contain several provisions specifically to guarantee it can be safely removed: each pack's own index file stays in the directory, so the multi-pack index can be deleted, the configuration turned off, or the version downgraded without losing any information; the configuration item is on by default, and when set off the file is not read even if it exists; packs in the directory not registered in the multi-pack index are loaded and used through their own indexes as usual ([`git@03b4152:Documentation/technical/multi-pack-index.adoc#L32-L62`](https://github.com/git/git/blob/03b4152/Documentation/technical/multi-pack-index.adoc#L32-L62), [`git@03b4152:repo-settings.c#L79-L79`](https://github.com/git/git/blob/03b4152/repo-settings.c#L79-L79)). On load it validates the file signature, version and required chunks, and does not use it if they do not match ([`git@03b4152:midx.c#L108-L234`](https://github.com/git/git/blob/03b4152/midx.c#L108-L234)).

**Why**: These are exactly the three questions [[pattern-derived-indexes]] asks of every derived structure: how it is verified, when it goes stale, and what happens without it. The answers here are crisp: there is a checksum and a separate verification command; it is responsible only for the packs registered in it, and a new pack not among them is fine; without it, lookup falls back to checking each pack index, slower but correct. Keeping the old indexes means the new format has no "point of no return", which lets it be on by default without compatibility worries.

**Cost**: Two sets of indexes coexist and take extra space; when "registered packs" and "unregistered packs" coexist, a lookup must consult the unified index and then the rest, and the further behind it lags, the smaller the benefit.

### 3. The same object appears several times: keep only one entry by a deterministic rule

**Approach**: In the unified index each object ID has exactly one record. When the same object exists in several packs, writing sorts by object ID first, and for equal IDs sorts by rule: the copy in the preferred pack comes first, otherwise the copy in the pack with the newest modification time, and if still equal, by pack number ([`git@03b4152:midx-write.c#L205-L224`](https://github.com/git/git/blob/03b4152/midx-write.c#L205-L224), [`git@03b4152:Documentation/technical/multi-pack-index.adoc#L32-L62`](https://github.com/git/git/blob/03b4152/Documentation/technical/multi-pack-index.adoc#L32-L62)).

**Why**: Content addressing guarantees that the several copies have identical content, so which one is pointed to does not affect correctness; but the choice must be deterministic, otherwise two runs produce different indexes, and other structures that depend on object position (such as a cross-pack reachability bitmap) have nothing stable to build on. The "preferred pack" exists because position has a performance meaning: the more objects point into the same pack, the better the locality on read, and the greater the chance of directly reusing existing compressed data.

**Cost**: The chosen copy is not necessarily the best-compressed one; the preferred pack is a concept the caller must understand and specify.

### 4. The index can be stale: confirm once more after a hit

**Approach**: After finding an object in the unified index, the code does not return the position directly; it first opens the pack it points to and checks whether that pack is still usable. A source comment explains: before telling the caller where to find the object, it must confirm that the pack still exists and is accessible, because it may have been deleted after the multi-pack index was loaded. When unusable, it returns a dedicated result, "owner unavailable", distinct from "not found" ([`git@03b4152:midx.c#L592-L632`](https://github.com/git/git/blob/03b4152/midx.c#L592-L632)).

**Why**: The unified index and the packs it describes are two files, with no transaction tying them together: another process's repacking may already have deleted some old pack while this process still holds the old index. A derived index saying "it is there" is only a hint; the real fact is the data file itself. Distinguishing "the index says no" from "the index says yes but the data is gone" lets the caller react differently: the latter means it should rescan the directory, and the object is very likely already in a new pack.

**Cost**: Every hit costs one more validity check; the caller must handle a third result and have retry logic.

### 5. When even a full rewrite is too expensive: switch to an append-only index chain

**Approach**: In the incremental form, the unified index is no longer a single file but a directory: it holds several layer index files, plus a chain file that lists the layer names in order, one per line. Each layer covers only a few packs; appending a new layer does not invalidate the earlier layers ([`git@03b4152:Documentation/technical/multi-pack-index.adoc#L64-L165`](https://github.com/git/git/blob/03b4152/Documentation/technical/multi-pack-index.adoc#L64-L165), [`git@03b4152:midx.c#L255-L278`](https://github.com/git/git/blob/03b4152/midx.c#L255-L278), [`git@03b4152:midx.c#L364-L381`](https://github.com/git/git/blob/03b4152/midx.c#L364-L381)). An object's position in the whole chain is defined as the sum of the object counts of the preceding layers plus its position within its own layer. When both the single-file form and the chain form exist, the single file is read first ([`git@03b4152:midx.c#L383-L397`](https://github.com/git/git/blob/03b4152/midx.c#L383-L397)).

**Why**: This is the idea of "merge the catalogs" applied once again: when the catalogs themselves grow too large to rewrite, layer the catalogs too, so a newly added pack only needs a small new layer. It is the same structure as the chained file of the commit graph in [[commit-graph-reachability]], and the two implementations in the source tree are deliberately kept similar. Defining a position as "prefix sum plus position within the layer" lets other structures built on positions extend naturally across multiple layers.

**Cost**: The document candidly lists two things still missing at the time: adjacent layers cannot be compacted into one, and the only way to shorten the chain is a full rewrite without layering; the incremental form does not yet support reachability bitmaps. The document says neither has a fundamental obstacle and both were postponed to reduce the complexity of the first implementation. Lookup also goes from one binary search to one per layer.

### 6. The format leaves room for the future

**Approach**: The file format uses the same chunking scheme as the commit graph: a table of contents plus several identified chunks, and optional data can be added as new chunks; the format header records the parameters of the hash function used for object IDs, and the document says this means changing the hash algorithm later will not require changing the format ([`git@03b4152:Documentation/technical/multi-pack-index.adoc#L32-L62`](https://github.com/git/git/blob/03b4152/Documentation/technical/multi-pack-index.adoc#L32-L62), [`git@03b4152:midx.c#L108-L234`](https://github.com/git/git/blob/03b4152/midx.c#L108-L234)).

**Why**: Derived indexes are the part most likely to evolve frequently: bitmaps today, per-pack status flags tomorrow. A chunked format lets a new reader read old files and an old reader skip optional chunks it does not recognize, without bumping the format version for every new kind of data (see [[pattern-format-as-contract]]). Writing the hash parameters into the file is the realization of "state the algorithm in the format" from [[hash-function-transition]].

**Cost**: Readers must handle every combination of missing chunks; dependencies between optional chunks must be agreed separately.

## Reusable conclusions

- **Segmenting data makes writes and reorganization cheap, unifying the catalog makes lookup cheap**; the two can be decided separately: segmented data with one unified catalog spanning all segments.
- **Make a newly added index purely derived data**: keep the old indexes, let the new index be deleted without losing information, and let old versions that do not recognize it keep working, so it can be on by default.
- **The unified catalog is responsible only for registered segments**; unregistered segments take the original path; lagging only affects performance, not correctness.
- **When the same content has several copies, the choice in the catalog must be deterministic**, and the caller must be able to express a preference.
- **An index hit is only a hint**: confirm the data is still there before using it, and distinguish "absent" from "recorded but data unavailable".
- **When the catalogs themselves are too large, layer the catalogs too**, appending only; and state plainly which operations are not yet supported.

**When not to copy this**:

- When the number of segments is small anyway (a few to a dozen), the cost of per-segment lookup is negligible, and a unified catalog is just one more file to maintain.
- When segments have very short lifetimes and are added and removed very frequently, the unified catalog is always stale; structures that can be maintained per segment independently, such as Bloom filters, are more suitable.
- If the ledger's archive shards must each be independently verifiable and independently transferable, a unified catalog can exist only as an accelerator, never as the sole entry point for reading data.

## Comparison with AOSA

- V2-006-069, V2-006-070: AOSA introduces the pack file and its index. The multi-pack index is a layer added later on top of this pair of files for large repositories with many packs coexisting; it did not exist when AOSA was written (outside this codebase).
- V2-006-084: AOSA says design decisions are all trade-offs. The trade-off here is one extra derived file in exchange for "not having to merge the data just to look something up".

## Related chapters

- [[git-inspired-architecture]]: the multi-pack index belongs to the derived indexes above the L0 content layer; the corresponding pattern chapter is [[pattern-derived-indexes]].
- [[packfile-and-delta]]: a single pack and its index, and the reachability bitmap.
- [[gc-and-repack]]: why a repository keeps many packs for a long time.
- [[commit-graph-reachability]]: the same chunked format and chained incremental file.
- [[human-friendly-ids]]: why abbreviated-ID uniqueness checks benefit from a unified index.
- [[pattern-format-as-contract]]: chunked formats and optional extensions.
- [[hash-function-transition]]: recording hash parameters in the format.
- [[background-maintenance-scheduling]]: the incremental repack task in scheduled maintenance runs three steps in order, "write the unified index, clean up packs no longer referenced by any object, merge small packs", and the whole task is skipped when the multi-pack index is turned off ([`git@03b4152:builtin/gc.c#L1222-L1238`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1222-L1238)).
