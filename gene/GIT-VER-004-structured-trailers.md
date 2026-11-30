---
id: GIT-VER-004
topic: VER
checklist_row: 18
title: "Structured metadata inside a record"
chapters: [trailers-structured-metadata]
description: "Agree that a trailing paragraph of key-value lines is metadata, recognize it with a conservative heuristic that trusts the system's own markers, and make append policy explicit and idempotent."
born: 2026-11-30
---

## The design question

How do you carry parseable metadata in an immutable free-text record without changing the record format? Adding header fields means a format change that every reader and implementation must absorb, while parsing the body is ambiguous because ordinary prose can contain lines that look like `Key: value`. The metadata must also survive tools appending more of it, and must not be duplicated or shoved into the middle of the text.

## Git's answer

Git extends by convention, not by format. If the last paragraph of the commit message consists of `key: value` lines, it is a trailer block; the commit object and its hash input are unchanged, and old readers still store, transfer, and display it without parsing. `find_trailer_block_start` skips the first paragraph, which is always the title, then scans back from the end: the paragraph is a trailer block if every non-continuation line is trailer-shaped, or if it contains a Git-generated prefix such as `Signed-off-by: ` or `(cherry picked from commit ` and trailer lines make up at least one third of the lines. An indented line continues the previous trailer.

Appending is governed by a policy in `trailer.h`: where to insert, and what to do when the key already exists (append, replace, ignore, append only if different from the neighbor, or only if different from all existing values) and when it is missing. The default is end of message, append only if different from the neighbor. Values can be computed by `trailer.<name>.command`, whose argument is passed as a separate argv element rather than spliced into a shell string. Automated writers are idempotent and layout-preserving: `append_signoff` checks for an existing well-formed block and the same sign-off, adds exactly enough newlines for one blank line, and cherry-pick `-x` records its source in the same form. `%(trailers)` exposes a standard extraction format to downstream tools.

## Evidence

- `git@03b4152:trailer.c#L890-L983` — `find_trailer_block_start` implements the title skip and the conservative back-scan.
- `git@03b4152:trailer.c#L72-L82` — the prefixes Git itself writes are the high-confidence signal that relaxes the rest.
- `git@03b4152:trailer.h#L10-L29` — insertion position and the existing/missing key policies are enumerated.
- `git@03b4152:trailer.c#L218-L251` — a trailer value can be produced by an external command.
- `git@03b4152:sequencer.c#L360-L395` — sign-off is appended only when missing and preserves one blank line.
- `git@03b4152:pretty.c#L1288-L1330` — the log format extracts trailers so consumers need not reimplement the parser.

## Cost

Recognition is a heuristic, so users cannot always predict whether a paragraph will be treated as metadata, and different implementations can disagree on the same message. Key names have no registry, so the same key may mean different things in different teams. Append policy is configured per key and scattered across repositories, so behavior differs by environment. A failing command silently yields an empty value. The cherry-pick source line is text that points to an ID which may no longer exist after a later rewrite, not a verifiable reference. And because trailers are hashed with the commit, metadata that must change later cannot live there.

## When not to

- Business-critical fields such as amounts, accounts, or approval conclusions: make them formal fields of the record, or put them in a schema-bearing annotation, not in heuristically parsed text.
- Metadata that must be modified after the record is written: trailers are hashed with the record, so editing them rewrites history.
- Several tools write the same field without a shared parsing rule: a structured-text convention will drift; introduce a formal format and validation.

## Related genes

- [GIT-VER-003](GIT-VER-003-notes-and-errata.md) — modifiable metadata belongs in notes, not in the immutable body.
- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — the expensive alternative of adding a real format field.
- [GIT-VER-005](GIT-VER-005-change-identity-patch-id.md) — the cherry-pick source recorded as a trailer is exactly a change-identity hint.
