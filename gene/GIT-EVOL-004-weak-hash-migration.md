---
id: GIT-EVOL-004
topic: EVOL
checklist_row: 37
title: "Weak-hash migration"
chapters: [hash-function-transition]
description: "Once the identity hash weakens, migrate one repository at a time via a format extension, keep a recomputable two-way map between old and new names, make the two forms round-trip convertible, give new commitments a separate signature field, and stage input and output through four reversible modes."
born: 2026-11-30
---

## The design question

When practical collisions make the identity hash untrustworthy, every record name, every internal reference, and every signature made under that hash become weaker at once. Because objects refer to one another by name, changing the algorithm changes the content of the objects that refer. The whole ecosystem cannot switch on the same day, and old software must not misread wider names. What is the safe path from a weakened hash to a stronger one?

## Git's answer

Git migrates one repository at a time and never mixes algorithms inside one repository. A SHA-256 repository sets format version 1 and `extensions.objectFormat = sha256`, plus `extensions.compatObjectFormat = sha1` when it must talk to old peers; a repository format extension makes older versions exit with an error instead of truncating or misreading a 64-hex name. Because the same logical object has different bytes under the two algorithms, the two forms are made round-trip convertible (blobs need none), and the repository keeps a locally generated, `fsck`-verifiable two-way mapping between old and new names: packed objects in the pack index, loose objects in an append-only `loose-object-idx` file protected by a lockfile. This map is derived data, not trusted input, and can be discarded after migration.

Signatures get their own field. A commit gains `gpgsig-sha256`, signed over the SHA-256 form, so a commit may carry the old signature, both, or only the new one, and old verifiers treat the third case as an ordinary unsigned commit. The cutover is staged in four input/output modes: dark launch (store new, show old), early transition (accept both, output old), late transition (accept both, output new), and migration complete (only new), each selectable by configuration and rollback-able on its own. The design also records its non-goals and rejected alternatives, such as mixing hashes or one signature covering both.

## Evidence

- `git@03b4152:Documentation/technical/hash-function-transition.adoc#L148-L175` — a repository format extension declares the object format and the compatibility format.
- `git@03b4152:Documentation/technical/hash-function-transition.adoc#L177-L203` — object names and object formats are round-trip convertible between the two algorithms.
- `git@03b4152:object-file-convert.c#L253-L290` — object content is converted by type, with blobs rejected because they need no conversion.
- `git@03b4152:loose.c#L214-L227` — the loose-object two-way name map is appended under its own file.
- `git@03b4152:Documentation/technical/hash-function-transition.adoc#L412-L428` — the separate `gpgsig-sha256` field lets old and new signatures coexist.
- `git@03b4152:Documentation/technical/hash-function-transition.adoc#L597-L631` — the four input/output modes stage the externally visible switch.

## Cost

Conversion requires every referenced object to be present locally, so shallow clones and skipped submodules are not yet supported. The loose-object map is a linear search, so loose objects must be kept few. The compatibility layer is ongoing computation and storage that should be stripped once no longer needed. Signatures already in history remain valid only for the old form and do not get stronger. Four modes times two storage formats makes a large test matrix, and during the transition users see names of both lengths. Migration is repository-wide, so old names survive only through the map.

## When not to

- When the hash is only an integrity check and records do not refer to one another by it, recompute a new checksum per record; the whole mapping machinery is unnecessary.
- When a legal or compliance rule says the external record number is immutable, do not let the hash be that number; use a stable business number and treat the hash as a replaceable proof.
- When the system is small and every replica is under your control, agreeing on one switch day is feasible and far simpler than maintaining a two-way map for years.

## Related genes

- [GIT-EVOL-001](GIT-EVOL-001-swappable-hash-algorithm.md) — the precondition: abstract the hash and remove hard-coded lengths before any migration.
- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — why the algorithm is baked into every ID and every internal reference.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — the old-to-new mapping is recomputable derived data, not trusted state.
- [GIT-EVOL-003](GIT-EVOL-003-gradual-representation-change.md) — the same staged-switch discipline applied to an internal representation.
