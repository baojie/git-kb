---
id: signatures-and-trust
type: security
topic: SEC
genes: [GIT-SEC-003]
label: "Signatures and trust: adding \"who wrote it\" to immutable records"
description: "A content hash only proves \"it was not changed\", not \"who wrote it\"; Git puts the signature into the commit object itself as a header field (the signature covers everything except itself), handles signature formats through a pluggable backend table (OpenPGP, X.509, SSH), and reports the verification result separately from the trust level; a push certificate uses an HMAC-bearing nonce against replay, and the result is left to a hook to decide."
---

[[pattern-content-addressed-store]] lets anyone verify that "this data matches its ID," but that answers only integrity, not origin: anyone can create a commit and write someone else's name as the author. For ledger-like systems, "who recorded this entry, and when" is often as important as the record itself. Git's approach has three layers: **the signature is embedded in the immutable object**, so the object ID fixes the signature too; **the signature format and verification program are pluggable**, with Git only cutting out "the signed content" and "the signature" and handing them to an external tool; and **the verification result is reported separately from the degree of trust**, because "the signature is mathematically correct" and "I trust this signer" are two independent judgments. In the push direction there is also the push certificate, which uses a one-time nonce to prevent an old certificate from being replayed.

## The problem it solves

- A content hash cannot prove authorship; the author field is free text and can be filled in arbitrarily.
- A signature must cover the record content, but the signature itself must also be stored in the record: how does a signature sign the object it lives in?
- Signature technology changes (OpenPGP, X.509 certificates, SSH keys), and hash algorithms change too (SHA-1 to SHA-256); historical records must remain verifiable over the long term.
- Keys expire and get revoked: when verifying a signature from five years ago, the question should be "was this key valid then," not "is it valid now."
- A push is an operation, not a record: how do you prove that "this push was initiated by me, now," rather than that someone replayed a push I made earlier?

## Code map

- Putting the signature into the header: the header name `gpgsig` or `gpgsig-sha256` is chosen by hash algorithm, and the signature is inserted at the end of the headers line by line with a leading space for continuation ([`git@03b4152:commit.c#L1144-L1182`](https://github.com/git/git/blob/03b4152/commit.c#L1144-L1182)).
- Splitting signed content from signature: `parse_buffer_signed_by_header` collects the signature lines into signature and all remaining lines (including everything outside the signature headers of other algorithms) into payload ([`git@03b4152:commit.c#L1197-L1240`](https://github.com/git/git/blob/03b4152/commit.c#L1197-L1240)); the entry point for verifying a commit signature ([`git@03b4152:commit.c#L1326-L1348`](https://github.com/git/git/blob/03b4152/commit.c#L1326-L1348)).
- Tag signatures: appended at the end of the message and identified by the signature start marker ([`git@03b4152:gpg-interface.c#L702-L728`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L702-L728), [`git@03b4152:gpg-interface.c#L56-L74`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L56-L74)).
- Pluggable backends: three entries, `openpgp` (gpg), `x509` (gpgsm), and `ssh` (ssh-keygen), each with verification arguments, a signature marker, a verify function, and a sign function ([`git@03b4152:gpg-interface.c#L93-L124`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L93-L124)).
- Verification and trust: `check_signature` selects a backend by signature marker, parses payload metadata, calls the backend to verify, and finally combines "whether the result is a good signature" with "whether the trust level reaches the minimum" ([`git@03b4152:gpg-interface.c#L661-L688`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L661-L688)); the trust level enum ([`git@03b4152:gpg-interface.h#L10-L16`](https://github.com/git/git/blob/03b4152/gpg-interface.h#L10-L16)).
- Verifying SSH keys by signature time: take the timestamp from the committer or tagger line of the payload ([`git@03b4152:gpg-interface.c#L626-L657`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L626-L657)), pass it to `ssh-keygen` as `-Overify-time`, and require an allowed signers file to be configured ([`git@03b4152:gpg-interface.c#L483-L510`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L483-L510)).
- Push certificate: nonce = timestamp + HMAC(repository path:timestamp) ([`git@03b4152:builtin/receive-pack.c#L625-L637`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L625-L637)); constant-time comparison ([`git@03b4152:builtin/receive-pack.c#L639-L651`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L639-L651)); validation logic and clock-skew tolerance ([`git@03b4152:builtin/receive-pack.c#L653-L739`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L653-L739)); the certificate is stored as a blob, and the verification result is passed to hooks through environment variables ([`git@03b4152:builtin/receive-pack.c#L774-L821`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L774-L821)).

## Key design decisions

### 1. The signature is part of the object, and it signs "the object minus the signature"

**Approach**: the signature is inserted as a header field at the end of the commit headers, with a leading space continuing multi-line signatures ([`git@03b4152:commit.c#L1144-L1182`](https://github.com/git/git/blob/03b4152/commit.c#L1144-L1182)). Verification splits the object into two parts: the content of the signature header is signature, and all remaining lines are payload ([`git@03b4152:commit.c#L1197-L1240`](https://github.com/git/git/blob/03b4152/commit.c#L1197-L1240)), then the payload is used to verify the signature ([`git@03b4152:commit.c#L1326-L1348`](https://github.com/git/git/blob/03b4152/commit.c#L1326-L1348)).

**Why**: putting the signature into the object makes the object ID fix both content and signature at once: the signature cannot be quietly replaced or stripped without changing the ID, and no separate signature store or sync channel is needed. The signature covers "everything except itself," including the tree, parent commits, author, committer, time, and message, so it indirectly covers the whole history: the parent commit IDs are in the signed content, and a parent commit fixes all of its ancestors (see [[pattern-causal-history-dag]]). Signing one commit endorses that commit and its entire history.

**Cost**: the signature must be completed before the object is written, and cannot be "added later": adding it later creates a new commit with a new ID and requires rewriting every descendant. Signing history in bulk therefore amounts to rewriting history.

### 2. The header name carries the hash algorithm, allowing dual signatures during the transition

**Approach**: the name of the signature header is decided by the hash algorithm: `gpgsig` for SHA-1, `gpgsig-sha256` for SHA-256 ([`git@03b4152:commit.c#L1144-L1150`](https://github.com/git/git/blob/03b4152/commit.c#L1144-L1150)). When splitting, encountering "a signature header for another algorithm" skips that whole section, treating it neither as the signature nor as part of the payload ([`git@03b4152:commit.c#L1215-L1232`](https://github.com/git/git/blob/03b4152/commit.c#L1215-L1232)).

**Why**: during a hash migration, the same commit may have representations in two formats at the same time (see compatible hashes in [[pattern-content-addressed-store]]). Each representation signs its own way, without interfering with the other, and a verifier looks only at the signature corresponding to its own algorithm.

**Cost**: the signed payload depends on "which algorithm is being used to view this object," and the signed content differs between the two representations, a place where tool implementers can easily make mistakes.

### 3. Signature technology is pluggable: Git only splits, it does no cryptography

**Approach**: a backend table lists the three formats `openpgp`, `x509`, and `ssh`, each including the external program name, verification arguments, signature start marker, verify function, and sign function ([`git@03b4152:gpg-interface.c#L93-L124`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L93-L124)). During verification the backend is chosen automatically from the marker at the start of the signature (such as `-----BEGIN PGP SIGNATURE-----` or `-----BEGIN SSH SIGNATURE-----`) ([`git@03b4152:gpg-interface.c#L56-L74`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L56-L74)). A tag has no signature header; the signature is appended directly at the end of the message, and the marker is likewise used to find the boundary ([`git@03b4152:gpg-interface.c#L702-L728`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L702-L728)).

**Why**: cryptographic implementation, key management, and certificate chain validation should all be left to specialized tools. Git takes on only the part it is good at: determining precisely "which bytes were signed." Adding a new signature technology is a matter of adding one row to the table, and old historical signatures are still handed to the old backend by their markers.

**Cost**: verification depends on whether the external program is installed and sufficiently new (the code contains an error message about "requires openssh 8.2p1 or newer"), and the same signature may verify differently on different machines.

### 4. "The signature is valid" and "I trust it" are judged separately

**Approach**: `check_signature` first gets a result (good signature, bad signature, unknown key, and so on) and a trust level (undefined, never, marginal, fully, ultimate) from the backend; the final verdict is the conjunction of two conditions: the result must be a good signature, and the trust level must be at least the configured minimum `gpg.minTrustLevel` ([`git@03b4152:gpg-interface.c#L661-L688`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L661-L688), [`git@03b4152:gpg-interface.h#L10-L16`](https://github.com/git/git/blob/03b4152/gpg-interface.h#L10-L16)). The source of trust for SSH signatures is the "allowed signers file"; if it is not configured, verification is refused ([`git@03b4152:gpg-interface.c#L483-L486`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L483-L486)).

**Why**: "this signature was mathematically produced by this key" is an objective fact; "this key represents someone I trust" is a local policy. Separating the two lets the same repository be verified under different trust policies in different organizations while the signature itself stays unchanged.

**Cost**: users often mistake "the signature is correct" for "it is trustworthy." Reporting them separately requires interfaces to display both clearly; otherwise security depends on whether the user reads the output correctly.

### 5. Verify the key as of the time of signing

**Approach**: before verification, `parse_payload_metadata` extracts the timestamp from the committer (commit) or tagger (tag) line of the signed content ([`git@03b4152:gpg-interface.c#L626-L657`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L626-L657)), and passes it to `ssh-keygen` as `-Overify-time`, so a key with a validity period in the allowed signers file is judged valid as of "the time of signing" ([`git@03b4152:gpg-interface.c#L499-L510`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L499-L510)).

**Why**: ledger-like data is reviewed over the long term. After an employee leaves or a key is rotated, records they signed earlier should still be considered valid, while new records signed with the old key after they left should be rejected. This requires using the time declared in the record at verification time, not the current time.

**Cost**: the time in the record is written by the signer and can be forged to "the day the key was still valid." This mechanism is truly reliable only when time itself is constrained by something else (for example, a server checking the skew between the record time and the current time at receive time, or a trusted timestamp service); for commit and tag signatures, Git itself provides no such constraint: in the code and configuration documentation related to signing and receiving, only two things concern time — passing the committer time as the verification moment to SSH signature verification ([`git@03b4152:gpg-interface.c#L499-L501`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L499-L501)), and the push certificate's random number carrying a server-issued timestamp, where the receiver accepts only values within `receive.certNonceSlop` seconds of skew ([`git@03b4152:builtin/receive-pack.c#L682-L722`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L682-L722)). The latter does constrain time, but only for push certificates, not for the time declared inside commit objects (a conclusion from searching this version of the source by keyword on 2026-11-29).

### 6. Push certificate: a nonce prevents replay, the decision is left to a hook

**Approach**: the server issues a nonce for each push, in the form "timestamp-HMAC," where the HMAC input is "repository path:timestamp" and the key is a server-configured seed ([`git@03b4152:builtin/receive-pack.c#L625-L637`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L625-L637)). The client writes the nonce into the signed push certificate. When checking, the server requires it to match exactly the one it issued on a stateful connection; on a stateless connection (HTTP, multiple servers), it recomputes the HMAC to verify that the nonce really was issued by "a server holding the same seed," compares with a constant-time function, then computes the time skew and treats it as valid within `receive.certNonceSlop`, otherwise reporting SLOP ([`git@03b4152:builtin/receive-pack.c#L639-L739`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L639-L739)). The certificate is written into the object database as a blob, and the signature verification result, signer, key, and nonce status are passed to hooks such as `pre-receive` through `GIT_PUSH_CERT_*` environment variables ([`git@03b4152:builtin/receive-pack.c#L774-L821`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L774-L821)).

**Why**: a push certificate signs "I want to change these refs from A to B"; without a nonce, an attacker could replay an old certificate to the server. Using an HMAC instead of server-side nonce storage lets multiple stateless servers verify each other as long as they share the seed, without sharing state. Constant-time comparison prevents guessing the HMAC from response time. Whether to accept the push in the end is a policy question, so Git only supplies the facts and leaves the decision to a hook (see [[hooks]]).

**Cost**: Git does not require push certificates; if the server does not write a hook to check these environment variables, the certificate is useless. If the seed leaks, an attacker can issue nonces themselves.

## Reusable conclusions

- **Put the signature into the record itself, signing "every field except the signature"**, so the record ID fixes both content and signature; when the record contains the ID of the previous record, one signature endorses the whole history.
- **Put the algorithm version in the signature field name**, so multiple signatures can coexist during an algorithm migration.
- **The system is responsible only for "which bytes were signed"; cryptography is left to pluggable backends.**
- **Report "the signature is valid" and "the signer is trusted" separately**; trust is a local policy.
- **For long-lived records, verify key validity as of the signing moment**, but be aware that the time in the record can be forged.
- **A signature on a one-time operation needs a nonce against replay**; stateless servers use an HMAC nonce to share verification ability without sharing state; compare in constant time.

**When not to copy this**:

- Scenarios that need to withdraw a signature, or to have multiple parties add signatures afterward (approval flows, multi-signature), cannot be served by "the signature is embedded in the immutable record"; make the signature an independent annotation that references the record (similar to the idea of [[notes-and-replace]]) or an independent signature manifest.
- Scenarios that need trusted time (legal evidence, financial settlement) must not rely on the time a record reports about itself; they must introduce an external trusted timestamp or server-side receive time.
- In a system with a single writer where all writes go through a controlled server, client-side signatures have limited value; server audit logs plus access control are simpler.

## Comparison with AOSA

- V2-006-008, V2-006-061: AOSA points out that SHA provides corruption resistance. This chapter supplies the other half that AOSA does not discuss: corruption resistance is not attribution, and attribution requires signatures.
- V2-006-033: AOSA says a public repository makes a commit visible only after "validating the push." The push certificate is the identity-level extension of that validation.
- SSH signatures, the allowed signers file, verification by signing time, and dual-algorithm signature headers are all developments after AOSA was written.

## Related chapters

- [[git-inspired-architecture]]: signatures sit at the boundary between the L0 content layer and the L5 contract layer; the corresponding pattern chapters are [[pattern-content-addressed-store]] and [[pattern-format-as-contract]].
- [[object-model]]: the header format of commit and tag.
- [[hooks]]: checking the push certificate is left to `pre-receive`.
- [[transport-protocol]]: the push flow and the quarantine.
- [[notes-and-replace]]: attached metadata that does not change the object ID.
- [[mailmap-identity-normalization]]: the signature covers the raw identity; identity normalization happens only at the display layer.
- [[tags-as-release-records]]: what a signed tag object records, and why its name does not move.
