---
id: GIT-DATA-004
topic: DATA
checklist_row: 48
title: "Reproducible export"
chapters: [archive-reproducible-export]
description: "Make export a pure function of the version by deriving every environment-supplied archive field from the version or fixing it to a constant, embed the source content address in the artifact, read export rules from the exported tree itself, and tighten the remote export entry point to public names and enabled formats."
born: 2026-11-30
---

## The design question

What leaves the system to downstream is usually not the repository but a snapshot of one version, and two exports of the same version must yield the same bytes or downstream cannot confirm with a checksum that it received the right thing. Archive formats carry time, ownership, and permissions supplied by the exporting machine, which makes exports differ. Once the artifact leaves the repository, its origin is no longer visible. The design question is how to make export reproducible and how to make the artifact traceable back to its version.

## Git's answer

Export is made a pure function of the version. When a commit is given, the archive time is that commit's commit time; owner and group are fixed to 0 and `root`; permissions are derived from the type recorded in the tree rather than from any filesystem, directories and executables getting all bits and regular files read and write, then masked uniformly by a configurable mask whose default is 002; the entry order is the order of the tree. The full ID of the source commit is written into the comment field of a global extended header at the start of the tar, a position unpacking tools can ignore, giving a verifiable link from the artifact back to history.

Export rules travel with the version: `export-ignore` drops paths and `export-subst` expands `$Format:...$` placeholders from the commit information at export time, and the attributes are read from the exported tree loaded into the index rather than from the working tree, so an old version is exported with its own rules. For remote export the version must start from an existing ref name and cannot be an arbitrary object ID, and only formats marked as allowed for remote use are available; the archiver is a registry whose compressed variants delegate to a configurable external filter.

## Evidence

- `git@03b4152:archive.c#L485-L552` — the archive time is the commit time, and a remote request may start only from a ref name.
- `git@03b4152:archive-tar.c#L219-L238` — owner and group are fixed to 0 and `root`.
- `git@03b4152:archive-tar.c#L267-L277` — permission bits are derived from the tree type and masked.
- `git@03b4152:archive-tar.c#L330-L358` — the source commit ID is written into the global extended header comment.
- `git@03b4152:archive.c#L521-L545` — export attributes are read from the exported tree, not the working tree.
- `git@03b4152:archive.c#L703-L730` — only formats marked as remote-allowed can be used for a remote export.
- `git@03b4152:archive.c#L131-L228` — `export-ignore` skips paths and `export-subst` expands placeholders.

## Cost

Exported times and ownership reflect no real filesystem state. When a bare tree rather than a commit is given there is no commit time, so it falls back to the current time and the result is no longer reproducible. Only the tar format carries the source header, and a repackaged artifact loses it. If compression is delegated to an external program, a difference in its version changes the final bytes, and tree-only export does not expand placeholders. A wrong export rule silently leaves files out of the release package. A remote request by commit ID is refused by default, and content still reachable from an allowed ref remains reachable.

## When not to

- A report that must include export time and exporter: put that in a receipt record outside the archive, not mixed into an export that should be reproducible.
- Downstream needs to verify history rather than a single snapshot: provide a bundle or allow a clone.
- The export itself contains content that must stay confidential: excluding paths is not enough, because the excluded files remain in history and anyone with repository access can retrieve them.

## Related genes

- [GIT-VER-008](GIT-VER-008-tags-as-release-records.md) — a release package is normally exported from a tag record.
- [GIT-CFG-002](GIT-CFG-002-per-path-policy-stack.md) — the per-path attribute mechanism that `export-ignore` and `export-subst` rely on.
- [GIT-SEC-005](GIT-SEC-005-multitenant-storage-boundary.md) — why a remote export may start only from a ref name, not an arbitrary object ID.
- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — determinism rests on content-addressed identity.
