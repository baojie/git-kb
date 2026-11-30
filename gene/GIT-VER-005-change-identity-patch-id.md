---
id: GIT-VER-005
topic: VER
checklist_row: 19
title: "Change identity after rebasing"
chapters: [patch-id-change-identity]
description: "Give a change a second, normalized identity over its diff alone, so a replay onto a new base is still recognizable, and use a two-level fingerprint plus optimal pairing to decide what is the same change."
born: 2026-11-30
---

## The design question

A record's ID is a hash over its content and its parent, so replaying the same change onto a new base produces a new ID even though the change is identical. How do you recognize that a change already exists elsewhere, skip it during a replay, and pair the commits of one patch series with another, without confusing "the same change" with "the same record" or trusting content similarity where exact linkage is required?

## Git's answer

`commit_patch_id` defines a second identity over the diff alone, and it exists only for commits with zero or one parent; a merge has none because its diff differs against each parent. For each modified file the hash covers, in order, the normalized path, a creation or deletion or mode marker, the before and after blob IDs for binary files, and the text diff generated without hunk headers, with whitespace stripped from every line. Each file's hash is then added to a running total 20 bytes at a time with carry, so file order does not matter. This makes the identifier a property of the change rather than of one diff invocation.

Lookup is two-level. Insertion computes only a cheap header-only patch-id for bucketing; the full patch-id is computed lazily only when two commits in the same bucket are compared, and if either cannot be computed the comparison says unequal, preferring to keep both. `log --cherry-pick` and `--cherry-mark` build a table for the smaller side of a symmetric difference and probe with the other side; rebase generates its patch list with `--cherry-pick --right-only`, which skips changes already upstream, and `--reapply-cherry-picks` turns that off. `range-diff` first pairs exact matches, then builds an n by n cost matrix from diff sizes with a creation factor (60 percent by default) and solves a linear assignment for the globally cheapest one-to-one correspondence, refusing when the matrix exceeds the memory limit.

## Evidence

- `git@03b4152:patch-ids.c#L8-L27` — patch-id is defined only for commits with no parent or one parent.
- `git@03b4152:diff.c#L6860-L6957` — the per-file hash covers path, mode, binary IDs, and headerless text diff.
- `git@03b4152:diff.c#L6816-L6830` — per-file hashes are summed with carry, making the result independent of file order.
- `git@03b4152:patch-ids.c#L86-L98` — a cheap header-only id buckets, and the full id is computed on demand.
- `git@03b4152:revision.c#L1225-L1301` — `--cherry-pick` computes ids for the smaller side and looks up the other side.
- `git@03b4152:range-diff.c#L327-L397` — rewritten commits are paired by a cost matrix and a linear assignment.

## Cost

Context lines still enter the hash, so a change moved next to different surrounding code gets a different identity, while two changes differing only in whitespace collapse to the same one. Merge commits have no identity at all. Summation is commutative but weaker than chaining, so patch-id is not tamper-evident and must never be used as a security identifier. A hot file that many commits touch destroys the bucketing and degenerates into many full diffs. Any upstream edit, even one line, defeats the skip and forces a manual conflict resolution. The quadratic assignment is slow for large series and its pairing depends on the creation factor.

## When not to

- Tamper evidence or cryptographic identity is required: the summation and whitespace normalization are not collision-resistant.
- Strictly traceable sameness is required, such as matching a ledger reversal to its original transaction: write the link into a record or trailer rather than infer it from content.
- Whitespace itself carries meaning, as in whitespace-sensitive languages or aligned tables: a whitespace-stripped identity will merge distinct changes.

## Related genes

- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — the record identity that this change identity deliberately does not replace.
- [GIT-QRY-005](GIT-QRY-005-infer-or-store-relations.md) — when a relation should be stored explicitly instead of inferred from content.
- [GIT-TXN-001](GIT-TXN-001-resumable-multi-step-operations.md) — the replay engine that uses change identity to skip work already done.
