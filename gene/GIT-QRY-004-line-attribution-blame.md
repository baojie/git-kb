---
id: GIT-QRY-004
topic: QRY
checklist_row: 50
title: "Line attribution as a query"
chapters: [blame-line-attribution]
description: "Do not annotate each line at write time; derive per-line provenance by walking backwards from the current content and handing every surviving line to the parent that already contains it."
born: 2026-11-30
---

## The design question

Which change did each part of the current content come from? Recording an author per line at write time makes the storage format line-aware, forces every edit to maintain the annotations, and freezes the attribution rules: a wrong annotation cannot be corrected without rewriting history. Deriving the answer at query time keeps storage simple but costs computation on every question. Which side should carry the work?

## Git's answer

Git stores only whole snapshots, so blame is an algorithm over history. It starts from the queried version and tentatively charges every line to the newest commit as its suspects, then repeatedly takes a commit that still has suspects, diffs its lines against the same file in its parents, and hands responsibility for every line that already exists in a parent back to that parent; lines that cannot be handed off are confirmed as that commit's. Commits are processed from a priority queue ordered by time, and the work shrinks as lines are pinned down, so the walk can stop once everything is attributed. Merge commits are crossed cheaply: if a parent has exactly the same file content, all suspects move in one step. File location tries the same path first and rename detection only for parents where that failed, with a changed-path Bloom filter skipping commits that never touched the path. An ignore list lets responsibility pass through formatting commits by fuzzy matching and marks the lines whose attribution became approximate (`?`) or homeless (`*`). Optional move and copy detection matches identical line blocks within the file and in other files of the parent, and incremental mode streams each attribution as soon as it is determined.

## Evidence

- `git@03b4152:blame.c#L2588-L2650` — the main loop takes suspects from the priority queue and confirms whatever cannot be passed to a parent.
- `git@03b4152:blame.c#L2416-L2582` — responsibility is handed to parents by content equality, then per-parent diff, then lenient passes for ignored commits.
- `git@03b4152:blame.c#L1325-L1416` — the file is located in a parent first by its original path.
- `git@03b4152:blame.c#L1275-L1303` — a changed-path Bloom filter skips commits that did not touch the path.
- `git@03b4152:Documentation/blame-options.adoc#L119-L137` — ignored commits pass attribution through, with `?` and `*` marking approximate and homeless lines.
- `git@03b4152:builtin/blame.c#L280-L296` — each determined attribution is printed and flushed immediately.

## Cost

The result depends on the diff algorithm: a different diff may call different lines unchanged, so attribution shifts with settings. It answers when the text last changed, not who is responsible, and a whitespace-only commit can own a line. Rename tracking depends on a similarity threshold, so a heavily edited rename stops attribution at the rename commit. Move and copy detection is much slower and needs an empirical minimum block length. Every query recomputes, which is expensive on long histories, and incremental output arrives out of line order.

## When not to

- The relationship must be definite and auditable, such as which entries a ledger balance comes from: record the source explicitly at posting time instead of inferring it.
- Attribution is used for accountability or compliance: inferred per-line provenance is not evidence of responsibility.
- The data is not line-oriented (tables, binary, structured documents): per-line diff is meaningless and another attribution model is needed.
- Queries are very frequent and history very long: cache results or maintain a rebuildable attribution index.

## Related genes

- [GIT-QRY-005](GIT-QRY-005-infer-or-store-relations.md) — blame is the line-level instance of deriving relationships instead of storing them.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — attribution is disposable output computed above the immutable fact layer.
- [GIT-VER-005](GIT-VER-005-change-identity-patch-id.md) — change identity is the other provenance question that content can answer.
- [GIT-QRY-001](GIT-QRY-001-history-query-engine.md) — blame runs on the same history traversal and exclusion machinery.
