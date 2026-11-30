---
id: GIT-QRY-005
topic: QRY
checklist_row: 55
title: "Infer or store relationships"
chapters: [rename-detection, blame-line-attribution, patch-id-change-identity]
description: "Derive relationships that follow from content and can improve over time; store explicitly those that are business facts or must be audit-exact."
born: 2026-11-30
---

## The design question

Records have relationships: this file is that file renamed, this line came from that change, this commit is the same change as that one. A system can record the relationship at write time or compute it at query time. Storing makes the relationship cheap and stable but forces every writer to declare it and freezes the rules that produce it. Inferring keeps the fact layer minimal and lets the rules improve for all old data, but pays on every query and can be approximate. Which relationships belong where?

## Git's answer

Git's rule is to derive what can be derived from content and to store only what is a business fact. Three subsystems are the same decision at three granularities. Rename detection stores no rename in trees or commits: `diffcore_rename_extended` runs when two trees are compared, treats deletions as sources and additions as targets, first pairs identical content by hash, then pairs remaining unique same-name candidates, and only then computes a similarity matrix by counting chunk hashes; the matrix is quadratic and has an explicit budget (`rename_limit`, 1000 for diff and 7000 for merge) beyond which Git degrades and tells the user. Blame stores no line author: it walks backwards from the current content, handing each surviving line to a parent that already contains it, and lets an ignore list pass responsibility through formatting commits. Change identity is stored as neither: a commit ID cannot survive replay because it includes the parent, so `commit_patch_id` defines a second identity over the diff with hunk line numbers and whitespace normalized, per-file hashes combined commutatively so file order does not matter, and a two-level lookup that buckets by a cheap header-only ID and computes the full ID lazily. The counterpart is equally explicit: when a relation is a business fact, such as a ledger reversal naming its original entry, inference is not acceptable and the link must be written into the record.

## Evidence

- `git@03b4152:diffcore-rename.c#L1464-L1475` — rename detection runs on the comparison of two trees, not on stored rename data.
- `git@03b4152:diffcore-rename.c#L276-L324` — identical content is paired first through a hash table, the cheapest exact rule.
- `git@03b4152:diffcore-rename.c#L1086-L1128` — the similarity matrix is abandoned when the candidate count exceeds `rename_limit`.
- `git@03b4152:blame.c#L2588-L2650` — line attribution is recomputed by walking back from the result, not read from storage.
- `git@03b4152:diff.c#L6860-L6957` — patch-id hashes the normalized diff, excluding hunk headers and whitespace.
- `git@03b4152:patch-ids.c#L86-L98` — a cheap header-only patch-id buckets commits and the full ID is computed only on comparison.

## Cost

Every inference is paid at query time, and the same history can yield different answers under different versions, thresholds, and diff settings. Inference must be bounded: beyond the rename budget the relationship is simply lost, and blame depends on a similarity threshold and a diff algorithm. Approximations can be wrong, so their output carries markers rather than certainty. On the storage side, anything not stored must be recomputed everywhere it is needed, and callers must be taught that results are hints.

## When not to

- The relationship itself is the business fact (a reversal names its original entry, a document supersedes another): store it explicitly at write time.
- Inference feeds an automated decision (automatic merge, automatic migration) where an error is expensive: require human confirmation.
- The relationship must be auditable and reproducible, not approximate: store the link and the rule that produced it.
- There are few records and comparison is cheap: the staged pipeline and its budget are unnecessary complexity.

## Related genes

- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — inferred relationships live in the disposable layer above immutable facts.
- [GIT-QRY-004](GIT-QRY-004-line-attribution-blame.md) — the line-level instance of this rule, including its limits.
- [GIT-VER-005](GIT-VER-005-change-identity-patch-id.md) — the change-level instance and its deliberate non-cryptographic normalization.
- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — content equality is the cheap exact rule every inference starts from.
