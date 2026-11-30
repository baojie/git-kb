---
id: parallelism-model
type: scale
topic: CONC
genes: [GIT-CONC-002]
label: "Parallelism Model: Processes First, Threads Only in Hot Spots"
description: "Git's core code is full of global state, so its parallelism is mainly process-based: a general parallel process pool runs batch work such as hooks and submodules and keeps the output from interleaving; parallel checkout hands file writing to `checkout--worker` child processes over pkt-line, with eligibility rules and an enablement threshold; threads are used only in a few hot spots, for example pack-objects delta search uses work stealing split at name boundaries, and object reads take one recursive big lock that is released only during zlib decompression."
---
[[plumbing-porcelain]] and [[dag-and-merge]] both note that Git's core code relies heavily on global state and process-level bit flags, and on error it calls `die()` directly. A codebase like that is hard to multithread on a large scale. Git's choice is **to make the process the main unit of parallelism**: each child process has its own global state and they do not interfere with one another; processes communicate over the existing pkt-line protocol or over pipes. Threads are used only in a few hot spots that are "CPU-intensive with controllable state", and with the simplest synchronization primitives (one big lock, condition variables) plus a "temporary unlock" aimed at the hot spot. This is a concurrency strategy tailored to a "legacy single-threaded core", and it applies to many old systems.

## The problem it solves

- Much work is naturally parallel: running one fetch for each of dozens of submodules, several hooks for the same event, checking out tens of thousands of files, finding deltas for millions of objects.
- The core library is not thread-safe: object caches, flags, and error handling are all global.
- If the output of parallel tasks is written straight to the terminal, it interleaves into an unreadable mess.
- Load is uneven across threads: some shards finish quickly, others slowly, and the total time is set by the slowest one.
- Parallelism itself has overhead; parallelizing small tasks can be slower.

## Code map

- Parallel process pool: the contract of `run_processes_parallel`, including non-interleaved output and the `ungroup` exception ([`git@03b4152:run-command.h#L522-L543`](https://github.com/git/git/blob/03b4152/run-command.h#L522-L543)); the implementation of output ownership: one child's output is forwarded live, the rest is buffered and emitted in order when it ends ([`git@03b4152:run-command.c#L1798-L1870`](https://github.com/git/git/blob/03b4152/run-command.c#L1798-L1870)); hooks run through it, serial by default (see [[hooks]]).
- Parallel checkout: 1 worker by default (that is, no parallelism); not enabled when there are fewer than 100 files; tests can force it on with an environment variable ([`git@03b4152:parallel-checkout.c#L41-L67`](https://github.com/git/git/blob/03b4152/parallel-checkout.c#L41-L67)); eligibility rules: only regular files are parallelized, not symlinks, files that need an external filter, or files that need a long-running filter process ([`git@03b4152:parallel-checkout.c#L86-L152`](https://github.com/git/git/blob/03b4152/parallel-checkout.c#L86-L152)); the worker is a `git checkout--worker` child process, and tasks are dispatched in batches ([`git@03b4152:parallel-checkout.c#L460-L500`](https://github.com/git/git/blob/03b4152/parallel-checkout.c#L460-L500)).
- Packing threads and work stealing: the design note ([`git@03b4152:builtin/pack-objects.c#L3134-L3148`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L3134-L3148)); an idle thread takes half of the remaining work from the thread that has the most left, and the split point is aligned to a boundary between "objects with the same name" ([`git@03b4152:builtin/pack-objects.c#L3280-L3330`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L3280-L3330)).
- Object read lock: when enabled, it allows multiple threads to read objects concurrently; the lock is a recursive mutex ([`git@03b4152:odb.h#L504-L529`](https://github.com/git/git/blob/03b4152/odb.h#L504-L529), [`git@03b4152:odb.c#L519-L538`](https://github.com/git/git/blob/03b4152/odb.c#L519-L538)); during decompression the lock is temporarily released so that zlib can run in parallel ([`git@03b4152:packfile.c#L918-L936`](https://github.com/git/git/blob/03b4152/packfile.c#L918-L936)).

## Key design decisions

### 1. The process is the default unit of parallelism

**Approach**: `run_processes_parallel` runs N child processes at once and, whenever a slot is free, calls `get_next_task` to take the next task ([`git@03b4152:run-command.h#L522-L543`](https://github.com/git/git/blob/03b4152/run-command.h#L522-L543)). Hooks and batch submodule operations all run through it, and the degree of parallelism is set by configuration (for hooks, `hook.jobs`, see [[hooks]]). Parallel checkout also chose processes: it starts several `git checkout--worker` child processes and sends them the list of files to write in batches ([`git@03b4152:parallel-checkout.c#L460-L500`](https://github.com/git/git/blob/03b4152/parallel-checkout.c#L460-L500)).

**Why**: A child process isolates global state for free: each worker has its own object cache and its own flags, and a crash or `die()` affects only itself. Processes communicate using the existing pkt-line frame format (see [[transport-protocol]]), so there is no need to design a thread-safe shared data structure. For a codebase written on the assumption of a single thread, this is the lowest-risk path to parallelism.

**Cost**: Process startup and communication cost far more than threads; every worker must reopen the pack and rebuild its caches. So parallel checkout uses only 1 worker by default (that is, off), and only becomes worth enabling once the file count reaches the threshold (100 by default) ([`git@03b4152:parallel-checkout.c#L41-L67`](https://github.com/git/git/blob/03b4152/parallel-checkout.c#L41-L67)).

### 2. Output of parallel tasks: one live, the rest buffered

**Approach**: In the default mode, each child's stdout is redirected to stderr and captured by the parent into its own buffer. At any moment only one child is the "output owner", and its output is written to the terminal live; the other children's output is buffered first. When the owner ends, its remaining output is written first, then the buffered output of other children that have already ended is written out at once, and then the next child that is still running is chosen by rotation as the new owner ([`git@03b4152:run-command.c#L1798-L1870`](https://github.com/git/git/blob/03b4152/run-command.c#L1798-L1870)). The source leaves a NEEDSWORK: for now the choice is by rotation, but later it could pick by output volume or run time. A caller that does not need this protection can set `ungroup` and take responsibility for its own output ([`git@03b4152:run-command.h#L522-L543`](https://github.com/git/git/blob/03b4152/run-command.h#L522-L543)).

**Why**: Users want to see progress (output cannot all be buffered until the end) but cannot accept interleaved output. "One live, the rest queued" satisfies both: there is always one task scrolling in real time on the terminal, and each task's output is one complete, contiguous stretch.

**Cost**: A buffered task is not shown until its turn comes or it ends, so a long-running task looks stuck; the buffers use memory in proportion to the output volume.

### 3. Whether something can run in parallel is decided by explicit eligibility rules

**Approach**: Parallel checkout accepts only regular files. Symlinks are not parallelized, because on a path conflict they "may racily replace the leading directory of other entries"; submodules are checked out by their own child process. Entries that need an external single-file filter are not parallelized, and the comment says "we cannot assume that all filters are safe to run concurrently in multiple processes"; entries that need a long-running filter process are not parallelized either, because such filters may respond late and there should be only one instance ([`git@03b4152:parallel-checkout.c#L86-L152`](https://github.com/git/git/blob/03b4152/parallel-checkout.c#L86-L152)). Entries that do not qualify go back to the sequential path.

**Why**: The most common mistake in parallelization is to treat "most cases can be parallel" as "all can be parallel". Write out the reason each non-parallel case cannot be parallelized (safety, unknown concurrency semantics of external programs, conflict with the delayed queue), and let ineligible entries fall back to the sequential path automatically, so correctness does not depend on the parallel path covering every case.

**Cost**: Repositories that use filters (large-file schemes such as LFS) get almost none of the benefit of parallel checkout.

### 4. Threads enter only hot spots: work stealing aligned to data boundaries

**Approach**: pack-objects' delta search is the most typical CPU hot spot (see [[packfile-and-delta]]). The object list is first cut into several segments and handed to the threads. The main thread waits on the condition "some thread is idle", then takes the second half of the remaining work from the thread that has the most left and gives it to the idle thread; splitting is worth it only when the remainder is more than 2 window sizes. The split point is moved forward to avoid objects with the "same path-name hash", so that different versions of the same file stay in the same segment; if no such boundary can be found, the segment is simply halved ([`git@03b4152:builtin/pack-objects.c#L3134-L3148`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L3134-L3148), [`git@03b4152:builtin/pack-objects.c#L3280-L3330`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L3280-L3330)).

**Why**: A static even split leaves load unbalanced because segments differ in difficulty; work stealing lets a fast thread help a slow one. The split point is aligned to a same-name boundary because delta search depends on "similar objects being in the same window": cutting through objects with the same name lowers delta quality. This is a concrete example of "a parallel split must respect the algorithm's locality".

**Cost**: Stealing needs coordination from the main thread and locking; objects at the window boundary cannot see each other across threads, so the delta quality of parallel packing is slightly below single-threaded packing (this is an inference from the structure of the algorithm; confirming it would require packing the same repository once single-threaded and once multi-threaded and comparing the output sizes, which this book did not measure).

### 5. Shared state uses one big lock, released only at the hot spot

**Approach**: A command that needs multiple threads to read objects (for example `grep`) calls `enable_obj_read_lock()`; after that, every entry point that reads an object must first take a recursive mutex ([`git@03b4152:odb.h#L504-L529`](https://github.com/git/git/blob/03b4152/odb.h#L504-L529), [`git@03b4152:odb.c#L519-L538`](https://github.com/git/git/blob/03b4152/odb.c#L519-L538)). When decompressing an object inside a pack, the code temporarily releases the lock before calling zlib and takes it back afterwards, and the comment argues point by point why this is safe: the pack window to be read during decompression is kept alive by the reference count `inuse_cnt`, and other threads will not reclaim it before the count reaches zero ([`git@03b4152:packfile.c#L918-L936`](https://github.com/git/git/blob/03b4152/packfile.c#L918-L936)).

**Why**: Turning the whole object read path into fine-grained locking would be too much work and risk. One big lock guarantees correctness; and most of the CPU time in reading an object goes to zlib decompression, so releasing the lock only for that stretch captures most of the parallel gain. The header comment also admits it plainly: when an object read function is called inside a region protected by the lock, decompression will not run in parallel and performance is lost.

**Cost**: How long the lock is held depends on the caller's discipline; a recursive lock hides reentrancy problems, and any new "read an object while holding the lock" silently degrades to serial.

## Reusable conclusions

- **When the core library has a lot of global state, parallelize with processes rather than threads first**: each worker isolates its state and communicates over an existing frame protocol.
- **Use "one live, the rest buffered" for the output of parallel tasks**, so it stays readable without losing the sense of progress.
- **Write explicit eligibility rules for the parallel path**, and let ineligible work fall back to the sequential path automatically.
- **Use threads only on CPU hot spots**; balance load with work stealing, and align the split point to the algorithm's locality boundary.
- **First put a big lock on shared state to guarantee correctness, then release it in the hottest stretch (such as decompression)**, and write "why releasing the lock here is safe" into the comment.
- **Parallelism needs an enablement threshold**: for small tasks the overhead of parallelism exceeds the gain.

**When not to copy this**:

- A new system does not have to carry this burden: if the core is written from the start as a library with no global state and reentrant, thread-level parallelism is usually more efficient than a process pool.
- When tasks need to share a lot of intermediate data frequently, process isolation brings expensive serialization and copying; use threads plus explicit shared data structures instead.
- For latency-sensitive interactive operations, process startup cost may exceed the parallel gain; Git itself leaves parallel checkout off by default.

**For ledger systems**: Parallelism should be used for reading and computing (verification, rebuilding derived indexes, reports), while the write path keeps a single writer and an explicit order. This agrees with this chapter's "processes first, threads only in hot spots, results merged in a deterministic order". The output of any parallel step must be identical to serial execution, otherwise the same batch of data processed twice would produce two different ledgers; this needs test coverage (see [[test-harness]]). Background maintenance tasks must be mutually exclusive with posting entries or independent of them (see [[background-maintenance-scheduling]]).

## Comparison with AOSA

- V2-006-037, V2-006-039: AOSA describes Git's Unix-toolkit design and how `die()` makes it hard to embed as a library. This chapter shows how the same limitation shaped Git's parallelism strategy: since the core is not reentrant, it parallelizes with processes.
- Parallel checkout, parallel hooks, and the object read lock were all added after AOSA was written.

## Related chapters

- [[git-inspired-architecture]]: the parallelism model is the performance instrument of the L3 derived layer and of workspace operations; the matching pattern chapter is [[pattern-derived-indexes]].
- [[plumbing-porcelain]]: where `die()` and global state come from.
- [[packfile-and-delta]]: the delta search window and name-hash ordering.
- [[index-and-worktree]]: where parallel checkout sits in the checkout flow.
- [[hooks]]: the parallel configuration of hooks and their serial default.
- [[content-filters-streaming]]: why files with filters cannot be checked out in parallel.
- [[background-maintenance-scheduling]]: background maintenance that detaches from the terminal after a foreground command.

## See also in other codebases

- [ZeroMQ: Lock-Free Queue and Yqueue](https://zeromq.memify.wiki/#/wiki/lock-free-queue-and-yqueue) — ZeroMQ gets parallelism from lock-free queues between threads instead of Git's process-per-task model.
- [ZeroMQ: Context and Thread Safety](https://zeromq.memify.wiki/#/wiki/context-and-thread-safety) — the rules that make those queues safe across threads, contrasted with Git's process isolation.

