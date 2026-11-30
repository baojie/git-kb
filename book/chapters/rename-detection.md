---
id: rename-detection
type: query
topic: QRY
genes: [GIT-QRY-005]
label: "Rename detection: not stored, inferred afterwards, with limits on the inference"
description: "Git's snapshot model does not record 'a rename'; a rename is inferred when comparing two trees: first find identical files by hash, then find same-named files, and only then compute a similarity matrix among the remaining candidates; similarity is approximated by counting hashes of chunks split by line or 64 bytes, with a cheap size-difference filter first; when the matrix size exceeds a limit (1000 for diff, 7000 for merge) it gives up and suggests raising it; directory renames are inferred from exact file-level renames. This is a typical approach of 'do not store what can be inferred, but give the inference a budget'."
---
Many version systems record at commit time "this file was renamed from that file". Git deliberately does not: a commit is just a snapshot of a tree (see [[object-model]]), with no rename information in it. The renames a user sees are **inferred afterwards** by Git when comparing two trees. This choice has profound consequences: users need no special command when renaming, and copy-paste or moving files with external tools are also recognized; the inference algorithm can keep improving, and old history benefits automatically. The cost is that inference has a cost and error, and it must be given a budget. For any system where "facts are stored only as snapshots and relationships are computed afterwards" (data lineage, document versions, configuration drift detection), this is a sample worth studying.

## The problem it solves

- m files were deleted and n files added between two trees; which of them are actually renames (possibly with modifications)?
- Comparing contents pairwise costs m×n comparisons, and each comparison also reads the contents of two files; during large refactors, m and n may be tens of thousands.
- How should similarity be defined so it works for text and also handles binary?
- When a whole directory is renamed, which file should each of its many same-named files (every directory has a `Makefile`) pair with?
- When inference fails or is given up, the user needs to know what happened.

## Code map

- Threshold: full similarity is 60000, and the default minimum score for rename and copy is 50% ([`git@03b4152:diffcore.h#L39-L42`](https://github.com/git/git/blob/03b4152/diffcore.h#L39-L42)).
- Three-stage flow: first find identical files; then match by name; only then compute the similarity matrix ([`git@03b4152:diffcore-rename.c#L1464-L1475`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1464-L1475), [`git@03b4152:diffcore-rename.c#L1495-L1527`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1495-L1527), [`git@03b4152:diffcore-rename.c#L1555-L1574`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1555-L1574)).
- Exact match: build a table by content hash, and among candidates with the same hash prefer the same name ([`git@03b4152:diffcore-rename.c#L276-L324`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L276-L324)).
- Similarity estimate: compare sizes first; if the size difference is too large, judge dissimilar immediately, and only then read the content and compute "how much of the target's content comes from the source" ([`git@03b4152:diffcore-rename.c#L132-L213`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L132-L213)); the approximation splits content by newline or 64 bytes and counts hashes ([`git@03b4152:diffcore-delta.c#L1-L19`](https://github.com/git/git/blob/03b4152/diffcore-delta.c#L1-L19)).
- The threshold for name matching is higher: the minimum score required for a same-name candidate = base threshold + half of the remaining score ([`git@03b4152:diffcore-rename.c#L1495-L1505`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1495-L1505)).
- Inferring directory renames: when the same-named file is not unique, use the exact renames already present in the directory to infer where the directory went ([`git@03b4152:diffcore-rename.c#L754-L800`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L754-L800)).
- Scale limit: if the candidate matrix exceeds the square of `rename_limit`, give up or degrade ([`git@03b4152:diffcore-rename.c#L1086-L1128`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1086-L1128)); the diff default limit is 1000 ([`git@03b4152:diff.c#L58-L58`](https://github.com/git/git/blob/03b4152/diff.c#L58-L58)), the merge default is 7000 ([`git@03b4152:merge-ort.c#L3451-L3453`](https://github.com/git/git/blob/03b4152/merge-ort.c#L3451-L3453)); when exceeded, print a warning and a suggested value ([`git@03b4152:diff.c#L7004-L7015`](https://github.com/git/git/blob/03b4152/diff.c#L7004-L7015)).

## Key design decisions

### 1. Do not store renames, infer them only when comparing

**Approach**: There is no "rename" field in trees or commits; `diffcore_rename_extended` runs on the result of comparing two trees: deleted files are candidate sources, added files are candidate targets, and a successful pairing merges one deletion and one addition into a single rename ([`git@03b4152:diffcore-rename.c#L1464-L1475`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1464-L1475)). During a merge, merge-ort also calls the same detection to find renames on both sides ([`git@03b4152:merge-ort.c#L3451-L3453`](https://github.com/git/git/blob/03b4152/merge-ort.c#L3451-L3453), rename conflicts during merges are in [[merge-and-conflict-resolution]]).

**Why**: Recording a rename requires the user to tell the system when renaming, and users often do not (they move files with an editor, a script, or another tool). Storing only snapshots means there is no "missed rename" problem; after the inference algorithm improves, the display of all old history improves with it, without changing a single byte of the storage format. This is consistent with [[pattern-derived-indexes]]: what can be computed does not enter the fact layer.

**Cost**: The same history may show different renames under different Git versions and different parameters; inference has a cost, and `log --follow` and `blame` get slower on large histories.

### 2. Candidates are eliminated level by level, from cheapest to most expensive

**Approach**: The first step finds identical files by content hash, at almost zero cost; when several sources share a hash, prefer the same name ([`git@03b4152:diffcore-rename.c#L276-L324`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L276-L324)). The second step compares only that pair when, among the remaining candidates, a source and target have the same name and are each unique ([`git@03b4152:diffcore-rename.c#L1495-L1527`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1495-L1527)). Only what the first two steps cannot handle enters the pairwise similarity matrix ([`git@03b4152:diffcore-rename.c#L1555-L1574`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1555-L1574)). The comment states the purpose plainly: "hopefully weed out the candidates with cheap tests as early as possible, to avoid computing deltas" (same code).

**Why**: In most real renames, a file is either completely unchanged or merely moved to another directory with the same name. Handling these two classes first usually shrinks the matrix dramatically. This is a general strategy for any combinatorial matching problem: use cheap exact rules to eliminate most of it, then leave the expensive approximate comparison to the remaining few.

**Cost**: Preferring the same name is a heuristic; a "same-named but unrelated" file may be paired incorrectly; for this reason name matching requires a higher similarity threshold (see decision 3).

### 3. Similarity: a cheap upper-bound filter plus approximate content counting

**Approach**: `estimate_similarity` handles only regular files. It first reads only the sizes: if the difference between the two sizes already exceeds the allowed range, it judges them dissimilar directly without reading content ([`git@03b4152:diffcore-rename.c#L132-L192`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L132-L192)). Only after passing does it read the content and use `diffcore_count_changes` to compute "how many bytes of the target come from the source", with score = bytes from the source ÷ the size of the larger file × full score ([`git@03b4152:diffcore-rename.c#L194-L213`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L194-L213)). The content comparison does not do a real diff; it splits both sides by newline or 64 bytes, hashes, counts, and compares the occurrence counts of each chunk ([`git@03b4152:diffcore-delta.c#L1-L19`](https://github.com/git/git/blob/03b4152/diffcore-delta.c#L1-L19)). By default, more than 50% is required to count as a rename ([`git@03b4152:diffcore.h#L39-L42`](https://github.com/git/git/blob/03b4152/diffcore.h#L39-L42)); the threshold for same-name candidates is higher, the base threshold plus half of the remaining score ([`git@03b4152:diffcore-rename.c#L1495-L1505`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1495-L1505)).

**Why**: The size difference is a cheap upper bound on similarity and can rule out many obviously unrelated pairs without reading content. Chunk-hash counting takes only linear time and applies equally to text and binary; the error is irrelevant for a coarse judgment like "over 50%".

**Cost**: The approximate algorithm has limited ability to distinguish "same content but greatly reordered" from "different content"; the threshold is a single global number, which may not suit every file type (it can be adjusted with `-M<n>`).

### 4. Infer directory-level facts from file-level facts

**Approach**: When a same-named file is not unique (for example every subdirectory has a `Makefile`), the comment gives a rule: if the directory containing the source file has disappeared, look at where the other files in that directory were exactly renamed; if there are several destinations, take the one with the most renames; apply the directory rename to this file and see whether the resulting target path is among the candidates, and if so confirm with another similarity check ([`git@03b4152:diffcore-rename.c#L754-L800`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L754-L800)).

**Why**: When a whole directory is renamed, most files move as-is, and exact matching finds them reliably; these high-confidence results happen to point out where the directory went, and are then used to resolve the low-confidence same-name ambiguity. This is "use definite conclusions to infer uncertain cases": first establish a few high-confidence facts, then use them as evidence.

**Cost**: The rules are complex and edge cases are many (directories split, partially renamed), which is why there are so many directory-rename conflict types during a merge (see [[merge-and-conflict-resolution]]).

### 5. Inference has a budget; when exceeded, stop and tell the user

**Approach**: `too_many_rename_candidates` checks whether "number of targets × number of sources" exceeds the square of `rename_limit`, and if so gives up the similarity matrix; in `-C -C` (find copies) mode, it first degrades to considering only modified sources and tries once more ([`git@03b4152:diffcore-rename.c#L1086-L1128`](https://github.com/git/git/blob/03b4152/diffcore-rename.c#L1086-L1128)). The default limit for diff is 1000 ([`git@03b4152:diff.c#L58-L58`](https://github.com/git/git/blob/03b4152/diff.c#L58-L58)), and the default limit for merge is 7000 ([`git@03b4152:merge-ort.c#L3451-L3453`](https://github.com/git/git/blob/03b4152/merge-ort.c#L3451-L3453)). When exceeded, it prints a warning and suggests "set such-and-such config to at least such-and-such value" ([`git@03b4152:diff.c#L7004-L7015`](https://github.com/git/git/blob/03b4152/diff.c#L7004-L7015)). Every stage of the process has a trace2 region, so one can see how much time each step took (the `trace2_region_enter` calls in the same function; for observability see [[observability-trace2]]).

**Why**: The similarity matrix is quadratic, and a single large auto-generated code commit can make a diff run for hours. Setting a limit changes the worst case from "stuck" to "show fewer renames", and explicitly tells the user that a degradation happened and how to adjust. Merging needs correct renames more than diff does (a missed rename produces a wrong conflict), so its default limit is higher.

**Cost**: When the limit is exceeded, rename information is simply lost, and the user may see a large number of "deletions + additions" without understanding why; warnings are easily ignored.

## Reusable conclusions

- **Relationships inferable from facts need not be stored**; make the inference an evolvable algorithm, and old data benefits automatically.
- **Grade combinatorial matching by cost**: exact first (hash), then strong heuristic (same name), finally approximate (similarity matrix).
- **Filter with a cheap upper bound before approximate comparison** (size difference), and use chunk-hash counting as the approximate method: linear time and effective on binary.
- **Use high-confidence conclusions to infer low-confidence cases** (directory renames inferred from exact renames).
- **Give quadratic inference a budget**, degrade rather than get stuck when exceeded, and tell the user how to adjust; set different budgets for different scenarios (display vs merge).

**When not to copy this**:

- When the relationship itself is a business fact rather than something that can be approximately inferred (for example "this entry is the reversal of that entry" in a ledger, or "this article replaces article N" in a legal document), it must be stored explicitly and must not rely on after-the-fact similarity inference.
- When inference results will be used for automated decisions (automatic merging, automatic data migration) and the cost of error is high, approximate inference needs a human confirmation step.
- When there are few objects and comparison is cheap, the three-stage flow and the budget are superfluous; direct pairwise comparison is simpler.

## Comparison with AOSA

- V2-006-019, V2-006-020: AOSA compares two storage approaches, incremental changesets and DAG snapshots, and Git chooses the latter. Rename detection is a direct corollary of the snapshot model: there is no "rename" in a snapshot, so it can only be inferred afterwards.
- V2-006-027: AOSA points out that nodes with the same ID necessarily have the same content, allowing comparison to be short-circuited. The first step of rename detection, "find identical files by hash", is an application of this property.

## Related chapters

- [[git-inspired-architecture]]: "do not store what can be computed" corresponds to the pattern chapter [[pattern-derived-indexes]].
- [[object-model]]: the snapshot model.
- [[merge-and-conflict-resolution]]: rename and directory-rename conflicts.
- [[dag-and-merge]]: rename detection and trivial resolution in merge-ort.
- [[observability-trace2]]: the timing instrumentation of each stage.
- [[patch-id-change-identity]]: "change identity" also inferred from content.
- [[blame-line-attribution]]: another example of "inference rather than storage": line-by-line attribution.
