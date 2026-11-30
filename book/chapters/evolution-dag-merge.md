---
id: evolution-dag-merge
type: practice
topic: VER
genes: ["GIT-VER-001", "GIT-VER-002", "GIT-TXN-001", "GIT-QRY-005", "GIT-EVOL-005"]
label: "Evolution of the commit DAG, merge, and sequencer"
description: "The commit DAG has been Git's history model since 2005. The merge implementation changed three times: recursive merge in C (2006), merge-ort (2020), ort as default (2021), and the deletion of merge-recursive (2025). The sequencer unified revert, cherry-pick, and rebase. The evolution is the clearest example of staged replacement: new implementation behind the old interface, separate default switch, shadow period, then deletion."
---
The commit DAG is the one part of Git that has never been replaced. Commits point to parents, merges have multiple parents, and history is a directed acyclic graph. What changed is how a merge is computed and how multi-step history operations are sequenced. The merge implementation went through three generations in twenty years, and the last transition is the book's best example of a staged rewrite.

## The problem this part solves

A versioned system needs to combine divergent histories. The combination must be deterministic enough to reproduce, conservative enough to leave conflicts for a human, and fast enough for large trees. It also needs to continue a multi-step operation (revert, cherry-pick, rebase) across interruptions. The design problem is to replace the merge algorithm without changing the history model or breaking the commands that depend on it.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-04-18 | [git@175785e5f](https://github.com/git/git/commit/175785e5f) | Commit parsing; the DAG is the history model from the start. |
| 2006-07-08 | [git@6d297f813](https://github.com/git/git/commit/6d297f813) | `merge-recursive` in C: the recursive merge strategy replaces the shell/script era. |
| 2008-02-07 | [git@e1b3a2cad](https://github.com/git/git/commit/e1b3a2cad) | Merge-recursive becomes a builtin, removing the fork/exec boundary. |
| 2012-01-11 | [git@043a4492b3](https://github.com/git/git/commit/043a4492b3) | The sequencer is factored out of `revert`: one state machine for revert, cherry-pick, and later rebase. |
| 2020-10-27 | [git@17e5574b0](https://github.com/git/git/commit/17e5574b0) | `merge-ort` barebones API: a new strategy starts behind the old interface, with an empty implementation. |
| 2021-08-04 | [git@6a5fb96672](https://github.com/git/git/commit/6a5fb96672) | Default merge backend switches from `recursive` to `ort`. |
| 2021-08-30 | [git@8778fa8b4f](https://github.com/git/git/commit/8778fa8b4f) | Merge of `en/ort-becomes-the-default`: the switch is a topic, reviewable and revertible. |
| 2025-04-08 | [git@75cd9ae05f](https://github.com/git/git/commit/75cd9ae05f) | Recursive merges in merge/sequencer switch over to ort. |
| 2025-04-08 | [git@ad45b327c0](https://github.com/git/git/commit/ad45b327c0) | `merge-recursive.[ch]` deleted (4,080 lines removed); the old design is retired, not kept as a fallback. |

## Turning points

### Recursive merge in C (2006–2008)

The first merge strategies were scripts or external programs. `merge-recursive` in C (2006) moved the recursive strategy into the main binary, and the builtin conversion (2008) removed the fork/exec boundary. The recursive strategy handles multiple merge bases by recursively merging them first; it is the behavior most users associate with `git merge`. The cost is complexity: the implementation is thousands of lines and has many conflict cases.

### The sequencer (2012)

The sequencer factors the state machine out of `revert`. It records the operation, the current step, and the original head in `.git/sequencer/`, so an interrupted revert or cherry-pick can continue or abort. Rebase later reuses the same machinery. This is a reusable design: a multi-step operation that can be interrupted writes its plan and progress to disk, and checks the scene before abandoning.

### merge-ort: a new implementation behind the old interface (2020)

`merge-ort` begins as an empty implementation of the existing merge API. The point is not that it is empty; the point is that it is callable through the same interface, so the existing tests and callers can exercise it while it grows. This is the first stage of a staged replacement: bring the new implementation up behind the old contract, and compare it against the old behavior.

### The default switch as its own step (2021)

The switch from `recursive` to `ort` is a separate topic (`en/ort-becomes-the-default`), not a side effect of the rewrite. A user or script that names `recursive` explicitly still gets the old behavior; only the default changes. The switch can be reverted independently if a regression appears. This separation is what makes the transition reviewable.

### Shadow period and deletion (2021–2025)

The old `merge-recursive` implementation survives for four years after the default switch. During that period, both implementations are tested and bugs can be compared. In 2025 the remaining internal callers switch to ort, and `merge-recursive.[ch]` is deleted in one commit that removes 4,080 lines. The deletion is the final stage: keeping the old path forever would double the test surface and let the old path drift.

## What the evolution teaches

- **Rewrite behind the same interface.** `merge-ort` began as an empty implementation of the existing merge API, so it could be tested against the old strategy before it was trusted.
- **Default switches are separate, reversible events.** The 2021 switch is its own topic, not a side effect of the rewrite.
- **Delete the old path after a shadow period.** The old strategy survived four years after the default switch, then was removed in one commit.
- **A state machine shared by many commands is a leverage point.** The sequencer let revert, cherry-pick, and rebase share conflict and continuation semantics.
- **A history model can be stable while its algorithms change.** The DAG did not change; the merge implementation changed three times.

## Design lessons and boundaries

- **A correctness-critical rewrite needs a differential test suite and a long shadow period.** Switching the default on day one would have made every merge a beta test.
- **Keeping the old implementation forever is not safety.** It is an untested fallback that drifts; once the new path is trusted, delete the old one.
- **Separate the operation state machine from the operation.** The sequencer's plan/progress format is reusable across revert, cherry-pick, and rebase.
- **When not to stage a replacement:** a small, self-contained algorithm with one caller does not need a years-long shadow period; one differential test and a switch are enough.

## Related chapters

- [[dag-and-merge]] — the current DAG, merge base, and ort.
- [[merge-and-conflict-resolution]] — merge drivers, conflict classes, and rerere.
- [[resumable-operations-sequencer]] — the sequencer's on-disk state machine.
- [[pattern-causal-history-dag]] — the reusable DAG pattern.
- [[evolution-refs]] — the other part with a staged backend replacement.
