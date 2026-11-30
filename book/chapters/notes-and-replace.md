---
id: notes-and-replace
type: history
topic: VER
genes: [GIT-VER-003]
label: "notes and replace: attaching mutable metadata to immutable history"
description: "Once an object is written it cannot change, but afterwards there is always information to add (review conclusions, build results, errata) and history to correct (a wrong parent commit, bad data). Git offers two ways that do not change object IDs: notes stores an 'object ID -> note' mapping as a tree with its own history, synchronized separately and mergeable; replace uses refs/replace/<old ID> to transparently swap one object for another at the read layer, and can be disabled per command."
---
Immutable history brings a practical problem: **what if, after writing, you find you need to add or correct something?** Changing an object changes its ID, and thus the IDs of all descendants (see [[object-model]]). In ledger systems the problem is sharper: audit conclusions, reconciliation results, and risk flags are all produced after the record is written, and a wrong record cannot simply be deleted. Git has two mechanisms that map exactly onto the two needs. **notes** is the "margin note": without touching the original object, attach to any object a note that can be modified at any time and carries its own version history. **replace** is the "errata": declare "from now on, when you read A, treat it as reading B"; the original object and its ID are unchanged, the read layer performs the substitution transparently, and some commands (fsck, packing) deliberately bypass the replacement to see the real data.

## The problem it solves

- Add information to an already published commit (code review link, CI result, related ticket) without changing the commit itself.
- This additional information must itself be modifiable, traceable, synchronizable between copies, and mergeable when several people modify it at once.
- History contains a wrong object (wrong parent commit, corrupted file), and its effect must be "corrected" without rewriting all downstream.
- The correction must be revocable and auditable, and the system's own integrity checks must not be fooled by the "correction".

## Code map

- notes combination strategy: when old and new notes conflict, a combination function decides the result; built in are concatenate, overwrite, ignore, and concatenate-then-sort-dedupe; an empty OID result means deletion ([`git@03b4152:notes.h#L10-L41`](https://github.com/git/git/blob/03b4152/notes.h#L10-L41)).
- notes tree data structure and refs: `struct notes_tree` records the root node, the corresponding ref, and the combination function ([`git@03b4152:notes.h#L43-L60`](https://github.com/git/git/blob/03b4152/notes.h#L43-L60)); four-level source of the default ref: command-line `--ref`, `GIT_NOTES_REF`, `core.notesRef`, and the default `refs/notes/commits` ([`git@03b4152:notes.h#L62-L74`](https://github.com/git/git/blob/03b4152/notes.h#L62-L74)).
- Adaptive fanout: with few notes all go in the root tree; with many they are split into directories level by level as 2/38, 2/2/36 ([`git@03b4152:notes.c#L505-L540`](https://github.com/git/git/blob/03b4152/notes.c#L505-L540)).
- notes has its own history: each modification writes the notes tree as a commit whose parent is the ref's previous value, then updates the ref ([`git@03b4152:notes-utils.c#L12-L66`](https://github.com/git/git/blob/03b4152/notes-utils.c#L12-L66)).
- notes merge strategies: manual, ours, theirs, union, cat_sort_uniq ([`git@03b4152:notes-utils.h#L29-L35`](https://github.com/git/git/blob/03b4152/notes-utils.h#L29-L35)); conflicts are written into the `NOTES_MERGE_WORKTREE` directory ([`git@03b4152:notes-merge.h#L31-L56`](https://github.com/git/git/blob/03b4152/notes-merge.h#L31-L56)).
- Carrying notes across history rewrites: `notes.rewrite.<command>` and `notes.rewriteMode`, also overridable by environment variables ([`git@03b4152:notes-utils.c#L103-L176`](https://github.com/git/git/blob/03b4152/notes-utils.c#L103-L176)).
- replace read path: `lookup_replace_object` returns the original ID directly when replacement is disabled or the replacement table is empty ([`git@03b4152:replace-object.h#L45-L53`](https://github.com/git/git/blob/03b4152/replace-object.h#L45-L53)); the replacement table is loaded from refs under `refs/replace/`, and the ref name is the ID of the replaced object ([`git@03b4152:replace-object.c#L11-L55`](https://github.com/git/git/blob/03b4152/replace-object.c#L11-L55)); recursive replacement is at most 5 levels ([`git@03b4152:replace-object.c#L57-L83`](https://github.com/git/git/blob/03b4152/replace-object.c#L57-L83)).
- Enabling conditions: `disable_replace_refs()` not called, `GIT_NO_REPLACE_OBJECTS` not set, `core.useReplaceRefs=false` not set ([`git@03b4152:replace-object.h#L22-L32`](https://github.com/git/git/blob/03b4152/replace-object.h#L22-L32)); fsck, prune, pack-objects, index-pack, commit-graph, multi-pack-index and other commands disable replacement unconditionally (such as [`git@03b4152:builtin/fsck.c#L879-L879`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L879-L879), [`git@03b4152:builtin/commit-graph.c#L356-L356`](https://github.com/git/git/blob/03b4152/builtin/commit-graph.c#L356-L356), [`git@03b4152:builtin/pack-objects.c#L5254-L5254`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L5254-L5254)).
- Type constraint: the replacement object and the original object must have the same type unless `--force` ([`git@03b4152:builtin/replace.c#L173-L195`](https://github.com/git/git/blob/03b4152/builtin/replace.c#L173-L195)).
- Retirement of the old mechanism: `info/grafts` is deprecated, and users are prompted to convert to replace refs ([`git@03b4152:commit.c#L287-L300`](https://github.com/git/git/blob/03b4152/commit.c#L287-L300)).

## Key design decisions

### 1. A note is an "object ID -> note blob" mapping stored as an ordinary tree

**Approach**: A notes ref (default `refs/notes/commits`, see [`git@03b4152:notes.h#L62-L74`](https://github.com/git/git/blob/03b4152/notes.h#L62-L74)) points to a commit; in the commit's tree, the path is the hex ID of the annotated object and the content is the note blob. With few notes they sit directly in the root tree; when a level has many notes, the IDs are split into directories by the first two characters, then two more, and so on (2/38, 2/2/36); the criterion is "are all 16 branches at this level already subtrees" ([`git@03b4152:notes.c#L505-L540`](https://github.com/git/git/blob/03b4152/notes.c#L505-L540)).

**Why**: notes reuses all of Git's existing machinery: it is an ordinary object, content-addressed, packable, synchronizable through ordinary fetch/push (as long as `refs/notes/*` is synchronized); its storage format is just a tree, requiring no new object type. Adaptive fanout gives both small and large note sets reasonable lookup cost, the same idea as loose objects being split into directories by first byte (see [[object-model]]).

**Cost**: notes do not propagate automatically with the annotated object: the default refspec that `git clone` writes is `+refs/heads/*:refs/remotes/<remote>/*` (the whole `refs/` only with `--mirror`), see [`git@03b4152:builtin/clone.c#L890-L890`](https://github.com/git/git/blob/03b4152/builtin/clone.c#L890-L890), [`git@03b4152:builtin/clone.c#L1296-L1296`](https://github.com/git/git/blob/03b4152/builtin/clone.c#L1296-L1296), [`git@03b4152:builtin/clone.c#L824-L826`](https://github.com/git/git/blob/03b4152/builtin/clone.c#L824-L826); `refs/notes/*` is not among them, so teams must configure synchronization explicitly. The relationship between a note and its object is a weak reference: once the annotated object is reclaimed by gc, the note becomes an orphan.

### 2. Notes carry their own version history and can be merged

**Approach**: On every note modification, `create_notes_commit` writes the entire notes tree as a new commit whose parent is the commit the notes ref previously pointed to, then moves the notes ref with an ordinary ref update and records a reflog message prefixed with `notes:` ([`git@03b4152:notes-utils.c#L12-L66`](https://github.com/git/git/blob/03b4152/notes-utils.c#L12-L66)). After two people modify notes concurrently, the notes ref can be merged like a branch: the strategies are manual, ours, theirs, union, cat_sort_uniq ([`git@03b4152:notes-utils.h#L29-L35`](https://github.com/git/git/blob/03b4152/notes-utils.h#L29-L35)); under the manual strategy, conflicts are written into the `.git/NOTES_MERGE_WORKTREE` directory and committed after resolution ([`git@03b4152:notes-merge.h#L31-L56`](https://github.com/git/git/blob/03b4152/notes-merge.h#L31-L56)).

**Why**: notes are mutable, and mutable data needs an audit trail: who changed "review passed" to "review rejected", and when? Storing every version of the notes as a chain of commits yields a free changelog (see [[pattern-immutable-core-mutable-pointers]]: the only mutable thing is the single notes ref pointer). The merge semantics of notes differ from code; in most cases "keep both sides' notes", so dedicated strategies such as union and sort-dedupe are provided.

**Cost**: The notes history and the annotated object's history are two independent lines, so "which version of the code a given note corresponded to at a given moment" must be correlated by hand. Merge strategies work at the granularity of a whole note; structured merging inside a note is left to the caller.

### 3. Multiple notes on the same object: the combination function decides the semantics

**Approach**: When adding a note to an object that already has one, the combination function passed in by the caller decides the result: built in are concatenate, overwrite, ignore the new value, and concatenate-then-sort-dedupe; an empty OID result means delete the note ([`git@03b4152:notes.h#L10-L41`](https://github.com/git/git/blob/03b4152/notes.h#L10-L41)). During a history rewrite (amend, rebase), `notes.rewrite.<command>` decides whether to carry the old commit's notes over to the new commit, and `notes.rewriteMode` decides which combination mode to use when carrying ([`git@03b4152:notes-utils.c#L103-L176`](https://github.com/git/git/blob/03b4152/notes-utils.c#L103-L176)).

**Why**: "A second value arrived for the same key" is the most common conflict in metadata systems, and there is no universal answer: CI results should overwrite, review comments should append, tag sets should deduplicate. Making the choice a passable function is more general than hard-coding one semantics. Automatically carrying notes across a history rewrite prevents all notes from "disappearing" after a rebase (in fact they are attached to the old commits that are no longer on the branch).

**Cost**: The combination semantics is the caller's choice; if the same notes ref is written by different tools with different combination modes, the results may be inconsistent.

### 4. replace: treat A as B at the read layer, leaving the original object unchanged

**Approach**: `refs/replace/<ID of A>` points to the replacement object B. On first need, `prepare_replace_object` walks the refs under `refs/replace/`, parses the original ID from the ref name, and builds an "original ID -> replacement ID" map under a lock that guarantees initialization once; duplicate replacement refs are an immediate error ([`git@03b4152:replace-object.c#L11-L55`](https://github.com/git/git/blob/03b4152/replace-object.c#L11-L55)). When reading an object, `lookup_replace_object` first does two cheap checks: if replacement is disabled or the map is empty, return the original ID directly ([`git@03b4152:replace-object.h#L45-L53`](https://github.com/git/git/blob/03b4152/replace-object.h#L45-L53)); otherwise look up the map, allowing B to be replaced by C again, but at most 5 levels, erroring beyond that to prevent cycles ([`git@03b4152:replace-object.c#L57-L83`](https://github.com/git/git/blob/03b4152/replace-object.c#L57-L83)). The object read path calls it when the `OBJECT_INFO_LOOKUP_REPLACE` flag is set ([`git@03b4152:odb.c#L550-L551`](https://github.com/git/git/blob/03b4152/odb.c#L550-L551)).

**Why**: A replacement is just a ref, so it can be pushed, fetched, deleted, and recorded in the reflog like a ref; undoing a replacement is deleting the ref. Not a single byte of the original object changes, nor the IDs of any downstream commits, so signatures (see [[signatures-and-trust]]) remain valid. A typical use is to "splice" one piece of history onto another, or to overwrite a problematic object with a corrected one, without rewriting the whole repository.

**Cost**: Replacement makes "the history I see" depend on which `refs/replace/` refs exist locally; two clones may see different content for the same commit ID. That is dangerous for auditing, hence decision 5.

### 5. Integrity-related commands bypass replacement unconditionally

**Approach**: Replacement is enabled only when all three conditions hold: `disable_replace_refs()` has not been called, `GIT_NO_REPLACE_OBJECTS` is not set, and the repository has not set `core.useReplaceRefs=false` ([`git@03b4152:replace-object.h#L22-L32`](https://github.com/git/git/blob/03b4152/replace-object.h#L22-L32)). `fsck`, `prune`, `pack-objects`, `index-pack`, `commit-graph`, `multi-pack-index` and other commands call `disable_replace_refs()` directly at startup (such as [`git@03b4152:builtin/fsck.c#L879-L879`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L879-L879), [`git@03b4152:builtin/commit-graph.c#L356-L356`](https://github.com/git/git/blob/03b4152/builtin/commit-graph.c#L356-L356), [`git@03b4152:builtin/pack-objects.c#L5254-L5254`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L5254-L5254)). When creating a replacement, the replacement object must have the same type as the original unless `--force` is explicit ([`git@03b4152:builtin/replace.c#L173-L195`](https://github.com/git/git/blob/03b4152/builtin/replace.c#L173-L195)).

**Why**: Replacement is a "display-layer" correction, whereas integrity checks, garbage collection, packing, and derived indexes must all be based on the actually stored objects: if fsck saw the replaced data, it could not detect corruption of the real object; if commit-graph built its index according to replaced parent relationships, it would disagree with the object database (see [[commit-graph-reachability]]); if pack-objects packed according to the replaced data, what it sent to others would not be the original object. The type constraint prevents replacements like "replace a commit with a blob" that would crash upper-layer code.

**Cost**: The same repository presents two views under different commands, and users need to understand that "what log sees" and "what fsck checks" may not be the same data.

### 6. Explicit retirement of the old mechanism: grafts give way to replace

**Approach**: The earlier `info/grafts` file could directly rewrite a commit's parent list, but it was a local file that was not transferred with synchronization and did not enter the reflog. Reading a grafts file now prompts that it is deprecated and will be removed in a future version, and tells the user to convert with `git replace --convert-graft-file` ([`git@03b4152:commit.c#L287-L300`](https://github.com/git/git/blob/03b4152/commit.c#L287-L300)). Shallow clones still internally use a graft structure to represent the truncation point (see [[repository-layout]]).

**Why**: For the same capability, implementing it with "a ref" is better than with "a side-channel file": synchronizable, auditable, revocable, and automatically protected by ref transactions and hooks. Giving a concrete migration command when deprecating is the standard way to evolve (see [[pattern-format-as-contract]]).

**Cost**: A graft data structure still exists internally for shallow, and only the user-visible file is deprecated; the two are easily confused.

## Reusable conclusions

- **Metadata on immutable records is stored in a separate "record ID -> note" mapping**, and the mapping itself is versioned (one pointer plus a chain of snapshots), giving both mutability and auditability.
- **Multiple values for the same key are given semantics by a pluggable combination function** (overwrite, append, dedupe).
- **When records are rewritten, metadata needs explicit carrying rules**, or it will "go missing" attached to the old record.
- **Correct errors with "read-layer replacement" rather than changing the original record**: the replacement declaration is itself a synchronizable, revocable record; integrity checks, reclamation, and indexes must bypass replacement to see the real data.
- **Replacement needs a depth limit and a type constraint**, to prevent cycles and type confusion.

**When not to copy this**:

- When metadata must be strongly consistent with the record (written in the same transaction, no record allowed to exist with metadata missing), a separate mapping is unsuitable; write the metadata as part of the record (at the cost of changing the ID), or use external storage that supports transactions.
- When law or compliance requires "everyone sees the same history", read-layer replacement is dangerous: different copies may see different content. Errata in such scenarios should use "append a correction record" rather than replacement.
- When the volume of notes far exceeds the volume of records and retrieval is by note content (for example, querying by reviewer), a tree keyed by ID does not help, and a separate index is needed.

## Comparison with AOSA

- V2-006-057, V2-006-058: AOSA introduces the four object types and the structure of a tree. notes introduces no new object type; it reuses a tree to store "object ID -> note" as a path-to-blob mapping.
- V2-006-074, V2-006-075: AOSA discusses cases in the DAG where commit ownership is hard to determine and cherry-pick can be used. `notes.rewrite` carries notes across a history rewrite precisely so metadata is not lost after cherry-pick and rebase.
- notes and replace already existed when AOSA was written, but the book does not discuss them.

## Related chapters

- [[git-inspired-architecture]]: notes is a "metadata pointer" on the L2 pointer layer, and replace is a controlled exception at the read layer; the corresponding pattern chapter is [[pattern-immutable-core-mutable-pointers]].
- [[signatures-and-trust]]: replacement does not break the original object's signature.
- [[commit-graph-reachability]]: why derived indexes must bypass replacement.
- [[repository-layout]]: the internal graft representation for shallow.
- [[gc-and-repack]]: notes become orphans after the annotated object is reclaimed.
