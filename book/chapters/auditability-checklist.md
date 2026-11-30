---
id: auditability-checklist
type: guide
kb_id: GIT-SEC-007
topic: SEC
label: "Auditable ledger checklist: what Git provides and what it lacks"
description: "Collects Git's audit-related mechanisms into one checklist: content integrity (hashing, fsck), history integrity (the parent-pointer chain), provenance (signatures, push certificates), state-change records (compare-and-swap, reflog, ref-transaction hooks), admission (quarantine, receive-side checks), notes and errata (notes, replace), runtime evidence (trace2 session lineage), and retention and deletion (the gc grace period); and points out item by item what Git does not provide and a ledger system must add itself: trusted time, total order, mandatory signing, and a server-side tamper-resistant change log."
---
This is a summary page, written for people designing an "auditable ledger" and for the agents working for them. Earlier chapters separately cover Git's content addressing, signatures, refs, hooks, observability, and other mechanisms, and each mentions auditing only from its own angle. This chapter takes a different angle: **which questions an auditor will ask, which Git mechanism answers each, how far the answer goes, and where you must fill the gap yourself**. Use it by walking your own system row by row: every row either has a corresponding mechanism, or explicitly records "not provided, because ...".

## The problem it solves

An auditor facing a ledger usually asks seven questions:

1. **Content**: Is the current content of this record what was written in the first place?
2. **History**: Has the history before this record been replaced, inserted into, or deleted?
3. **Provenance**: Who wrote this record? Who pushed it here?
4. **State changes**: When, by whom, and from what to what did the "current state" change?
5. **Admission**: Which checks did data entering the system pass? Did data that failed the checks leave anything behind?
6. **Additions and corrections**: How are later review comments and errata attached without altering the original record?
7. **Retention**: How long is evidence kept? Under what circumstances is it deleted?

## Code map: audit question -> Git mechanism

| Question | Git mechanism | Code | In detail |
|---|---|---|---|
| Content | The object ID is a hash of "type + length + content" and can be recomputed on read | [`git@03b4152:object-file.c#L102-L124`](https://github.com/git/git/blob/03b4152/object-file.c#L102-L124) | [[object-model]] |
| Content | fsck checks the canonical serialization; the receive side can turn on object checks | [`git@03b4152:fsck.c#L797-L804`](https://github.com/git/git/blob/03b4152/fsck.c#L797-L804), [`git@03b4152:builtin/receive-pack.c#L178-L181`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L178-L181) | [[path-and-input-security]] |
| History | A commit records its parent commit IDs; changing any ancestor changes the IDs of all descendants | [`git@03b4152:commit.c#L1677-L1698`](https://github.com/git/git/blob/03b4152/commit.c#L1677-L1698) | [[dag-and-merge]] |
| Provenance | The signature is embedded in the commit header and covers everything except itself | [`git@03b4152:commit.c#L1144-L1182`](https://github.com/git/git/blob/03b4152/commit.c#L1144-L1182) | [[signatures-and-trust]] |
| Provenance | The verification result and the trust level are judged separately; SSH keys are verified at their signing time | [`git@03b4152:gpg-interface.c#L661-L688`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L661-L688), [`git@03b4152:gpg-interface.c#L626-L657`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L626-L657) | [[signatures-and-trust]] |
| Provenance | Push certificates: an HMAC nonce prevents replay, and the result is handed to hooks | [`git@03b4152:builtin/receive-pack.c#L625-L637`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L625-L637), [`git@03b4152:builtin/receive-pack.c#L774-L821`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L774-L821) | [[signatures-and-trust]] |
| State changes | A ref update is a compare-and-swap that is rejected if the old value does not match | [`git@03b4152:refs/files-backend.c#L2615-L2666`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2615-L2666) | [[refs-and-index]] |
| State changes | The reflog appends "old new committer description" | [`git@03b4152:refs/files-backend.c#L1986-L2006`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1986-L2006) | [[refs-and-index]] |
| State changes | A ref transaction fires hooks at prepare, commit, and abort | [`git@03b4152:refs.c#L2663-L2679`](https://github.com/git/git/blob/03b4152/refs.c#L2663-L2679), [`git@03b4152:refs.c#L2712-L2727`](https://github.com/git/git/blob/03b4152/refs.c#L2712-L2727), [`git@03b4152:refs.c#L2783-L2786`](https://github.com/git/git/blob/03b4152/refs.c#L2783-L2786) | [[hooks]] |
| State changes | In reftable, records of the same transaction share one update_index | [`git@03b4152:Documentation/technical/reftable.adoc#L941-L946`](https://github.com/git/git/blob/03b4152/Documentation/technical/reftable.adoc#L941-L946) | [[refs-reftable-transactions]] |
| Admission | A push enters a quarantine area and is migrated in only after hooks pass; ref changes are forbidden inside quarantine | [`git@03b4152:builtin/receive-pack.c#L2081-L2108`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2081-L2108), [`git@03b4152:refs.c#L2702-L2706`](https://github.com/git/git/blob/03b4152/refs.c#L2702-L2706) | [[transport-protocol]] |
| Additions and corrections | notes carry their own commit history; replace affects reads only, and fsck bypasses it | [`git@03b4152:notes-utils.c#L12-L66`](https://github.com/git/git/blob/03b4152/notes-utils.c#L12-L66), [`git@03b4152:builtin/fsck.c#L879-L879`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L879-L879) | [[notes-and-replace]] |
| Runtime evidence | The trace2 session ID is inherited down the process tree; passwords in URLs are redacted by default | [`git@03b4152:trace2/tr2_sid.c#L9-L93`](https://github.com/git/git/blob/03b4152/trace2/tr2_sid.c#L9-L93), [`git@03b4152:trace2.c#L252-L278`](https://github.com/git/git/blob/03b4152/trace2.c#L252-L278) | [[observability-trace2]] |
| Retention | Unreachable objects are deleted only after two weeks by default; the reflog is expired by time by maintenance tasks | [`git@03b4152:builtin/gc.c#L135-L145`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L135-L145), [`git@03b4152:builtin/gc.c#L329-L335`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L329-L335) | [[gc-and-repack]] |
| Trust boundary | When the repository owner is not the current user, its configuration is not read and its hooks are not run | [`git@03b4152:setup.c#L1423-L1461`](https://github.com/git/git/blob/03b4152/setup.c#L1423-L1461) | [[hooks]] |

## Key design decisions: five things Git lends directly

### 1. Integrity must be independently verifiable, not a matter of trusting the storage party

**Approach**: Anyone holding an object can recompute its ID with the same formula ([`git@03b4152:object-file.c#L102-L124`](https://github.com/git/git/blob/03b4152/object-file.c#L102-L124)); anyone holding a commit can verify all the history before it by following parent pointers ([`git@03b4152:commit.c#L1677-L1698`](https://github.com/git/git/blob/03b4152/commit.c#L1677-L1698)).

**Why**: The auditor need not trust the hosting party, the backup party, or the network; with one trusted latest ID in hand (for example a signed commit or tag), they can verify a whole stretch of history.

**Cost**: This proves only that "this data matches this ID", not that "this ID was the ID at the time". The trusted starting point must come from outside the data (signatures, release records, multi-party archives).

### 2. Provenance is expressed by signatures, and signing does not change what was signed

**Approach**: The signature is embedded into the commit as a header, and it signs all the content with the signature removed ([`git@03b4152:commit.c#L1144-L1182`](https://github.com/git/git/blob/03b4152/commit.c#L1144-L1182)); the trust judgement is separate from signature validity ([`git@03b4152:gpg-interface.c#L661-L688`](https://github.com/git/git/blob/03b4152/gpg-interface.c#L661-L688)).

**Why**: The signature becomes part of the record, is copied along with it, and cannot be stripped off on its own; the trust policy is each auditor's local business, so the same data can be audited under different policies.

**Cost**: Git does not mandate signatures, so unsigned and signed commits can be mixed together; mandating them needs a server-side hook or a hosting platform's rules.

### 3. A state change needs a before image, an after image, and an operator

**Approach**: A ref update must give the old value it expects ([`git@03b4152:refs/files-backend.c#L2615-L2666`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2615-L2666)), each reflog line records the old value, the new value, the committer, and a description ([`git@03b4152:refs/files-backend.c#L1986-L2006`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1986-L2006)), and every stage of a ref transaction notifies hooks ([`git@03b4152:refs.c#L2712-L2727`](https://github.com/git/git/blob/03b4152/refs.c#L2712-L2727)).

**Why**: "Current state" is mutable, and auditing depends on a complete sequence of changes. Compare-and-swap guarantees the sequence loses no link to concurrency; hooks let external systems write each change synchronously into an independent audit log.

**Cost**: The reflog is a local file, does not travel with a push, expires, and can be modified directly by an administrator (see "Gaps" below).

### 4. Data that fails admission leaves no trace, and the admission checks themselves are configurable

**Approach**: Pushed data enters a quarantine area and is migrated into the official store only after `pre-receive` passes ([`git@03b4152:builtin/receive-pack.c#L2081-L2108`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2081-L2108)); the receive side can turn on object checks ([`git@03b4152:builtin/receive-pack.c#L178-L181`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L178-L181)).

**Why**: The auditor needs to be able to say "every record in the store passed the admission checks". If failed data also stayed in the store, that sentence would not hold.

**Cost**: A rejected push leaves no data, and therefore no evidence of "who tried to push what"; a hook must record rejected requests deliberately.

### 5. Additions and corrections take a side channel; the original record stays untouched

**Approach**: Review comments and build results are attached with notes, and notes have their own commit history ([`git@03b4152:notes-utils.c#L12-L66`](https://github.com/git/git/blob/03b4152/notes-utils.c#L12-L66)); errata can be replaced at the read layer with replace, but the integrity check bypasses the replacement and looks at the real data ([`git@03b4152:builtin/fsck.c#L879-L879`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L879-L879)).

**Why**: What auditing fears most is "the original record was modified". Put all later information outside the original record and make the annotations auditable in their own right, and the original record can always serve as evidence.

**Cost**: Read-layer replacement lets different replicas "see" different content, which is unfriendly to auditing; the safer practice is to append a correction record.

## What Git does not provide and a ledger system must add itself

The following gaps follow from the mechanisms; Git itself does not promise these properties:

- **Trusted time**: The time in a commit is filled in by the writer (signature verification also uses this time; see [[signatures-and-trust]]) and can be forged. You need a server-side receive time, a trusted timestamp service, or multi-party witnessing.
- **Total order**: A DAG gives only a partial order (see [[pattern-causal-history-dag]]). To answer "which of these two entries came first", a ledger needs an orderer: a single primary node, a consensus protocol, or a server-side sequence number.
- **Mandatory signing and mandatory admission**: Signatures, push certificates, and fsck are all optional and off by default. A ledger system should make them required on the server and reject non-compliant writes.
- **A server-side tamper-resistant change log**: The reflog is local only, can expire, and can be modified by anyone with permission ([`git@03b4152:builtin/gc.c#L329-L335`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L329-L335)). A ledger needs an append-only, externally verifiable log of ref changes: a ref-transaction hook can write each change into another hash-chain log or transparency log (an outside-this-codebase practice; it is not in the Git source).
- **A record of rejected requests**: The quarantine area guarantees failed data leaves no data, but auditing often needs "who tried to do what". This must be recorded explicitly in a hook.
- **Read isolation between tenants**: Ref namespaces isolate only pointers; a shared object store, together with have negotiation and delta transfer, can be used to obtain other tenants' objects; the official documentation says outright that namespaces cannot enforce read permissions ([`git@03b4152:Documentation/transfer-data-leaks.adoc#L1-L10`](https://github.com/git/git/blob/03b4152/Documentation/transfer-data-leaks.adoc#L1-L10)). Ledgers that do not trust each other must use physically separate storage (see [[ref-namespaces-multitenancy]]).
- **Compliant deletion**: A grace period plus "delete only when unreachable" ([`git@03b4152:builtin/gc.c#L135-L145`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L135-L145)) means deletion is slow and requires rewriting history. Data that must be deleted should never enter the content-addressed history in the first place; keep it in external storage that supports deletion and cryptographic erasure, and store only a reference to it in the history.

## Reusable conclusions

- **An audit checklist lists questions first, then finds mechanisms**: content, history, provenance, state changes, admission, additions and corrections, retention, and trust boundaries are eight kinds of question, and each needs a corresponding mechanism or an explicit "not provided".
- **Independently verifiable integrity** + **signatures embedded in the record** + **a state-change log with before and after images** + **quarantine-then-publish admission** + **additions and corrections on a side channel** are the five components Git can lend a ledger system directly.
- **The four things Git lacks** (trusted time, total order, mandatory policy, a server-side tamper-resistant change log) are exactly the parts a ledger system must design for itself.

**When not to copy this**:

- When a system has a single trusted writer and auditing is internal only, a full signature and certificate system is over-engineering; a server-side audit log plus access control is simpler.
- A financial system that needs strong consistency and real-time reconciliation cannot be built on Git-style "write locally first, sync later"; it should use a database with consensus or a single primary and borrow only the hash-chain and signature ideas from it.

## Comparison with AOSA

- V2-006-007, V2-006-008, V2-006-061: AOSA lists "preventing content corruption" as one of Git's design goals and credits SHA. This chapter shows that this covers only the first of the seven audit questions; the rest are answered by mechanisms that matured later, such as signatures, the reflog, and hooks.
- V2-006-033: AOSA describes how a public repository makes commits visible only after a push is verified, which corresponds to the "Admission" row of this chapter.

## Related chapters

- [[git-inspired-architecture]]: the six-layer architecture and review checklist; this chapter expands its "audit" dimension.
- [[signatures-and-trust]], [[notes-and-replace]], [[refs-and-index]], [[hooks]], [[observability-trace2]], [[gc-and-repack]]: detailed explanations of each mechanism.
- [[pattern-immutable-core-mutable-pointers]], [[pattern-content-addressed-store]]: the two foundational patterns behind the checklist.
- [[ident-and-time-recording]]: how declared identity and time are recorded faithfully, and why they are not the same as trusted identity and time.
- [[design-question-index]]: choose a reading path by the type of system you are designing.
- [[ledger-design-playbook]]: a playbook that starts from the ledger designer's process; this chapter refines it along the audit dimension.
