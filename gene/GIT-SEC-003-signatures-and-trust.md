---
id: GIT-SEC-003
topic: SEC
checklist_row: 16
title: "Signatures and trust"
chapters: [signatures-and-trust]
description: "Put the signature inside the immutable record so its ID covers both content and signer, isolate the signed bytes for pluggable backends, report validity separately from trust, and use a nonce to bind a signature to one operation."
born: 2026-11-30
---

## The design question

A content hash proves that bytes did not change, not who wrote them: the author field is free text and anyone can copy a name. Attribution must cover the record content, yet the signature has to live inside the record it signs, and signature technologies, keys, and hash algorithms all change over decades. How do you attach "who wrote it" to a record, and separately "who pushed it" to an operation, without making either unverifiable later?

## Git's answer

The commit signature is a header field, `gpgsig` for SHA-1 or `gpgsig-sha256` for SHA-256, inserted at the end of the header block with a leading space on continuation lines. Verification calls `parse_buffer_signed_by_header`, which collects the signature lines into the signature and every remaining line, including the other algorithm's signature section, into the payload; signing "the object minus the signature" means the object ID fixes both content and signature, and because parents are in the payload, one signature endorses the whole ancestry. Tags append the signature at the end of the message and find it by its start marker.

Git does no cryptography itself. A backend table lists `openpgp`, `x509`, and `ssh` with their external program, verification arguments, marker, verify function, and sign function, and the marker at the start of the signature selects the backend. `check_signature` returns two independent facts: whether the signature is mathematically good, and the trust level (undefined through ultimate), with acceptance requiring the trust to reach `gpg.minTrustLevel`. SSH verification takes the timestamp from the committer or tagger line and passes it to `ssh-keygen` as `-Overify-time`, so key validity is judged as of signing time, and an allowed-signers file is mandatory. For a push, the server issues a nonce of timestamp plus HMAC over repository path and timestamp, compared in constant time with a clock-skew allowance, stores the certificate as a blob, and hands the result to `pre-receive` through `GIT_PUSH_CERT_*` environment variables.

## Evidence

- `git@03b4152:commit.c#L1144-L1182` — the `gpgsig` or `gpgsig-sha256` header is inserted into the commit header block.
- `git@03b4152:commit.c#L1197-L1240` — verification splits the object into signature lines and the payload that was actually signed.
- `git@03b4152:gpg-interface.c#L93-L124` — a table of pluggable backends with program, arguments, marker, verify, and sign.
- `git@03b4152:gpg-interface.c#L661-L688` — a good signature and a sufficient trust level are combined into the verdict.
- `git@03b4152:gpg-interface.c#L626-L657` — the signing time is read from the committer or tagger line of the payload.
- `git@03b4152:builtin/receive-pack.c#L625-L637` — each push gets a timestamp-plus-HMAC nonce that a replayed certificate cannot reuse.

## Cost

The signature must exist before the object is written; adding one later creates a new ID and forces every descendant to be rewritten. During a hash transition the signed payload depends on which algorithm is viewing the object, a subtle place for implementers to diverge. Verification depends on an external program being installed and new enough, so the same signature can verify differently on two machines. Signing-time validity is only as trustworthy as the time inside the record, which the signer wrote and can forge, and Git constrains that time only for push certificates, not for commits or tags. Push certificates are optional, useless without a checking hook, and forgeable by anyone who learns the HMAC seed.

## When not to

- Approval flows that need to withdraw a signature or add several signatures after the fact: an embedded signature cannot be removed without changing the ID; use an independent signature annotation or manifest that references the record.
- Legal or financial evidence that needs trusted time: do not rely on a record's self-reported time; introduce an external timestamp or a server-side receive time.
- A single writer behind one controlled server: client-side signatures add little over server audit logs plus access control.

## Related genes

- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — the integrity guarantee that signatures extend with attribution.
- [GIT-VER-003](GIT-VER-003-notes-and-errata.md) — attached metadata for signatures that cannot live in the immutable record.
- [GIT-VER-007](GIT-VER-007-author-and-time-recording.md) — where the time used for signing-time verification comes from.
- [GIT-SEC-006](GIT-SEC-006-credential-helpers.md) — the other secret the system must keep out of its own code and logs.
