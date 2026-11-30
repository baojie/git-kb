---
id: GIT-DATA-007
topic: DATA
checklist_row: 54
title: "Staging area and safe checkout"
chapters: [index-and-worktree]
description: "Keep pre-commit drafts in one local mutable index with flagged extension chunks, and switch the working copy by computing the whole new state in memory, refusing any overwrite, and only then touching files."
born: 2026-11-30
---

## The design question

A commit should be assembled from a draft that can be revised repeatedly before it becomes immutable, so the draft needs a mutable home between the object store and the working tree. Switching the working copy from state A to state B then has to overwrite that draft's territory, where uncommitted modifications and untracked files may live. How do you keep the draft cheap to revise, and how do you switch states without destroying unsaved work?

## Git's answer

The index is the buffer layer between working tree and object database. It grows capabilities through extension chunks after the main body, each a 4-byte signature, a length, and data; an unrecognized signature whose first letter is uppercase is skipped with an "ignoring" message, while a lowercase signature is an error and refuses to read the index, so cache-like extensions (`TREE`, `REUC`, `UNTR`, `FSMN`) stay optional while meaning-changing ones (`link` split index, `sdir` sparse index) are mandatory. Checkout is `unpack_trees`: it walks the current index and one to three target trees, calls a merge function per path, and writes results into a separate in-memory index `o->internal.result` without touching the working tree. `verify_uptodate_1` compares stat data for every path that would be modified or deleted, even when the entry says assume-unchanged or skip-worktree, and all offending paths are collected and reported at once. Only when everything passes does `check_updates` delete first and write after, and only then is the target index replaced as a whole by the result. Multiple worktrees share objects and most refs but give each worktree its own HEAD and index; creation writes a `locked` file, then `gitdir` and `commondir`, and `die_if_checked_out` refuses a branch already checked out elsewhere.

## Evidence

- `git@03b4152:read-cache.c#L1759-L1794` — extension dispatch skips an unknown uppercase signature and refuses an unknown lowercase one.
- `git@03b4152:Documentation/gitformat-index.adoc#L38-L47` — the "capital first letter means ignorable" rule is written down as a format contract.
- `git@03b4152:unpack-trees.c#L1886-L1952` — checkout builds the complete result in an in-memory index before writing anything.
- `git@03b4152:unpack-trees.c#L2224-L2270` — `verify_uptodate_1` rechecks every path that may be overwritten, ignoring optimization flags.
- `git@03b4152:unpack-trees.c#L2079-L2103` — the result index replaces the target only after all paths succeed.
- `git@03b4152:branch.c#L881-L897` — `die_if_checked_out` refuses a branch already checked out in another worktree.

## Cost

The draft index exists only locally and in one copy, outside the protection of immutable history, so losing it loses the draft. Checkout holds both old and new indexes in memory, which is heavy on millions of paths. The overwrite check depends on the stat cache and sometimes refuses operations that are actually harmless. Writing the working tree is not atomic: the guarantee stops before `check_updates`, so a failure mid-write leaves a partly updated tree. Branch exclusivity is enforced only inside Git commands, dangling metadata survives a hand-deleted worktree, and the `locked` file doubles as a creation lock and a keep marker.

## When not to

- The state switch must be truly atomic (deploying a live directory, a database migration): write a new directory and swap a link, or use transactional storage.
- The data is far larger than memory: a streaming or chunked switch is needed instead of building the complete new state first.
- There is a single user and nothing unsaved (a build artifact directory): the overwrite check is pure overhead.
- Several operators need independent drafts and an audit trail: the local single-copy index is not enough; isolate and persist the drafts.

## Related genes

- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — the index is one of the few mutable pointers above immutable facts.
- [GIT-CONC-003](GIT-CONC-003-multi-session-shared-store.md) — several worktrees sharing a store but owning their current pointer.
- [GIT-CONC-004](GIT-CONC-004-lockfile-atomic-update.md) — the atomic update protocol behind the index and pointers.
- [GIT-RELY-001](GIT-RELY-001-undo-safety-net.md) — where the pre-overwrite check sits in the wider safety net.
