---
id: GIT-VER-006
topic: VER
checklist_row: 29
title: "Identity normalization with a mailmap"
chapters: [mailmap-identity-normalization]
description: "Keep raw identities in the immutable records, maintain a versioned mapping from raw to canonical identity, match primarily by the stable identifier with an optional secondary key, and apply the mapping only at display time while keeping the raw view available."
born: 2026-11-30
---

## The design question

An entity changes name, email, or account, but its old identity is written into immutable, signed records; rewriting those records changes every derived ID and breaks signatures. Yet per-author statistics split one person into several, and readers want one canonical identity. How do you reconcile an entity that changed identity without editing history?

## Git's answer

Git never rewrites the author field, because it participates in the commit hash and in the signature. Instead `.mailmap` is a versioned mapping table from raw identities to canonical ones: committed and reviewed like any file, read from `HEAD:.mailmap` in a bare repository, optionally layered by `mailmap.blob` and a local `mailmap.file`. The original email is the primary key, with an optional original name in a secondary table under that email, compared case-insensitively; lookup goes by email, subdivides by name when a secondary entry exists, and falls back to the email-only entry when no name matches.

The mapping is applied only when displaying or counting: `map_user` replaces the raw name and email at the point of use, `log` enables it by default, and the format placeholders expose both views with uppercase `%aN` giving the canonical value and lowercase `%an` the raw one. `cat-file --use-mailmap` rewrites only the author, committer, and tagger headers on output; the object database and object IDs are untouched. Because the mapping file is untrusted repository content, reading the in-repository copy does not follow symbolic links.

## Evidence

- `git@03b4152:mailmap.c#L209-L235` — the mapping sources are the working-tree `.mailmap`, `HEAD:.mailmap` for a bare repository, `mailmap.blob`, and a local `mailmap.file`.
- `git@03b4152:mailmap.c#L58-L96` — the table is keyed by original email, with name-keyed entries in a secondary table.
- `git@03b4152:mailmap.c#L294-L331` — lookup goes by email first, then by name, then falls back to the email-only entry.
- `git@03b4152:pretty.c#L777-L812` — uppercase placeholders use the mapping while lowercase placeholders keep the raw identity.
- `git@03b4152:builtin/cat-file.c#L90-L99` — `cat-file --use-mailmap` rewrites only the headers on output, not the stored object.
- `git@03b4152:mailmap.c#L141-L167` — the in-repository mapping file is opened without following symbolic links.

## Cost

Every display point must remember to apply the mapping or it shows the raw value, and different tools using different tables see different canonical identities. A committed mapping table is public and linking an old email to a new identity can itself leak personal information. Case-insensitive matching can merge two genuinely different people, and the four line forms take effort to learn. The same command can print different authors under different configuration.

## When not to

- When the identity merge affects permissions or money (treating two accounts as the same entity), a display-layer mapping is not enough; establish a formal entity relationship with approval in the business layer.
- When the mapping itself is private (an old name or email), do not put it in a public repository table; use only the local file.
- In case-sensitive identifier systems, case-insensitive matching causes wrong merges; use exact matching.

## Related genes

- [GIT-VER-007](GIT-VER-007-author-and-time-recording.md) — how the raw identity was originally written into each record.
- [GIT-VER-003](GIT-VER-003-notes-and-errata.md) — another way to correct a record without rewriting it.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — normalization is a derived view computed from the raw facts, not written back.
- [GIT-SEC-003](GIT-SEC-003-signatures-and-trust.md) — signatures cover the raw author field, which is why it cannot be rewritten.
