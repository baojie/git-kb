---
id: GIT-RELY-001
topic: RELY
checklist_row: 40
title: "A safety net made of immutable facts"
chapters: [undo-safety-net]
description: "Make rewriting structurally non-destructive with immutable objects and movable pointers, log every pointer move and keep logged values alive, write a fixed road sign before dangerous operations, express unsaved work in existing record types, guard what cannot be protected, and state what the net does not cover."
born: 2026-11-30
---

## The design question

A system that lets operators rewrite history, reset pointers, and discard working state must also let them dare to do so. A general undo button is impossible; instead the system can make most operations leave the old state recoverable and block the few that truly destroy information. The tension is that the safety net must not turn the store into an ever-growing archive, and it cannot protect content that never entered storage. The design question is where recovery information comes from and when it may be dropped.

## Git's answer

Because content is immutable and content-addressed, a rewrite only moves a pointer at new objects and leaves the old objects in place; undo is a pointer move back. The gap is remembering the old name, which the reflog fills: branches, remote-tracking branches, notes refs, and `HEAD` record a log by default, each update appending old value, new value, actor, and reason. Reachability for collection treats reflog entries as roots, so logged values stay alive. Expiry has two tiers: a long total period, and a shorter period applied only when the entry's commit is already unreachable from the current tip.

Operations that move `HEAD` far write the previous position into `ORIG_HEAD` first, a fixed-name road sign for the most common regret. Unsaved work is not given a new format: stash writes the index and the working tree as ordinary commit objects whose shape is a merge, registers them on `refs/stash`, and forces a reflog for it, so the stash stack is that reflog. Before any operation that would overwrite or delete, the working-tree update checks each path against the index and against untracked files and refuses as a whole before acting. Leaving commits that no branch points to triggers a warning and the command to branch them, destructive cleaning requires an explicit force or dry run, and fsck can list or export dangling starting points.

## Evidence

- `git@03b4152:refs.c#L1064-L1078` — the refs that record a reflog by default.
- `git@03b4152:reachable.c#L326-L332` — reflog entries are treated as reachability roots during collection.
- `git@03b4152:reflog.c#L370-L402` — two-tier expiry, deleting earlier when the entry is already unreachable.
- `git@03b4152:reset.c#L43-L58` — the old `HEAD` position is saved to `ORIG_HEAD` before a long move.
- `git@03b4152:builtin/stash.c#L1556-L1626` — stash writes the index and working tree as commit objects with `HEAD` as parent.
- `git@03b4152:unpack-trees.c#L2224-L2270` — a path differing from the index is rejected before the working tree is changed.
- `git@03b4152:builtin/checkout.c#L1072-L1123` — leaving unnamed commits warns and gives the command to recover them.

## Cost

The store accumulates data the user thought was discarded, including accidentally committed large files and sensitive content, and permanently deleting it afterwards is hard. The reflog is local only and does not travel with push or clone, and a bare repository records none by default, so a force-pushed overwrite may not be recoverable on the server. After expiry the data is really gone. Anyone with permission can edit the reflog, so it is not audit evidence. Pre-flight checking makes an operation fail as a whole because of one insignificant local change. The dangling-object path is manual archaeology without names or context.

## When not to

- A posted ledger record: a correction must be an appended reversal record, not a pointer rolled back; rolling back suits drafts and working state only.
- Content under a compliant-deletion requirement: the safety net directly conflicts with the right to be forgotten.
- State shared on a server: do not rely on each user's local log; the server needs its own ref-change log and protection rules.
- Frequently rewritten large files: the retention window and logs inflate storage, so shorten the window or move large content out.

## Related genes

- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — the immutable-core and mutable-pointer split is what makes rewriting non-destructive.
- [GIT-STOR-001](GIT-STOR-001-deletion-and-gc.md) — the grace period and roots decide when recovery stops being possible.
- [GIT-VER-003](GIT-VER-003-notes-and-errata.md) — a posted record is corrected by an appended record, not by rolling back.
- [GIT-DATA-007](GIT-DATA-007-staging-area-and-safe-checkout.md) — the staging area and the two-phase checkout the pre-flight checks rely on.
