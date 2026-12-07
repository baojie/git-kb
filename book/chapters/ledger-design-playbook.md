---
id: ledger-design-playbook
type: guide
topic: PRAC
genes: []
label: "Ledger design playbook: reading Git's lessons through the ledger's own process"
description: "Every page on this dossier ends with a section on using it for a ledger; this chapter rearranges those sections by the ledger's own process: how a record takes shape, how it is ingested, where the current state lives, how to reconcile and sync, how to correct, how to close the books and publish, how to archive and organize, how to migrate from an old system and interoperate with external ones, and how to operate and troubleshoot; each step has three columns: practices that can be copied from Git as is, things that must change, and things Git does not provide that the ledger must add itself, with links to the chapters that expand them."
---
Git is a chain ledger that has been used for twenty years: records are immutable, named by content, and each record writes the hash of the previous one. But it was designed for source-code collaboration, and many of its choices do not suit financial transaction flows, operation logs, or compliance records. [[git-inspired-architecture]] summarizes the lessons by Git's layers, [[design-question-index]] gives reading paths by target system, and [[auditability-checklist]] starts from the auditor's questions; this chapter switches to **the bookkeeper's and ledger designer's point of view**, walking through the whole process of one record from creation to archiving. Each step has three columns: **copy as is** (Git's approach can be used directly), **needs change** (the idea works but the rules must be tightened), **add yourself** (Git does not provide it). It is an index; the evidence and cost of every conclusion live in the linked pages.

## The problem it solves

- People building a ledger do not care about Git's subsystem boundaries; they care how each step of their own process should be designed.
- The same lesson (for example, "a correction can only be appended") appears once in several chapters, and one place is needed to line them up.
- The most dangerous part of copying Git is the set of properties it "does not provide but a ledger must have"; these must be listed together, not scattered among counterexamples on individual pages.
- After reading, the result must land on a checklist that can be verified item by item.

## Code map: the ledger's nine stages and the chapters for them

| Stage | Core question | Corresponding mechanism in Git | Read first |
|---|---|---|---|
| Record formation | How a record's identity, author, and time are decided | Content-addressed immutable objects ([`git@03b4152:object-file.c#L102-L124`](https://github.com/git/git/blob/03b4152/object-file.c#L102-L124)) | [[object-model]], [[ident-and-time-recording]] |
| Ingestion | Which checks incoming data passes, and where failures go | Quarantine first, run hooks, then migrate in ([`git@03b4152:builtin/receive-pack.c#L2081-L2108`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2081-L2108)) | [[transport-protocol]], [[path-and-input-security]] |
| Current state | Where the balance and the effective version live, and how they update | Compare-and-swap with the old value ([`git@03b4152:refs/files-backend.c#L2615-L2666`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2615-L2666)) | [[refs-and-index]], [[push-concurrency-control]] |
| Reconciliation and sync | Whether two replicas agree, and where they differ | Equal head hashes mean the whole history agrees | [[pattern-set-reconciliation-sync]] |
| Correction | What to do when a record is wrong | notes and read-layer replacement; the original record stays untouched | [[notes-and-replace]], [[undo-safety-net]] |
| Closing the books and publication | How to pin a moment that is published externally | Signed tag objects whose names do not move | [[tags-as-release-records]], [[signatures-and-trust]] |
| Archiving and housekeeping | How to compress, build derived lookup indexes, and collect without harming records | Housekeeping changes no identity, derived data can be rebuilt, and unreachable data is deleted only after a grace period ([`git@03b4152:builtin/gc.c#L135-L145`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L135-L145)) | [[gc-and-repack]], [[pattern-derived-indexes]] |
| Migration and interop | How to migrate old books in, and how to connect external systems | A source-independent import stream, a separate bridge process | [[fast-import-interop]], [[remote-helpers]] |
| Operation and troubleshooting | How to investigate and recover when something goes wrong | Query tools over history, telemetry, and diagnostics | [[bisect-debugging-as-query]], [[observability-trace2]] |

## Key design decisions: the three columns for each stage

### 1. Record formation

**Copy as is**: Records are immutable, and identity is decided by a hash over "type, length, content"; anyone who has a record can independently verify that it has not been changed (see [[object-model]], [[pattern-content-addressed-store]]). Each record writes the previous record's hash, so changing any record changes the identity of everything after it (see [[pattern-causal-history-dag]]). "Where an event came from" and "the writing of the record" each have their own party and time; time is stored as an absolute instant plus the time zone offset in force; when identity is missing, the write fails rather than filling in a guessed value (see [[ident-and-time-recording]]).

**Needs change**: Do not use the hash directly as the external record number; assign a separate stable business number and keep the hash only as a replaceable integrity proof. State the algorithm in the format and leave room for replacing the hash (see [[hash-function-transition]]). Do not put structured business fields into free text that depends on heuristic parsing (see [[trailers-structured-metadata]]).

**Add yourself**: The identity and time in a record are only the writer's declarations. Trusted identity must come from an authenticated principal; trusted time must be recorded separately by the receiving side or a trusted timestamp service, and kept alongside the declared value (see [[auditability-checklist]]). Content that may have to be lawfully deleted later must not be written into immutable records; store only a reference to it in the record.

### 2. Ingestion

**Copy as is**: Foreign data first enters a quarantine area, and objects are migrated into the official object store only after `pre-receive` passes; admission rules hang on a mandatory server-side step, and client-side checks are only an early warning (see [[transport-protocol]], [[hooks]]). **Boundary**: this is an object-admission gate, not a final checkpoint. After migration, each ref still runs its `update` hook, server policy, and CAS, so a late rejection can leave unreferenced objects behind; a ledger that needs the whole request rejected without residue must commit objects and pointers together, and must not assume Git's push path gives that.

**Needs change**: Size, entry count, nesting depth, and any computation the peer can trigger must all have limits, and an over-limit request must fail as a whole batch rather than warn and skip, or the books will silently come up short (see [[resource-limits-untrusted-input]]). Things that Git turns off by default or makes optional, such as signatures and format checks, should be mandatory in a ledger (see [[signatures-and-trust]]). When a write counts as durable must be an explicit decision, not the default setting that favors performance ([`git@03b4152:write-or-die.h#L34-L36`](https://github.com/git/git/blob/03b4152/write-or-die.h#L34-L36), see [[durability-fsync]]).

**Add yourself**: A rejected request leaves no trace in Git, yet auditing usually needs to know "who tried to submit what"; this must be recorded deliberately at the admission step.

### 3. Current state

**Copy as is**: "Current balance" and "current effective version" are mutable pointers to immutable records; a request to update a pointer must carry the old value it expects, and the party that owns the data compares and swaps it in an atomic operation, even across the network (see [[refs-and-index]], [[push-concurrency-control]], [[pattern-immutable-core-mutable-pointers]]). Every mutable file updates the same way: write a side file, then atomically replace, so readers see only a complete old or new version. **Boundary**: the rename gives old-or-new visibility; it does not roll anything back for the writer. A normal exit or a catchable signal removes the uncommitted lock, but `SIGKILL`, a kernel crash, or power loss leaves a stale `.lock` for the operator to remove (see [[lockfile-discipline]]).

**Needs change**: A single business transaction that changes several records needs true all-or-nothing, and single-file atomicity is not enough (see [[refs-reftable-transactions]]). The bookkeeping interface offers no form of overwrite, not even a conditional one.

**Add yourself**: A total order. A parent-pointer chain gives only causality and cannot answer "which of two records that know nothing of each other came first"; a ledger needs an orderer: a single primary node, a consensus protocol, or a server-side sequence number (see [[pattern-causal-history-dag]]). It also needs an append-only, externally verifiable log of pointer changes; Git's reflog is local only, expires, and can be modified, so it cannot serve as one.

### 4. Reconciliation and sync

**Copy as is**: If two replicas have the same head hash, that proves the whole history agrees, with no need to compare record by record; when they differ, exchange heads first, then send only the parts the other side lacks (see [[pattern-set-reconciliation-sync]]). Precomputed summaries and derived lookup indexes are computed entirely from the raw records, carry checksums, can be rebuilt if lost, and fall back to reading the raw records when absent (see [[pattern-derived-indexes]], [[commit-graph-reachability]]).

**Needs change**: Ledger replicas generally must not each write independently and merge later; even when a fork occurs, the merge rule is a business rule, not a line-based three-way merge, and conflicts must be handed to a person for a ruling in a structured form, with a record kept (see [[merge-and-conflict-resolution]]). A replica holding only part of the data is suitable for queries only; auditing, reconciliation, and disaster recovery must run on a complete, self-contained replica that can be verified offline (see [[partial-clone-promisor]]).

**Add yourself**: Read isolation between ledgers that do not trust each other. Multiple ledgers sharing one content-addressed store isolate only pointers, not data; real isolation requires physically separate storage ([`git@03b4152:Documentation/transfer-data-leaks.adoc#L1-L10`](https://github.com/git/git/blob/03b4152/Documentation/transfer-data-leaks.adoc#L1-L10), see [[ref-namespaces-multitenancy]]).

### 5. Correction

**Copy as is**: The original record stays untouched; later opinions, errata, and identity merges all live outside the record, and this attached information has its own history (see [[notes-and-replace]], [[mailmap-identity-normalization]]). An operator's drafts and working area can have generous undo: rewriting does not destroy the old version, and every move of a pointer leaves the old value behind (see [[undo-safety-net]], [[index-and-worktree]]).

**Needs change**: A posted record offers no "move the pointer back" undo, and no read-layer replacement, because that would let different people see different histories; a correction can only be a reversing entry appended as a new record, leaving both the original and the correction in the official history.

**Add yourself**: The relationship between a reversing entry and the original record must be recorded explicitly, not inferred later from content similarity (see [[patch-id-change-identity]], [[blame-line-attribution]]).

### 6. Closing the books and publication

**Copy as is**: Freezing a version is a separate immutable record with its own owner, time, description, and signature, and the name is written inside the record so that the signature covers it; a published name is never corrected, only revoked, and a correction uses a new name (see [[tags-as-release-records]]). A snapshot exported to the outside is a pure function of the version: the same version exports byte-for-byte identical each time, and the artifact carries an origin identifier (see [[archive-reproducible-export]]).

**Needs change**: The closing point must have no force-overwrite option; the server must enforce "once created, never updated, never deleted", and the creation action itself goes into the audit log. The export time and the exporter go in a receipt record outside the artifact.

**Add yourself**: The time that signature verification relies on is the signer's own declaration; deciding "whether the key was valid at signing time" needs an external trusted time (see [[signatures-and-trust]]).

### 7. Archiving and housekeeping

**Copy as is**: Compression, packing, sharding, and rebuilding lookup indexes change no record's identity; data can be split into segments with one unified directory spanning them (see [[packfile-and-delta]], [[multi-pack-index]]). The trigger for housekeeping shifts with scale and is either mutually exclusive with writes or independent of them (see [[background-maintenance-scheduling]]).

**Needs change**: A formally posted record has no "unreachable" state and should not be collected; grace-period collection applies only to drafts and session state (see [[gc-and-repack]]). Archiving and reconciliation with a statutory deadline need job scheduling with monitoring and an audit trail, not "best effort, skip it if the lock is unavailable". If archive shards are to be handed over independently, each shard must be verifiable on its own; the unified directory is only a speed-up.

**Add yourself**: Compliant deletion. An immutable, content-addressed history cannot be cleanly deleted from structurally; data that must be deleted belongs in external storage that supports deletion and cryptographic erasure.

### 8. Migration and interop

**Copy as is**: The migration interface is independent of the source system; it is a simple text stream. A long import has checkpoints and can resume after interruption; the source system's original identifier is kept with the record so entries can be checked one by one later (see [[fast-import-interop]], [[resumable-operations-sequencer]]). Continuous interop with external systems lives in a separate bridge process; fetched data lands first in a private namespace and is posted only after passing the same set of checks (see [[remote-helpers]]).

**Needs change**: The import stream is untrusted input and needs the same validation and size limits as normal ingestion. Where the migration semantics do not line up, keep a complete archive of the source data rather than forcing a conversion.

**Add yourself**: Proof that the books balance before and after migration: the summaries by period and by account agree on both sides, and the reconciliation result is kept as a record.

### 9. Operation and troubleshooting

**Copy as is**: Classify errors by whose fault they are and fix exit codes; the library only reports and the entry point decides the consequence, and all output filters control characters (see [[error-handling-conventions]]). Machine interfaces are stable and human interfaces may change; reconciliation and audit tools depend only on the former (see [[plumbing-porcelain]], [[pattern-format-as-contract]]). "From which entry the balance stops balancing" can be located by binary search over history, provided the state at every point in history can be rebuilt cheaply, so periodic checkpoints are needed (see [[bisect-debugging-as-query]], [[revision-walk-and-pathspec]]). Diagnostics collect scale and shape by default, not content (see [[diagnostics-supportability]]).

**Needs change**: Security and compliance settings should honor only administrator- or user-level protected configuration, never loading from the working directory or from content distributed with the data (see [[config-system]], [[repository-discovery-trust]]). Secrets go to external credential management, and machines use platform workload identity (see [[credential-helpers]]).

**Add yourself**: Telemetry and the audit log are two different things: telemetry may be dropped or sampled, but the audit log must be complete, append-only, and independently verifiable, and must not lose records because the telemetry pipeline failed (see [[observability-trace2]]).

## Reusable conclusions

- **The core that can be copied is only four things**: immutable records named by content; pointers to them updated by compare-and-swap; derived data that can be discarded and rebuilt at any time; an entry point that quarantines before admitting. Everything else is a rule built on these four.
- **The direction in which tightening is needed is consistent**: wherever Git is "off by default, can be forced, best effort, continue after a warning", a ledger must make it "required, not overridable, must complete, failure means the whole batch fails".
- **Seven things must be added by you**: trusted time, authenticated identity, total order, an append-only and externally verifiable change log, a record of rejected requests, physical isolation between mutually distrusting parties, and a way out for compliant deletion.
- **The reader's view and the provenance view must be kept apart**: what people see can be merged, corrected, and prettified; the signed raw record is always available.

**When not to copy this**:

- Core transaction systems that need strong consistency and real-time settlement should not be built on "write locally first, sync later"; use a database with consensus or a single primary, borrowing only the ideas of a hash chain, signatures, and immutable records.
- A stream of very many, very small records (tens of thousands of events per second) cannot afford per-record content addressing and signatures; batch them into blocks, and hash-chain and sign the blocks.
- A system with a single trusted writer and only internal auditing would be over-engineered by copying this whole mechanism; a server-side audit log plus access control is simpler.

## Comparison with AOSA

- V2-006-007, V2-006-008, V2-006-061: AOSA lists "preventing content corruption" as a Git design goal and credits SHA. This chapter shows that this is only the starting point of what a ledger needs: beyond integrity, it needs order, trusted time and identity, and a tamper-evident log of state changes.
- V2-006-084: AOSA says every design decision is a trade-off. This chapter compares Git's trade-offs item by item against a ledger's needs and marks which ones must be reversed in a ledger.

## Related chapters

- [[git-inspired-architecture]]: the six-layer architecture and the fifty-nine-item review checklist.
- [[design-question-index]]: reading paths by target system; the ledger is the first of them.
- [[auditability-checklist]]: a checklist that starts from the auditor's seven questions.
- The six pattern chapters: [[pattern-content-addressed-store]], [[pattern-causal-history-dag]], [[pattern-immutable-core-mutable-pointers]], [[pattern-derived-indexes]], [[pattern-set-reconciliation-sync]], [[pattern-format-as-contract]].
- [[batch-interfaces-for-machines]]: shapes a batch ingestion interface can borrow: whole-batch atomicity, a prior state per entry, and separate prepare and commit.
