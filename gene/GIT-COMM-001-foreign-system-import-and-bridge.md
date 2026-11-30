---
id: GIT-COMM-001
topic: COMM
checklist_row: 24
title: "Importing and bridging foreign systems"
chapters: [fast-import-interop, remote-helpers]
description: "Separate understanding the source system from writing the target: a text command stream with caller-allocated marks for one-time migration, and a capability-negotiated helper process for continuous bridging."
born: 2026-11-30
---

## The design question

A new system must ingest years of history from an old one and may also bridge continuously to an external authoritative system. The source has no target IDs, its identifiers and semantics do not map one-to-one, and an import can run for hours. How do you keep the source-specific translation out of the target writer, support incremental and resumable migration, and let the same target accept objects, a history stream, or a tunneled native protocol from different kinds of remote?

## Git's answer

For one-time migration, fast-import reads a plain-text command stream independent of any source system: `blob`, `commit`, `tag`, `reset`, query commands (`ls`, `cat-blob`, `get-mark`), and control commands (`checkpoint`, `done`, `progress`, `feature`, `option`), with an unknown command aborting immediately. A frontend that cannot yet compute a hash writes `mark :<n>` and later refers to the object as `:<n>`; numbers are allocated by the frontend, 0 is reserved, and reuse moves the mark. The mapping lives in a 1024-way sparse tree in memory, is exported as a marks table at the end, and can be read back on the next run for incremental migration; `original-oid` records the source system's own ID for later reconciliation. `checkpoint` closes the current pack, starts a new one, and writes branches, tags, and marks so a failed multi-hour import resumes from the last visible state. Branch updates allow only fast-forwards by default, tags are written in one ref transaction, and export applies an explicit signature policy, stripping commit signatures and aborting on signed tags.

For continuous bridging, a remote helper is an external program `git-remote-<name>`, selected when the URL is written `name::address` or uses an unknown protocol. The two sides open with a capability handshake; a leading `*` means the capability must be understood or the operation aborts, while unknown unstarred capabilities are ignored. Capabilities fall into families that match the shape of the remote: `fetch`/`push` move Git objects, `import`/`export`/`bidi-import` exchange a fast-import stream fed straight into fast-import, and `connect`/`stateless-connect` tunnel the native protocol. Imported refs first land in a helper-private namespace declared by the `refspec` capability, and Git then publishes them to remote-tracking refs under its normal rules.

## Evidence

- `git@03b4152:builtin/fast-import.c#L4258-L4291` — the command loop accepts a fixed vocabulary and aborts on anything unknown.
- `git@03b4152:Documentation/git-fast-import.adoc#L891-L910` — marks are caller-allocated integers that stand in for hashes not yet computed.
- `git@03b4152:builtin/fast-import.c#L3648-L3663` — checkpoint closes the pack and writes refs and marks to a visible state.
- `git@03b4152:builtin/fast-import.c#L1659-L1722` — import updates a branch only by fast-forward unless forced.
- `git@03b4152:transport.c#L1247-L1291` — an unknown protocol or a `name::address` URL dispatches to an external helper.
- `git@03b4152:transport-helper.c#L200-L234` — capabilities are grouped into object, stream, and tunnel families.

## Cost

The stream format becomes a long-lived contract, and its fixed command set limits what can be expressed, so source semantics with no matching command are dropped or stuffed into a message. Mark uniqueness is entirely the frontend's responsibility, and a reused number silently points a reference at the wrong object. A checkpoint must compute a whole pack checksum and index, so frequent checkpoints slow the import. Export loses proof of origin when signatures are stripped. A helper adds a process and a protocol conversion to every request, and the more capability combinations exist, the larger the test matrix; imported private refs can also confuse users.

## When not to

- A small, one-time migration: a script calling the target's API directly is simpler than designing an intermediate stream.
- The source semantics are far richer than the target's: a single stream loses information; archive the source completely and carry only what maps.
- Continuous two-way synchronization across very different semantics: import plus a marks table handles conflicts poorly and lossless mapping is unlikely; prefer one-way sync or a one-time migration.

## Related genes

- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — why an import stream and a helper are untrusted input with a trust boundary.
- [GIT-DIST-001](GIT-DIST-001-replica-set-difference-sync.md) — the native synchronization protocol a bridging helper may tunnel.
- [GIT-DATA-005](GIT-DATA-005-patch-interchange-format.md) — the other human-reviewable interchange format that loses record identity in transit.
