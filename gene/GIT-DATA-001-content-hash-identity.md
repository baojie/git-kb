---
id: GIT-DATA-001
topic: DATA
checklist_row: 1
title: "Content-hash identity"
chapters: [object-model, pattern-content-addressed-store]
description: "Let a record's identity be the hash of its canonical bytes, so any replica can name and verify the same fact without a central assigner."
born: 2026-11-30
---

## The design question

Who assigns the identity of a record? A central service can hand out increasing numbers, but then offline writers and independent replicas cannot agree on names. A writer-chosen random ID avoids coordination but says nothing about the bytes. Content addressing asks the record to name itself: identity is a function of what the record is.

## Git's answer

An object ID is the hash of `"<type> <size>\0" + content`, where the type is one of blob, tree, commit, and tag. The type and length are inside the hash input, so the same bytes read as two different types get two different IDs, and a streaming reader learns the size before it allocates. Writes are idempotent: if the object already exists, Git only refreshes its timestamp. Any reader recomputes the hash from the bytes it received and compares, so a replica does not have to trust the sender. Identity is decoupled from location: the same ID can be served by the local store, an alternate, or an in-memory layer.

## Evidence

- `git@03b4152:object-file.c#L102-L111` — `format_object_header` builds the `"<type> <size>"` header and counts the trailing NUL in its return value.
- `git@03b4152:object-file.c#L459-L473` — `hash_object_file` feeds the header and then the content into the hash.
- `git@03b4152:object-file.c#L113-L124` — `check_object_signature` recomputes the ID from the bytes for independent verification.
- `git@03b4152:odb.c#L992-L999` — `odb_write_object_ext` returns early, refreshing only the mtime, when the object already exists.
- `git@03b4152:odb.h#L44-L50` — the object database is a chain of sources, so lookup by ID is separate from where the bytes live.

## Cost

The ID freezes the serialization: any change of field order, whitespace, or encoding produces a different name, so the format becomes a long-lived contract. The hash algorithm is embedded in every ID ever issued, which makes a later algorithm change a migration project rather than a configuration change. Content cannot be deleted or edited in place; every reference to it must be rewritten or the bytes must be kept.

## When not to

- Records have a natural business key and a single writer: canonicalization plus hashing buys little.
- The data is fine-grained mutable state (balances, counters) updated in place: rewriting a whole record per change is write amplification.
- The content must be truly deleted (private data, a leaked secret): put it in deletable external storage and keep only a non-sensitive reference in the content-addressed layer.

## Related genes

- [GIT-DATA-002](GIT-DATA-002-canonical-serialization.md) — unique serialization is the precondition that makes the hash a stable name.
- [GIT-EVOL-001](GIT-EVOL-001-swappable-hash-algorithm.md) — the algorithm behind the hash must be replaceable.
- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — immutable facts need a small mutable pointer layer above them.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — deduplication and packing live in the disposable derived layer.
