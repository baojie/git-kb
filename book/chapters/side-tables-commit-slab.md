---
id: side-tables-commit-slab
type: storage
topic: MEM
genes: [GIT-MEM-001]
label: "Objects in memory: unique instances, side tables, and shared flag bits"
description: "Git keeps exactly one struct instance in memory per object ID, takes the first bytes of the object ID directly as the hash value, and moves a hit to the first probe position; the extra data various algorithms need is not stuffed into the struct but put into side tables (commit-slab) subscripted by commit sequence number and allocated in chunks; a few boolean states live in the object's shared flag bits, with an allocation table in a header recording which file uses which bits; and objects are allocated in batches by a per-type block allocator."
---
Previous pages focused on disk formats and protocols. This chapter looks at how objects are represented inside a Git process, because several lessons here apply to any system with "massive numbers of small records plus many algorithms": graph algorithms walking millions of commits (see [[dag-and-merge]], [[commit-graph-reachability]]) need to attach temporary data to each commit: indegree, weight, author date, Bloom filter, blame suspects... If every algorithm added fields to `struct commit`, the struct would balloon to hundreds of bytes per commit, and most fields would be unused most of the time. Git's approach: **the struct keeps only the minimal core every algorithm needs; each algorithm's own data goes in a "side table" subscripted by object sequence number; the very few boolean states share one set of flag bits, with documentation recording who owns each bit**.

## The problem it solves

- If the same object ID has several struct copies in memory, the state (whether parsed, flag bits) becomes inconsistent.
- Lookup among millions of objects must be fast, so the hash table itself must not be expensive.
- Different algorithms need to attach different data to commits, but each commit should not pay memory for all algorithms.
- Many algorithms need only a few boolean marks ("visited", "came from the left side"), and building a separate table for each is too wasteful.
- The generic `malloc` is slow and wasteful for large numbers of small objects of the same size.

## Code map

- Unique instance: `lookup_object` looks up by ID in the object pool's hash table; `create_object` creates and inserts, growing when the load exceeds one half ([`git@03b4152:object.c#L92-L118`](https://github.com/git/git/blob/03b4152/object.c#L92-L118), [`git@03b4152:object.c#L148-L163`](https://github.com/git/git/blob/03b4152/object.c#L148-L163)).
- The hash value is just the first bytes of the ID: `oidhash` directly takes one `unsigned int` at the start of the object ID ([`git@03b4152:hash.h#L488-L497`](https://github.com/git/git/blob/03b4152/hash.h#L488-L497)), and `hash_obj` takes it modulo the table size ([`git@03b4152:object.c#L66-L69`](https://github.com/git/git/blob/03b4152/object.c#L66-L69)); after a hit the object is moved to the first probe position ([`git@03b4152:object.c#L108-L116`](https://github.com/git/git/blob/03b4152/object.c#L108-L116)).
- Object pool: `struct parsed_object_pool` holds the object hash table, the per-type allocator state, and the grafts and shallow information ([`git@03b4152:object.h#L9-L30`](https://github.com/git/git/blob/03b4152/object.h#L9-L30)).
- Block allocator: allocates same-size objects in batches per type, avoiding the metadata and alignment waste of the generic `malloc` ([`git@03b4152:alloc.c#L1-L28`](https://github.com/git/git/blob/03b4152/alloc.c#L1-L28)); each new commit gets a globally increasing sequence number ([`git@03b4152:alloc.c#L107-L122`](https://github.com/git/git/blob/03b4152/alloc.c#L107-L122)).
- Side tables: `define_commit_slab(name, type)` generates a set of `_at`, `_peek`, `init`, `clear` functions ([`git@03b4152:commit-slab.h#L1-L66`](https://github.com/git/git/blob/03b4152/commit-slab.h#L1-L66)); in implementation it chunks by commit sequence number, about 512 KiB per chunk, allocating a chunk only when it is used ([`git@03b4152:commit-slab-impl.h#L1-L80`](https://github.com/git/git/blob/03b4152/commit-slab-impl.h#L1-L80), [`git@03b4152:commit-slab-decl.h#L5-L7`](https://github.com/git/git/blob/03b4152/commit-slab-decl.h#L5-L7)). Usages: author date and indegree ([`git@03b4152:commit.c#L855-L857`](https://github.com/git/git/blob/03b4152/commit.c#L855-L857)), commit message buffer ([`git@03b4152:commit.c#L350-L354`](https://github.com/git/git/blob/03b4152/commit.c#L350-L354)), commit-graph data ([`git@03b4152:commit-graph.c#L72-L107`](https://github.com/git/git/blob/03b4152/commit-graph.c#L72-L107)), Bloom filter ([`git@03b4152:bloom.c#L16-L16`](https://github.com/git/git/blob/03b4152/bloom.c#L16-L16)), blame suspects ([`git@03b4152:blame.c#L27-L27`](https://github.com/git/git/blob/03b4152/blame.c#L27-L27)).
- Shared flag bits and the allocation table: `struct object` has 29 flag bits ([`git@03b4152:object.h#L156-L164`](https://github.com/git/git/blob/03b4152/object.h#L156-L164)), and the header maintains a table listing which source file occupies which bits ([`git@03b4152:object.h#L64-L90`](https://github.com/git/git/blob/03b4152/object.h#L64-L90)).

## Key design decisions

### 1. Each object ID has exactly one instance in memory

**Approach**: Every "get the object struct by ID" operation goes through the object pool: `lookup_object` checks the hash table, and when it misses the caller creates and inserts through `create_object`, growing the table to the next power of two once the load exceeds one half ([`git@03b4152:object.c#L92-L118`](https://github.com/git/git/blob/03b4152/object.c#L92-L118), [`git@03b4152:object.c#L148-L163`](https://github.com/git/git/blob/03b4152/object.c#L148-L163)).

**Why**: One ID corresponds to one instance, so pointer equality means ID equality and comparing objects needs only pointer comparison; the state on an object (whether parsed, flag bits, side-table sequence number) exists in one copy, so two copies never mark themselves differently. This matters especially in graph traversal: "has this commit been visited" must be consistent for every path that reaches it.

**Cost**: Once created, an object stays in the pool until the process ends (or an explicit release), so in a long-running process memory only grows; the object pool is process-level state and one of the reasons Git is hard to turn into a library and hard to multithread (see [[plumbing-porcelain]], [[parallelism-model]]).

### 2. Hash the ID bytes directly, and move a hit to the first probe position

**Approach**: `oidhash` does no computation at all and takes the first 4 bytes of the object ID as the hash value ([`git@03b4152:hash.h#L488-L497`](https://github.com/git/git/blob/03b4152/hash.h#L488-L497)), and `hash_obj` takes the low bits modulo the table size ([`git@03b4152:object.c#L66-L69`](https://github.com/git/git/blob/03b4152/object.c#L66-L69)). Collisions are resolved by linear probing; if the object is finally found at a position other than its first probe position, it is swapped with the object there, so the next lookup of the same object hits in one step ([`git@03b4152:object.c#L108-L116`](https://github.com/git/git/blob/03b4152/object.c#L108-L116)).

**Why**: An object ID is itself a cryptographic hash and already uniformly distributed, so hashing it again is waste. "Move forward on hit" exploits locality of access: in graph traversal the same commit is looked up repeatedly, and moving it to the first probe position reduces the number of probes on later lookups.

**Cost**: This relies on IDs really being uniformly random; if someone deliberately constructs many objects with the same prefix, the hash table degrades (this is a risk inferred from the implementation; this chapter does not assess how far it can actually be exploited). The move operation changes the order inside the table, so you cannot look up while iterating the hash table.

### 3. Put an algorithm's extra data in a side table, not the struct

**Approach**: `struct commit` keeps only what everyone needs: the object header, date, parent list, root tree, and a sequence number `index` ([`git@03b4152:commit.h#L27-L39`](https://github.com/git/git/blob/03b4152/commit.h#L27-L39)). Each time a commit is created, it takes an increasing sequence number from a global counter ([`git@03b4152:alloc.c#L107-L122`](https://github.com/git/git/blob/03b4152/alloc.c#L107-L122)). A module that needs to attach data to commits declares a side table with `define_commit_slab(name, type)`; the macro generates functions to "get (allocating if necessary)", "peek without allocating", "init" and "clear" ([`git@03b4152:commit-slab.h#L1-L66`](https://github.com/git/git/blob/03b4152/commit-slab.h#L1-L66)). A side table is divided by commit sequence number into fixed-size chunks (about 512 KiB), and accessing a commit allocates only the chunk it falls in ([`git@03b4152:commit-slab-impl.h#L1-L80`](https://github.com/git/git/blob/03b4152/commit-slab-impl.h#L1-L80), [`git@03b4152:commit-slab-decl.h#L5-L7`](https://github.com/git/git/blob/03b4152/commit-slab-decl.h#L5-L7)). The source has more than a dozen such side tables: indegree and author date for topological sorting ([`git@03b4152:commit.c#L855-L857`](https://github.com/git/git/blob/03b4152/commit.c#L855-L857)), the commit message buffer ([`git@03b4152:commit.c#L350-L354`](https://github.com/git/git/blob/03b4152/commit.c#L350-L354)), commit-graph position and generation number ([`git@03b4152:commit-graph.c#L72-L107`](https://github.com/git/git/blob/03b4152/commit-graph.c#L72-L107)), the Bloom filter ([`git@03b4152:bloom.c#L16-L16`](https://github.com/git/git/blob/03b4152/bloom.c#L16-L16)), and the blame suspects ([`git@03b4152:blame.c#L27-L27`](https://github.com/git/git/blob/03b4152/blame.c#L27-L27)).

**Why**: The lifetime of extra data follows the algorithm, not the object: when topological sorting ends, the indegree table can be freed wholesale; the struct, however, lives as long as the object. Side tables let each algorithm pay memory only for the commits it uses and only while it runs. Subscripting by sequence number makes access O(1), far faster than another hash lookup by ID; chunked allocation avoids allocating a big array for all commits at once. Even the commit message itself lives in a side table, which means a traversal that only reads topology (for example the commits loaded by commit-graph) need not occupy message memory at all.

**Cost**: Sequence numbers are process-global; a comment says explicitly that side tables are "not maintained per repository", so opening several repositories in one process shares the sequence numbers ([`git@03b4152:alloc.c#L107-L111`](https://github.com/git/git/blob/03b4152/alloc.c#L107-L111)). A side table has no automatic lifetime link to the object, so forgetting to `clear` leaks it; macro-generated code is also unintuitive to debug.

### 4. A few boolean states share flag bits, tracked by an allocation table

**Approach**: `struct object` has 29 flag bits ([`git@03b4152:object.h#L156-L164`](https://github.com/git/git/blob/03b4152/object.h#L156-L164)). At the top of the header there is an "object flag allocation" table that shows, one file per line, which bits each module occupies: `revision.h` uses 0 to 10, 15, and 23 to 28; `commit-reach.c` uses 16 to 20; `bloom.c` uses 21 to 22; and so on ([`git@03b4152:object.h#L64-L90`](https://github.com/git/git/blob/03b4152/object.h#L64-L90)). The `PARENT1`, `PARENT2`, `STALE` and `RESULT` in [[dag-and-merge]] are exactly the bits occupied by `commit-reach.c`.

**Why**: States like "visited" and "came from which side" occur extremely often in graph traversal; keeping them in the object itself is the fastest access and uses only a few bits. The risk of shared flag bits is that two modules misuse the same bit; writing the allocation as a table everyone can see means a conflict is caught at code review. The table also shows which modules can run at the same time (their bits do not overlap) and which cannot.

**Cost**: This is a manually maintained table with no compiler check; there are only 29 bits, so it gets harder and harder for new algorithms to find a free one; and they must be cleaned up when done (`clear_commit_marks`), or the next algorithm sees dirty state (see [[dag-and-merge]]).

### 5. Allocate many small objects of the same type with a block allocator

**Approach**: The comment at the top of `alloc.c` explains: the standard `malloc` wastes too much space on these objects, both because it maintains its own allocation metadata and because it does not know the objects' alignment needs and allocates for the maximum alignment; so each object type (blob, tree, commit, tag) has its own allocation state and allocates a large block at a time ([`git@03b4152:alloc.c#L1-L28`](https://github.com/git/git/blob/03b4152/alloc.c#L1-L28)). The object pool stores the allocator state for each type separately ([`git@03b4152:object.h#L9-L30`](https://github.com/git/git/blob/03b4152/object.h#L9-L30)).

**Why**: Saving a dozen bytes of allocation overhead per object across a million small objects is tens of MB of memory; batch allocation also makes objects more compact in memory, so cache hits are better during traversal.

**Cost**: Objects in a block allocator cannot be freed individually, only the whole pool together; a comment in the object pool also says "TODO: move the allocators to mem-pool", showing that it coexists with the later generic memory pool and has not been unified.

## Reusable conclusions

- **One instance per ID** (interning): pointer comparison is ID comparison, and state exists in one copy.
- **When the key is itself a uniform hash, use the key's bytes directly as the hash value**; tables that are read often can use "move forward on hit" to exploit locality.
- **Keep the core struct minimal and put an algorithm's extra data in a side table subscripted by object sequence number**; side tables allocate lazily by chunk and are released with the algorithm.
- **A few shared flag bits need an allocation table** naming the bits each module occupies, to make conflicts easy to review.
- **Use a per-type block allocator for masses of same-size small objects**.

**When not to copy this**:

- When the number of objects is small (a few thousand), adding fields to the struct directly is simpler, and side tables plus a flag allocation table are over-engineering.
- In a long-running service with multiple threads or multiple repositories, global sequence numbers, a global object pool and shared flag bits all become obstacles to concurrency and isolation; put this state in an explicitly passed context object.
- When the key is not a uniform hash (for example auto-increment IDs, usernames), you cannot use the key's bytes directly as the hash value.

## Comparison with AOSA

- V2-006-057, V2-006-059: AOSA introduces objects identified by SHA. This chapter discusses how these IDs are represented in process memory: one instance per ID, and a hash table that uses the ID's bytes directly.
- AOSA does not discuss the in-memory representation; commit-slab, the flag allocation table and so on are engineering details of the source, and the time of their evolution cannot be verified from this dossier's shallow clone.

## Related chapters

- [[git-inspired-architecture]]: the in-process representation is the "disposable, rebuildable" principle of the L3 derived layer reflected in memory; the corresponding pattern chapter is [[pattern-derived-indexes]].
- [[dag-and-merge]]: how shared flag bits are used in merge base computation.
- [[commit-graph-reachability]]: the side table for commit-graph data.
- [[parallelism-model]]: the conflict between the global object pool and multithreading.
- [[c-api-hygiene]]: memory allocation macros and overflow checks.
