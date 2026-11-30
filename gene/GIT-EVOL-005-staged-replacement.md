---
id: GIT-EVOL-005
topic: EVOL
checklist_row: 60
title: "Staged replacement of a core algorithm or storage backend"
chapters: [evolution-dag-merge, evolution-refs, evolution-pack-gc]
description: "Replace a core algorithm or storage backend in three separately reversible steps: bring the new implementation up behind the old interface, switch the default as its own reviewed topic, keep the old path through a shadow period, then delete it; register the eventual break instead of surprising users."
born: 2026-11-30
---

## The design question

A long-lived system eventually has to replace something central: the merge algorithm, the ref storage backend, the object store, the default garbage-collection policy. A flag-day rewrite makes every user a beta tester; keeping both implementations forever doubles the bug and test surface. How do you move the installed base from the old design to the new one without a flag day and without maintaining two designs indefinitely?

## Git's answer

Git separates the replacement into stages, and makes each stage independently reviewable and reversible.

First, the new implementation is brought up **behind the old interface**. `merge-ort` began as an empty implementation of the existing merge API, so the same callers and the same test suite could exercise it while it grew. The strategy table still lists both `recursive` and `ort`; the caller selects one name.

Second, the **default switch is its own step**. The switch from `recursive` to `ort` was a separate merge topic (`en/ort-becomes-the-default`), not a side effect of the rewrite. A user or a script that names `recursive` explicitly still gets the old behavior; only the default changes.

Third, the old path stays through a **shadow period**. `merge-recursive` survived for years after `ort` became the default, so regressions could be compared and, if necessary, worked around. Only when the old path is no longer needed is it deleted, in one commit that removes thousands of lines.

The same shape appears elsewhere. The reftable library was merged years before the reftable ref backend became selectable, and the backend is selected by a repository extension, so old repositories keep the files backend. Cruft packs became the default only after the mechanism and its mtime side data had shipped, and `gc.cruftPacks` remains a config knob. Breaking changes that cannot be staged this way are registered in `Documentation/BreakingChanges.adoc`, implemented behind `WITH_BREAKING_CHANGES`, and exercised by CI; a command slated for removal can ask users to confirm with `--i-still-use-this`, which measures real usage before the deletion is made final.

## Evidence

- `git@03b4152:builtin/merge.c#L101-L109` — the strategy table keeps `recursive` and `ort` side by side; the new implementation is selectable by name.
- `git@03b4152:builtin/merge.c#L178-L185` — when the configured default is `ort`, an explicit request for `recursive` is redirected to `ort`: the default and the explicit name are separate decisions.
- `git@03b4152:builtin/merge.c#L800-L834` — the two-head merge path calls `merge_ort_recursive` while preserving the old call shape.
- `git@03b4152:builtin/gc.c#L123-L143` — `cruft_packs` defaults to 1, but remains a field read from `gc.cruftPacks`, so the policy can be turned off.
- `git@03b4152:setup.c#L690-L706` — ref storage is a repository extension (`extensions.refStorage`), so a repository opts into the new backend instead of being migrated by the binary alone.
- `git@03b4152:Documentation/BreakingChanges.adoc#L62-L78` — breaking changes are guarded by `WITH_BREAKING_CHANGES` and exercised by a CI job, so the eventual break is prepared over time.
- `git@03b4152:Documentation/BreakingChanges.adoc#L243-L268` — a command nominated for removal first warns, then dies unless the user passes `--i-still-use-this`: usage is measured before deletion.

## Cost

Keeping two implementations alive for years doubles the test matrix and lets the old path drift; a bug fixed in one may not be fixed in the other. Every extra config knob multiplies the states users can be in, and the default switch has to be explained in release notes and advice messages for a long time. Deletion is itself a breaking change: scripts that named the old strategy or the old command stop working, so the removal needs a major-version boundary or a long warning period. The shadow period also costs reviewer attention: every change to the shared interface must be checked against both paths.

## When not to

- A young system with no installed base and no third-party scripts: one switch and a migration note are enough; a years-long shadow period is pure overhead.
- A small, well-tested algorithm where the old and new versions can be compared by one differential test: keep the old version only in the test, not in production.
- A security fix: it is the explicit exception to "wait for a major-version boundary"; the unsafe path must be removed now.
- A change that cannot be made behavior-compatible behind the old interface: then it is a format or protocol change, and the versioning rules of GIT-EVOL-002 apply instead.

## Related genes

- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — versioning formats and registering breaking changes.
- [GIT-EVOL-003](GIT-EVOL-003-gradual-representation-change.md) — changing a representation one case at a time.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — why the new backend can be optional and rebuildable.
- [GIT-API-001](GIT-API-001-stable-interface-format-and-protocol.md) — which interface is promised stable during the transition.
