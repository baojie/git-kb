---
id: GIT-DATA-005
topic: DATA
checklist_row: 52
title: "The patch as an interchange artifact"
chapters: [patch-interchange-format]
description: "Make one text carry both the review draft and the replay input: author, message, and diff in a familiar container, the base state written in, lenient parsing for discussion around it, and a three-way fallback when exact application fails."
born: 2026-11-30
---

## The design question

A change must be proposed through a channel that carries only text, read and discussed by people, approved, and then replayed by a machine on the other side. The artifact has two audiences with different needs: a human needs readable context and room for discussion, while a machine needs author, date, message, and an exact diff. It also travels through an uncontrolled medium that may alter whitespace, and the receiver's base may not match the proposer's. What must the exchange artifact carry?

## Git's answer

`format-patch` writes each commit as a mailbox message: the sender is the author, the date is the author date, the subject is the commit title, the body is the message, and the diff follows. The first line is a `From <commit-id>` line with a fixed magic timestamp that cannot occur in real mail, marking the file as tool output while still naming the original commit. An optional base block records `base-commit:` with a full commit ID and zero or more `prerequisite-patch-id:` lines, using a globally stable ID for the base and content fingerprints for patches not yet merged. On receipt, `mailinfo` is lenient: `From:`, `Date:`, and `Subject:` at the start of the body override the mail headers, and an optional scissors line discards discussion before it; the region after the three dashes is for the reviewer only and never enters history. `am` splits a mailbox into per-patch files and writes progress, author data, message, and options into a state directory so the series is interruptible. When a patch does not apply, it rebuilds a fake ancestor tree from the before/after blob IDs in the diff header, applies the patch to it, and three-way merges the result with the current state; if a required object is missing it says fallback is impossible. At start it records the then-current HEAD as an abort credential and refuses to roll back if HEAD has moved since the failure.

## Evidence

- `git@03b4152:log-tree.c#L508-L508` — each patch opens with `From <commit-id>` and a fixed magic timestamp.
- `git@03b4152:builtin/log.c#L1894-L1913` — the base block carries `base-commit:` and `prerequisite-patch-id:` lines.
- `git@03b4152:mailinfo.c#L628-L638` — header lines at the start of the body override the mail headers.
- `git@03b4152:mailinfo.c#L695-L745` — the scissors line is recognized with a constrained pattern and everything before it is discarded.
- `git@03b4152:builtin/am.c#L1562-L1659` — three-way fallback builds a fake ancestor from the blob IDs recorded in the patch.
- `git@03b4152:builtin/am.c#L2155-L2180` — abort compares HEAD with the recorded credential before rolling back.

## Cost

The text form fits textual content only; binary files need special encoding. The replayed commit has the same content but a new ID, so the two sides must match by content fingerprint. The base block is optional and not emitted by default, and prerequisites give only fingerprints the receiver must resolve. Lenient parsing has many edge cases, and a message line resembling a separator is misread. Fallback needs the receiver to already have the base blobs, and a three-way merge can succeed while merging wrongly, so affected files are listed for review. Correct use depends on mail clients being configured not to damage whitespace.

## When not to

- Both sides can synchronize directly and a platform carries review: the patch round trip is needless friction.
- The content is not text (binary files, structured database records): a line-based diff is neither readable nor reliable.
- The replayed record must keep the original identity: patch replay always produces a new commit ID.
- The change is a ledger posting whose base moved: re-approve rather than silently three-way merge a result nobody approved.

## Related genes

- [GIT-VER-005](GIT-VER-005-change-identity-patch-id.md) — the content fingerprint that survives replay and names prerequisites.
- [GIT-TXN-001](GIT-TXN-001-resumable-multi-step-operations.md) — the state directory that makes a patch series interruptible.
- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — content IDs in the diff header are what make the fake ancestor reconstructible.
- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — mail is untrusted input, so parsing must tolerate and bound it.
