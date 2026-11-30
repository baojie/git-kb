---
id: merge-and-conflict-resolution
type: history
topic: VER
genes: [GIT-VER-002]
label: "Merge drivers, conflict classification, and rerere"
description: "[[dag-and-merge]] covers merging at the tree level; this chapter covers how a single file is merged, how conflicts are classified and expressed when it cannot be merged, and how Git remembers a manual resolution to replay it automatically next time: merge drivers are selected through gitattributes, binary and oversized files are downgraded automatically, conflicts are normalized and hashed into an ID, and the preimage/postimage pairs are stored in rr-cache."
---
The tree-level three-way merge (see [[dag-and-merge]]) decides "which paths really need their content merged". For a single file, the problem becomes three things: what algorithm merges this file; when it cannot merge, how the conflict is recorded and shown to the person; and when the same conflict recurs, does the person have to resolve it anew every time. Git's answer has three layers: a **merge driver table selected by file attributes** (built-in text, binary, union, plus user-defined commands); a set of **typed conflict classifications** plus in-file conflict markers and stages in the index (staging area); and **rerere**, which normalizes a conflict and hashes it into an ID, records "preimage of the conflict -> postimage after resolution", and automatically replays it the next time the same conflict appears.

## The problem it solves

Different files need different merge semantics: source code merges three-way by line, binary files cannot be merged at all, files like changelogs where "both sides append" are suited to taking the union directly, and lock files and generated files may need specialized tools. Conflicts have many kinds too, not just "both sides changed the same line": one side changed and the other deleted; both sides renamed the same file to different names; one side turned a file into a directory.

A long-maintained branch also runs into the same conflict over and over: every merge from the mainline, every rebase, requires resolving it again. This is not sustainable in human effort, and each manual resolution may be inconsistent.

## Code map

- Merge driver table: the three built-in drivers `binary`, `text`, `union` ([`git@03b4152:merge-ll.c#L171-L175`](https://github.com/git/git/blob/03b4152/merge-ll.c#L171-L175)); the driver is selected by the `merge` attribute ([`git@03b4152:merge-ll.c#L363-L394`](https://github.com/git/git/blob/03b4152/merge-ll.c#L363-L394)); the entry point `ll_merge` reads attributes, handles the conflict-marker length and the driver substitution for recursive merges ([`git@03b4152:merge-ll.c#L406-L451`](https://github.com/git/git/blob/03b4152/merge-ll.c#L406-L451)).
- Automatic downgrade: the text driver switches to the binary driver when it encounters oversized or binary content ([`git@03b4152:merge-ll.c#L117-L129`](https://github.com/git/git/blob/03b4152/merge-ll.c#L117-L129)); the binary driver does not merge, it only picks one side ([`git@03b4152:merge-ll.c#L58-L101`](https://github.com/git/git/blob/03b4152/merge-ll.c#L58-L101)).
- External drivers: the `%O %A %B %L %P` and other placeholders in the `merge.<name>.driver` command template ([`git@03b4152:merge-ll.c#L191-L269`](https://github.com/git/git/blob/03b4152/merge-ll.c#L191-L269)), and `merge.<name>.recursive` for specifying an alternative driver for recursive merges ([`git@03b4152:merge-ll.c#L349-L350`](https://github.com/git/git/blob/03b4152/merge-ll.c#L349-L350)).
- Conflict markers: default length 7 ([`git@03b4152:xdiff/xdiff.h#L144-L144`](https://github.com/git/git/blob/03b4152/xdiff/xdiff.h#L144-L144)), merge style constants ([`git@03b4152:xdiff/xdiff.h#L59-L69`](https://github.com/git/git/blob/03b4152/xdiff/xdiff.h#L59-L69)).
- Conflict classification: merge-ort's `enum conflict_and_info_types` ([`git@03b4152:merge-ort.c#L530-L586`](https://github.com/git/git/blob/03b4152/merge-ort.c#L530-L586)); the note on lengthening conflict markers in nested merges ([`git@03b4152:merge-ort.c#L2197-L2201`](https://github.com/git/git/blob/03b4152/merge-ort.c#L2197-L2201)).
- Exposing conflicts: `merge_get_conflicted_files` lists conflicted paths by stage ([`git@03b4152:merge-ort.h#L145-L163`](https://github.com/git/git/blob/03b4152/merge-ort.h#L145-L163)).
- rerere: conflict normalization and ID computation ([`git@03b4152:rerere.c#L340-L409`](https://github.com/git/git/blob/03b4152/rerere.c#L340-L409)), replaying a recorded resolution ([`git@03b4152:rerere.c#L598-L680`](https://github.com/git/git/blob/03b4152/rerere.c#L598-L680)), storage path `rr-cache/<id>/preimage|postimage` ([`git@03b4152:rerere.c#L95-L107`](https://github.com/git/git/blob/03b4152/rerere.c#L95-L107)).

## Key design decisions

### 1. The merge algorithm is selected per path, not fixed globally

**Approach**: `ll_merge` first looks up the `merge` and `conflict-marker-size` attributes of the path, then uses `find_ll_merge_driver` to pick the driver: if the attribute is true use text, if false use binary, if unset use the default driver, otherwise look up a user-defined driver by name first and then the built-in table, falling back to a three-way text merge if none is found ([`git@03b4152:merge-ll.c#L363-L394`](https://github.com/git/git/blob/03b4152/merge-ll.c#L363-L394), [`git@03b4152:merge-ll.c#L406-L451`](https://github.com/git/git/blob/03b4152/merge-ll.c#L406-L451)). An external driver is a command template in which `%O`, `%A`, `%B` are replaced by temporary files for the ancestor, our side and their side, and the result is written back to `%A`; exit code 0 means a clean merge, 1 to 128 means conflict, and being killed by a signal means error ([`git@03b4152:merge-ll.c#L191-L269`](https://github.com/git/git/blob/03b4152/merge-ll.c#L191-L269)).

**Why**: Merge semantics belong to the data, not to the version control system. Handing the choice to an attribute file matched by path lets a project specify a specialized tool for `*.lock` and use union for `CHANGELOG`, without Git itself having to understand those formats. The driver interface uses temporary files plus exit codes, and is language-agnostic like [[hooks]].

**Cost**: Attributes are matched by path, so a file after a rename may fall under a different rule. An external driver starts a process per file, which is slow with many conflicts. The driver also has to handle the "virtual ancestor" case itself, hence the dedicated `recursive` configuration item that swaps in another driver for inner merges ([`git@03b4152:merge-ll.c#L441-L444`](https://github.com/git/git/blob/03b4152/merge-ll.c#L441-L444)).

### 2. What cannot be merged is explicitly downgraded, not forced

**Approach**: When the text driver finds that either side exceeds the size limit or is judged binary, it switches straight to the binary driver ([`git@03b4152:merge-ll.c#L117-L129`](https://github.com/git/git/blob/03b4152/merge-ll.c#L117-L129)). The binary driver never attempts a merge: for the final merge it defaults to taking our side and reporting a conflict, while `-Xours`/`-Xtheirs` can change this to cleanly take one side; for a virtual-ancestor merge it takes the common ancestor's version ([`git@03b4152:merge-ll.c#L58-L101`](https://github.com/git/git/blob/03b4152/merge-ll.c#L58-L101)).

**Why**: A line-level three-way merge of binary content almost always produces a corrupted file. It is better to report a conflict and keep one side's complete content than to produce a bad file that "looks like the merge succeeded".

**Cost**: The judgment relies on heuristics (`buffer_is_binary` looks for NUL bytes and so on in the content), and large text-format files (large JSON, SQL dumps) are also treated as unmergeable because they exceed the limit.

### 3. Conflicts have types, not just "text conflicts"

**Approach**: merge-ort splits conflicts and informational messages into one enum: content conflict, binary conflict, file/directory conflict, mode difference, modify/delete; rename/rename, rename collision, rename/delete among the rename kinds; several special cases of directory renames; and various submodule failures ([`git@03b4152:merge-ort.c#L530-L586`](https://github.com/git/git/blob/03b4152/merge-ort.c#L530-L586)). There is a dividing line at the end of the enum: before `NB_REGULAR_CONFLICT_TYPES` are conflicts that can be handed to the user to resolve, after it are errors that abort the merge outright. Externally, conflicts are provided as "path -> at most three stage entries", corresponding to the output of `ls-files -u` ([`git@03b4152:merge-ort.h#L145-L163`](https://github.com/git/git/blob/03b4152/merge-ort.h#L145-L163)).

**Why**: Different kinds of conflict need different resolution interfaces and default actions. A modify/delete conflict has no conflict markers to look at; the user can only be asked "keep or delete". A file/directory conflict requires moving one side aside first. Typing lets upper-layer tools (IDEs, hosting platforms, callers of `merge-tree`) give targeted handling instead of uniformly opening a text editor.

**Cost**: The more finely types are divided, the more combinations there are; the "special cases" paragraph in the enum and the `FIXME` comment ([`git@03b4152:merge-ort.c#L2220-L2222`](https://github.com/git/git/blob/03b4152/merge-ort.c#L2220-L2222)) show that this part is still evolving.

### 4. Lengthen conflict markers for nested merges

**Approach**: When the input of a content merge is itself the result of another merge (for example the recursive virtual ancestor, rename/rename(2to1), rename/add), merge-ort lengthens the conflict markers so that the inner and outer `<<<<<<<` do not mix together indistinguishably ([`git@03b4152:merge-ort.c#L2197-L2201`](https://github.com/git/git/blob/03b4152/merge-ort.c#L2197-L2201)); `ll_merge` adds this extra length to the marker length specified by the attribute ([`git@03b4152:merge-ll.c#L445-L447`](https://github.com/git/git/blob/03b4152/merge-ll.c#L445-L447)).

**Why**: Conflict markers are an in-band signal written into the file content, and the same strings may already appear in the content. Lengthening the markers by nesting depth preserves parseability as far as possible given the in-band signal.

**Cost**: Users occasionally see 9- or 11-character conflict markers and do not understand why; any tool that parses conflict markers must match the actual length rather than hard-coding 7.

### 5. rerere: turn a "manual resolution" into replayable data

**Approach**: rerere reads a file with conflict markers and normalizes each conflict hunk: it drops the common-ancestor part of the diff3 style, sorts the two sides lexicographically, then computes a hash over "one side, NUL, the other side, NUL" to get the conflict ID ([`git@03b4152:rerere.c#L340-L409`](https://github.com/git/git/blob/03b4152/rerere.c#L340-L409)). The first time it sees a conflict, it saves the normalized file as `preimage`; after the user resolves it, it saves the result as `postimage`, both under `rr-cache/<ID>/` ([`git@03b4152:rerere.c#L95-L107`](https://github.com/git/git/blob/03b4152/rerere.c#L95-L107)). The next time it meets a conflict with the same ID, it applies the change "preimage -> postimage" to the current file as a three-way merge, applies it automatically if successful, and refreshes the `postimage` timestamp for gc to judge ([`git@03b4152:rerere.c#L598-L680`](https://github.com/git/git/blob/03b4152/rerere.c#L598-L680)).

**Why**: When the same conflict appears in different merges, rebases and cherry-picks, the surrounding context may differ, but the conflict hunk itself is the same. Normalization removes the parts irrelevant to identity (the ancestor version, the order of the two sides), so that the same conflict with "our side/their side" swapped also matches. The replay itself also goes through `ll_merge`, so it respects the user's merge driver settings.

**Cost**: rerere is off by default: without `rerere.enabled` set, it takes effect only if the `rr-cache` directory already exists ([`git@03b4152:rerere.c#L858-L872`](https://github.com/git/git/blob/03b4152/rerere.c#L858-L872)). It is local data and is not transferred by push. Automatic replay may quietly apply a resolution that "was right then and no longer applies", so by default it only rewrites working-tree files and does not automatically add them to the index (`rerere.autoUpdate` is off by default, see [`git@03b4152:rerere.c#L30-L34`](https://github.com/git/git/blob/03b4152/rerere.c#L30-L34)); the user must `add` after checking.

## Reusable conclusions

- **Leave merge semantics to the owner of the data**: choose the merge strategy by path or type, and allow external tools to plug in.
- **What cannot be merged is explicitly downgraded**, keeping one side's complete content plus conflict markers, and never producing a bad result that looks successful.
- **Conflicts must have types**, and be exposed in structured form (path + three versions), not just a marked-up stretch of text.
- **A repeated human decision must be recordable and replayable**: first normalize (drop irrelevant parts, eliminate order), then hash into an ID, and store "preimage -> postimage". This trick works for automated configuration migration, data-cleaning rules, and "confirmed" marks in code review.

**When not to copy this**:

- Structured data (JSON, YAML, database rows) merged three-way by line often yields syntactically valid, semantically wrong results. Implement structure-aware drivers for such formats, or run validation after merging.
- Automatic replay of past decisions (rerere-style) is unsuitable for strongly context-dependent conflicts, such as security patches or environment differences in configuration. In such cases, confirm manually every time.
- In-band conflict markers are unsuitable for files that machines consume directly (configuration, generated code); the conflict state should be out of band (index stages, a separate conflict list), keeping the file itself parseable.

**For ledger systems**: What can be borrowed is the structure, not the algorithm: conflicts must have types and be given in structured form (which record, which two versions, what kind of conflict), not as markers mixed into the data; human adjudications should be recorded and reviewable. What cannot be borrowed is line-based three-way merging: a ledger's merge rules are business rules (the same entry is not posted twice, balance constraints, a closed period cannot be changed), and should be enforced by domain logic; automatically replaying past adjudications is very risky in a ledger unless every replay leaves a trail and can be undone (see [[auditability-checklist]]).

## Comparison with AOSA

- V2-006-074, V2-006-075: AOSA points out that in DAG history it is hard to determine which commits belong to which branch, and that cherry-pick can handle simple cases. Cherry-pick and rebase repeatedly trigger the same conflict, and rerere exists precisely for this.
- AOSA does not discuss merge drivers, conflict types or rerere. Everything on this chapter comes from the source, and supplements the "merging history" section of the V2 Git chapter.

## Related chapters

- [[git-inspired-architecture]]: merging belongs to the L1 history layer in the six-layer architecture; the corresponding pattern chapter is [[pattern-causal-history-dag]].
- [[dag-and-merge]]: tree-level three-way merging and merge bases.
- [[index-and-worktree]]: the stage representation of conflicts in the index and working-tree updates.
- [[hooks]]: another extension point that "calls an external program by convention".
