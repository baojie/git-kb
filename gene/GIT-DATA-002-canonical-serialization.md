---
id: GIT-DATA-002
topic: DATA
checklist_row: 3
title: "Canonical serialization"
chapters: [object-model, path-and-input-security]
description: "Define one byte sequence per logical record, fix field order and terminator handling, and reject alternate spellings of names that a target filesystem would treat as the same thing."
born: 2026-11-30
---

## The design question

When identity is the hash of bytes, two encoders that disagree about field order, whitespace, or a terminator give the same fact two different names, and every reference to it breaks. Cross-implementation agreement also fails if the same name can be spelled several ways. Is serialization unique, and who enforces that uniqueness on untrusted input?

## Git's answer

The hash input is `"<type> <size>\0" + content`, so the type and length are part of the identity, and a reader learns the size before allocating. Commit headers have one order: `tree`, then zero or more `parent`, then `author`, then `committer`; the source states that the same tree with a different parent order is a different commit. The parser requires the first line to be exactly `tree <hex>\n` followed by consecutive `parent` lines and reports `bogus commit object` otherwise. Tags likewise put `object` before `type`. Trees use a compact binary form, `mode name\0<raw oid>`, and the parser checks that the tail can hold a raw hash.

Uniqueness also applies to what an entry may name. On the road into the index, `verify_path_internal` and `verify_dotfile` reject `.`, `..`, and `.git` in any case, plus the aliases a target filesystem would resolve to `.git`: NTFS trailing spaces and dots, the `git~1` short name, alternate data streams, and the zero-width characters HFS+ ignores. A path may not have two spellings that land on the same file.

## Evidence

- `git@03b4152:object-file.c#L102-L111` — `format_object_header` builds the `"<type> <size>"` header and counts the trailing NUL in its return value.
- `git@03b4152:commit.c#L1677-L1698` — commit generation writes tree, parents, author, and committer in a fixed order.
- `git@03b4152:commit.c#L1692-L1696` — a source comment states that the same tree with a different parent order is a different commit.
- `git@03b4152:commit.c#L538-L577` — parsing requires the exact `tree` first line and consecutive parent lines, else `bogus commit object`.
- `git@03b4152:tree-walk.c#L17-L49` — tree entries are binary `mode name\0<raw oid>`, and the parser checks the tail can hold a raw hash.
- `git@03b4152:read-cache.c#L959-L1009` — `verify_dotfile` rejects `.`, `..`, and `.git` in any case, even without case folding.

## Cost

The identity freezes the serialization: renaming, reordering, or reformatting a field produces a new name, so the format becomes a long-lived contract. Extension is possible only by appending header lines, as signatures did, and existing fields cannot be renamed. The binary tree form is compact but unreadable without tools. The alias blacklist must grow with every filesystem quirk discovered, and it is inherently able to miss one. A parser that accepts an extra spelling silently creates a second name for the same fact.

## When not to

- A single trusted encoder writes the data and no second implementation will ever parse it: a stable canonical form buys little.
- Records must be edited by hand as plain text: a strict fixed order makes every manual edit a chance to produce a new identity.
- The target filesystem is controlled and homogeneous: the cross-platform alias checks cost without protecting anyone.

## Related genes

- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — the canonical bytes are what the hash names.
- [GIT-EVOL-001](GIT-EVOL-001-swappable-hash-algorithm.md) — the same bytes must be convertible when the algorithm changes.
- [GIT-SEC-001](GIT-SEC-001-validate-external-writes.md) — validation on the single road into the store is where path uniqueness is enforced.
- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — appending fields is the only extension route a frozen serialization leaves.
