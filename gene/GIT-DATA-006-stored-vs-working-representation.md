---
id: GIT-DATA-006
topic: DATA
checklist_row: 53
title: "Stored and working representations"
chapters: [content-filters-streaming]
description: "Keep one canonical representation in storage and let every local representation enter and leave through a configurable symmetric pipeline whose steps are composed in reverse order."
born: 2026-11-30
---

## The design question

Content addressing needs exactly one stored representation, or two machines that check out, edit, and commit the same logical file produce different objects. The working environment wants its own representation: CRLF line endings, a local encoding, expanded `$Id$` tags, or a large file replaced by a pointer. The two representations are both legitimate. How do you keep storage canonical without forcing every consumer to speak the canonical bytes?

## Git's answer

The object database holds the canonical representation and the working tree holds the local representation, connected by a symmetric conversion pipeline. Inbound, `convert_to_git` applies, in order, the external clean filter, working-tree encoding to UTF-8, CRLF to LF, and `$Id$` contraction; outbound, `convert_to_working_tree_ca_internal` runs the same steps in exactly reverse order, ending with the smudge filter. The external converter has two tiers: one process per file when `filter.<name>.clean` or `smudge` is configured, and one resident process when `filter.<name>.process` is configured. The resident process performs a handshake exchanging the protocol name and version and negotiating the `clean`, `smudge`, and `delay` capabilities, then handles one pkt-line request per file. Failures are graded in three levels: `error` affects one file, `abort` permanently disables the capability, and any other protocol error restarts the process; whether failure is fatal is set by the `required` flag. With the `delay` capability Git may continue with other files and collect the answers later through `list_available_blobs`. Content whose attribute combination permits streaming never enters memory, and files above `core.bigFileThreshold` (512 MiB by default) are streamed into the object database and skipped for delta when packing.

## Evidence

- `git@03b4152:convert.c#L1431-L1463` — the inbound pipeline runs clean filter, encoding, CRLF, and ident contraction in that order.
- `git@03b4152:convert.c#L1482-L1521` — the outbound pipeline applies the same steps in reverse, ending with the smudge filter.
- `git@03b4152:convert.c#L745-L770` — the long-running filter handshake negotiates protocol version and the `clean`, `smudge`, and `delay` capabilities.
- `git@03b4152:convert.c#L772-L794` — the three error replies distinguish a per-file failure, a capability abort, and a broken process.
- `git@03b4152:convert.c#L1976-L1999` — streaming is offered only for attribute combinations that can be converted without reading the whole content.
- `git@03b4152:repo-settings.c#L167-L173` — `core.bigFileThreshold` defaults to 512 MiB and separates streamed large files from in-memory ones.

## Cost

The pipeline is correct only if each step is truly invertible; a user filter that does not satisfy `clean(smudge(x)) = x` makes a clean checkout look modified. The resident protocol is much more complex than one process per invocation, and third-party implementations get it wrong easily. A non-required filter that fails passes content through silently, so the conversion may never have happened. Delayed checkout makes checkout two-phase and excludes those files from parallel checkout. Files above the threshold lose delta compression, and the threshold is one global number rather than per file type.

## When not to

- The canonical representation is hard to define because several spellings are equally valid and the original must be preserved: store the original and normalize only for comparison.
- The conversion is irreversible (lossy compression, hashing, redaction): handle it as a separate derived artifact, not as a pipeline step.
- A conversion is security-critical, such as encryption: never rely on "non-required, pass through on failure".
- There is only one representation and no external converter: the pipeline is pure overhead.

## Related genes

- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — unique content identity is the reason a canonical stored representation is mandatory.
- [GIT-DATA-002](GIT-DATA-002-canonical-serialization.md) — canonicalization is the storage-side counterpart of the conversion pipeline.
- [GIT-CFG-002](GIT-CFG-002-per-path-policy-stack.md) — attributes select which conversion applies to which path.
- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — external filters and their output are an untrusted boundary.
