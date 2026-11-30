---
id: GIT-VER-002
topic: VER
checklist_row: 7
title: "Merge semantics"
chapters: [merge-and-conflict-resolution, dag-and-merge]
description: "Merge against a computed common ancestor with a per-path driver, classify what cannot be merged into typed conflicts, expose them as structured state, and replay recorded resolutions."
born: 2026-11-30
---

## The design question

When two lines of development diverge, what does combining them mean? Picking one side silently loses the other's work, while applying a line-based diff to every format produces syntactically valid but semantically wrong data. The semantics must say where the two sides diverged, who decides how a given path merges, and how a case that cannot be resolved is represented so a person or a tool can act on it.

## Git's answer

The merge base is computed on the DAG, and with several equally good ancestors they are recursively merged into one virtual ancestor before a single three-way merge. Merge semantics are chosen per path through the `merge` attribute: the built-in `text`, `binary`, and `union` drivers, or an external command whose template receives `%O`, `%A`, `%B` as temporary files and writes the result back to `%A`, with exit code 0 for clean, 1 to 128 for conflict, and a signal for error. Content judged binary or oversized is downgraded to the binary driver, which never attempts a merge in the middle.

Conflicts are typed rather than uniform: `enum conflict_and_info_types` separates content, binary, file/directory, mode, modify/delete, the rename kinds, and submodule failures, with a dividing line between conflicts a user can resolve and errors that abort. Externally a conflict is a path with at most three stage entries, so it is queryable state rather than only markers in a file. Nested merges lengthen the markers so inner and outer conflict blocks stay distinguishable, and rerere normalizes a conflict hunk, hashes it into an ID, and stores `preimage` and `postimage` under `rr-cache/<ID>/` so a repeated manual resolution can be replayed.

## Evidence

- `git@03b4152:merge-ll.c#L363-L394` — the merge driver is selected per path from the `merge` attribute.
- `git@03b4152:merge-ll.c#L191-L269` — external drivers receive ancestor, ours, and theirs as temporary files and signal the outcome by exit code.
- `git@03b4152:merge-ll.c#L117-L129` — the text driver switches to the binary driver on oversized or binary content.
- `git@03b4152:merge-ort.c#L530-L586` — the typed conflict enum, with a dividing line between resolvable conflicts and fatal errors.
- `git@03b4152:merge-ort.h#L145-L163` — conflicts are exposed as a path plus at most three stage entries.
- `git@03b4152:rerere.c#L340-L409` — a conflict hunk is normalized and hashed into a stable conflict ID.

## Cost

Attributes are matched by path, so a renamed file may fall under a different driver. An external driver starts one process per file, which is slow with many conflicts, and it must handle the virtual-ancestor case itself. Rename detection defeats the OID short-circuit, forcing content to be read and deferred structures to be maintained. The whole result tree is built in memory before anything is written, which costs memory on a large merge. rerere is off by default, lives only locally, and may replay a resolution that was right once and is no longer.

## When not to

- Structured data such as JSON, YAML, or database rows: a line-based three-way merge often yields valid syntax with wrong meaning, so use a structure-aware driver or validate afterwards.
- Conflicts depend strongly on context, such as security patches or environment-specific configuration: replaying an old resolution automatically is unsafe.
- The consumer is a machine that must parse the file: in-band conflict markers break it, so keep the conflict state out of band.
- Only last-writer-wins is needed: introducing a DAG and three-way merging is over-engineering.

## Related genes

- [GIT-VER-001](GIT-VER-001-history-dag.md) — the multi-parent record and merge base this semantics operates on.
- [GIT-RELY-001](GIT-RELY-001-undo-safety-net.md) — a recorded, replayable resolution is a safety net for repeated mistakes.
- [GIT-VER-005](GIT-VER-005-change-identity-patch-id.md) — recognizing the same change across rebases is the other side of repeated merges.
- [GIT-SEC-002](GIT-SEC-002-extension-code-trust.md) — external merge drivers are another extension point that executes configured code.
