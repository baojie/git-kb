---
id: blame-line-attribution
type: query
topic: QRY
genes: [GIT-QRY-004, GIT-QRY-005]
label: "blame: line-by-line attribution is computed, not stored"
description: "Git does not record who wrote a line; it stores only the full content of each version, so per-line attribution is derived from history at query time. Starting from the final version it charges every line to the newest commit, then repeatedly compares the lines under a commit with its parent version and hands responsibility for every line already present in the parent to the parent commit, leaving only the lines that cannot be handed off; with several parents it tries each in turn, for renames it looks under the old name first and only then by rename, it lets an ignore list carry responsibility through formatting commits and marks lines it cannot pass, it can find moved or copied lines in other files of the same commit, and it streams results out as soon as they are determined."
---
Who wrote this line, and in which change, is one of the most frequently asked questions in audit and debugging. The intuitive approach is to record the author of each line when writing, but that means the storage format must understand lines, every edit must maintain those annotations, and once an annotation is wrong there is no way to correct it. Git went the opposite way: the storage layer has only immutable full snapshots (see [[object-model]]), and **per-line attribution is a query, re-derived from history every time**. This comes from the same trade-off as renames are inferred in [[rename-detection]]: do not record at write time what can be derived from the data. The benefit is that the attribution rules can keep improving and be adjusted as needed (ignoring certain commits, recognizing moves and copies) without changing a single byte of history data; the cost is computation on every query. The corresponding questions in a ledger are which entries does each part of this balance come from, and which change set the current value of this configuration.

## The problem it solves

- For the current version of a file, point out in which commit each line was last changed.
- History is not a line: merge commits have several parents, and a line may come from any of them.
- A file may be renamed during history.
- Commits that reformat the whole repository or do bulk replacements steal attribution for many lines while contributing nothing to understanding the code.
- A block of code is moved from one place to another, or copied from another file; a line-based comparison counts it as newly written.
- On a large file with a long history, the full computation may be slow, and the interface needs partial results as early as possible.
- Uncommitted modifications in the working tree must also be able to take part.

## Code map

- Main loop: take a commit from the priority queue, find the suspects among the lines still pending under it, and pass responsibility to the parent commits; whatever cannot be passed is owned by this commit, and the caller is notified at that point ([`git@03b4152:blame.c#L2588-L2650`](https://github.com/git/git/blob/03b4152/blame.c#L2588-L2650)).
- Passing to parents: first look for all parents by the original path, then by rename; if some parent has exactly the same file content, hand everything over at once; then diff each parent in turn and pass over unchanged lines; for ignored commits do one more lenient pass; optionally look for moves and copies ([`git@03b4152:blame.c#L2416-L2582`](https://github.com/git/git/blob/03b4152/blame.c#L2416-L2582)).
- Locating the file in a parent: by path ([`git@03b4152:blame.c#L1325-L1416`](https://github.com/git/git/blob/03b4152/blame.c#L1325-L1416)), by rename ([`git@03b4152:blame.c#L1422-L1459`](https://github.com/git/git/blob/03b4152/blame.c#L1422-L1459)); a changed-path Bloom filter skips commits that did not touch the path ([`git@03b4152:blame.c#L1275-L1303`](https://github.com/git/git/blob/03b4152/blame.c#L1275-L1303)).
- Moves and copies: find moved lines within the same file in the parent ([`git@03b4152:blame.c#L2159-L2202`](https://github.com/git/git/blob/03b4152/blame.c#L2159-L2202)), and copied lines in other files of the parent ([`git@03b4152:blame.c#L2236-L2336`](https://github.com/git/git/blob/03b4152/blame.c#L2236-L2336)).
- Ignore list: read the list files given by configuration and on the command line ([`git@03b4152:builtin/blame.c#L933-L955`](https://github.com/git/git/blob/03b4152/builtin/blame.c#L933-L955), [`git@03b4152:builtin/blame.c#L764-L782`](https://github.com/git/git/blob/03b4152/builtin/blame.c#L764-L782)); lines changed by an ignored commit are matched to the corresponding parent lines by fuzzy matching ([`git@03b4152:blame.c#L1696-L1727`](https://github.com/git/git/blob/03b4152/blame.c#L1696-L1727)); the options and markers are described in ([`git@03b4152:Documentation/blame-options.adoc#L119-L137`](https://github.com/git/git/blob/03b4152/Documentation/blame-options.adoc#L119-L137)).
- Uncommitted content: construct a fake commit whose author is written as not yet committed ([`git@03b4152:blame.c#L215-L226`](https://github.com/git/git/blob/03b4152/blame.c#L215-L226)).
- Streaming output: print each attribution as soon as it is determined ([`git@03b4152:builtin/blame.c#L280-L296`](https://github.com/git/git/blob/03b4152/builtin/blame.c#L280-L296)).

## Key design decisions

### 1. Work backwards from the result: first charge everything to the newest commit, then hand it back step by step

**Approach**: The algorithm starts from the version being queried and tentatively records every line of the file under that commit, calling them its suspects. Then it repeats: take a commit that still has suspect lines, diff those lines against the same file in its parent commits; lines the diff shows as unchanged have their responsibility handed to the parent commit, and the remaining lines that cannot be handed off are confirmed as this commit's responsibility ([`git@03b4152:blame.c#L2588-L2650`](https://github.com/git/git/blob/03b4152/blame.c#L2588-L2650), [`git@03b4152:blame.c#L2416-L2582`](https://github.com/git/git/blob/03b4152/blame.c#L2416-L2582)). Commits are processed from a priority queue ordered by time.

**Why**: The backwards direction matches the question: the user asks where these current lines come from, so only surviving lines need to be traced, and content that appeared in history but was later deleted is never looked at. Each step's work is proportional to the number of lines not yet attributed, so as more lines are pinned down later steps get lighter; once every line has an attribution the algorithm can stop and need not go to the end of history. Using a diff to decide whether a line already exists in the parent version reuses comparison ability the system already has and needs no dedicated storage.

**Cost**: The result depends on the diff algorithm's judgment: for the same change, a different diff algorithm may decide that different lines are unchanged, and the attribution changes with it. It answers when this line of text was last changed; a commit that only changed whitespace or punctuation becomes the owner of that line.

### 2. Several parents: hand over as a whole when possible

**Approach**: At a merge commit, first locate the corresponding file in each parent. If some parent has exactly the same file content as the current one (equal content ID), hand all suspects to it in one go and end this step. Otherwise diff each parent in order and pass over unchanged lines until none remain; a parent with the same content is processed only once ([`git@03b4152:blame.c#L2416-L2582`](https://github.com/git/git/blob/03b4152/blame.c#L2416-L2582)).

**Why**: For most files in most merges, the merge simply takes one side's version as is. Content addressing turns that check into a single ID comparison (see [[pattern-content-addressed-store]]), and when it holds no diff is needed at all, so merge commits are crossed almost for free and attribution lands on the branch that actually made the change. Only files changed on both sides need to be compared parent by parent, and then what stays under the merge commit is exactly the lines newly written while resolving the conflict.

**Cost**: The order in which parents are processed affects which side gets identical lines present on both; an octopus merge with many parents requires trying every one.

### 3. Locating a file in two passes: by original name first, then by rename

**Approach**: Locating the file in the parents is done in two passes: the first pass looks only for the same path; only for parents where the first pass found no corresponding file does the second pass start rename detection. The source comment explains that the first pass is an optimization for the common case ([`git@03b4152:blame.c#L2416-L2582`](https://github.com/git/git/blob/03b4152/blame.c#L2416-L2582), [`git@03b4152:blame.c#L1325-L1416`](https://github.com/git/git/blob/03b4152/blame.c#L1325-L1416), [`git@03b4152:blame.c#L1422-L1459`](https://github.com/git/git/blob/03b4152/blame.c#L1422-L1459)). Before the path lookup, the changed-path Bloom filter is asked whether this commit touched this path; a negative answer means the file in the parent is identical to the current one ([`git@03b4152:blame.c#L1275-L1303`](https://github.com/git/git/blob/03b4152/blame.c#L1275-L1303)).

**Why**: Rename detection compares content similarity and is expensive (see [[rename-detection]]); yet most commits in history did not rename the file, or did not touch it at all. Putting the cheap check first and doing the expensive one only when necessary is what lets this algorithm work on a long history. The Bloom filter lets a commit that did not touch this file skip reading even the tree (see [[commit-graph-reachability]]).

**Cost**: Rename tracking depends on a similarity threshold; a rename with large changes is lost, and attribution stops at the rename commit.

### 4. Ignore list: let responsibility pass through meaningless commits, and mark where it cannot pass

**Approach**: You can give a list of commits to ignore, either one by one on the command line or in a file that a configuration points to ([`git@03b4152:builtin/blame.c#L933-L955`](https://github.com/git/git/blob/03b4152/builtin/blame.c#L933-L955), [`git@03b4152:builtin/blame.c#L764-L782`](https://github.com/git/git/blob/03b4152/builtin/blame.c#L764-L782)). When processing a commit on the list, lines that remain under it after the normal hand-off get another pass: fuzzy matching guesses which parent lines they correspond to, and responsibility is passed further up ([`git@03b4152:blame.c#L2416-L2582`](https://github.com/git/git/blob/03b4152/blame.c#L2416-L2582), [`git@03b4152:blame.c#L1696-L1727`](https://github.com/git/git/blob/03b4152/blame.c#L1696-L1727)). The documentation says the effect is as if this change never happened, and provides two markers: lines that the ignored commit changed but whose attribution was passed to another commit can be marked with `?`; lines that really cannot be attributed to another commit can be marked with `*` ([`git@03b4152:Documentation/blame-options.adoc#L119-L137`](https://github.com/git/git/blob/03b4152/Documentation/blame-options.adoc#L119-L137)).

**Why**: An automatic reformat of the whole repository turns every line's attribution into that one commit, and per-line attribution then contributes nothing to understanding the code. Because attribution is computed rather than stored, ignoring some commits only needs a change to the query rules, and history itself needs no modification; the list file can be committed to the repository and shared by the team. This is the most direct payoff of the infer, do not store choice. Marking the results of passing through explicitly is just as important: passing through relies on guessing, and the reader should know which lines' attribution is approximate and which have no home at all.

**Cost**: Fuzzy matching can guess wrong; the ignore list is written with commit IDs and becomes invalid once history is rewritten; abusing it can erase a substantive change from attribution, so the list itself must be reviewed.

### 5. An optional deeper layer: recognize moves and copies

**Approach**: Lines that remain under a commit after the normal hand-off can get two more kinds of lookup: find identical line blocks within the same file in the parent (moves inside the file), and find identical line blocks in other files of the parent (moves or copies across files). Both have a minimum match length threshold, and blocks that are too short are not considered ([`git@03b4152:blame.c#L2159-L2202`](https://github.com/git/git/blob/03b4152/blame.c#L2159-L2202), [`git@03b4152:blame.c#L2236-L2336`](https://github.com/git/git/blob/03b4152/blame.c#L2236-L2336), [`git@03b4152:blame.c#L2416-L2582`](https://github.com/git/git/blob/03b4152/blame.c#L2416-L2582)).

**Why**: When a refactor moves a block of code elsewhere, a line-based comparison treats it as deleted and newly written, and attribution lands on the person who did the refactor. Tracking content instead of position can answer a more valuable question: who originally wrote this logic. The storage model is content-centric (see [[object-model]]), which makes finding the same content elsewhere natural and feasible. It is made optional because it is clearly slower, especially cross-file lookup, which must check the other files the commit touched.

**Cost**: Computation grows a lot; short or very common line blocks (blank lines, a lone brace) produce false matches, hence the length threshold, whose value is empirical.

### 6. Deliver results as soon as they exist: streaming output

**Approach**: In incremental mode, every time a block of lines gets its attribution, one record is printed immediately (commit ID, line numbers in the original and final files, number of lines) and the output is flushed; the commit's details are attached only the first time it appears ([`git@03b4152:builtin/blame.c#L280-L296`](https://github.com/git/git/blob/03b4152/builtin/blame.c#L280-L296), [`git@03b4152:blame.c#L2588-L2650`](https://github.com/git/git/blob/03b4152/blame.c#L2588-L2650)).

**Why**: The backwards algorithm naturally produces results step by step: newer attributions are determined earlier, and users usually care most about recent changes. Handing intermediate results over immediately lets a GUI show the parts already determined, so the user need not wait for the whole history to be walked. This requires an output format that is machine-readable and in which each record is self-contained (see [[plumbing-porcelain]]).

**Cost**: Results do not arrive in line-number order, so the consumer must assemble them; incremental mode and progress display cannot be used at the same time.

### 7. Treat uncommitted changes as a fake commit

**Approach**: When attributing a file in the working tree, Git constructs a fake commit that is not stored in the object database, with content taken from the working tree, parent the current `HEAD`, and author written as not yet committed; the algorithm uses it as the starting point and treats it like a real commit ([`git@03b4152:blame.c#L215-L226`](https://github.com/git/git/blob/03b4152/blame.c#L215-L226)).

**Why**: Expressing the uncommitted state in the same shape as committed data means the algorithm needs no special case for it; lines not yet committed naturally stay under this fake commit. This is the same device as expressing working-tree state as a commit object in [[undo-safety-net]].

**Cost**: The fake commit's ID is meaningless, so the consumer must recognize and display it specially.

## Reusable conclusions

- **Do not store at write time an attribution that can be derived from history**: storage stays simple, the attribution rules can evolve and be adjusted as needed, and history need not be rewritten.
- **Work backwards from the result and track only surviving content**; the work shrinks as pending parts shrink, and it can stop once everything is determined.
- **Use content equality as a shortcut**: identical content is handed over as a whole, without fine-grained comparison.
- **Cheap checks first, expensive ones later**, and use precomputed summaries to skip irrelevant history.
- **Provide a mechanism to ignore certain changes, and explicitly mark the results that become approximate or homeless because of it**.
- **Track content rather than position** to recognize moves and copies, but put it behind a minimum-size threshold and make it optional.
- **Deliver results step by step as they are produced**, with self-contained records.
- **Express un-stored state in the same shape as stored data** to avoid special cases.

**When not to copy this**:

- In a ledger, which entries does this amount come from must be a definite, auditable relationship and must not be inferred from similarity; record the source explicitly when posting (see the discussion of reversal relationships in [[patch-id-change-identity]]).
- When attribution results are used as a basis for accountability or compliance, inferred per-line attribution is not enough: it answers when the text last changed, not who is responsible for this decision.
- When the data is not organized by line (tables, binary, structured documents), per-line diff is meaningless; you need an attribution method for that data model.
- When queries are extremely frequent and history extremely long, recomputing every time is too expensive; cache results or maintain an incremental attribution index (as rebuildable derived data).

## Comparison with AOSA

- V2-006-057, V2-006-064: AOSA explains that a commit records a snapshot of the whole tree. Per-line attribution is exactly a query built on this snapshot-only model, not part of storage.
- AOSA's Git chapter does not discuss the blame algorithm (a view from outside this codebase).

## Related chapters

- [[git-inspired-architecture]]: per-line attribution is another query tool above the L1 history layer.
- [[rename-detection]]: also chooses inference over storage, and the limits of rename tracking.
- [[revision-walk-and-pathspec]]: general history traversal; blame uses its revision range and exclusion set.
- [[bisect-debugging-as-query]]: another tool that turns a debugging problem into a history query.
- [[commit-graph-reachability]]: the changed-path Bloom filter.
- [[patch-id-change-identity]]: change identity, and why a ledger's provenance relationships must be recorded explicitly.
- [[plumbing-porcelain]]: the machine-readable incremental output format.
- [[mailmap-identity-normalization]]: identity merging when attribution displays the author.
