---
id: patch-id-change-identity
type: query
topic: VER
genes: [GIT-QRY-005, GIT-VER-005]
label: "Change identity: patch-id and range-diff"
description: "A commit ID depends on its parent commit, so the same change cherry-picked onto another branch gets a new ID; Git defines a second identity for this, patch-id, which hashes the diff content, drops hunk line numbers and whitespace, and hashes each file separately then sums the results so file order does not matter, bucketing by a cheap header-only ID and computing the full ID lazily, treating an uncomputable ID as different; rebase and log --cherry-pick use it to skip changes already applied, and range-diff first pairs exactly by patch-id, then matches rewritten commits with a linear assignment algorithm."
---
A commit's ID in [[object-model]] is a hash over "tree + parent commits + author + time + message". This means that the **same change** (the same code delta), as soon as its parent commit changes (because it was cherry-picked or rebased), gets a brand-new ID. Many problems need exactly to know "are these two commits the same change": has this patch already been merged upstream? which commits can be skipped during a rebase? what is the one-to-one correspondence between the second and first versions of the same patch series? Git's answer is to define another kind of identity: **patch-id, which depends only on the change itself and not on where the change is applied**. This matters for ledger systems too: a business change replayed in a different ledger or at a different time gets a different record ID, but its business identity should be the same.

## The problem it solves

- A commit ID changes with the parent commit, so it cannot be used to decide whether the same change has already appeared on another branch.
- A change's identity should be insensitive to irrelevant factors: the line numbers where the change sits move as context changes, and whitespace may be reflowed.
- Computing a patch-id requires a full diff, which is not cheap; comparing hundreds of commits on two branches pairwise is even more expensive.
- A patch gets modified during review (the message changes, a line or two changes); it is then no longer the same change, but people still want to know which commit in the old version the third commit of the new version corresponds to.

## Code map

- Definition domain: patch-id is defined only for commits with no parent or exactly one parent; merge commits have none ([`git@03b4152:patch-ids.c#L8-L27`](https://github.com/git/git/blob/03b4152/patch-ids.c#L8-L27)).
- Computation: for each modified file, hash in turn the normalized path, the file mode change, the before/after blob IDs for binary files, and the diff content without hunk headers for text files ([`git@03b4152:diff.c#L6860-L6957`](https://github.com/git/git/blob/03b4152/diff.c#L6860-L6957)); each line has its whitespace stripped before hashing ([`git@03b4152:diff.c#L6832-L6844`](https://github.com/git/git/blob/03b4152/diff.c#L6832-L6844)); each file's hash is added, 20 bytes at a time, with carry, so the result does not depend on file order ([`git@03b4152:diff.c#L6816-L6830`](https://github.com/git/git/blob/03b4152/diff.c#L6816-L6830)).
- Two-level lookup: the hash table buckets by the header-only patch-id, and the full patch-id is computed lazily only when comparing; if either side cannot be computed it is treated as unequal, preferring to keep more ([`git@03b4152:patch-ids.c#L29-L66`](https://github.com/git/git/blob/03b4152/patch-ids.c#L29-L66), [`git@03b4152:patch-ids.c#L86-L98`](https://github.com/git/git/blob/03b4152/patch-ids.c#L86-L98)); rename detection is turned off here ([`git@03b4152:patch-ids.c#L69-L78`](https://github.com/git/git/blob/03b4152/patch-ids.c#L69-L78)).
- Usage: `log --cherry-pick`/`--cherry-mark` computes patch-ids for the smaller side of the symmetric difference and then looks up with the other side ([`git@03b4152:revision.c#L1225-L1301`](https://github.com/git/git/blob/03b4152/revision.c#L1225-L1301)); rebase generates its list of patches with `--cherry-pick --right-only`, skipping changes already upstream ([`git@03b4152:builtin/rebase.c#L668-L672`](https://github.com/git/git/blob/03b4152/builtin/rebase.c#L668-L672)), and `--reapply-cherry-picks` turns this off ([`git@03b4152:builtin/rebase.c#L1248-L1248`](https://github.com/git/git/blob/03b4152/builtin/rebase.c#L1248-L1248)).
- range-diff: first pair identical changes by exact match ([`git@03b4152:range-diff.c#L252-L287`](https://github.com/git/git/blob/03b4152/range-diff.c#L252-L287)), then build a cost matrix for the remaining commits, where the cost of leaving a commit unpaired is scaled by a creation factor (60% by default), and solve for the optimal correspondence with a linear assignment algorithm; if the matrix exceeds the memory limit it refuses to compute ([`git@03b4152:range-diff.c#L327-L397`](https://github.com/git/git/blob/03b4152/range-diff.c#L327-L397), [`git@03b4152:range-diff.h#L7-L7`](https://github.com/git/git/blob/03b4152/range-diff.h#L7-L7)).

## Key design decisions

### 1. A second identity: look only at the change content

**Approach**: `commit_patch_id` diffs a commit against its parent (or the empty tree) and computes a patch-id over the resulting diff ([`git@03b4152:patch-ids.c#L8-L27`](https://github.com/git/git/blob/03b4152/patch-ids.c#L8-L27)). For each modified file it hashes, in order: the normalized path, and the marker and mode value for a creation, deletion, or mode change; for binary files it hashes the before and after blob IDs; for text files it hashes the diff content, but with hunk headers (the `@@ -10,3 +12,4 @@` line) turned off when generating the diff, so line numbers do not enter the hash ([`git@03b4152:diff.c#L6860-L6957`](https://github.com/git/git/blob/03b4152/diff.c#L6860-L6957)). Each line has its whitespace stripped before hashing ([`git@03b4152:diff.c#L6832-L6844`](https://github.com/git/git/blob/03b4152/diff.c#L6832-L6844)).

**Why**: When the same change is applied on a different base, only which line of the file it sits on and the context change; excluding line numbers and whitespace from the identity means the same change gets the same patch-id on any base. This is consistent with [[pattern-content-addressed-store]]: identity is determined by content, except that here the content is a change rather than a snapshot, and it has been normalized first.

**Cost**: Context lines still enter the hash, so if the code around a change differs, the same change can get a different patch-id; two changes that differ only in whitespace get the same patch-id. Merge commits have no patch-id, because a merge's diff against each parent is different.

### 2. Independent of file order: hash by file, then sum

**Approach**: After each file is processed, the file's hash value is added to the running total 20 bytes at a time with carry, and then the hash state is reset ([`git@03b4152:diff.c#L6816-L6830`](https://github.com/git/git/blob/03b4152/diff.c#L6816-L6830)).

**Why**: Under different diff settings (for example sort options or path filtering) the same change may output its files in a different order. Summation is a commutative way to combine, so the result does not depend on order; only then is the patch-id a property of the change rather than a property of one diff output.

**Cost**: Summation is weaker than chaining hashes: in theory one can construct several file hashes whose sum is equal. That is acceptable for a non-security judgment such as whether this is the same change, but a patch-id must not be used as a tamper-evident identifier.

### 3. Two-level lookup: cheap header ID for bucketing, full ID on demand

**Approach**: When inserting a commit into the hash table, only the header-only patch-id is computed (file contents are not read and no content diff is done) and used for bucketing; only when two commits in the same bucket actually need to be compared are their full patch-ids computed lazily ([`git@03b4152:patch-ids.c#L86-L98`](https://github.com/git/git/blob/03b4152/patch-ids.c#L86-L98), [`git@03b4152:patch-ids.c#L29-L66`](https://github.com/git/git/blob/03b4152/patch-ids.c#L29-L66)). The comparison function's comment explains: when either side's full patch-id cannot be computed, return unequal, so that both are kept — better to miss a duplicate than to wrongly drop a commit.

**Why**: Most commits touch different sets of files, and the file headers alone separate them, so no expensive content diff is needed. Full computation happens only in the few cases where the same set of files changed. This is the standard two-level hashing of cheap fingerprint for bucketing plus expensive fingerprint for confirmation. Erring toward keeping is because these results decide which commits to skip, and a wrong skip loses the user's changes (the same conservative stance as degrade when it cannot merge in [[merge-and-conflict-resolution]]).

**Cost**: When the same set of files is modified by many commits (for example one hot file), bucketing breaks down and degenerates into many full computations.

### 4. Deduplication by change identity: rebase and cherry-pick detection

**Approach**: `log --cherry-pick` or `--cherry-mark` works on the symmetric difference of two branches: it first counts the commits on each side, computes patch-ids for the smaller side and puts them in a table, then looks up each commit of the other side, marking both sides on a hit ([`git@03b4152:revision.c#L1225-L1301`](https://github.com/git/git/blob/03b4152/revision.c#L1225-L1301)). When rebase generates the patches to replay, it uses `--cherry-pick --right-only`, so a change that already entered upstream in the form of another commit is skipped automatically ([`git@03b4152:builtin/rebase.c#L668-L672`](https://github.com/git/git/blob/03b4152/builtin/rebase.c#L668-L672)); the user can turn this behavior off with `--reapply-cherry-picks` ([`git@03b4152:builtin/rebase.c#L1248-L1248`](https://github.com/git/git/blob/03b4152/builtin/rebase.c#L1248-L1248)).

**Why**: When a patch is accepted upstream it is usually cherry-picked or reapplied, and its commit ID has already changed. Without change identity, rebase would try to apply the same change again, producing a conflict or a duplicate. Building the table for the smaller side is a simple optimization that keeps the table as small as possible.

**Cost**: If upstream modified the patch in any way (even one line), the patch-id differs, rebase will not skip it, and the user hits a conflict during the replay and must skip manually.

### 5. Rewritten commits: use linear assignment to find the best correspondence

**Approach**: `range-diff` compares two versions of the same patch series. It first finds identical changes by exact match ([`git@03b4152:range-diff.c#L252-L287`](https://github.com/git/git/blob/03b4152/range-diff.c#L252-L287)); for the remaining commits it builds a cost matrix: the cost between two unpaired commits is the size of the difference between their diffs, and the cost of a commit having no counterpart in the other version is its own diff size multiplied by a creation factor (60% by default); then it solves for the one-to-one correspondence with the least total cost using a linear assignment algorithm ([`git@03b4152:range-diff.c#L327-L397`](https://github.com/git/git/blob/03b4152/range-diff.c#L327-L397), [`git@03b4152:range-diff.h#L7-L7`](https://github.com/git/git/blob/03b4152/range-diff.h#L7-L7)). The cost matrix is n×n; when it exceeds the memory limit, the computation is refused outright and the amount of memory needed is reported.

**Why**: A patch under review gets modified, split, merged, and reordered, so the same change no longer has an exact identity, and one can only find the most similar counterpart. Linear assignment guarantees a global optimum rather than pairing greedily one at a time, avoiding A grabbing the counterpart that should have belonged to B. The creation factor is an adjustable threshold: when two commits are too unlike, it is better to judge them one deletion plus one addition than to force a pairing.

**Cost**: The quadratic matrix and the assignment algorithm make very large patch series slow; the correspondence depends on the creation factor, and a different threshold may give a different pairing.

## Reusable conclusions

- **Besides the recorded identity, define a change identity** that depends only on the change itself, not on where or when it was applied.
- **Normalize before computing the identity**, excluding parts that do not affect meaning (line numbers, whitespace, file order); combine the hashes of the parts in a way that is commutative.
- **Two-level fingerprints**: cheap fingerprints for bucketing, expensive fingerprints confirmed on demand; when unsure, lean toward unequal to avoid dropping data by mistake.
- **Use change identity for idempotent replay**: when replaying a set of changes, skip those that already exist in another form, and provide a switch to turn this off.
- **When there is no exact identity, use a globally optimal assignment to find the correspondence**, and set a cost threshold for rather not pair.

**When not to copy this**:

- Do not use patch-id when you need tamper evidence or cryptographic identity: its combination (summation) and normalization (whitespace stripping) are not designed to resist collisions.
- When the business need is strictly traceable sameness (for example the correspondence between a ledger reversal and the original transaction), do not infer it from content similarity; write the correspondence explicitly into the record (for example a [[trailers-structured-metadata]] trailer or a separate association record).
- Content where whitespace itself carries meaning (whitespace-sensitive languages, aligned tabular data) should not be judged equal by a whitespace-stripped identity.

## Comparison with AOSA

- V2-006-074, V2-006-075: AOSA notes that with a DAG or a linear history it is hard to determine which commits belong to which branch, and that cherry-pick works for simple cases. patch-id is a partial answer to that problem: it does not rely on history relationships but on change content to decide whether this change is already over there.
- V2-006-027: AOSA says nodes with the same ID necessarily have the same content. patch-id carries the same property up to the level of change: commits with the same patch-id introduce the same change (in the normalized sense).

## Related chapters

- [[git-inspired-architecture]]: change identity is a second identity above the L1 history layer; the corresponding pattern chapters are [[pattern-content-addressed-store]] and [[pattern-causal-history-dag]].
- [[object-model]]: why a commit ID depends on its parent commit.
- [[resumable-operations-sequencer]]: how rebase skips changes already applied.
- [[rename-detection]]: another inferred-after-the-fact correspondence.
- [[human-friendly-ids]]: different names for the same object.
- [[blame-line-attribution]]: per-line attribution also infers from content, with the same limits.
- [[patch-interchange-format]]: a patch's commit ID changes after a round trip through email, which is exactly where a content fingerprint helps.
