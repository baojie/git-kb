---
id: GIT-CONC-003
topic: CONC
checklist_row: 34
title: "Multi-session shared store"
chapters: [worktrees-shared-repo]
description: "Mount several working sessions on one store, classify every piece of state as shared or private in one table, encode ownership in name prefixes, let only one session occupy a shared mutable pointer, treat every session as a garbage-collection root, and clean abandoned sessions with a lock, a back-pointer, and a grace period."
born: 2026-11-30
---

## The design question

Several working sessions often run on the same underlying data: long transactions on one database, analysts running hypotheticals on one ledger, experiment branches on one repository. Sharing the data and keeping only a little private state per session is cheap, but the boundary is hard: which state is shared, how shared state keeps two sessions from overwriting each other, and how an abnormally ended session is cleaned without deleting someone else's work.

## Git's answer

A worktree is one of several working areas mounted on one repository. A single table in `path.c` classifies each known path under `.git` as shared (object database, refs, configuration, hooks) or private (HEAD, index, `logs/HEAD`, `refs/bisect`, `refs/rewritten`, `refs/worktree`), and paths not in the table default to private, because a wrongly private item only hides state while a wrongly shared one lets two sessions overwrite each other. Ref names carry ownership by prefix, with explicit `worktrees/<name>/` and `main-worktree/` prefixes to reach another session's private refs.

Only one worktree may occupy a branch: checkout checks every other worktree's HEAD and counts an in-progress rebase or bisect as occupancy. Garbage collection treats every worktree's HEAD and every worktree's index as roots of reachability, so uncommitted staging state is not deleted. Abandoned sessions are cleaned with a lock marker that can carry a reason, validation of the back-pointer file, and a three-month grace period based on the index's modification time, and every cleanup records a reason. Per-worktree configuration requires the `extensions.worktreeConfig` format extension first and moves `core.bare` and `core.worktree` to the main worktree's private configuration.

## Evidence

- `git@03b4152:path.c#L89-L124` — one table classifies each path under `.git` as shared or private.
- `git@03b4152:refs.c#L880-L885` — refs under `refs/worktree/`, `refs/bisect/`, and `refs/rewritten/` belong to the current worktree.
- `git@03b4152:worktree.c#L500-L537` — a branch already pointed at by another worktree cannot be checked out again.
- `git@03b4152:revision.c#L1835-L1866` — every worktree's index contributes reachable objects during garbage collection.
- `git@03b4152:worktree.c#L937-L1030` — cleanup checks the lock, the back-pointer, and the grace period before removing a record.
- `git@03b4152:worktree.c#L1043-L1103` — per-worktree configuration requires a format extension and moves misplaced settings.

## Cost

The shared/private table must stay in sync with actual use, and it contains exceptions such as a shared `logs` directory whose `HEAD` is private. The private ref prefixes are a fixed few, so a user-defined private ref must be placed under `refs/worktree/`. A branch cannot be checked out in two places at once. Every collection must read every worktree's index, and a deleted record lingers for up to three months while still counting as a reachability root. After the format extension is enabled, an old version can no longer operate on the repository.

## When not to

- When sessions need strong isolation (different tenants, different permissions), do not share the underlying store; separate the storage instead.
- With an enormous number of short sessions, "collection must read every session" becomes a bottleneck; give session state an explicit lifecycle or keep temporary state out of collection.
- In ledger work, results of several analysis sessions should not be written straight into shared pointers; finish them privately and merge through an admission process.

## Related genes

- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — the shared mutable pointers that sessions contend over.
- [GIT-STOR-001](GIT-STOR-001-deletion-and-gc.md) — reachability roots and the grace period that this gene extends to many sessions.
- [GIT-CONC-004](GIT-CONC-004-lockfile-atomic-update.md) — the update protocol behind each mutable file.
- [GIT-SEC-005](GIT-SEC-005-multitenant-storage-boundary.md) — when sharing storage is the wrong boundary and namespaces are needed instead.
