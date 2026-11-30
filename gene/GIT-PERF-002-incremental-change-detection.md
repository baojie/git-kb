---
id: GIT-PERF-002
topic: PERF
checklist_row: 32
title: "Incremental change detection"
chapters: [fsmonitor-and-untracked-cache]
description: "Layer caches that answer what changed since last time, write down every invalidation condition for each, use an opaque cursor for external change reports, and make every failure path fall back to a full scan so the speedup may fail but the result never is wrong."
born: 2026-11-30
---

## The design question

Every synchronization-like system must answer "what changed since the last recorded state." A full scan is always correct but costs the whole set, and the set is huge. Caches are fast but can be wrong when their inputs change, and an external monitor can lose events or restart. Under what conditions can an incremental answer be trusted, and what happens when it cannot?

## Git's answer

Git layers three incremental mechanisms, each defined by its invalidation conditions. The stat cache trusts a file when its stat is unchanged, and racy git is the correction: an entry whose modification time is not earlier than the index file's own time is not trusted and its content is re-compared, and such entries have their cached size zeroed when the index is written. The untracked cache stores the previous per-directory scan result and refuses to use it if any input differs: additional command-line ignore rules, a path-limited scan, collecting ignored files, a changed ignore-file name, a different machine or path identity (worktree path plus OS name), or different display options; each directory's own validity is its stat, again subject to the racy rules.

fsmonitor asks an external monitor for "what changed since this token" with an opaque cursor, trying protocol v2 first and falling back to v1. Only reported paths are marked for re-checking. A lone `/` means "no information, assume everything changed"; on a failed query, an empty token, or that answer, Git clears every valid mark and falls back to a full scan. When the reported change list exceeds a threshold (100 by default), the index is marked for write-back so the new token and valid marks persist, preventing the next query from starting from a stale cursor. Environments where notifications are unreliable, such as bare repositories and network filesystems, are declared incompatible with a one-time warning.

## Evidence

- `git@03b4152:Documentation/technical/racy-git.adoc#L60-L105` — the index file's own time is the watermark for trusting stat, and possibly-racy entries get a zero cached size.
- `git@03b4152:dir.c#L2977-L3102` — the untracked cache checks each input and bypasses itself if any one differs.
- `git@03b4152:dir.c#L2887-L2910` — the cache's identity is the working-area path plus the operating-system name.
- `git@03b4152:fsmonitor.c#L506-L726` — the token query tries v2 then v1, and a lone `/` or any failure clears every valid mark.
- `git@03b4152:fsmonitor.c#L504-L504` — a change list above the threshold marks the index so the new token is written back.
- `git@03b4152:fsmonitor-settings.h#L16-L24` — unreliable environments are declared incompatible and warned about once.

## Cost

Frequently modified files repeatedly land on the watermark and must have their content re-read, which depends on filesystem timestamps being monotonic and consistent with write order. The untracked cache works only for the main whole-tree scenario, so a slightly different configuration gets no speedup. The monitor must keep running and keep correct accounts, the token loses meaning after a monitor restart, and one "I don't know" costs a full scan, so frequent restarts erase the gain. Read-only commands may write the index.

## When not to

- When the data is small and a full scan takes milliseconds, a resident monitor and several cache layers only add failure points.
- When an audit or reconciliation must conclude "definitely no change," do not rely on an external monitor's report alone; run a periodic full check.
- On network or virtualized filesystems, file event notifications are unreliable; do not base correctness on them.

## Related genes

- [GIT-PERF-001](GIT-PERF-001-sparse-subset-materialization.md) — the same goal of making common operations proportional to the smaller magnitude.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — every cache here can be discarded and rebuilt from the facts.
- [GIT-DIST-001](GIT-DIST-001-replica-set-difference-sync.md) — the "changes since a cursor, plus a new cursor" shape is the same incremental-sync pattern.
