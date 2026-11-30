---
id: GIT-EVOL-003
topic: EVOL
checklist_row: 33
title: "Gradual representation change"
chapters: [sparse-checkout-and-cone]
description: "Introduce a new internal representation behind a conservatively defaulted switch so unadapted callers automatically see the old one, flip callers one at a time, mark the format with a required extension old versions must refuse, and fall back silently when the optimization's premise fails."
born: 2026-11-30
---

## The design question

A new internal representation can make common operations much cheaper, but it violates assumptions scattered across a large codebase and cannot be adopted by every caller at once. Old versions must not misread the new format, and a caller that is not yet adapted must keep working correctly rather than crashing. How do you roll out a representation change incrementally and safely?

## Git's answer

The sparse index collapses directories outside the cone into single entries, which violates the deep assumption that traversing the index only ever sees files. Git gates the representation behind a repository setting, "commands need a full index", that defaults to true; after the index is read, if the flag is true the sparse entries are expanded into a full file list, so every unadapted caller sees the old representation and pays only a small slowdown. A command is adapted one at a time: after review it sets the flag to false at its entry point, and the first unexpected expansion emits a one-time notice that this operation did not benefit from the sparse index.

Old versions that do not understand the new entry must not misread it, so the format carries a required index extension, `sdir`, that makes them refuse to operate on the index. When the optimization's premise fails, such as hand-written patterns that do not fit cone mode, unmerged entries, or an un-updatable cache tree, collapsing is silently abandoned and the index stays full rather than erroring, because sparseness is only a performance choice and correctness must not depend on its preconditions.

## Evidence

- `git@03b4152:repo-settings.c#L140-L140` — "commands need a full index" defaults to true.
- `git@03b4152:read-cache.c#L2350-L2353` — the index is expanded after reading when the flag is true.
- `git@03b4152:repository.c#L457-L460` — the expansion point used by unadapted commands.
- `git@03b4152:builtin/add.c#L482-L482` — an adapted command sets the flag to false at its entry point.
- `git@03b4152:read-cache.c#L76-L76` — the sparse index carries the required `sdir` extension.
- `git@03b4152:sparse-index.c#L370-L374` — the first unexpected expansion produces a one-time notice.

## Cost

An unexpected expansion makes performance fall back or even worsen, so the one-time notice is the only signal. After the representation is enabled, an old version of Git cannot operate on the same working area. Adapting the representation requires reviewing every index traversal, which is a long, one-command-at-a-time effort. Silent fallback can leave users thinking the optimization is on while it is not.

## When not to

- For a small codebase with only a few callers, changing them all at once is cheaper than maintaining two representations behind a switch.
- When the new representation changes security or permission semantics, a silent default-to-old switch is not enough; require an explicit, audited migration.
- When the universe and the scope of attention differ by only a small factor, the complexity of expansion, collapsing, and compatibility is not worth it.

## Related genes

- [GIT-PERF-001](GIT-PERF-001-sparse-subset-materialization.md) — the sparse representation whose rollout this gene describes.
- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — required versus optional extensions and staged rollout of format changes.
- [GIT-EVOL-004](GIT-EVOL-004-weak-hash-migration.md) — another multi-mode transition between representations.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — the index is derived state that can be rebuilt in either representation.
