---
id: packfile-and-delta
type: storage
topic: STOR
genes: [GIT-ARCH-002]
label: "Packfile, delta chains, bitmap, and gc"
description: "The object model stores snapshots, and the storage layer then heuristically finds similar objects to delta against: after sorting by type, path tail and size it tries bases in a sliding window, with a cap on chain depth; the read side keeps delta bases in an LRU cache; and gc triggers automatically when there are too many loose objects or packs."
---
[[object-model]] makes every version a complete snapshot, which is logically simple and physically wasteful. Git's solution splits the "logical model" from "physical storage": the object ID is always a hash of the complete content, but when written to disk a large batch of objects is packed into one packfile, where similar objects store one complete copy and the rest are stored as deltas against it. Which objects serve as each other's delta base is not decided by history but by a set of heuristics. On read, the delta chain is unwound, with an LRU cache to avoid repeated decompression. Bitmap and commit-graph are derived indexes layered on top of the pack, and gc is responsible for folding loose objects into packs at the right time.

## The problem it solves

AOSA acknowledges that for most repositories incremental storage saves more space than a loose DAG of objects (V2-006-062). For the snapshot model to hold up, it must achieve space efficiency close to incremental storage without changing object identity, and at the same time support network transfer: during `fetch` the server must generate on the spot a pack containing only the objects the other side lacks (V2-006-067, see [[transport-protocol]]).

There are several tensions here. The longer the delta chain, the more space saved, but reading the object at the far end requires applying deltas level by level, which is slower. Finding the best delta base is a combinatorial explosion and must rely on heuristics. Packing is a rewrite operation and cannot be done on every commit, yet letting loose objects pile up overwhelms the filesystem.

## Code map

- Pack format: the `PACK` signature, version 2/3, and a header with the object count ([`git@03b4152:pack.h#L12-L23`](https://github.com/git/git/blob/03b4152/pack.h#L12-L23)); the two delta types `OBJ_OFS_DELTA`, `OBJ_REF_DELTA` share the type-number space with ordinary objects ([`git@03b4152:object.h#L95-L110`](https://github.com/git/git/blob/03b4152/object.h#L95-L110)).
- Pack index: since v2 it has a `\377tOc` header, followed by a 256-entry fanout table keyed on the first byte of the OID ([`git@03b4152:pack-write.c#L100-L122`](https://github.com/git/git/blob/03b4152/pack-write.c#L100-L122)).
- Packing and delta selection: `builtin/pack-objects.c` default window 10 and depth 50 ([`git@03b4152:builtin/pack-objects.c#L228-L230`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L228-L230)), candidate sorting `type_size_sort` ([`git@03b4152:builtin/pack-objects.c#L2654-L2685`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2654-L2685)), a single attempt `try_delta` ([`git@03b4152:builtin/pack-objects.c#L2808-L2963`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2808-L2963)), and cutting overlong chains when reusing old deltas ([`git@03b4152:builtin/pack-objects.c#L2584-L2603`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2584-L2603)). The path-name hash is at [`git@03b4152:pack-objects.h#L204-L222`](https://github.com/git/git/blob/03b4152/pack-objects.h#L204-L222).
- Reading: the three stages of `unpack_entry` ([`git@03b4152:packfile.c#L1504-L1720`](https://github.com/git/git/blob/03b4152/packfile.c#L1504-L1720)), the delta-base LRU cache ([`git@03b4152:packfile.c#L1266-L1306`](https://github.com/git/git/blob/03b4152/packfile.c#L1266-L1306)), default cap 96 MiB ([`git@03b4152:pack-objects.h#L12-L12`](https://github.com/git/git/blob/03b4152/pack-objects.h#L12-L12)).
- Bitmap: the on-disk header ([`git@03b4152:pack-bitmap.h#L16-L24`](https://github.com/git/git/blob/03b4152/pack-bitmap.h#L16-L24)), and the note that "a repository has only one active bitmap" ([`git@03b4152:pack-bitmap.c#L38-L46`](https://github.com/git/git/blob/03b4152/pack-bitmap.c#L38-L46)).
- Automatic gc: trigger conditions ([`git@03b4152:odb/source-files.c#L522-L546`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L522-L546)), loose-object estimation ([`git@03b4152:odb/source-files.c#L307-L324`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L307-L324), [`git@03b4152:odb/source-loose.c#L547-L572`](https://github.com/git/git/blob/03b4152/odb/source-loose.c#L547-L572)), default expiry period ([`git@03b4152:builtin/gc.c#L135-L145`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L135-L145)).

## Key design decisions

### 1. Delta is a storage-layer matter, unrelated to history

**Approach**: Each entry in a pack is either a complete object (types 1–4) or a delta (types 6, 7). The former points by offset to a base object in the same pack; the latter points by OID. The type numbers share the same 3-bit space as object types, and a comment notes that these values are part of the pack format ([`git@03b4152:object.h#L95-L110`](https://github.com/git/git/blob/03b4152/object.h#L95-L110)). The object ID is still a hash of the restored complete content, and what base an object uses and how deep its chain is are completely invisible to upper layers.

**Why**: Incremental storage systems usually make deltas follow history (new version against old version). Git is not bound by that: any two objects of the same type can be each other's base, even if they come from different files or different branches, and it can even be "new version as base, old version stored as delta". This lets compression ratio be optimized independently without touching history or identity.

**Cost**: Pack contents depend on the heuristics and parameters at packing time; packing the same set of objects twice can yield different bytes, so the pack itself is not content-addressed. Deltas also make the cost of reading a single object depend on its position in the chain, no longer a single O(1) decompression.

### 2. Heuristic ordering plus a sliding window, not a global optimum

**Approach**: Sort first by `type_size_sort`: same type together, then by path-name hash, then by size from large to small ([`git@03b4152:builtin/pack-objects.c#L2654-L2685`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2654-L2685)). The path-name hash looks only at the last sixteen non-whitespace characters, weighting later characters more, so files with the same name or extension sort together ([`git@03b4152:pack-objects.h#L204-L222`](https://github.com/git/git/blob/03b4152/pack-objects.h#L204-L222)). Then each object looks for a base only among objects earlier in the window (default 10), with chain depth by default no more than 50 ([`git@03b4152:builtin/pack-objects.c#L228-L230`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L228-L230)). `try_delta` has a series of fast rejections: different types are not tried; a chain already at the depth limit is not tried; a predicted delta larger than half the target object is not tried; a large size difference is not tried; and the closer to the depth limit, the smaller the allowed delta ([`git@03b4152:builtin/pack-objects.c#L2819-L2860`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2819-L2860)).

**Why**: Different versions of the same path are most likely to be similar; sorting by "path tail plus size" squeezes them into the same window, needing only O(n·window) attempts. Large objects sort first so that larger objects are more likely to become bases and smaller ones to be stored as deltas. The design-interview notes in the source tree give two reasons: files usually grow as they change, and the larger one is often the newer version, so the newest version is rarely stored as a delta and reading recent history is fastest; and generating a delta from a large object to a small one saves more space, because "deleting a region" needs only one copy instruction while "adding a region" must write the new data itself ([`git@03b4152:Documentation/technical/pack-heuristics.adoc#L283-L330`](https://github.com/git/git/blob/03b4152/Documentation/technical/pack-heuristics.adoc#L283-L330)).

**Cost**: The heuristic misses similar objects across the window, and is misled by many files with the same name (such as one `index.js` per directory). Hence variants like `pack_name_hash_v2` ([`git@03b4152:pack-objects.h#L224-L229`](https://github.com/git/git/blob/03b4152/pack-objects.h#L224-L229)), and `--window`, `--depth` and `gc --aggressive` (window 250, depth 50, see [`git@03b4152:builtin/gc.c#L135-L145`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L135-L145)). A larger window means packing time grows multiplicatively.

### 3. Chain depth is capped, with an LRU fallback on the read side

**Approach**: When reusing deltas from an existing pack, if the joined chain exceeds the limit, the chain is split into segments of at most `depth + 1` objects, and the object at each cut point is stored complete ([`git@03b4152:builtin/pack-objects.c#L2584-L2603`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L2584-L2603)). On read, `unpack_entry` has three steps: drill down the chain to the innermost base object (stopping on a cache hit), fetch the base, then apply the deltas level by level in order ([`git@03b4152:packfile.c#L1521-L1530`](https://github.com/git/git/blob/03b4152/packfile.c#L1521-L1530), [`git@03b4152:packfile.c#L1613-L1705`](https://github.com/git/git/blob/03b4152/packfile.c#L1613-L1705)). Each intermediate result is put into the LRU cache keyed by `(pack, offset)`, and when the total exceeds the cap the least recently used are evicted first ([`git@03b4152:packfile.c#L1266-L1306`](https://github.com/git/git/blob/03b4152/packfile.c#L1266-L1306)), with a default cap of 96 MiB ([`git@03b4152:pack-objects.h#L12-L12`](https://github.com/git/git/blob/03b4152/pack-objects.h#L12-L12)).

**Why**: The depth cap puts a ceiling on worst-case read latency. When walking history, the same file in adjacent commits often shares a prefix of the delta chain, so caching intermediate results saves `log -p`, `blame` and similar operations from rebuilding from the chain bottom every time.

**Cost**: Depth and cache size are two knobs that need tuning: a shorter chain makes the pack larger, a smaller cache means more repeated decompression. The cache is process-global state, so multi-threaded reads of the same object need an extra check to avoid duplicate insertion ([`git@03b4152:packfile.c#L1274-L1282`](https://github.com/git/git/blob/03b4152/packfile.c#L1274-L1282)).

### 4. Bitmap: precompute reachability into bitmaps to buy speed for fetch and clone

**Approach**: The bitmap index file begins with `BITM` and carries a version, options, entry count and checksum ([`git@03b4152:pack-bitmap.h#L16-L24`](https://github.com/git/git/blob/03b4152/pack-bitmap.h#L16-L24)). Each selected commit has a bitmap, whose i-th bit says whether the i-th object in the pack (or multi-pack index) is reachable from that commit. A comment notes that a repository has only one active bitmap, that of the largest pack, because the bitmap needs a complete closure ([`git@03b4152:pack-bitmap.c#L38-L46`](https://github.com/git/git/blob/03b4152/pack-bitmap.c#L38-L46)).

**Why**: When answering `fetch`, the server must compute "the set of objects reachable from the commits the other side wants but not reachable from the commits it already has"; walking trees and blobs one by one is slow. With bitmaps this is a few bitwise ORs and ANDs.

**Cost**: A bitmap must cover the full reachable closure of the selected commits, so it can only hang off one large pack or MIDX containing all objects, and incremental packs cannot use it. The bitmap is recomputed on repack, and newly pushed commits fall back to traversal until the next repack.

### 5. gc: trigger by counts, delete with a time grace period

**Approach**: Automatic gc triggers by default when loose objects exceed 6700 or packs exceed 50; setting `gc.auto` to 0 or a negative number disables it ([`git@03b4152:odb/source-files.c#L522-L546`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L522-L546)). The loose-object count is not counted one by one; instead only the single bucket `objects/17/` is counted and multiplied by 256 ([`git@03b4152:odb/source-loose.c#L547-L572`](https://github.com/git/git/blob/03b4152/odb/source-loose.c#L547-L572)), so the threshold is effectively rounded up to a multiple of 256 ([`git@03b4152:odb/source-files.c#L307-L324`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L307-L324)). Deleting unreachable objects has a grace period, with `prune_expire` defaulting to two weeks ago ([`git@03b4152:builtin/gc.c#L135-L145`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L135-L145)).

**Why**: OIDs are uniformly distributed, so sampling one bucket estimates the total accurately enough, at the cost of one `readdir`. The time grace period works together with the "refresh mtime" behavior in [[object-model]]: an object that was just written but is not yet referenced will not be deleted as garbage by a concurrently running gc.

**Cost**: Sampling is inaccurate for small repositories and useless against an artificially constructed OID distribution. The grace period means mistakenly deleted things can be recovered within two weeks, but sensitive data "really disappearing" also waits that long, and requires every clone to have run gc. Rewriting packs during gc needs extra disk space, and large repositories must plan for it (geometric repack, cruft pack and similar strategies exist for this).

## Reusable conclusions

- **Identity is fixed by logical content, storage by physical efficiency**: the hash is computed over the decompressed complete content, so the compression scheme can evolve freely without breaking references.
- **Use "sort plus window" for similarity search**: sort first by cheap features (type, tail of the name, size), then do the expensive comparison in a small window. Log deduplication and approximate image deduplication can use the same trick.
- **A chained encoding must always cap its depth**, and cache intermediate results on the read side.
- **Use bucketed sampling for large-scale counting**; use a time grace period for deletion instead of trying to do precise concurrent coordination.

**When not to copy this**:

- When most content is already-compressed or encrypted binary (video, archives, encrypted data), deltas find almost no similarity and the window search wastes CPU, so deltas should be turned off (Git does this via `-delta` in `.gitattributes`: paths with a false attribute are marked "do not attempt delta" when packing, see [`git@03b4152:builtin/pack-objects.c#L1521-L1531`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L1521-L1531)) or such files should be moved out of the object store.
- Online storage that needs low-latency random reads (for example hot data on an object-storage backend) should not use deep delta chains: read amplification is unpredictable.
- Systems that are write-heavy and read-light and require immediate space reclamation are a poor fit for the "pile up first, rewrite in batches" gc model.

**For ledger systems**: Compression, packing and archiving are all storage-layer matters and should not change the identity of any record; this can be copied directly, and it lets a ledger change its storage layout at any time without affecting the credential numbers and signatures already issued. What needs adjusting is reclamation: the "delete only when unreachable and past the grace period" approach here directly conflicts with compliant deletion (see [[gc-and-repack]]); and if archive shards must be handed over or verified independently, a unified index can only be an accelerator, never the sole entry point for reading (see [[multi-pack-index]]).

## Comparison with AOSA

- V2-006-062, V2-006-063: AOSA says Git solves the space problem of snapshots with an indexed compressed pack. The source fills in how delta bases are chosen (sort plus window) and the chain-depth cap.
- V2-006-065: AOSA uses `count-objects` and gc to demonstrate packing. In v2.56.1 the automatic gc decision has moved to `odb/source-files.c`, and a geometric strategy has been introduced.
- V2-006-066: AOSA mentions that the early pack format put the CRC in the index, with a risk of undetectable corruption, later improved. The v2 index header is written at [`git@03b4152:pack-write.c#L100-L106`](https://github.com/git/git/blob/03b4152/pack-write.c#L100-L106).
- V2-006-067: AOSA says a pack is generated on the spot for remote communication. The generation process is this chapter's pack-objects, see [[transport-protocol]].
- AOSA does not mention bitmap, commit-graph or MIDX; these are derived acceleration structures added after the book.

## Related chapters

- [[git-inspired-architecture]]: overview of the architectural pattern drawn from this chapter; the corresponding pattern chapter is [[pattern-derived-indexes]].
- [[object-model]]: the objects being packed, and how the mtime refresh on write works with the gc grace period.
- [[transport-protocol]]: how packs serve as the network transfer format.
- [[dag-and-merge]]: generation numbers, another derived index, in commit-graph.
- [[repository-layout]]: where `objects/pack/`, alternates and promisor packs live.
- [[fast-import-interop]]: the stream format that writes packs directly during bulk import.
- [[multi-pack-index]]: once there are many packs, a unified index spanning all of them.
