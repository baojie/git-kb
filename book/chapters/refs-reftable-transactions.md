---
id: refs-reftable-transactions
type: storage
topic: TXN
genes: [GIT-CONC-001]
label: "reftable: ref transactions on an immutable stack of tables"
description: "Loose files plus packed-refs are both slow and hard to update atomically with hundreds of thousands of refs; reftable stores refs and reflogs in sorted immutable binary tables, with the table-name list tables.list as the only mutable point, a transaction as writing one new table plus atomically changing the list, deletion as a tombstone, background compaction by geometric progression, essentially an LSM tree customized for refs."
---
[[refs-and-index]] introduced the `files` backend for refs: one file per ref, plus a `packed-refs` aggregate file. It is simple and transparent, but in a large repository it has three hard drawbacks: looking up a single ref requires a linear scan of `packed-refs`; an atomic push that changes two refs must rewrite the whole `packed-refs`; and a huge number of small files exhausts inodes. reftable is Git's second answer: **all tables are immutable, and the only mutable thing is one list file naming the current tables**. A write is appending a new small table and atomically changing the list; reading merges by "a newer table overrides an older one"; when tables pile up, they are compacted into bigger ones by geometric progression. Anyone familiar with storage engines will recognize this as the structure of an LSM tree, only customized for refs and reflogs.

## The problem it solves

The design document gives concrete numbers: the Android repository has 866,000 refs, the `packed-refs` file is 62 MB, and looking up a single ref requires a linear scan; an atomic push that changes only 2 refs must also read and write 62 MB; each loose ref occupies one file plus one reflog file, and many repositories on the same filesystem exhaust inodes ([`git@03b4152:Documentation/technical/reftable.adoc#L10-L25`](https://github.com/git/git/blob/03b4152/Documentation/technical/reftable.adoc#L10-L25)).

The goals are written as six items: near-constant-time lookup of a single ref with a cold cache; near-constant-time determination of whether an object is pointed at by any ref; efficient enumeration of a namespace; the cost of an atomic push proportional only to the size of the update; storing the reflog together with the refs for small transactions; and keeping base refs and the history log in separate places ([`git@03b4152:Documentation/technical/reftable.adoc#L28-L37`](https://github.com/git/git/blob/03b4152/Documentation/technical/reftable.adoc#L28-L37)).

## Code map

- Design document: motivation, goals, the read protocol, and the seven steps of an update transaction ([`git@03b4152:Documentation/technical/reftable.adoc#L10-L37`](https://github.com/git/git/blob/03b4152/Documentation/technical/reftable.adoc#L10-L37), [`git@03b4152:Documentation/technical/reftable.adoc#L921-L946`](https://github.com/git/git/blob/03b4152/Documentation/technical/reftable.adoc#L921-L946)).
- Record format: a ref record carries the logical timestamp `update_index`, and in the value type `0` is a tombstone that "hides a record of the same name in an older table" ([`git@03b4152:reftable/reftable-record.h#L22-L45`](https://github.com/git/git/blob/03b4152/reftable/reftable-record.h#L22-L45)).
- Stack and transactions: `reftable_addition` takes the `tables.list` lock and checks whether the stack is stale ([`git@03b4152:reftable/stack.c#L677-L719`](https://github.com/git/git/blob/03b4152/reftable/stack.c#L677-L719)); on commit it writes the new list, `fsync`s, atomically replaces it, and then triggers automatic compaction ([`git@03b4152:reftable/stack.c#L775-L840`](https://github.com/git/git/blob/03b4152/reftable/stack.c#L775-L840)).
- Race analysis of cache invalidation: why the file descriptor of `tables.list` must be held all along ([`git@03b4152:reftable/stack.c#L451-L490`](https://github.com/git/git/blob/03b4152/reftable/stack.c#L451-L490)).
- Merged reads: a priority queue over multiple tables, taking only the newest table's record for the same key, with tombstones filtered out ([`git@03b4152:reftable/merged.c#L90-L176`](https://github.com/git/git/blob/03b4152/reftable/merged.c#L90-L176)).
- Compaction policy: finding the segment of tables to merge by geometric progression ([`git@03b4152:reftable/stack.c#L1550-L1624`](https://github.com/git/git/blob/03b4152/reftable/stack.c#L1550-L1624)).
- Interfacing with the ref layer: the backend checks each old value one by one in the prepare phase ([`git@03b4152:refs/reftable-backend.c#L1247-L1292`](https://github.com/git/git/blob/03b4152/refs/reftable-backend.c#L1247-L1292)), and in the finish phase writes one table per involved stack and commits ([`git@03b4152:refs/reftable-backend.c#L1666-L1697`](https://github.com/git/git/blob/03b4152/refs/reftable-backend.c#L1666-L1697)); the backend's function-table registration is at [`git@03b4152:refs/refs-internal.h#L603-L605`](https://github.com/git/git/blob/03b4152/refs/refs-internal.h#L603-L605).

## Key design decisions

### 1. Tables are immutable, and the only mutable point is the table list

**Approach**: An update takes seven steps: lock `tables.list.lock`; read the current list; take the newest table's `max_update_index + 1` as this transaction's `update_index`; write the refs and logs into a temporary table; rename the temporary table to its formal name with an index number; write the old list plus the new table name into the lockfile; finally rename the lockfile to `tables.list` ([`git@03b4152:Documentation/technical/reftable.adoc#L921-L946`](https://github.com/git/git/blob/03b4152/Documentation/technical/reftable.adoc#L921-L946)). In the code, `reftable_addition_commit` writes the existing table names and the new table name line by line, `fsync`s, and then commits the lockfile ([`git@03b4152:reftable/stack.c#L775-L816`](https://github.com/git/git/blob/03b4152/reftable/stack.c#L775-L816)). The reader's protocol is: read the list, open every file in the list, and if any file has disappeared, re-read the list from the beginning ([`git@03b4152:Documentation/technical/reftable.adoc#L921-L924`](https://github.com/git/git/blob/03b4152/Documentation/technical/reftable.adoc#L921-L924)).

**Why**: This applies [[pattern-immutable-core-mutable-pointers]] inside the storage engine: tables are the immutable facts, and the list is the only pointer. However many refs a transaction changes, the mutable part is a single list replacement, atomicity is guaranteed by `rename`, and the cost is proportional only to the size of this update. All log entries of the same transaction use the same `update_index`, so they can be correlated afterwards ([`git@03b4152:Documentation/technical/reftable.adoc#L941-L946`](https://github.com/git/git/blob/03b4152/Documentation/technical/reftable.adoc#L941-L946)).

**Cost**: All writers contend for the same list lock, so write concurrency is 1. A reader that encounters "a table in the list has been compacted away" must retry, and in the worst case must read several times.

### 2. Deletion is a tombstone, and reading is a multi-way merge where "a newer table overrides an older one"

**Approach**: A ref record with value type `0` means deletion; its role is to hide a record of the same name in an older table during a merged read ([`git@03b4152:reftable/reftable-record.h#L22-L45`](https://github.com/git/git/blob/03b4152/reftable/reftable-record.h#L22-L45)). The merge iterator uses a priority queue to walk all tables at once, keeps only the first occurrence for the same key (from the newer table), and skips the rest; when needed it also filters out the tombstone itself ([`git@03b4152:reftable/merged.c#L90-L176`](https://github.com/git/git/blob/03b4152/reftable/merged.c#L90-L176)). The source comment also points out deliberately: if reftable is used on top of a global database whose replicas lag, compaction may produce a new table that contains old entries, and this loop must then be changed to "collect all records of the same key and take the newest" ([`git@03b4152:reftable/merged.c#L130-L137`](https://github.com/git/git/blob/03b4152/reftable/merged.c#L130-L137)).

**Why**: An immutable table cannot delete in place, and a tombstone is the standard way for an LSM structure to express deletion. The merge decides by "which table is newer" rather than "the timestamp in the record", which is simplest and fastest under single-machine sequential writes.

**Cost**: Tombstones take up space until compaction drops them together with the records they hide. The assumption "the newer the table, the more authoritative" does not hold in a distributed deployment, and the comment already names this boundary.

### 3. Geometric compaction keeps the number of tables logarithmic

**Approach**: After each commit, if automatic compaction is not disabled, `reftable_stack_auto_compact` is called; lock errors and stale errors caused by a concurrent writer compacting or the stack having been rewritten are treated as harmless and ignored ([`git@03b4152:reftable/stack.c#L828-L840`](https://github.com/git/git/blob/03b4152/reftable/stack.c#L828-L840)). `suggest_compaction_segment` requires the table sizes from old to new to form a geometric progression with ratio 2: starting from the newest table it searches back for the first position that violates "the previous one is at least twice the next one", then keeps accumulating sizes backward to determine the longest segment that needs merging ([`git@03b4152:reftable/stack.c#L1550-L1624`](https://github.com/git/git/blob/03b4152/reftable/stack.c#L1550-L1624)). The comment gives an example that needs no compaction: `64, 32, 16, 8, 4, 2, 1`.

**Why**: The geometric progression guarantees that the number of tables is logarithmic in the total size, so the number of tables to merge during a lookup is bounded; the number of times each record is rewritten over its lifetime is also logarithmic, so write amplification stays under control. This is the same idea as the geometric repack in [[gc-and-repack]].

**Cost**: Compaction happens synchronously on the writer's commit path, which occasionally slows a small update. Compaction competes with concurrent writers for the same batch of tables and can only rely on the optimistic policy of "if it fails, never mind, compact next time".

### 4. Reader cache invalidation must guard against inode reuse

**Approach**: A reader uses the stat information of `tables.list` to decide whether the stack has changed. The comment describes a concrete race: A caches the list's stat; B appends a new table (new inode, new size); B then compacts, and the size happens to return to the original value, and the filesystem also reuses the old inode number; when A re-checks, the inode, size, and timestamp are all unchanged, so it wrongly believes the cache is valid. The countermeasure is to hold the list's file descriptor all along, so that its inode number cannot be reused ([`git@03b4152:reftable/stack.c#L451-L490`](https://github.com/git/git/blob/03b4152/reftable/stack.c#L451-L490)).

**Why**: The stat cache is an optimization Git uses everywhere (see the racy determination in [[refs-and-index]]), and its correctness depends on "if the file changed, the stat must change". This premise is broken by inode reuse under the "replace the file" style.

**Cost**: Every reader holds one more file descriptor; on platforms with incomplete stat semantics it can only fall back to comparing file contents (as the beginning of the same comment explains).

### 5. The new backend still goes through the same ref transaction interface

**Approach**: The reftable backend checks the old value for each update in the prepare phase, with error messages identical to the `files` backend: "reference already exists" and "is at X but expected Y" ([`git@03b4152:refs/reftable-backend.c#L1247-L1292`](https://github.com/git/git/blob/03b4152/refs/reftable-backend.c#L1247-L1292)). In the finish phase it writes and commits one table per involved stack ([`git@03b4152:refs/reftable-backend.c#L1666-L1697`](https://github.com/git/git/blob/03b4152/refs/reftable-backend.c#L1666-L1697)). The upper-layer hooks and isolation-area checks are all done in the generic transaction layer, invisible to the backend (see [[hooks]]).

**Why**: The value of a replaceable backend is realized here: callers do not need to know whether refs live in files or in tables.

**Cost**: When a transaction involves multiple stacks at once (the main repository and the private refs of some worktree), atomicity across stacks is weaker than within one stack. The prepare phase takes one write lock for each involved stack and fails as a whole if it cannot ([`git@03b4152:refs/reftable-backend.c#L997-L1010`](https://github.com/git/git/blob/03b4152/refs/reftable-backend.c#L997-L1010)), so conflicts caused by other writers are blocked before commit; but the finish phase is "write the new table, commit" stack by stack in order, and if one stack fails midway it jumps straight to cleanup, without rolling back the stacks already committed ([`git@03b4152:refs/reftable-backend.c#L1666-L1697`](https://github.com/git/git/blob/03b4152/refs/reftable-backend.c#L1666-L1697)). In other words, a cross-stack transaction guards against concurrent conflicts but not against write failures during commit (verified against this version of the code on 2026-11-29, without fault-injection testing).

## Reusable conclusions

- **"Immutable segments + one mutable list" is the minimal LSM skeleton**: writes append a new segment and atomically swap the list; reads merge multiple ways with newer segments first; deletions use tombstones; compaction runs in the background. Any metadata store with "many keys, small updates, atomic batch writes required" can apply it directly.
- **Geometric compaction** uses one simple rule to keep the number of segments logarithmic, and is easier to implement than leveled compaction with a fixed number of levels.
- **Records of the same transaction share one logical timestamp**, so afterwards you can correlate "these changes happened together".
- **Stat-based cache invalidation must account for inode reuse**; holding a file descriptor or comparing contents are two countermeasures.

**When not to copy this**:

- In a small repository with only a few dozen refs (keys), loose files are simpler, readable, and directly debuggable, and reftable's complexity does not pay off.
- In scenarios with very high write concurrency, the single list lock becomes a bottleneck; partitioning or multiple lists is needed.
- In deployments with multiple replicas and replication lag between them, "a newer table overrides an older one" is no longer equivalent to "a newer value overrides an older one", and merging must use the logical timestamp in the record; the source comment already makes this clear.

**For ledger systems**: The structure of this chapter is almost a microcosm of ledger storage: appended blocks of records, records of the same transaction sharing one update sequence number, readers reading by snapshot, and small blocks merged into large ones in the background. What can be copied is the "transaction sequence number": within one storage stack it gives every state change a definite order, which is exactly the total order that the DAG does not provide and a ledger needs (see [[pattern-causal-history-dag]]). What needs supplementing is atomicity across multiple storage units: the cross-stack transaction here only guards against concurrent conflicts, not against write failures during commit, while a ledger needs true all-or-nothing.

## Comparison with AOSA

- V2-006-045, V2-006-046: AOSA lists the `refs` directory and configuration files under `.git`. After reftable appeared, "a ref is a file under refs/" no longer holds.
- At the time AOSA was written, reftable did not yet exist. This chapter's content comes entirely from the v2.56.1 source and `Documentation/technical/reftable.adoc`.

## Related chapters

- [[git-inspired-architecture]]: reftable is a storage backend of the L2 pointer layer; the corresponding pattern chapter is [[pattern-immutable-core-mutable-pointers]].
- [[refs-and-index]]: the `files` backend, the lockfile, and compare-and-swap.
- [[gc-and-repack]]: geometric compaction at the object layer.
- [[hooks]]: the ref transaction hook.
