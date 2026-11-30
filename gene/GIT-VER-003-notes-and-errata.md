---
id: GIT-VER-003
topic: VER
checklist_row: 17
title: "Notes and errata on immutable history"
chapters: [notes-and-replace]
description: "Attach later commentary as a versioned object-to-note mapping in its own ref, and correct a wrong record by a read-layer replacement ref that leaves the original bytes and signature untouched."
born: 2026-11-30
---

## The design question

Records are immutable, but review conclusions, audit results, and errata always arrive after the record is written. Editing the record changes its ID and every descendant, while keeping comments in a side file loses synchronization, merge, and audit trail. Where does later commentary go, and how do you correct a wrong record without rewriting history or breaking its signature?

## Git's answer

Two mechanisms cover the two needs. A note is a mapping from an object ID to a note blob, stored as an ordinary tree: a notes ref (default `refs/notes/commits`) points to a commit whose tree uses the annotated object's hex ID as the path and the note as the blob. With many notes the tree fans out adaptively (2/38, then 2/2/36) so lookup stays reasonable. Every modification calls `create_notes_commit`, which writes the whole notes tree as a new commit whose parent is the ref's previous value, so notes have their own changelog behind one mutable pointer. Notes merge like a branch, with `manual`, `ours`, `theirs`, `union`, and `cat_sort_uniq` strategies, and a pluggable combination function (concatenate, overwrite, ignore, sort-dedupe, empty means delete) decides what a second value for the same key means.

A replacement is a ref named `refs/replace/<old ID>` pointing at the substitute. `prepare_replace_object` builds the old-to-new map from those refs under a once-only lock, and `lookup_replace_object` consults it when the read path sets `OBJECT_INFO_LOOKUP_REPLACE`. Recursion is capped at five levels to prevent cycles, and the substitute must have the same type unless `--force`. Because correction is a display-layer view, integrity commands such as `fsck`, `prune`, `pack-objects`, `index-pack`, `commit-graph`, and `multi-pack-index` call `disable_replace_refs()` and see the real data. The old `info/grafts` file is deprecated in favor of replacement refs.

## Evidence

- `git@03b4152:notes.h#L43-L60` — a notes tree records its root, its ref, and its combination function.
- `git@03b4152:notes.c#L505-L540` — note paths fan out into directories as a level fills up.
- `git@03b4152:notes-utils.c#L12-L66` — each note change is a new commit whose parent is the previous notes commit.
- `git@03b4152:notes.h#L10-L41` — the combination function defines concatenate, overwrite, ignore, and dedupe semantics.
- `git@03b4152:replace-object.c#L11-L55` — the replacement table is built from refs under `refs/replace/`, keyed by the old ID.
- `git@03b4152:replace-object.h#L22-L32` — replacement can be disabled globally, and integrity commands do disable it.

## Cost

Notes do not travel with the objects they annotate: the default clone refspec covers branches, not `refs/notes/*`, so teams must synchronize notes explicitly, and a note is a weak reference that becomes an orphan when its object is reclaimed. The note history and the record history are separate lines, so correlating "which version of the record this note described" is manual. Merge works per whole note, not inside it. Replacement makes the visible history depend on which local refs exist, so two clones can show different content for the same ID, and the same repository presents one view to `log` and another to `fsck`.

## When not to

- Metadata must be strongly consistent with the record, written in one transaction with no record allowed to lack it: a separate mapping is unsuitable; put it in the record or in transactional external storage.
- Compliance requires everyone to see exactly the same history: read-layer replacement is dangerous; issue errata as appended correction records instead.
- Note volume far exceeds record volume and retrieval is by note content: a tree keyed by record ID needs a separate index.

## Related genes

- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — the single mutable pointer above an immutable snapshot chain.
- [GIT-VER-004](GIT-VER-004-structured-trailers.md) — metadata that rides inside the record rather than beside it.
- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — why correcting a record in place would change every downstream ID.
