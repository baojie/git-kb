---
id: bisect-debugging-as-query
type: query
topic: QRY
genes: [GIT-QRY-002]
label: "bisect: which change introduced the problem, as a binary search over history"
description: "With an immutable, replayable history, which change introduced a problem is no longer a guess but a query that can be executed mechanically: given one bad version and several good ones, bisect repeatedly picks a commit that halves the candidate set on the graph between them for a person or a script to test; it reuses the general history traversal for the candidate set, finds the midpoint on the DAG by the number of reachable ancestors rather than by linear position, first checks the premise that the good versions really are ancestors of the bad one, allows marking a version as undecidable and offsets past it with a pseudo-random shift, stores state as a per-worktree private ref plus a replayable log, and its automated mode talks to any test script through an exit-code protocol."
---
If a history is immutable and every version can be checked out in full, it is not only a record but a machine that can return to any moment. bisect is one of the most valuable uses of that machine: the system worked yesterday and is broken today, with thousands of changes in between — which one is the cause? The answer needs nobody to understand those thousands of changes, only a way to decide whether a version is good or bad, and then a dozen or so tests. For a ledger system the same question is from which entry the balance stops reconciling, or after which configuration change this rule stopped working. This chapter looks at how Git turns this into a robust, automatable query, focusing on how it handles the practical mess: history is not a line, some versions cannot be tested at all, the tester makes mistakes, and the process gets interrupted.

## The problem it solves

- With a known bad version and a known good version and many changes in between, testing one by one is too slow.
- History is a graph with branches and merges, not a linear sequence, so midpoint has no direct definition.
- The good version the user gives may not be an ancestor of the bad version at all, in which case the premise of binary search does not hold.
- Some versions cannot be tested (they do not compile, dependencies are missing) and cannot simply be counted as good or bad.
- Pinpointing takes a dozen rounds, may be interrupted, and a round may be marked wrong.
- Testing should ideally be handed to a script and run unattended.
- The pinpointing should not disturb ordinary branches and other worktrees.

## Code map

- Candidate set: use the general traversal engine to find commits reachable from the bad version and not reachable from any good version, optionally with a path limitation ([`git@03b4152:bisect.c#L675-L698`](https://github.com/git/git/blob/03b4152/bisect.c#L675-L698)).
- Choosing the midpoint: for each candidate commit, compute how many commits in the candidate set it reaches (including itself), and pick the one closest to half; when there are many candidates, a point within about one thousandth of half is accepted ([`git@03b4152:bisect.c#L281-L398`](https://github.com/git/git/blob/03b4152/bisect.c#L281-L398), [`git@03b4152:bisect.c#L110-L140`](https://github.com/git/git/blob/03b4152/bisect.c#L110-L140)); estimate the remaining steps ([`git@03b4152:bisect.c#L1173-L1185`](https://github.com/git/git/blob/03b4152/bisect.c#L1173-L1185)).
- Premise check: if a good version is not an ancestor of the bad version, test their merge base first ([`git@03b4152:bisect.c#L859-L889`](https://github.com/git/git/blob/03b4152/bisect.c#L859-L889), [`git@03b4152:bisect.c#L920-L970`](https://github.com/git/git/blob/03b4152/bisect.c#L920-L970)); if the merge base itself is bad, explain and stop ([`git@03b4152:bisect.c#L798-L829`](https://github.com/git/git/blob/03b4152/bisect.c#L798-L829)).
- Skipping: filter commits marked as skipped out of the candidates; when the best point is skipped, pick another at a pseudo-random offset ([`git@03b4152:bisect.c#L598-L673`](https://github.com/git/git/blob/03b4152/bisect.c#L598-L673)).
- State: the bad version is stored as `refs/bisect/<term>`, each good or skipped version as a ref with an object ID suffix, and a replayable command line is appended to the log ([`git@03b4152:builtin/bisect.c#L372-L418`](https://github.com/git/git/blob/03b4152/builtin/bisect.c#L372-L418)); customizable terms ([`git@03b4152:bisect.c#L1006-L1034`](https://github.com/git/git/blob/03b4152/bisect.c#L1006-L1034)); `refs/bisect/` is a per-worktree private ref ([`git@03b4152:refs.c#L880-L885`](https://github.com/git/git/blob/03b4152/refs.c#L880-L885)).
- Automated mode: run the given command and use its exit code to decide good, bad, skip, or abort; if the first round yields 126 or 127, first validate the script itself on a known good version ([`git@03b4152:builtin/bisect.c#L1351-L1477`](https://github.com/git/git/blob/03b4152/builtin/bisect.c#L1351-L1477)).

## Key design decisions

### 1. The candidate set is just a history query

**Approach**: At the start of each round, bisect takes the current bad version as the starting point and all good versions as exclusion points, hands them to the general traversal engine, and gets the set of commits reachable from the bad version but from no good version; when the user gives paths, the same path limitation is passed in, keeping only commits that touched those paths ([`git@03b4152:bisect.c#L675-L698`](https://github.com/git/git/blob/03b4152/bisect.c#L675-L698)).

**Why**: Between which two changes the problem was introduced and which commits does this branch have that the other does not are the same kind of query (see [[revision-walk-and-pathspec]]). By reusing the traversal engine, bisect itself needs to know nothing about graph traversal, path pruning, or the commit graph acceleration; those capabilities come for free. The path limitation is especially useful here: if the problem is known to be in a certain module, the candidate set can first shrink by one or two orders of magnitude.

**Cost**: Each round repeats the traversal; on a very large history that alone is a noticeable cost (mitigated by [[commit-graph-reachability]]).

### 2. Finding the midpoint on the graph: by reachable ancestors, not by position

**Approach**: For each candidate commit, compute how many commits in the candidate set are its ancestors (including itself), called its weight, and choose the one whose weight is closest to half the total number of candidates. This way, whether it is judged good or bad, about half the candidates can be eliminated. When there are many candidates, an exact half is not required: if the weight is within 1/1024 of the total from half, it is accepted immediately without further computation ([`git@03b4152:bisect.c#L281-L398`](https://github.com/git/git/blob/03b4152/bisect.c#L281-L398), [`git@03b4152:bisect.c#L110-L140`](https://github.com/git/git/blob/03b4152/bisect.c#L110-L140)).

**Why**: In a linear history the midpoint is the middle one; in a graph with merges, middle must be defined by information content: the two outcomes of a test should eliminate as equal a number of candidates as possible. If a commit is judged good, all its ancestors can be eliminated; if bad, the problem is among its ancestors (including itself). So a commit whose ancestor count is near half discriminates best. The relaxation to near half is enough is because computing every commit's weight exactly is expensive on a large graph, while being off by one thousandth hardly affects the total number of rounds.

**Cost**: This partition assumes that once introduced, the problem stays. If the problem is introduced, fixed, and introduced again, binary search still gives an answer, but only one of the transition points.

### 3. Check the premise first: the good must be an ancestor of the bad

**Approach**: Binary search requires every good version to be an ancestor of the bad version. bisect checks this before starting; if it does not hold, it first computes their merge base and asks the user to test the merge base ([`git@03b4152:bisect.c#L920-L970`](https://github.com/git/git/blob/03b4152/bisect.c#L920-L970), [`git@03b4152:bisect.c#L859-L889`](https://github.com/git/git/blob/03b4152/bisect.c#L859-L889)). If the merge base itself is bad, then the situation is the opposite of what the user believes: the problem was not introduced between good and bad but fixed between the merge base and the good version; bisect explains this in a paragraph and stops, rather than continuing to give a misleading result ([`git@03b4152:bisect.c#L798-L829`](https://github.com/git/git/blob/03b4152/bisect.c#L798-L829)). Once the check passes, a mark is recorded and later rounds do not repeat it.

**Why**: When the user says 1.0 is good and main is bad, 1.0 may be on another maintenance branch that carries fixes main does not have. Binarily searching among the commits reachable from main but not from 1.0 would then find a first bad commit that is entirely an artifact. Testing the merge base turns an implicit assumption into an explicit step; when the assumption fails the system tells the user what the real situation is. A query tool should check its own premises, which matters far more than outputting a seemingly definite wrong answer.

**Cost**: Sometimes several merge bases must be tested, adding a few rounds.

### 4. Allow undecidable, and route around it

**Approach**: The user can mark a version as skipped. When choosing the point, skipped commits are first filtered out of the candidates; if the best point happens to be skipped, the code does not simply take the next one but shifts a distance along the candidate list by a pseudo-random number determined by a counter and picks from there ([`git@03b4152:bisect.c#L598-L673`](https://github.com/git/git/blob/03b4152/bisect.c#L598-L673)). When all remaining candidates are skipped and nothing can be distinguished, bisect lists all possible commits and says it cannot narrow it further ([`git@03b4152:bisect.c#L708-L725`](https://github.com/git/git/blob/03b4152/bisect.c#L708-L725)).

**Why**: Real history always has versions that cannot be tested: a build failure, or another defect unrelated to the problem blocking the test. Forcing the user to choose between good and bad pollutes the result. Skipped commits often come in runs (a build error usually lasts several commits before it is fixed), so trying again right next to a skipped point most likely still cannot be tested; jumping farther is more likely to land in a testable region. Pseudo-random rather than truly random makes the whole process produce the same sequence when replayed.

**Cost**: Deviating from the optimal midpoint means each round no longer eliminates half, so the number of rounds grows; when the skipped region happens to cover the point where the problem was introduced, only a range can be given.

### 5. State is a private ref plus a replayable log

**Approach**: Every mark writes two things: a ref (one for the bad version, one each for good and skipped versions, with the object ID in the name), and a line appended to a log file, first a comment line with the commit summary, then a line with the command equivalent to the user's input ([`git@03b4152:builtin/bisect.c#L372-L418`](https://github.com/git/git/blob/03b4152/builtin/bisect.c#L372-L418)). These refs live under `refs/bisect/`, a namespace private to each worktree ([`git@03b4152:refs.c#L880-L885`](https://github.com/git/git/blob/03b4152/refs.c#L880-L885)). The log can be replayed as a whole to restore or correct a session. The words good and bad can be replaced with custom terms ([`git@03b4152:bisect.c#L1006-L1034`](https://github.com/git/git/blob/03b4152/bisect.c#L1006-L1034)).

**Why**: Storing the marks as refs puts the marked commits under the protection of the garbage-collection rules and lets every existing tool see the state. Under a per-worktree private prefix, two worktrees can hunt different problems at the same time, and the temporary marks are never pushed (see [[worktrees-shared-repo]]). The log is a sequence of commands rather than a dump of internal state, so a person can read and edit it: if round seven was marked wrong, delete that line and replay, no need to start over; it is also a record one can send to someone else to reproduce (the same write the plan to disk approach as in [[resumable-operations-sequencer]]). Custom terms exist because the tool is not used only for finding defects: when finding which change made this fast, the words good and bad would make people mark the direction backwards.

**Cost**: During the session the worktree stays on some commit in history and cannot do other work (unless another worktree is opened); the state files must be cleaned up explicitly after an abnormal exit.

### 6. Hand testing to a script with an exit-code protocol

**Approach**: In automated mode, bisect runs the user's command on each candidate version and uses the exit code to decide the next step: 0 means good, 125 means skip, other values from 1 to 127 mean bad, and less than 0 or at least 128 aborts the whole session. If the first round yields 126 or 127 (the codes a shell uses for cannot execute and command not found), bisect does not take them directly as bad but first runs the same command on a known good version: if the good version yields the same code, the script itself is broken and bisect reports an error and stops ([`git@03b4152:builtin/bisect.c#L1351-L1477`](https://github.com/git/git/blob/03b4152/builtin/bisect.c#L1351-L1477)).

**Why**: By leaving how to decide good or bad entirely to an external command, bisect can combine with any testing means: compile and run tests, compare output, measure elapsed time. The exit code is the plainest and most universal inter-process protocol. Reserving one code for skip lets a script say I cannot compile this version; treating 128 and above as abort is because that usually means the test process was killed by a signal rather than that the test reached a conclusion. The extra check for 126 and 127 prevents a script with a wrong path from judging every version bad and then solemnly reporting the earliest commit as the culprit: an automated query especially needs to check whether the checking tool itself is usable.

**Cost**: The result depends entirely on the quality of the test script; a flaky test (sometimes good, sometimes bad) steers the binary search to the wrong side without any warning.

## Reusable conclusions

- **When history is immutable and every version is reproducible, which change caused it is a query that can be executed mechanically**; it deserves a first-class tool rather than having people dig through logs and guess.
- **Bisect on a graph, defining the midpoint by how many candidates one judgement can eliminate**; at large scale an approximate midpoint is enough.
- **A query tool must first check its own premises**, and when they do not hold, explain the real situation instead of giving a seemingly definite answer.
- **Allow undecidable as a third answer**, and route around runs of undecidable regions reproducibly.
- **Store the state of a multi-round process as a readable, editable, replayable command log**, so a wrong step can be corrected without starting over; keep temporary state in a private namespace that is never shared.
- **Use the simplest protocol with an external checker** (exit codes), reserve dedicated values for skip and abort, and validate the checker itself at the start.
- **Make the terms replaceable**: when a tool's abstraction is wider than its original use, let the user name the two ends.

**When not to copy this**:

- When versions cannot be reproduced independently (they depend on external state, database migrations are irreversible, the environment changes over time), checking out an old version and testing does not hold, and the conclusion of binary search is untrustworthy.
- When the problem is intermittent and test results are uncertain, you cannot bisect directly; either make the test stable first (run it several times and take a conclusion) or switch to statistical methods.
- When the problem is caused by a combination of several changes and no single one triggers it, binary search finds only the one that completed the conditions last, and a person must continue the analysis.
- When locating from which entry the books stop balancing in a ledger, if the state at each point in history cannot be rebuilt cheaply, first build checkpoints (periodic balance snapshots), otherwise every round of testing costs too much.

## Comparison with AOSA

- V2-006-062, V2-006-063: AOSA introduces the DAG that commits form and what it means for tools. bisect is a direct capability that the DAG plus content addressing gives: any historical version can be checked out exactly and tested.
- V2-006-080: AOSA mentions Git's toolbox-style design. bisect's automated mode is exactly this style: it is only responsible for navigating history, and judging good or bad is left to any external command.

## Related chapters

- [[git-inspired-architecture]]: bisect is a query tool built on the L1 history layer; the corresponding pattern chapter is [[pattern-causal-history-dag]].
- [[revision-walk-and-pathspec]]: the general traversal and path limitation used by the candidate set.
- [[dag-and-merge]]: computing the merge base.
- [[worktrees-shared-repo]]: why `refs/bisect/` is private to each worktree.
- [[resumable-operations-sequencer]]: another example of writing a multi-step process as a replayable plan.
- [[commit-graph-reachability]]: making each round's traversal faster.
- [[undo-safety-net]]: the guarantee of returning to the original position after the session.
- [[test-harness]]: where reliable test scripts come from.
- [[blame-line-attribution]]: after locating the commit, trace each line's origin.
