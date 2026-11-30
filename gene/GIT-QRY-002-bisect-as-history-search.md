---
id: GIT-QRY-002
topic: QRY
checklist_row: 42
title: "Bisect as a binary search over history"
chapters: [bisect-debugging-as-query]
description: "Turn which change introduced a problem into a mechanical query: take the reachable-from-bad minus reachable-from-good candidate set, choose the point whose ancestor count is nearest half, check the premise, allow undecidable versions, store state as a private ref plus a replayable log, and drive an external checker by exit code."
born: 2026-11-30
---

## The design question

Between a known good version and a known bad one lie thousands of changes, and testing them one by one is too slow. A binary search needs a midpoint, but history is a graph with merges where position means nothing, some versions cannot be tested at all, the premise "good is an ancestor of bad" may be false, and the process spans many rounds and may be interrupted. The design question is how to make location a robust, automatable query that handles this practical mess instead of assuming a clean line.

## Git's answer

Each round builds the candidate set with the general traversal engine: commits reachable from the bad version and from no good version, optionally limited to given paths. The midpoint is defined by information content: for each candidate, compute how many candidates it reaches (including itself), and pick the one nearest half the total; on large sets a point within about one thousandth of half is accepted without further computation. Before starting, the code checks that the good versions really are ancestors of the bad one; if not, it asks the user to test the merge base, and if the merge base is itself bad it explains that the problem was fixed rather than introduced and stops rather than report a misleading first-bad commit.

A version can be marked skipped; skipped commits are filtered out, and when the best point is skipped the code shifts along the candidate list by a pseudo-random offset so a run of untestable versions can be routed around reproducibly. State is two things: per-worktree private refs under `refs/bisect/` for the marked versions, and a replayable command log so a mis-marked round can be deleted and replayed. Automated mode runs any command and maps its exit code to good, bad, skip, or abort, and validates the script itself when the first round returns the codes for command-not-found.

## Evidence

- `git@03b4152:bisect.c#L675-L698` — the candidate set is computed as a traversal from the bad version excluding all good ones, with an optional path limit.
- `git@03b4152:bisect.c#L281-L398` — each candidate's weight counts the candidates it reaches and the point nearest half is chosen.
- `git@03b4152:bisect.c#L798-L829` — when the merge base is itself bad, the situation is explained and the search stops.
- `git@03b4152:bisect.c#L598-L673` — skipped commits are filtered out and a pseudo-random offset replaces the best point.
- `git@03b4152:builtin/bisect.c#L372-L418` — each mark writes a ref plus a replayable command line to the log.
- `git@03b4152:refs.c#L880-L885` — `refs/bisect/` is a per-worktree private namespace.
- `git@03b4152:builtin/bisect.c#L1351-L1477` — automated mode maps exit codes to decisions and validates the checker on the not-executable codes.

## Cost

Each round repeats the traversal, a noticeable cost on very large history. The partition assumes the problem, once introduced, stays; if it is fixed and reintroduced the search returns only one of the transitions. Premise checks add rounds when several merge bases must be tested. Skipping deviates from the optimal midpoint and grows the round count, and if the skipped region covers the introduction point only a range can be given. During a session the worktree is occupied, and state files need explicit cleanup after an abnormal exit. The result depends entirely on the quality of the test script, and a flaky test silently steers the search to the wrong side.

## When not to

- Versions cannot be reproduced independently, for example because they depend on external state or irreversible migrations: checking out an old version does not hold.
- The problem is intermittent and test results are uncertain: stabilize the test first or use statistical methods.
- The problem is caused by a combination of changes and no single one triggers it: binary search finds only the one that completed the conditions last.
- A ledger where the state at each point cannot be rebuilt cheaply: build periodic balance checkpoints first.

## Related genes

- [GIT-QRY-001](GIT-QRY-001-history-query-engine.md) — the candidate set is one call to the general traversal engine.
- [GIT-TXN-001](GIT-TXN-001-resumable-multi-step-operations.md) — the same replayable-plan idea stores this multi-round session.
- [GIT-CONC-003](GIT-CONC-003-multi-session-shared-store.md) — why the session state lives in a per-worktree private namespace.
- [GIT-VER-001](GIT-VER-001-history-dag.md) — the merge base the premise check computes.
