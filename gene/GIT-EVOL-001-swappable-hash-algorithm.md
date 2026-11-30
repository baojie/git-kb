---
id: GIT-EVOL-001
topic: EVOL
checklist_row: 2
title: "Swappable hash algorithm"
chapters: [hash-function-transition]
description: "Turn the hash into a function table, declare one algorithm per storage unit through a format extension, keep old and new names convertible, and switch inputs and outputs in stages."
born: 2026-11-30
---

## The design question

A content-addressed store makes the hash function the name of every record, and every record that refers to another embeds that name. The algorithm will eventually weaken, but replacing it renames all of history at once, while peers, servers, and tools migrate on their own schedules. Can the identity algorithm be swapped later without requiring the whole world to change on the same day?

## Git's answer

The algorithm is an entry in a function table. `struct git_hash_algo` holds the name, a four-byte format ID, the raw and hex lengths, the init/update/final pointers, and the well-known IDs of the empty tree and empty object under that algorithm; `struct object_id` is sized for the longest algorithm and carries an algorithm number. Hard-coded 20-byte and 40-hex assumptions are replaced by an abstract length. One algorithm is used per repository, declared as repository format version 1 plus `extensions.objectFormat`, and `extensions.compatObjectFormat` when interoperability is wanted, so older software refuses the repository instead of misreading a 64-bit name.

The two object forms are round-trip convertible by object type (blobs need no conversion), and a locally generated mapping between old and new names is kept: for loose objects in an append-only `loose-object-idx` protected by a lockfile, for packed objects in the pack index. Because the mapping can be recomputed from the objects and checked by `fsck`, it is derived data that no one has to trust. Signatures get a separate field (`gpgsig-sha256`), and the visible switch is decoupled from the internal one through four modes: dark launch, early transition, late transition, and complete migration.

## Evidence

- `git@03b4152:hash.h#L294-L335` — the algorithm description table: name, format ID, lengths, function pointers, and the well-known empty-tree and empty-object IDs.
- `git@03b4152:hash.h#L186-L232` — the object ID struct is allocated at the maximum length and carries an algorithm number.
- `git@03b4152:setup.c#L660-L689` — parsing of the `objectformat` and `compatobjectformat` repository format extensions.
- `git@03b4152:object-file-convert.c#L253-L290` — object content is converted by type, and blobs are rejected because they need no conversion.
- `git@03b4152:loose.c#L214-L227` — the old-to-new name mapping for loose objects is appended to a separate map file.
- `git@03b4152:Documentation/technical/hash-function-transition.adoc#L597-L631` — the four input/output modes that decouple storage migration from the names users see.

## Cost

Every object ID occupies memory at the maximum length and carries an extra algorithm field, and every hash computation gains an indirect call. Migration is repository-wide: after conversion every object name changes, and old names kept in tickets, mail, or commit messages are recoverable only through the mapping table. Conversion requires all objects a record refers to to be present locally, so shallow clones are excluded. The loose-object map is a linear search, so loose objects must stay few, and the whole compatibility layer carries ongoing computation and storage until it is stripped.

## When not to

- Records do not reference one another by hash and the hash is only an integrity check: recompute a checksum per record instead of maintaining two namings.
- A legal or compliance rule fixes the record number: keep a stable business number and treat the hash as a replaceable integrity proof.
- The system is small and all replicas are under one party's control: agreeing on a single switch day is simpler than maintaining a two-way mapping for years.

## Related genes

- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — content addressing is the premise that makes the algorithm hard to replace.
- [GIT-DATA-002](GIT-DATA-002-canonical-serialization.md) — the canonical bytes are what the algorithm hashes and what must stay convertible.
- [GIT-EVOL-004](GIT-EVOL-004-weak-hash-migration.md) — the same identity migration seen from the side of a weakening hash.
- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — declaring the algorithm as a format extension is one instance of the general evolution rules.
