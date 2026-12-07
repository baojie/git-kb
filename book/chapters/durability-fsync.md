---
id: durability-fsync
type: storage
topic: STOR
genes: [GIT-STOR-002]
label: "Durability: per-component fsync, batched flushing, and 'flush first, then visible'"
description: "Git turns 'which data must still be there after a power cut' into a bitmap of components (loose objects, packs, pack metadata, commit-graph, index (staging area), refs) that users select via levels such as committed, added, and all; flushing comes in three modes, fsync, writeout-only (page cache only), and batch; in batch mode each object only gets a writeback request and, at the end, one temporary file gets a real hardware flush as a barrier before the objects are renamed into their final locations; the default level skips loose objects for performance, and tests turn fsync off entirely by default."
---
A ledger's first promise is "what is written will not be lost". But a successful `write()` only means the data entered the operating system's page cache, and after a power cut it may be gone entirely; `fsync()` can truly write data to disk, but it is slow, and flushing once per file is enough to make bulk operations slower by orders of magnitude. Git's handling of this classic tension is worth borrowing: **split "whether to flush" down to the component level, and let the user choose explicitly between safety and performance**; **make "how to flush" a selectable strategy**, where the batch mode uses "many lightweight writebacks + one hardware flush barrier + atomic rename" to cut the cost from once per file to once per operation; **and guarantee order**: data becomes visible only after it is durable, and refs are updated only after the objects are durable.

## The problem it solves

- Losing different data has different consequences: if an object is lost while a ref still points at it, the repository is corrupt; if the commit-graph is lost, it only gets slower (see [[pattern-derived-indexes]]); if the index is lost, the user must `add` again.
- `fsync` is expensive, and when `git add` handles tens of thousands of files, fsyncing each file once is unacceptable.
- Different platforms have different "flush" semantics: some `fsync` only flushes to the disk cache, and on some platforms a special call is needed to truly land on disk.
- Whether the crash happens at "the object is half written", "the object is written but the ref is not updated", or "the ref is updated but the object is not on disk", the repository should be in some consistent state.

## Code map

- Component bitmap: seven components, loose objects, packs, pack metadata, commit-graph, index, refs, and object map; aggregate levels `objects`, `derived-metadata`, `committed`, `added`, and `all`; the default is "objects and derived metadata, minus loose objects" ([`git@03b4152:write-or-die.h#L12-L54`](https://github.com/git/git/blob/03b4152/write-or-die.h#L12-L54)); the mapping from configuration names to bits ([`git@03b4152:environment.c#L248-L262`](https://github.com/git/git/blob/03b4152/environment.c#L248-L262)), initialization of the default ([`git@03b4152:environment.c#L51-L51`](https://github.com/git/git/blob/03b4152/environment.c#L51-L51)).
- Flush modes: `fsync`, `writeout-only`, and `batch` ([`git@03b4152:write-or-die.h#L68-L79`](https://github.com/git/git/blob/03b4152/write-or-die.h#L68-L79)); macOS defaults to `writeout-only` and other platforms to `fsync` ([`git@03b4152:git-compat-util.h#L1045-L1050`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L1045-L1050)); the actual call is `maybe_fsync` ([`git@03b4152:write-or-die.c#L58-L70`](https://github.com/git/git/blob/03b4152/write-or-die.c#L58-L70)), which decides per component whether to flush ([`git@03b4152:write-or-die.c#L78-L89`](https://github.com/git/git/blob/03b4152/write-or-die.c#L78-L89)).
- Where each component lands: after writing the ref lockfile, fsync and then rename ([`git@03b4152:refs/files-backend.c#L2058-L2077`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2058-L2077)); writing a pack ([`git@03b4152:pack-write.c#L469-L469`](https://github.com/git/git/blob/03b4152/pack-write.c#L469-L469)); writing the index ([`git@03b4152:read-cache.c#L3103-L3103`](https://github.com/git/git/blob/03b4152/read-cache.c#L3103-L3103)); writing the commit-graph ([`git@03b4152:commit-graph.c#L2222-L2222`](https://github.com/git/git/blob/03b4152/commit-graph.c#L2222-L2222)); loose objects choose among batch mode, the old configuration, and the component configuration ([`git@03b4152:odb/source-loose.c#L599-L615`](https://github.com/git/git/blob/03b4152/odb/source-loose.c#L599-L615)).
- Batch mode: objects are written into a temporary object directory ([`git@03b4152:object-file.c#L500-L520`](https://github.com/git/git/blob/03b4152/object-file.c#L500-L520)); each object only gets a writeback request ([`git@03b4152:object-file.c#L523-L546`](https://github.com/git/git/blob/03b4152/object-file.c#L523-L546)); on commit, one temporary file gets a full fsync as a barrier, and only then are the objects moved into the real directory ([`git@03b4152:object-file.c#L1259-L1297`](https://github.com/git/git/blob/03b4152/object-file.c#L1259-L1297)).
- Documentation: configuration notes, the trade-offs of the default level, and the applicable range of batch mode ([`git@03b4152:Documentation/config/core.adoc#L656-L712`](https://github.com/git/git/blob/03b4152/Documentation/config/core.adoc#L656-L712)); the old configuration `core.fsyncObjectFiles` is deprecated ([`git@03b4152:environment.c#L525-L530`](https://github.com/git/git/blob/03b4152/environment.c#L525-L530)).
- Tests: the test suite turns fsync off by default ([`git@03b4152:t/test-lib.sh#L605-L610`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L605-L610), [`git@03b4152:write-or-die.c#L58-L63`](https://github.com/git/git/blob/03b4152/write-or-die.c#L58-L63)).

## Key design decisions

### 1. "Whether to flush" is decided per component, with semantic levels

**Approach**: Each kind of durable data is one bit in the bitmap: loose objects, packs, pack metadata (index and bitmap), commit-graph, index, refs, and object map. Users can toggle each one, or pick an aggregate level ([`git@03b4152:write-or-die.h#L12-L54`](https://github.com/git/git/blob/03b4152/write-or-die.h#L12-L54), [`git@03b4152:environment.c#L248-L262`](https://github.com/git/git/blob/03b4152/environment.c#L248-L262)). The documentation explains what the levels mean: `committed` sacrifices some performance to guarantee that the work committed by commands such as `git commit` is durable; `added` sacrifices a bit more to guarantee that the result of `git add` is durable too; `all` flushes everything ([`git@03b4152:Documentation/config/core.adoc#L656-L695`](https://github.com/git/git/blob/03b4152/Documentation/config/core.adoc#L656-L695)). Each write point only asks "does my component need to be flushed" ([`git@03b4152:write-or-die.c#L78-L89`](https://github.com/git/git/blob/03b4152/write-or-die.c#L78-L89)).

**Why**: The durability requirement depends on "what happens if it is lost", and this differs a lot between components. With per-component configuration, a user can say precisely "objects and refs must be safe, derived indexes do not matter"; semantic levels let most users avoid the component details and only answer "do I need to guarantee commits are not lost, or staging too".

**Cost**: The default level does not flush loose objects ([`git@03b4152:write-or-die.h#L34-L36`](https://github.com/git/git/blob/03b4152/write-or-die.h#L34-L36)), and the documentation says outright that this "performs better, but risks losing recent work on an unclean shutdown". The default is a performance choice aimed at ordinary developers, and a ledger-type deployment must raise it explicitly.

### 2. "How to flush" is a selectable strategy, with a default that varies by platform

**Approach**: `fsync` calls the system fsync or a platform equivalent; `writeout-only` only requests that the page cache be written back, and the storage hardware's cache may not be flushed or may need a separate flush call; `batch` is covered in the next decision ([`git@03b4152:write-or-die.h#L68-L79`](https://github.com/git/git/blob/03b4152/write-or-die.h#L68-L79)). macOS defaults to `writeout-only`, and other platforms to `fsync` ([`git@03b4152:git-compat-util.h#L1045-L1050`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L1045-L1050)). When actually flushing, `writeout-only` mode first tries writeback only and falls back to a full flush (`FSYNC_HARDWARE_FLUSH`) on failure ([`git@03b4152:write-or-die.c#L58-L70`](https://github.com/git/git/blob/03b4152/write-or-die.c#L58-L70)).

**Why**: The cost of "truly landing on disk" varies enormously across platforms, and on some platforms a full flush forces the whole disk cache to be flushed, which is very slow. Separating the method from the components lets the same "which ones to flush" policy be executed in the most suitable way on each platform.

**Cost**: The safety of `writeout-only` depends on the filesystem and hardware, and the documentation says outright that the data "may not be durable"; it is hard for a user to know what guarantee the default on their platform actually provides.

### 3. Batch mode: many lightweight writebacks, one hardware barrier, and only then visible

**Approach**: With batch mode enabled, loose objects to be written first go into a temporary object directory ([`git@03b4152:object-file.c#L500-L520`](https://github.com/git/git/blob/03b4152/object-file.c#L500-L520)). After each object is written, only a "write back the page cache" request is issued, with no hardware flush ([`git@03b4152:object-file.c#L523-L546`](https://github.com/git/git/blob/03b4152/object-file.c#L523-L546)). At the end of the whole operation, one temporary file gets a full fsync, which the comment calls a "barrier": it ensures all new objects' data is durable before any rename happens; only after that are the objects in the temporary directory moved into the real object database, making them visible ([`git@03b4152:object-file.c#L1259-L1297`](https://github.com/git/git/blob/03b4152/object-file.c#L1259-L1297)).

**Why**: The cost of a hardware flush is mainly in the act of "flushing the whole disk cache" itself, not in the amount of data. Flushing each of thousands of objects once and flushing once have the same durability effect, but the costs differ by thousands of times. The temporary directory's role is to separate the two moments "the data is on disk" and "the data is visible": before the barrier, the new objects are all in the temporary directory, and after a crash at most a discardable temporary directory remains, never "the object is visible but its content is not on disk". This is the same temporary-object-directory mechanism as the push isolation area (see [[transport-protocol]]).

**Cost**: The documentation states that batch mode is currently used only for loose objects, other data is still handled by `fsync`, and its safety argument depends on the semantics of specific platforms and filesystems ([`git@03b4152:Documentation/config/core.adoc#L705-L712`](https://github.com/git/git/blob/03b4152/Documentation/config/core.adoc#L705-L712)).

### 4. Order: first make the referenced thing durable, then update the ref

**Approach**: When writing a ref, after the new value is written into the lockfile it is fsynced according to the `reference` component before it is closed and renamed ([`git@03b4152:refs/files-backend.c#L2058-L2077`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2058-L2077), the rename is in [[refs-and-index]]). When writing objects, loose objects and packs are flushed on their own write paths ([`git@03b4152:odb/source-loose.c#L599-L615`](https://github.com/git/git/blob/03b4152/odb/source-loose.c#L599-L615), [`git@03b4152:pack-write.c#L469-L469`](https://github.com/git/git/blob/03b4152/pack-write.c#L469-L469)), and updating a ref always happens after the object is written (for example, in a push the objects are moved first and then the refs changed, see [[transport-protocol]]).

**Why**: The core of crash consistency is the write order. As long as "the referenced thing is durable first and the pointer is updated after", a crash at any moment leaves the pointer either still pointing at the old, complete data, or pointing at the new, also complete data; there is never a pointer to an object that does not exist. The atomic rename guarantees that the pointer itself is never half new and half old (see [[pattern-immutable-core-mutable-pointers]]).

**Cost**: This guarantee holds completely only when the corresponding components all have fsync enabled; the default level does not flush loose objects, so "the ref is updated and the loose object it points at is lost after a power cut" is possible under the default configuration (this is a conclusion derived from the default level, and this chapter did not run a power-cut test).

### 5. Turn off fsync by default in tests

**Approach**: The test framework sets `GIT_TEST_FSYNC` to 0 when it is not explicitly set ([`git@03b4152:t/test-lib.sh#L605-L610`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L605-L610)), and `maybe_fsync` returns success immediately when it sees this ([`git@03b4152:write-or-die.c#L58-L63`](https://github.com/git/git/blob/03b4152/write-or-die.c#L58-L63)).

**Why**: The thousands of test scripts contain a lot of writing, and a real fsync would make the test suite too slow to use; the tests care about logical correctness, not power-cut behavior (for the test system see [[test-harness]]).

**Cost**: The fsync path itself is hardly ever executed in ordinary tests, so related defects can only be found by dedicated tests or user reports.

## Where the documentation and the code diverge (a reading observation)

The documentation says the default "is the equivalent of `core.fsync=committed,-loose-object`", and says `committed` "currently is equivalent to `objects`" ([`git@03b4152:Documentation/config/core.adoc#L671-L690`](https://github.com/git/git/blob/03b4152/Documentation/config/core.adoc#L671-L690)). There are two places in the code that do not match this. First, the macro that `committed` corresponds to in the name table is "objects plus refs", not just objects ([`git@03b4152:write-or-die.h#L38-L39`](https://github.com/git/git/blob/03b4152/write-or-die.h#L38-L39), [`git@03b4152:environment.c#L248-L263`](https://github.com/git/git/blob/03b4152/environment.c#L248-L263)). Second, the actual default is the three items "packs, pack metadata, commit-graph" ([`git@03b4152:write-or-die.h#L34-L36`](https://github.com/git/git/blob/03b4152/write-or-die.h#L34-L36), [`git@03b4152:environment.c#L51-L51`](https://github.com/git/git/blob/03b4152/environment.c#L51-L51)); yet feeding the string the documentation gives to the parse function gives "remove the negated items from the default, then union in the affirmed items" ([`git@03b4152:environment.c#L265-L318`](https://github.com/git/git/blob/03b4152/environment.c#L265-L318)), so the loose objects and refs in `committed` are both added back, giving five items rather than three.

The above is derived step by step from this version's bit operations (reviewed on 2026-11-29), without compiling or running it to verify, and without checking whether upstream is aware of it or has fixed it. It shows once more that invisible guarantees such as durability should be judged by the code and the tests, and it would be best to have a test that asserts the final bitmap of the default configuration (similar to the lesson about cascading defaults in [[evolution-and-deprecation]]).

## Reusable conclusions

- **Split the durability requirement per component by "what happens if it is lost"**, and offer semantic levels ("commits not lost", "staging not lost either", "everything").
- **Configure "which ones to flush" and "how to flush" separately**, the latter choosing the most suitable primitive per platform.
- **Batched flushing: many lightweight writebacks + one hardware barrier + rename to make visible**; use a temporary area to separate the two moments "on disk" and "visible".
- **Write order: first make the referenced data durable, then atomically update the pointer**.
- **The default is an explicit trade-off** and must be written into the documentation; deployments with high durability requirements must raise it explicitly.
- **Tests may turn off fsync, but there must be dedicated tests covering the durability path**.

**When not to copy this**:

- Systems such as ledgers and transactions where "confirmed means it must not be lost" should not adopt Git's default level; they should enable all relevant components and return success to the user only after the application layer confirms "durability is complete".
- The batch trick that relies on page-cache writeback semantics is unreliable on network filesystems or storage with unknown behavior; such environments should use the transaction or replication mechanisms the storage itself provides.
- When the data itself can be rebuilt (caches, derived indexes), there is no need to pay the fsync cost for it.

## Comparison with AOSA

- V2-006-061: AOSA credits SHA with preventing corruption, but a hash can only detect corruption, not prevent data loss caused by a crash. This chapter adds the layer of "is it really still there after being written".
- The `core.fsync` component configuration and batch mode did not exist when AOSA was written.

## Related chapters

- [[git-inspired-architecture]]: durability is the write discipline of the L0 content layer and the L2 pointer layer; the corresponding pattern chapter is [[pattern-immutable-core-mutable-pointers]].
- [[object-model]]: the write flow of loose objects.
- [[refs-and-index]]: lockfiles and atomic rename.
- [[transport-protocol]]: the same temporary object directory is used for push isolation.
- [[auditability-checklist]]: durability is a precondition for "preserving evidence".
- [[test-harness]]: the switch that turns off fsync in tests.
