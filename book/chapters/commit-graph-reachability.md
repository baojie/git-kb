---
id: commit-graph-reachability
type: storage
topic: QRY
genes: [GIT-ARCH-002]
label: "commit-graph: a derived index for reachability queries"
description: "Parsing commits from the object database is too slow; commit-graph pre-stores each commit's tree, parent pointers, generation number and changed-path Bloom filter in a chunked binary file, uses OID sequence numbers instead of OIDs for parent edges, and writes increments as a chain of files merged by the 2x rule; if it is corrupt or missing, things only get slower, never wrong."
---
[[dag-and-merge]] uses generation numbers to prune common-ancestor queries, but there it only says "the generation numbers are stored in the commit-graph file". This chapter is about that file itself. It is the most complete example of [[pattern-derived-indexes]] in Git: a binary index that **can be fully rebuilt from the object database**, storing everything needed to walk the commit graph (root tree ID, parent commits, commit time, generation number), plus a Bloom filter of "which paths changed" for each commit. With it, `log`, `merge-base`, `--contains` and path-filtered history queries never have to decompress commit objects.

## The problem it solves

Every step of walking the commit graph has to read a commit: find it in a pack, decompress it, possibly restore it along a delta chain, then parse the text header (see [[object-model]], [[packfile-and-delta]]). In a repository with millions of commits, one `git log --graph` or `merge-base` does millions of such operations.

Querying history by path (`git log -- path`) is more expensive: for each commit it must compare the tree with the parent's to see whether the path changed, and the vast majority of commits never touch that path.

The lookup index must also support incremental updates: rewriting the whole large file on every fetch is unacceptable.

## Code map

- File format: the signature `CGPH` and ten chunk IDs, including OID fanout, OID lookup table, commit data, generation-number data, extra edges, Bloom index and data, and the base-graph chain ([`git@03b4152:commit-graph.c#L44-L62`](https://github.com/git/git/blob/03b4152/commit-graph.c#L44-L62)); a version mismatch is rejected outright ([`git@03b4152:commit-graph.c#L391-L402`](https://github.com/git/git/blob/03b4152/commit-graph.c#L391-L402)).
- The generic chunked format: the "table of contents plus chunks" read/write library shared by commit-graph, MIDX and the pack index ([`git@03b4152:chunk-format.h#L1-L35`](https://github.com/git/git/blob/03b4152/chunk-format.h#L1-L35)).
- Filling commits from the graph: parent edges are encoded with in-graph sequence numbers, and the second parent pointer may point into the "extra edges" chunk ([`git@03b4152:commit-graph.c#L925-L978`](https://github.com/git/git/blob/03b4152/commit-graph.c#L925-L978)); trees are loaded on demand ([`git@03b4152:commit.c#L458-L478`](https://github.com/git/git/blob/03b4152/commit.c#L458-L478)).
- Chained incremental files: `info/commit-graphs/commit-graph-chain` and `info/commit-graphs/graph-<hash>.graph` ([`git@03b4152:commit-graph.c#L204-L214`](https://github.com/git/git/blob/03b4152/commit-graph.c#L204-L214)), checking the base-graph hash level by level when joining the chain ([`git@03b4152:commit-graph.c#L570-L614`](https://github.com/git/git/blob/03b4152/commit-graph.c#L570-L614)), and the 2x rule of the merge policy ([`git@03b4152:commit-graph.c#L2282-L2322`](https://github.com/git/git/blob/03b4152/commit-graph.c#L2282-L2322)).
- Generation pruning: stop when below the minimum generation during traversal ([`git@03b4152:commit-reach.c#L150-L160`](https://github.com/git/git/blob/03b4152/commit-reach.c#L150-L160)); "is A an ancestor of B" compares generation numbers first and can answer no directly ([`git@03b4152:commit-reach.c#L682-L719`](https://github.com/git/git/blob/03b4152/commit-reach.c#L682-L719)).
- Bloom filter: default parameters (7 hashes, 10 bits per entry, no filter above 512 changed paths) and the hash-version note ([`git@03b4152:bloom.h#L8-L45`](https://github.com/git/git/blob/03b4152/bloom.h#L8-L45)); skip the tree comparison during history traversal when it says "definitely not changed" ([`git@03b4152:revision.c#L749-L777`](https://github.com/git/git/blob/03b4152/revision.c#L749-L777)).
- Test switch: `GIT_TEST_COMMIT_GRAPH` makes tests force-write the graph after every operation ([`git@03b4152:commit-graph.c#L31-L42`](https://github.com/git/git/blob/03b4152/commit-graph.c#L31-L42)).
- Switch configuration: `core.commitGraph` is on by default ([`git@03b4152:repo-settings.c#L67-L67`](https://github.com/git/git/blob/03b4152/repo-settings.c#L67-L67)).

## Key design decisions

### 1. Chunked file format: a table of contents plus ID-addressed chunks

**Approach**: The header is the signature `CGPH`, the version number, the hash version and the chunk count, followed by a chunk table of contents, each chunk identified by a four-byte ID ([`git@03b4152:commit-graph.c#L44-L62`](https://github.com/git/git/blob/03b4152/commit-graph.c#L44-L62)). The read/write logic is provided by the generic chunk-format library, used by commit-graph, the multi-pack index and the pack index ([`git@03b4152:chunk-format.h#L1-L35`](https://github.com/git/git/blob/03b4152/chunk-format.h#L1-L35)). On a signature or version mismatch it errors out and does not use the file ([`git@03b4152:commit-graph.c#L391-L402`](https://github.com/git/git/blob/03b4152/commit-graph.c#L391-L402)).

**Why**: The chunk table lets new features join as "new chunks": generation v2 (`GDA2`), the Bloom filter (`BIDX`/`BDAT`) and the base-graph chain (`BASE`) were all chunks added later. A reader that cannot find a chunk treats it as absent and falls back to the old behavior. It is the same idea as the extension chunks of the index (staging area) in [[index-and-worktree]], except that here whether it can degrade is decided by "whether the chunk exists" rather than by letter case.

**Cost**: Every reader must correctly handle all combinations of "chunk missing", and the test matrix grows with the number of chunks.

### 2. Parent edges use sequence numbers, not OIDs; multi-parent commits go to extra edges

**Approach**: In the commit data chunk each commit occupies a fixed `hash length + 16` bytes: root-tree OID, two 32-bit parent edges, generation number and commit time. A parent edge stores the parent commit's sequence number within the graph, with `GRAPH_PARENT_NONE` meaning none; if the highest bit of the second parent edge is set, it means "go read from the extra-edges chunk until the entry with the end marker", for octopus merges ([`git@03b4152:commit-graph.c#L925-L978`](https://github.com/git/git/blob/03b4152/commit-graph.c#L925-L978)). A commit loaded from the graph does not load its tree immediately; it reads it only when actually needed ([`git@03b4152:commit.c#L458-L478`](https://github.com/git/git/blob/03b4152/commit.c#L458-L478)).

**Why**: A sequence number is much smaller than an OID (4 bytes versus 20 or 32), and can be used directly as an array subscript, finding the parent's data in O(1). The vast majority of commits have only one or two parents, so a fixed-length record plus an overflow area balances compactness and generality.

**Cost**: Sequence numbers are valid only within the same graph (or the same chain); rewriting the graph changes every sequence number, so they must never be leaked to the outside for long-term storage. On an out-of-range extra edge it can only error and mark the commit unparsed (the bounds check in the same piece of code).

### 3. Incremental: chained files merged by the "2x rule"

**Approach**: New commits are written to a new graph file, and `commit-graph-chain` lists the layer file names in order ([`git@03b4152:commit-graph.c#L204-L214`](https://github.com/git/git/blob/03b4152/commit-graph.c#L204-L214)). Each layer file's `BASE` chunk records the hash of the lower layer file it depends on, checked level by level at load time; a mismatch discards the whole chain ([`git@03b4152:commit-graph.c#L570-L614`](https://github.com/git/git/blob/03b4152/commit-graph.c#L570-L614)). On write, if the commit count of the layer below is no more than "twice the new layer's commit count", it is merged in, and the check continues downward ([`git@03b4152:commit-graph.c#L2282-L2322`](https://github.com/git/git/blob/03b4152/commit-graph.c#L2282-L2322)).

**Why**: This is another geometric series: the number of layers stays logarithmic, and the number of times each commit is rewritten over its lifetime is also logarithmic. It is the same idea as the table compaction in [[refs-reftable-transactions]] and the geometric repack in [[gc-and-repack]]. Checking the base-graph hash prevents "the upper file thinks it is stacked on A while the lower layer has actually been replaced by B".

**Cost**: A query must pass through several layers; chain consistency relies on hash checks, and any corrupt layer invalidates the whole chain and falls back to the slow path without a graph.

### 4. Generation numbers make "no" answers almost free

**Approach**: To decide "whether a commit is reachable from a reference", first take the maximum generation number of all references; if the commit's generation number is greater, answer "not reachable" directly without a single traversal ([`git@03b4152:commit-reach.c#L682-L719`](https://github.com/git/git/blob/03b4152/commit-reach.c#L682-L719)). When traversal is needed, stop as soon as the priority queue yields a commit whose generation number is below the lower bound ([`git@03b4152:commit-reach.c#L150-L160`](https://github.com/git/git/blob/03b4152/commit-reach.c#L150-L160)); the same code also uses `BUG()` to assert that generation numbers are monotonic, so a violation of the assumption is exposed immediately.

**Why**: The monotonicity of generation numbers gives a cheap upper bound (defined in [[dag-and-merge]]). A large share of queries (`branch --contains`, `tag --contains`, fast-forward checks on push) have the answer "no", and those queries benefit most.

**Cost**: A commit not in the graph (newly fetched, not yet written into the graph) has infinite generation, pruning fails for it, and the query degrades.

### 5. Bloom filters: answer only "definitely not changed"

**Approach**: Each commit can carry a Bloom filter recording the paths it changed relative to its first parent; the default parameters are 7 hash functions and 10 bits per entry, and commits that change more than 512 paths get no filter ([`git@03b4152:bloom.h#L8-L45`](https://github.com/git/git/blob/03b4152/bloom.h#L8-L45)). When filtering history by path, the traversal queries the filter first: if it returns "not contained", the commit definitely did not touch those paths, and the expensive tree comparison is skipped; only on "maybe contained" or no filter does it do the real comparison ([`git@03b4152:revision.c#L749-L777`](https://github.com/git/git/blob/03b4152/revision.c#L749-L777)).

**Why**: A Bloom filter has no false negatives, so the "definitely not present" side is reliable, and that is exactly the common case when querying history by path. The cap exists because a commit with enormous changes (a large refactor, an import) would have a filter that is nearly all ones, with no filtering value.

**Cost**: The hash implementation once had a defect, and filters written by old versions (hash version 1) are incompatible with the fixed version 2; a reader must check the version and treat an incompatible one as absent ([`git@03b4152:bloom.h#L8-L17`](https://github.com/git/git/blob/03b4152/bloom.h#L8-L17)). This is yet another example of "the format of derived data must carry a version number".

## Reusable conclusions

- **The derived index for graph queries = fixed-length node records + sequence-numbered edges + a monotonic generation number + an optional path filter**. Dependency graphs, task DAGs and lineage-tracking systems can all build an index on this structure.
- **A chunked format** (a table of contents plus ID-addressed chunks) is the simplest way to leave room for extension in a binary derived file; a missing chunk means degrade.
- **Incremental indexes use chained files plus a 2x merge rule**, with each layer recording the lower layer's hash to prevent mismatches.
- **Use a Bloom filter only to answer "definitely not"**, and set a cap for oversized entries; the filter's hash algorithm must also carry a version number.
- **Force the optimization on in tests** (as `GIT_TEST_COMMIT_GRAPH` does), so that the whole test suite covers both the fast and the slow path (see [[test-harness]]).

**When not to copy this**:

- When the graph is small (a few thousand nodes), direct traversal is fast enough, and maintaining a derived index and its invalidation logic is not worth it.
- When the graph is frequently rewritten wholesale (for example, history is often rebased entirely), sequence-numbered edges must be rebuilt every time, and the advantage of the incremental chain disappears.
- When queries are mostly predicates other than "is there a change to some path" (by author, by time range), path Bloom filters do not help and other indexes are needed.

**For ledger systems**: A ledger likewise needs indexes precomputed for queries (period summaries, balances by account, flows by entity), and this chapter's three disciplines can be copied: the index is derived entirely from the original records and can be rebuilt if lost; the index carries checksums and has an independent means of verification; when there is no index or the index lags, queries fall back to reading the original records directly, same result only slower (see [[pattern-derived-indexes]]). Do not let any business conclusion exist only in an index: the balance is derived data, the journal entry is the fact. A filter that "only answers definitely not" is good for quick exclusion, not for drawing positive conclusions.

## Comparison with AOSA

- V2-006-023, V2-006-026: AOSA explains that commits form a DAG through parent, and that history is linked all the way from the directory structure to commits. commit-graph is a compact copy of this DAG pulled out on its own.
- commit-graph, generation numbers and Bloom filters did not exist when AOSA was written. They are a typical case of "the derived layer can evolve independently": not one byte of the object format changed, yet query performance improved by orders of magnitude ("orders of magnitude" is the common claim; this dossier has run no benchmarks and does not treat it as a conclusion of this chapter).

## Related chapters

- [[git-inspired-architecture]]: commit-graph belongs to the L3 derived layer; the corresponding pattern chapters are [[pattern-derived-indexes]] and [[pattern-causal-history-dag]].
- [[dag-and-merge]]: how generation numbers are used in merge base computation.
- [[refs-reftable-transactions]], [[gc-and-repack]]: structures that likewise use geometric-series merging.
- [[test-harness]]: using environment variables to force derived structures on in tests.
- [[revision-walk-and-pathspec]]: the traversal engine these derived indexes accelerate.
- [[multi-pack-index]]: another derived index that uses the same chunked format and chained incremental file.
