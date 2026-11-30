---
id: GIT-TXN-001
topic: TXN
checklist_row: 21
title: "Resumable multi-step operations"
chapters: [resumable-operations-sequencer]
description: "Turn a long batch into an on-disk state machine: a human-editable plan, a write-ahead move from todo to done before each step, persisted options, and a guarded abort that refuses to roll back a scene someone else changed."
born: 2026-11-30
---

## The design question

A long batch may stop between any two steps for a human decision, a crash, or a reboot, and the next process must know exactly which step it reached, which options were used, and what remains. A human must also be able to read and edit the remaining plan. How do you keep that state without a resident process, and how do you give up safely when the world may have changed during the pause?

## Git's answer

The sequencer, shared by rebase, multi-commit cherry-pick, and revert, makes the plan and the progress files on disk. A cherry-pick or revert sequence keeps `todo`, `opts`, `head`, and `abort-safety` under `sequencer/`; interactive rebase uses `rebase-merge/`, where lines move from the head of `todo` to the tail of `done`. The plan is one instruction per commit from a small set (pick, reword, edit, squash, fixup, exec, break, label, reset, merge, update-ref, drop, noop), so a text editor is the plan editor; after editing, Git compares the old and new plans and applies `rebase.missingCommitsCheck` to catch accidental deletions.

Before executing a step, `save_todo` atomically rewrites the remaining todo through a lockfile and appends the current step to `done`, so the ledger records the intent before the action, exactly like a write-ahead log. All options are written as files at the start and reconstructed by `read_populate_opts`, so `--continue` in a fresh process behaves like the original invocation. After each step, `update_abort_safety_file` records the current HEAD; `--abort` calls `rollback_is_safe`, which rolls back only if HEAD still equals the recorded value and otherwise warns without resetting. An existing state directory makes a new operation refuse to start, and the autostash mechanism saves and restores uncommitted changes around the operation.

## Evidence

- `git@03b4152:sequencer.c#L69-L74` — the sequence state lives in fixed files under `sequencer/`.
- `git@03b4152:sequencer.c#L76-L106` — a step moves from the head of todo to the tail of done before user operations.
- `git@03b4152:sequencer.c#L3692-L3732` — `save_todo` rewrites the remaining plan under a lockfile before each step.
- `git@03b4152:sequencer.c#L3254-L3364` — options are rebuilt from marker files when the operation is resumed.
- `git@03b4152:sequencer.c#L633-L645` — each step records the current HEAD as the abort safety point.
- `git@03b4152:sequencer.c#L3518-L3540` — abort compares the recorded HEAD and refuses to roll back a moved scene.

## Cost

Every step writes several files, which is measurable overhead on long batches. "Moved to done" does not mean "completed", so a resume must inspect the working state to tell whether the step really finished. Each new option needs both a save and a restore path, and the state-file layout becomes a compatibility interface across upgrades. A leftover state directory after a crash blocks the next operation until a human decides. The abort path prefers to do nothing and leave an intermediate state rather than risk destroying manual work.

## When not to

- No human intervention is expected and the whole batch fits one transaction: an on-disk state machine is superfluous; a transaction gives stronger atomicity.
- Many independent batches run concurrently: a single global "one operation per worktree" mutex is a bottleneck; give each batch its own state directory or row.
- The plan must be strictly machine-validated, as in financial batch approval: a freely editable text plan is too risky; use a structured plan with signatures or approval records.

## Related genes

- [GIT-CONC-004](GIT-CONC-004-lockfile-atomic-update.md) — the atomic rewrite that keeps the todo file from being half-written.
- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — the pointer layer whose moves the abort guard compares.
- [GIT-VER-005](GIT-VER-005-change-identity-patch-id.md) — how a replay decides that a step is already done elsewhere.
