---
id: GIT-CONC-002
topic: CONC
checklist_row: 28
title: "Process-first parallelism"
chapters: [parallelism-model]
description: "Parallelize with child processes that isolate global state, keep output readable with one live stream and the rest buffered, apply explicit eligibility rules and thresholds, and use threads only in CPU hot spots under one big lock."
born: 2026-11-30
---

## The design question

Much work is naturally parallel, but the core library carries global state, caches, flags, and error handling, so it is not thread-safe. Parallel tasks also interleave their output into an unreadable mess, and load is uneven across shards. Should concurrency be built on threads, on processes, or on something in between, and how do you keep correctness when some work cannot safely run in parallel?

## Git's answer

The process is the unit of parallelism. `run_processes_parallel` runs N children at once and calls `get_next_task` whenever a slot frees; hooks and batch submodule work use it, and parallel checkout spawns `git checkout--worker` children that receive file batches over pkt-line. Each child has its own global state, so a crash or `die()` affects only itself and no thread-safe shared structure is needed. Output is kept readable by giving one child live ownership of the terminal while the others buffer; when the owner ends, its remainder is written, then the buffered output of finished children, and the next running child is chosen. Parallelism is off by default (one worker) and only engages above a threshold (100 files), and eligibility is explicit: only regular files qualify, while symlinks, external single-file filters, and long-running filter processes stay on the sequential path.

Threads are reserved for CPU hot spots. Pack-objects delta search uses work stealing: an idle thread takes half of the remaining work from the busiest thread, and the split point is moved to a boundary between objects with the same path-name hash so similar objects stay together. Object reads take one recursive lock that is released during zlib decompression, with the comment explaining why the pack window stays alive.

## Evidence

- `git@03b4152:run-command.h#L522-L543` — the parallel-pool contract with non-interleaved output and an `ungroup` exception.
- `git@03b4152:run-command.c#L1798-L1870` — one child owns the output live while the others are buffered and flushed in order.
- `git@03b4152:parallel-checkout.c#L41-L67` — parallel checkout defaults to one worker and only enables above a file-count threshold.
- `git@03b4152:parallel-checkout.c#L86-L152` — eligibility rules exclude symlinks and filter-driven files from the parallel path.
- `git@03b4152:builtin/pack-objects.c#L3280-L3330` — work stealing splits at a boundary between objects with the same name hash.
- `git@03b4152:packfile.c#L918-L936` — the object read lock is released during decompression with a documented safety argument.

## Cost

Process startup and communication cost far more than threads, and every worker must reopen packs and rebuild caches, which is why parallel checkout is off by default. Buffered output hides a long task until its turn and uses memory proportional to output. Repositories that use filters get almost none of the parallel checkout benefit. Stealing needs coordination, and the window boundary lowers delta quality slightly. A recursive lock hides reentrancy, and any new "read an object while holding the lock" silently degrades to serial.

## When not to

- A new system written as a reentrant library with no global state is usually better served by thread-level parallelism than a process pool.
- When tasks must share large intermediate data frequently, process isolation forces expensive serialization and copying; use threads with explicit shared structures.
- For latency-sensitive interactive work, process startup can exceed the parallel gain, which is why Git leaves parallel checkout off.
- For tiny task batches, the overhead of parallelism outweighs the benefit; an enablement threshold is needed.

## Related genes

- [GIT-CONC-003](GIT-CONC-003-multi-session-shared-store.md) — the other route to parallelism: several isolated sessions over one shared store.
- [GIT-MEM-001](GIT-MEM-001-side-tables.md) — shared per-record state is part of why the core is hard to thread.
- [GIT-PRAC-001](GIT-PRAC-001-error-reporting-conventions.md) — process isolation makes a child's fatal error local, which the error model relies on.
