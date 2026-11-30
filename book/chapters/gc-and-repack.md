---
id: gc-and-repack
type: storage
topic: STOR
genes: [GIT-STOR-001]
label: "gc, repack, and maintenance: reclaiming and reorganizing immutable storage"
description: "[[packfile-and-delta]] covers how a pack is built; this chapter covers when to build one, which ones, and how to delete safely: geometric repacking keeps the pack count logarithmic, promisor packs are grouped separately, unreachable objects go into a cruft pack with per-object timestamps kept in .mtimes, gc excludes itself with a pid file containing the hostname, and the whole body of work is split into a table of maintenance tasks that can be scheduled by policy."
---
Immutable storage only grows (see [[pattern-content-addressed-store]]), so there must be a background process responsible for two things: **reorganization** (merging many small packs into a few large ones so that lookup and transfer get faster) and **reclamation** (deleting objects that are unreachable from any reference and past the grace period). The simplest approach is to periodically "repack everything into one pack, then delete unreachable objects", but on a large repository that is both slow and dangerous. The v2.56.1 approach splits into four parts: geometric repacking merges only the packs that violate the ratio; unreachable objects go into a cruft pack with per-object timestamps; gc processes exclude each other with a pid file; and all background work is entries in one maintenance task table, run at different frequencies by policy.

## The problem it solves

- Every fetch and push adds a pack, the number of packs grows without bound, and looking up an object means checking the index of each pack.
- The cost of a full repack is proportional to repository size, and doing it fully every time is unacceptable on large repositories.
- Unreachable objects cannot be deleted immediately: there may be a push in progress that is about to reference one. But to keep a grace period, the "last used time" of each object must be remembered.
- Two gcs running at once delete files each other needs.
- Background tasks are varied (packing, writing commit-graph, expiring reflogs, cleaning worktrees, clearing the rerere cache), each with a different frequency and cost.

## Code map

- Automatic trigger thresholds: 6700 loose objects and 50 packs, plus the sampling estimate ([`git@03b4152:odb/source-files.c#L522-L546`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L522-L546), [`git@03b4152:odb/source-files.c#L307-L324`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L307-L324)).
- Geometric repacking: sort packs by object count, find the "heavy end" that already forms a geometric series, merge the rest, and if necessary keep absorbing small packs from the heavy end ([`git@03b4152:repack-geometry.c#L113-L189`](https://github.com/git/git/blob/03b4152/repack-geometry.c#L113-L189)); the weight is the pack's object count ([`git@03b4152:repack-geometry.c#L10-L15`](https://github.com/git/git/blob/03b4152/repack-geometry.c#L10-L15)); keep packs and cruft packs do not take part, and promisor packs form a separate group ([`git@03b4152:repack-geometry.c#L29-L111`](https://github.com/git/git/blob/03b4152/repack-geometry.c#L29-L111), [`git@03b4152:repack-geometry.c#L191-L197`](https://github.com/git/git/blob/03b4152/repack-geometry.c#L191-L197)).
- Cruft pack: background, steps and alternatives in the design document ([`git@03b4152:Documentation/gitformat-pack.adoc#L611-L700`](https://github.com/git/git/blob/03b4152/Documentation/gitformat-pack.adoc#L611-L700)); entry point to the `.mtimes` file format ([`git@03b4152:pack-mtimes.h#L1-L24`](https://github.com/git/git/blob/03b4152/pack-mtimes.h#L1-L24)).
- Default grace periods: `prune_expire` two weeks, worktrees three months ([`git@03b4152:builtin/gc.c#L135-L145`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L135-L145)).
- gc mutual exclusion: `gc.pid` holds "pid + hostname", and a valid lock within 12 hours makes a new gc exit ([`git@03b4152:builtin/gc.c#L419-L484`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L419-L484)).
- Maintenance task table and policies: the names of the ten tasks, their foreground/background functions and automatic conditions ([`git@03b4152:builtin/gc.c#L1290-L1341`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1290-L1341)), and the gc, incremental, geometric and other policies ([`git@03b4152:builtin/gc.c#L1452-L1505`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1452-L1505)).

## Key design decisions

### 1. Geometric repacking: touch only the segment that violates the ratio

**Approach**: Sort the participating packs by object count from small to large. Start checking back from the largest end; the part where "each one is at least twice the previous one" (the split factor) holds is already a geometric series and is left alone; the remaining small packs are to be merged. But the merged new pack may be larger than some packs at the heavy end and break the series, so walk from the split point toward the heavy end and absorb any pack smaller than "merged total × 2" ([`git@03b4152:repack-geometry.c#L113-L189`](https://github.com/git/git/blob/03b4152/repack-geometry.c#L113-L189)). The weight is the object count, not the byte count ([`git@03b4152:repack-geometry.c#L10-L15`](https://github.com/git/git/blob/03b4152/repack-geometry.c#L10-L15)).

**Why**: A geometric series guarantees that the number of packs is the logarithm of the total object count, and the number of times each object is rewritten over its lifetime is also logarithmic. It is the same rule as the table compaction in [[refs-reftable-transactions]] and the chain merging in [[commit-graph-reachability]], appearing three times in Git.

**Cost**: The geometric series controls only the count, not whether the best delta is found every time: deltas are searched only within the objects being merged, and similarity across the large packs at the heavy end is not exploited. Weighting by object count rather than byte count may make a poor choice in a repository with "a few huge blobs" (this is an inference from the definition; confirming it would require measurement on a repository containing only a few huge blobs, which this dossier has not done).

### 2. Promisor packs are reorganized separately from ordinary packs

**Approach**: When collecting packs for geometric repacking, packs marked `.keep` and cruft packs are skipped outright; promisor packs go into a separate array ([`git@03b4152:repack-geometry.c#L29-L111`](https://github.com/git/git/blob/03b4152/repack-geometry.c#L29-L111)), and the two groups compute their split points separately ([`git@03b4152:repack-geometry.c#L191-L197`](https://github.com/git/git/blob/03b4152/repack-geometry.c#L191-L197)).

**Why**: Whether a pack carries the `.promisor` marker decides whether the missing objects it references count as a "promise" or as "corruption" (see [[partial-clone-promisor]]). If a promisor pack and an ordinary pack were merged into one new pack without the marker, the promise relation would be lost, and a later fsck would report a flood of "missing objects". Grouping preserves this metadata. `.keep`, meanwhile, is the operator's "do not touch this pack" switch.

**Cost**: Grouping means similar objects in the two groups cannot serve as each other's delta.

### 3. Unreachable objects go into a cruft pack, with a timestamp per object

**Approach**: The design document spells out the motivation: unreachable objects cannot be deleted immediately, or they would race with a push in progress; the traditional approach was to unpack them as loose objects, because only one file per object can store each one's mtime. If they were packed into one large pack, refreshing the pack's mtime would extend the life of every object inside together, and they would never leave the grace period. The cost is that a large number of loose objects bloats the directory, exhausts inodes, and cannot be delta-compressed. The cruft pack approach is: pack all unreachable objects into one pack, and write a separate `.mtimes` file recording a timestamp per object ([`git@03b4152:Documentation/gitformat-pack.adoc#L611-L700`](https://github.com/git/git/blob/03b4152/Documentation/gitformat-pack.adoc#L611-L700), [`git@03b4152:pack-mtimes.h#L1-L24`](https://github.com/git/git/blob/03b4152/pack-mtimes.h#L1-L24)). The generation steps are: start a reachability walk from the objects "not in a keep pack and with an mtime within the grace period", add them to the cruft pack, and write out the timestamps.

**Why**: Moving "when an object lives or dies" out of filesystem metadata (mtime) and into a dedicated data file gives both "packed compression" and "per-object expiry" at once. The document also records the abandoned alternative: putting the timestamps into `.idx`, dropped because `.idx` did not support optional chunks at the time (same document).

**Cost**: There is one more kind of pack and one more auxiliary file, and all code that handles packs must recognize cruft packs and decide whether to skip them (geometric repacking skips them, see decision 2).

### 4. gc mutual exclusion: a pid file with the hostname

**Approach**: At startup gc takes a lock and writes `gc.pid`, whose content is "pid hostname". When another gc starts, it reads this file: if the file is within 12 hours old and (the hostname differs, or the pid is still alive), it assumes a gc is already running and exits; `--force` skips the check ([`git@03b4152:builtin/gc.c#L419-L484`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L419-L484)). A source comment explains that 12 hours is a "very loose" upper bound: gc should not run that long, and running `gc --auto` a day late is not a big problem.

**Why**: A repository may sit on a network filesystem accessed by several machines at once; the pid alone cannot tell whether a process on another machine is alive, so the hostname is included, and locks from remote hosts are "gently" respected unconditionally. The time limit prevents a lock file left by a crash from blocking gc forever.

**Cost**: This is a heuristic lease lock: pid reuse on the same host, or a gc on a remote host that has already crashed, can both be misjudged. The design accepts "at most 12 hours late" in exchange for simplicity of implementation.

### 5. Maintenance is a task table; policy decides frequency

**Approach**: All background work is defined as one table: prefetch, loose-objects, incremental-repack, geometric-repack, gc, commit-graph, pack-refs, reflog-expire, worktree-prune, rerere-gc, each with a foreground or background execution function and an automatic condition function for "does it need to run" ([`git@03b4152:builtin/gc.c#L1290-L1341`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1290-L1341)). The policy is another table, specifying for each task whether it runs under scheduled maintenance and under manual maintenance, and whether hourly, daily or weekly ([`git@03b4152:builtin/gc.c#L1452-L1505`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1452-L1505)). For example, the incremental policy writes commit-graph and prefetches every hour, does incremental packing and loose-object handling every day, and packs refs every week.

**Why**: Different maintenance actions differ greatly in cost and benefit: commit-graph is cheap and pays off immediately, a full gc is expensive. With the two tables "task × policy", adding a maintenance action means adding one row, and changing the schedule means changing one policy, without touching the tasks themselves. The automatic condition function separates the judgment "should it be done" from "how to do it" (gc's own trigger conditions are the thresholds in [[packfile-and-delta]]).

**Cost**: With two layers of configuration (task switches, policies, each task's `auto` thresholds) stacked, it is hard for users to predict "what will actually run tonight". The special-case comment kept in the source for backward compatibility (the incremental policy still runs gc under manual maintenance) shows that this configuration already carries historical baggage ([`git@03b4152:builtin/gc.c#L1485-L1499`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1485-L1499)).

## Reusable conclusions

- **For storage that only grows, reorganize with a geometric series**: merge only the segment that violates the ratio, keeping the segment count and the write amplification logarithmic.
- **Data with different metadata semantics must be reorganized in groups**; do not lose the marker of "what identity this batch of data has" when merging.
- **Store the expiry time per item in the data**, not in the mtime of the container (file, pack); otherwise one refresh extends the life of the whole batch at once.
- **A cross-host mutex must carry a hostname and a lease duration**, and accept the cost of "at most one lease period late".
- **Background maintenance = task table × policy table**, with each task carrying its own "does it need to run" judgment.

**When not to copy this**:

- Scenarios that need immediate, provable deletion of data (compliant deletion, key compromise) are not satisfied by a grace period plus batch reclamation; there must be a forced-deletion channel that bypasses the grace period, and every reference to it in history must be rewritten (see "costs paid after the fact" in [[git-inspired-architecture]]).
- For single-writer systems with little data, the complexity of geometric repacking and cruft packs does not pay off, and periodic full compaction is simpler.
- In environments without reliable hostnames, or where hostnames are reused (containers, autoscaling instances), a "pid + hostname" lock fails, and a real distributed lock or lease service should be used.

**For ledger systems**: "Reorganization does not change the identity of any record" and "derived files can be rebuilt at any time" can be copied directly, and a ledger's archiving, compression and index rebuilding should all satisfy these two points. What cannot be copied is reclamation: records formally entered in the books have no "unreachable" state, so they should not be reclaimed; the grace-period mechanism here is only suitable for temporary data such as drafts and session state. Conversely, data that genuinely has a compliant-deletion obligation should never enter immutable history in the first place (see [[auditability-checklist]]). If archiving and reconciliation have statutory deadlines, they need a job scheduler with monitoring and audit trails, not best-effort execution (see [[background-maintenance-scheduling]]).

## Comparison with AOSA

- V2-006-063, V2-006-065: AOSA uses `git count-objects` and gc to demonstrate packing loose objects and deleting redundant packs. v2.56.1 splits this step into geometric repacking, cruft packs and a maintenance task table.
- Geometric repack, cruft pack and `git maintenance` did not exist when AOSA was written; all are evolution after the book.

## Related chapters

- [[git-inspired-architecture]]: gc belongs to the maintenance of the L3 derived layer; the corresponding pattern chapter is [[pattern-derived-indexes]].
- [[packfile-and-delta]]: pack format, delta selection and automatic gc thresholds.
- [[partial-clone-promisor]]: why promisor packs must be reorganized separately.
- [[refs-reftable-transactions]], [[commit-graph-reachability]]: the same geometric-series rule.
- [[object-model]]: refreshing the mtime when writing an existing object, and how it works with the grace period.
- [[undo-safety-net]]: how the grace period and the reflog together form a safety net for mistakes.
- [[background-maintenance-scheduling]]: who triggers these tasks and how they are registered with the system scheduler.
- [[multi-pack-index]]: what keeps lookup fast when many packs are kept for a long time.
