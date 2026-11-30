---
id: resumable-operations-sequencer
type: history
topic: TXN
genes: [GIT-TXN-001]
label: "Interruptible, resumable multi-step operations: the sequencer's on-disk state machine"
description: "rebase, multi-commit cherry-pick, and revert are all long operations that 'execute a series of steps and may stop midway for a human to resolve something'. Git makes such an operation an on-disk state machine: the plan is a human-readable, editable todo text; before executing each step it first moves the step from todo to done and rewrites todo with a lock file; all options are stored as files in the state directory; the process can exit at any time, and the next --continue restores from disk; --abort confirms that HEAD has not been moved before rolling back; starting a new operation is refused when the state directory exists."
---
Many systems have the scenario of "batching a series of operations, with the possibility of human intervention midway": a data migration table by table, where one table's conflict needs manual confirmation; a batch of ledger reversals, one of which needs approval; a deployment pipeline advancing step by step, where a failure needs repair before continuing. These operations share two difficulties: **the process may exit between any two steps** (a person goes to resolve a conflict, the terminal is closed, the machine reboots), and **a human must be able to understand and modify the remaining plan**. Git's sequencer (the common engine of rebase, cherry-pick, and revert) turns these two into a simple, reliable pattern: **the plan and the progress are both text files on disk, and the process itself holds no unrecoverable state**.

## The problem it solves

- A rebase may apply dozens of commits, any of which may conflict; on conflict the process must exit and hand control back to the user.
- After the user resolves the conflict and runs `--continue`, the new process must know exactly "which step it reached, what the options are, and what to do next".
- The user may want to modify the plan before starting or midway: reorder, squash, delete some, insert a test command.
- The user may want to give up and return to the state before starting; but if they made other commits manually midway, a blind rollback would lose their work.
- When one operation is already halfway, another must not start, or the two operations' states would overwrite each other.

## Code map

- State directories: a cherry-pick/revert sequence uses `todo`, `opts`, `head`, `abort-safety` under `sequencer/` ([`git@03b4152:sequencer.c#L69-L74`](https://github.com/git/git/blob/03b4152/sequencer.c#L69-L74)); interactive rebase uses a set of files under `rebase-merge/`, with a comment explaining the todo/done relationship: lines are moved from the head of todo and appended to the tail of done, "before any relevant user operation" ([`git@03b4152:sequencer.c#L76-L106`](https://github.com/git/git/blob/03b4152/sequencer.c#L76-L106)).
- The plan's instruction set: pick, revert, edit, reword, fixup, squash, exec, break, label, reset, merge, update-ref, noop, drop, each with a single-letter abbreviation ([`git@03b4152:sequencer.c#L1825-L1841`](https://github.com/git/git/blob/03b4152/sequencer.c#L1825-L1841)).
- Persisting each step: `save_todo` rewrites the remaining todo with a lock file, then appends the current step to done ([`git@03b4152:sequencer.c#L3692-L3732`](https://github.com/git/git/blob/03b4152/sequencer.c#L3692-L3732)).
- Persisting and restoring options: on resume, the marker files in the state directory are checked one by one to rebuild the options ([`git@03b4152:sequencer.c#L3254-L3364`](https://github.com/git/git/blob/03b4152/sequencer.c#L3254-L3364)).
- Safe abort: after each step, record the current HEAD into `abort-safety` ([`git@03b4152:sequencer.c#L633-L645`](https://github.com/git/git/blob/03b4152/sequencer.c#L633-L645)); on abort, compare first, and if HEAD has moved, only warn without rolling back ([`git@03b4152:sequencer.c#L3518-L3540`](https://github.com/git/git/blob/03b4152/sequencer.c#L3518-L3540), [`git@03b4152:sequencer.c#L3578-L3625`](https://github.com/git/git/blob/03b4152/sequencer.c#L3578-L3625)).
- Validation after editing: compare the todo before and after editing, find deleted commits, and ignore, warn, or error according to `rebase.missingCommitsCheck` ([`git@03b4152:rebase-interactive.c#L176-L234`](https://github.com/git/git/blob/03b4152/rebase-interactive.c#L176-L234)).
- Mutual exclusion: if the state directory exists, refuse to start a new rebase and tell the user they can continue, skip, or give up the current operation, or delete the directory after confirming it is useless ([`git@03b4152:builtin/rebase.c#L1455-L1473`](https://github.com/git/git/blob/03b4152/builtin/rebase.c#L1455-L1473)).
- Temporarily saving uncommitted changes: creation and restoration of the autostash ([`git@03b4152:sequencer.c#L4723-L4785`](https://github.com/git/git/blob/03b4152/sequencer.c#L4723-L4785)).

## Key design decisions

### 1. The plan is human-readable, editable text

**Approach**: When interactive rebase starts, it generates a `git-rebase-todo`, one instruction plus one commit per line, for example `pick abc123 fix login`; the instruction set includes pick, reword, squash into the previous, exec a command, label, reset, merge, update-ref, drop, and so on ([`git@03b4152:sequencer.c#L1825-L1841`](https://github.com/git/git/blob/03b4152/sequencer.c#L1825-L1841)). The user edits this text in an editor, which is editing the plan. After editing, Git compares the plan before and after, finds deleted commits, and ignores, warns, or errors according to configuration, to prevent accidental deletion ([`git@03b4152:rebase-interactive.c#L176-L234`](https://github.com/git/git/blob/03b4152/rebase-interactive.c#L176-L234)).

**Why**: The simplest interface for letting users change the plan is to hand the plan itself to them. A text format needs no special UI, works with any editor, and can be generated and rewritten by scripts. The "loss check" after editing turns the most common human error (accidentally deleting a line) into configurable protection.

**Cost**: The semantics of the text plan is decided by the parser, and users may write a plan that is syntactically valid but wrong in intent; the instruction set keeps growing (label, reset, merge are used to replay merges), so the learning cost rises with it.

### 2. Write the ledger first, then execute: persist before every step

**Approach**: Before executing a step, `save_todo` atomically rewrites "the remaining todo" with a lock file, then appends the current step to `done` ([`git@03b4152:sequencer.c#L3692-L3732`](https://github.com/git/git/blob/03b4152/sequencer.c#L3692-L3732)). The comment stresses that a line is moved from todo to done "before any relevant user operation" ([`git@03b4152:sequencer.c#L76-L106`](https://github.com/git/git/blob/03b4152/sequencer.c#L76-L106)). The progress counter (which step, of how many) is also a separate file.

**Why**: This is the write-ahead log idea: before performing an action that may fail or need interruption, persist "I am doing this step". Afterwards, whether it is a conflict, a user interrupt, or a process crash, the next process that opens the state directory knows which step it stopped at and what remains. Rewriting todo with a lock file plus rename (see the lock-file protocol in [[refs-and-index]]) guarantees that the todo file itself is never half-written.

**Cost**: Every step writes several files, adding I/O when there are many steps; "moved to done" does not mean "completed", and on resume one must combine the working tree state to judge whether the step is really done (for example, whether conflicts remain unresolved).

### 3. The process is stateless; all options are written as files

**Approach**: Options such as signing, date policy, whether to reschedule exec after failure, and whether to drop redundant commits are all written at the start as files in the state directory; some are a single value, others are just marker files where "existence means true". The new process started by `--continue` checks these files one by one through `read_populate_opts` and rebuilds exactly the same options ([`git@03b4152:sequencer.c#L3254-L3364`](https://github.com/git/git/blob/03b4152/sequencer.c#L3254-L3364)).

**Why**: When the user runs `git rebase --continue`, they will not, and should not, repeat the original command-line arguments. Writing the options into the state lets any subsequent process get exactly the same behavior; it also lets users and scripts directly see "which options this rebase used".

**Cost**: Every new option requires writing both "save" and "restore" code, and missing either one changes behavior after `--continue`; the state file format also becomes an interface that must stay compatible (continuing a rebase started by an older version after upgrading Git).

### 4. Before aborting, confirm no one touched the scene

**Approach**: After each step, `update_abort_safety_file` writes the current HEAD into `abort-safety` ([`git@03b4152:sequencer.c#L633-L645`](https://github.com/git/git/blob/03b4152/sequencer.c#L633-L645)). When the user runs `--abort`, `rollback_is_safe` compares the recorded HEAD with the current HEAD: only if they are equal does it perform the rollback; if they differ, it means the user made commits or moved HEAD midway, and it only prints the warning "you seem to have moved HEAD, not rolling back, please check" rather than force-resetting ([`git@03b4152:sequencer.c#L3518-L3540`](https://github.com/git/git/blob/03b4152/sequencer.c#L3518-L3540), [`git@03b4152:sequencer.c#L3578-L3625`](https://github.com/git/git/blob/03b4152/sequencer.c#L3578-L3625)).

**Why**: "Giving up" is a destructive operation: it resets the branch back to where it started. If the user did extra work during the pause, a blind rollback would turn that work into unreachable objects. Comparing "the last state I knew" with "the current state" is optimistic concurrency control applied to human-computer interaction (the same idea as the compare-and-swap of refs in [[refs-and-index]]).

**Cost**: When an inconsistency is detected, the system chooses to do nothing and leaves the cleanup to the user, who may be left in an intermediate state where "the operation was not fully abandoned".

### 5. Only one operation in progress at a time

**Approach**: When starting a new rebase, if the state directory already exists, refuse to run and tell the user three choices: continue, skip, or give up the current operation; or manually delete the state directory after confirming there is nothing useful in it. The error message says "I am stopping in case you still have something valuable there" ([`git@03b4152:builtin/rebase.c#L1455-L1473`](https://github.com/git/git/blob/03b4152/builtin/rebase.c#L1455-L1473)). If the working tree has uncommitted changes before starting, they can be stashed automatically and restored after the operation ends ([`git@03b4152:sequencer.c#L4723-L4785`](https://github.com/git/git/blob/03b4152/sequencer.c#L4723-L4785)).

**Why**: The state directory is the entire memory of this operation; overwriting it means losing progress and whatever conflict resolutions the user may have already done. Refusing and explaining why is much safer than cleaning up automatically. Auto-stash turns the precondition "the working tree must be clean" into something the system handles for the user, and guarantees the changes are returned at the end.

**Cost**: A state directory left behind after a crash blocks subsequent operations, and the user needs to understand whether to continue or delete; auto-stash can also conflict on restoration.

## Reusable conclusions

- **For long, interruptible multi-step operations, put both the plan and the progress on disk**: the plan is human-readable, editable text, and the progress is two lists, "done" and "to do".
- **Write the ledger before executing**: before executing a step, move it from to-do to done and atomically rewrite the to-do list.
- **Make the process stateless**: write all options into the state directory at the start and restore them when continuing.
- **Before a destructive "give up", confirm the scene matches the last state the system knows**; if not, stop and do not decide for the user.
- **Allow only one long operation in progress per worktree at a time**, and explain the reason and the way out when refusing.
- **Validate once after a human edits the plan**, to catch the most common mistake (accidental deletion).

**When not to copy this**:

- When there is no human intervention between steps and the whole operation can be completed in one transaction, the on-disk state machine is superfluous; using a transaction directly is simpler and gives stronger atomicity.
- In a system that runs several independent batches concurrently, the global "only one at a time" mutex becomes a bottleneck; each batch needs its own state directory or database row.
- When the plan must be strictly validated by a machine (for example the approval flow of financial batch processing), a freely editable text plan is too risky; use a structured plan format with signatures or approval records.

## Comparison with AOSA

- V2-006-006: AOSA records that Git's earliest scripts existed precisely so that "a merge could be aborted quickly, letting the maintainer merge by hand midway through a patch stream and then continue applying subsequent patches". The sequencer is the complete implementation of this original need today: abort, continue, skip, give up.
- V2-006-074, V2-006-075: AOSA mentions that cherry-pick is used for simple cases. Multi-commit cherry-pick and revert are also driven by the same sequencer (the `sequencer/` state directory).

## Related chapters

- [[git-inspired-architecture]]: resumable operations build on the atomic updates of the L2 pointer layer; the corresponding pattern chapter is [[pattern-immutable-core-mutable-pointers]].
- [[dag-and-merge]]: each pick step is an in-memory three-way merge.
- [[merge-and-conflict-resolution]]: stopping midway to wait for the user to resolve a conflict, and rerere's automatic replay.
- [[notes-and-replace]]: carrying notes across a history rewrite.
- [[refs-and-index]]: lock files and compare-and-swap.
- [[patch-interchange-format]]: a session that applies patches one by one, and the scene check before giving up.
