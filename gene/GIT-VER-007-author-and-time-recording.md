---
id: GIT-VER-007
topic: VER
checklist_row: 38
title: "Recording who and when for every record"
chapters: [ident-and-time-recording]
description: "Record two identities and two moments per commit, store time as an absolute epoch plus the zone offset at that instant, resolve identity strictly and refuse to guess, and validate the ident line character by character when reading."
born: 2026-11-30
---

## The design question

Every record must answer "who, and when", but one field cannot serve two questions: the person who wrote the content is often not the person who wrote this record, and "when it first happened" differs from "when this object was generated". Time must compare across zones yet still say what time it was locally for the party involved. A missing identity that is silently filled in becomes permanent the moment the record is immutable. The design question is how to separate these facts and how strict to be on the write path without making the read path brittle.

## Git's answer

A commit carries an `author` line and a `committer` line, each with a name, an email, an absolute time, and a zone offset. When history is rewritten, the author fields are copied and the committer fields are updated, and rebase can optionally force the committer time equal to the author time. Identity is resolved in a fixed order: caller-supplied value, the corresponding environment variables (`GIT_AUTHOR_*`, `GIT_COMMITTER_*`), configuration (`user.name`, `author.name`, `committer.name`), and only last the system account and hostname. The path that writes a permanent record uses strict mode: if the configuration forbids guessing, or the detected value is untrustworthy, or the name is empty, it errors and prints the commands that would configure identity.

Time is stored once in one format: epoch seconds, a space, a sign, and four digits of hours and minutes, where the offset is computed from local time versus UTC at write time. Human-supplied dates are parsed and rewritten into the same format at the entry point. Before formatting, characters that are delimiters of the line, such as newlines and angle brackets, are stripped from name and email, so a caller-supplied name cannot forge extra header lines. The default "now" is taken once per process and cached, with an explicit reset for multi-step operations, so all records of one operation share a time. fsck validates the ident line character by character on the read side, with a separate message identifier per malformation.

## Evidence

- `git@03b4152:commit.c#L1700-L1706` — a commit writes an author line then a committer line, both obtained in strict mode by default.
- `git@03b4152:ident.c#L565-L589` — the author and committer identities are read from separate environment variables and flagged as explicitly given or not.
- `git@03b4152:ident.c#L456-L542` — the ident formatter takes a value level by level and, in strict mode, errors instead of guessing.
- `git@03b4152:date.c#L835-L844` — the timestamp is written as epoch seconds, a space, a sign, and four digits.
- `git@03b4152:date.c#L1057-L1069` — the offset is computed at write time from the difference between local time and UTC.
- `git@03b4152:ident.c#L191-L201` — the default timestamp is generated once per process and cached.
- `git@03b4152:fsck.c#L877-L948` — the ident line is validated character by character, including zero padding and time overflow.

## Cost

The two times coexist, so "sort by time" is ambiguous and different commands default to different choices. Both times are only declared values and can be set arbitrarily, so neither is a trusted time. An offset is not a time zone, so `+0800` cannot be turned back into a named region. Precision is one second, so several records in the same second cannot be ordered by time. Strict mode forces configuration before the first commit, which makes automated build machines and containers fail unless they set the environment variables. Delimiter cleaning is silent, so the name finally stored may not match what was typed.

## When not to

- The ledger needs a trusted time and provenance: keep the declared time but add a receiving-side or timestamp-authority time alongside it.
- The system has unified authentication: record the authenticated subject identifier directly and do not let clients fill in free-form name and email.
- Events need sub-second ordering: use a higher-precision clock plus a logical sequence number.
- Business logic depends on region-specific time-zone rules: store the zone identifier separately, because the offset alone is not enough.

## Related genes

- [GIT-VER-006](GIT-VER-006-identity-normalization-mailmap.md) — a wrongly written identity can only be merged at the display layer after it is immutable.
- [GIT-SEC-003](GIT-SEC-003-signatures-and-trust.md) — a declared identity becomes verifiable only through signatures.
- [GIT-QRY-001](GIT-QRY-001-history-query-engine.md) — traversal order relies on the declared commit time recorded here.
- [GIT-VER-008](GIT-VER-008-tags-as-release-records.md) — a tag's tagger line reuses the same identity and time formatting.
