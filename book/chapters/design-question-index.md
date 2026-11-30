---
id: design-question-index
type: guide
kb_id: GIT-PRAC-001
topic: PRAC
label: "Design Question Navigator: I Want to Build X, Which Pages Should I Read"
description: "The site's sixty chapters are organized by Git subsystem; this chapter reorganizes them by the system you are designing: audit ledgers, configuration centers, data and model version repositories, artifact repositories and build caches, offline collaboration, multitenant platforms, and migration from old systems, plus a common engineering foundation, each with a reading order, the questions that must be answered, and the most common copy-and-paste traps; it ends by explaining each chapter's fixed structure and what the markers \"verified against this source, not run\", \"inferred, not measured\", \"inferred from the code\", and \"outside this codebase\" mean, so that agents can use the site correctly."
---
Most pages on this dossier are named after Git's subsystems (object model, refs, pack, protocol, and so on), which is convenient for people who want to understand Git but not direct enough for people who want to design their own system. This chapter reorganizes them by **target system**: first say which kind of system you are building, then give which chapters to read, in what order, which questions you must be able to answer after reading, and the pitfalls most easily hit when copying Git. All chapters follow the same structure (see "How to use this dossier" at the end), so an agent can extract "approach, evidence, cost, counterexample" page by page.

## The problem it solves

- There are sixty pages of content, and the reader does not know where to start or which of them are irrelevant to them.
- The same design question (for example "where does the current state live") is scattered across several chapters and needs a path that strings them together.
- The most dangerous thing when copying is the properties that "Git does not provide but your system needs"; these are scattered through each chapter's "when not to copy this", and need a consolidated warning.

## Code map: the common starting point for all paths

No matter which kind of system you are designing, read these three chapters first:

1. [[git-inspired-architecture]]: the six-layer architecture, the 59-item review checklist, and the 9 "prices paid afterward". The division of labor among the six layers (content immutable, pointers mutable, derived discardable) is the common premise of all paths; for example, the write entry point of the content layer is at [`git@03b4152:odb.c#L982-L1022`](https://github.com/git/git/blob/03b4152/odb.c#L982-L1022), and the compare-and-swap of the pointer layer is at [`git@03b4152:refs/files-backend.c#L2615-L2666`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2615-L2666).
2. [[pattern-content-addressed-store]] and [[pattern-immutable-core-mutable-pointers]]: the two most fundamental patterns.
3. [[auditability-checklist]]: the seven audit questions, plus the parts Git does not provide and you must add yourself (trusted time, total order, mandatory signatures, a server-side tamper-proof change log, tenant read isolation, compliant deletion). One of the source-level bases for these gaps is [`git@03b4152:Documentation/transfer-data-leaks.adoc#L1-L10`](https://github.com/git/git/blob/03b4152/Documentation/transfer-data-leaks.adoc#L1-L10).

## Key design decisions: reading paths by target system

### 1. Audit ledger (financial transactions, operation logs, compliance records)

**Reading order**: [[pattern-content-addressed-store]] → [[hash-function-transition]] → [[pattern-causal-history-dag]] → [[ident-and-time-recording]] → [[signatures-and-trust]] → [[tags-as-release-records]] → [[durability-fsync]] → [[pattern-immutable-core-mutable-pointers]] → [[notes-and-replace]] → [[trailers-structured-metadata]] → [[patch-id-change-identity]] → [[mailmap-identity-normalization]] → [[auditability-checklist]].

**Dedicated page**: a ledger designer can read [[ledger-design-playbook]] directly; it arranges the conclusions of the chapters below into three columns "copy / change / add yourself" following the ledger's own process.

**Must answer**: what determines the identity of a record, and how the hash algorithm is replaced; at what moment "written down" counts as durable (fsync setting, flush barrier); who signs, what the signature covers, and against what time keys are validated; whether the current balance is a fact or derived data; how the relation between a reversal and the original transaction is recorded explicitly; how to merge when the same entity changes its identifier without rewriting records; whether review comments go in the record or in an annotation; whether tenants can share storage.

**Most common traps**: treating a DAG (directed acyclic graph) as a total order (a DAG gives only a partial order, and a ledger needs an orderer; see [[pattern-causal-history-dag]]); keeping Git's performance-favoring default durability setting ([`git@03b4152:write-or-die.h#L34-L36`](https://github.com/git/git/blob/03b4152/write-or-die.h#L34-L36)); inferring reversal relations by similarity (see [[patch-id-change-identity]]); believing namespaces can isolate tenants (see [[ref-namespaces-multitenancy]]); putting data that must be compliantly deleted into content-addressed history (see [[gc-and-repack]]).

### 2. Configuration center / GitOps

**Reading order**: [[pattern-immutable-core-mutable-pointers]] → [[refs-and-index]] → [[refs-reftable-transactions]] → [[config-system]] → [[hooks]] → [[pattern-format-as-contract]] → [[attributes-per-path-policy]] → [[evolution-and-deprecation]] → [[scalar-opinionated-defaults]].

**Must answer**: is the "currently effective version" a pointer that can be compared and swapped; the layering order of configuration and the "last one wins" rule; which switches accept only a high-trust layer; at which mandatory step validation before rollout is attached; how defaults evolve and how users are notified; how recommended configuration is delivered without overwriting user settings.

**Most common traps**: bringing in DAG merging where parallel editing is not needed; cascading defaults being overwritten by a constant default at the next layer (see the code-reading doubt in [[evolution-and-deprecation]]); passing sensitive values to child processes through environment variables (see [[config-system]]).

### 3. Data and model version repository

**Reading order**: [[object-model]] → [[packfile-and-delta]] → [[content-filters-streaming]] → [[partial-clone-promisor]] → [[sparse-checkout-and-cone]] → [[bundles-offline-transport]] → [[pattern-derived-indexes]] → [[multi-pack-index]] → [[commit-graph-reachability]] → [[revision-walk-and-pathspec]] → [[gc-and-repack]] → [[rename-detection]] → [[submodules-composition]].

**Must answer**: whether large files are streamed into storage and whether delta is skipped; how the canonical representation and the working representation are converted and whether the conversion is reversible; whether the client must get the entire history (the cost of partial clone and on-demand fetch); whether a broken derived index can be rebuilt; how static distribution (bundle, CDN) and online increment work together; whether "the same dataset was renamed" is stored or inferred.

**Most common traps**: running a delta search on already-compressed binaries (see [[packfile-and-delta]]); making a replica that needs complete offline auditing a partial clone (see [[partial-clone-promisor]]); applying line-based three-way merging to structured data (see [[merge-and-conflict-resolution]]); writing per-data-type handling policies (whether to delta, which merge driver to use) into global configuration instead of a rule table that travels with the data (see [[attributes-per-path-policy]]).

### 4. Artifact repository and build cache

**Reading order**: [[pattern-content-addressed-store]] → [[object-model]] → [[durability-fsync]] → [[pattern-derived-indexes]] → [[gc-and-repack]] → [[archive-reproducible-export]] → [[fsmonitor-and-untracked-cache]] → [[human-friendly-ids]] → [[side-tables-commit-slab]] → [[c-api-hygiene]].

**Must answer**: whether the key is the content hash of the input, and whether type and length take part in the hash; whether writes are lock-free and idempotent (temporary file plus atomic creation); whether reclaim uses "unreachable + grace period"; how people refer to a digest (abbreviation length, ambiguity handling).

**Most common traps**: hash input is not canonicalized, so the same content gets several keys; reclaiming without a grace period, racing with concurrent writes (see [[gc-and-repack]]); using modification time to decide whether an input changed without handling timestamp granularity (the racy problem, see [[fsmonitor-and-untracked-cache]]).

### 5. Offline-first collaboration tool

**Reading order**: [[pattern-causal-history-dag]] → [[dag-and-merge]] → [[merge-and-conflict-resolution]] → [[pattern-set-reconciliation-sync]] → [[transport-protocol]] → [[push-concurrency-control]] → [[bundles-offline-transport]] → [[patch-interchange-format]] → [[index-and-worktree]] → [[worktrees-shared-repo]] → [[resumable-operations-sequencer]] → [[undo-safety-net]].

**Must answer**: how causality is recorded; how the merge base is chosen; how conflicts are typed and provided in structured form; how sync negotiates differences, batch size, and give-up conditions; how an interrupted multi-step operation is resumed.

**Most common traps**: using periodic three-way merging for real-time collaborative text (CRDTs or operational transformation are more suitable; see [[pattern-causal-history-dag]]); expressing conflicts only as in-band markers (see [[merge-and-conflict-resolution]]).

### 6. Multitenant hosting platform

**Reading order**: [[ref-namespaces-multitenancy]] → [[path-and-input-security]] → [[repository-discovery-trust]] → [[resource-limits-untrusted-input]] → [[hooks]] → [[credential-helpers]] → [[observability-trace2]] → [[diagnostics-supportability]] → [[parallelism-model]] → [[background-maintenance-scheduling]] → [[sparse-checkout-and-cone]] → [[fsmonitor-and-untracked-cache]] → [[scalar-opinionated-defaults]].

**Must answer**: what tenants share and what is isolated, and what guarantees read isolation; at which mandatory step untrusted repository content is validated; which trust layer the switch that executes extension code comes from; how credentials, telemetry, and diagnostics avoid cross-tenant leaks; how background maintenance is scheduled.

**Most common traps**: using namespaces or hidden refs instead of read permission control (the documentation states outright that this does not work; see [[ref-namespaces-multitenancy]]); letting repository configuration turn telemetry on or rewrite it (see [[observability-trace2]]).

### 7. Migrating from old systems and bridging to external systems

**Reading order**: [[fast-import-interop]] → [[remote-helpers]] → [[signatures-and-trust]] → [[trailers-structured-metadata]] → [[mailmap-identity-normalization]] → [[resumable-operations-sequencer]] → [[auditability-checklist]].

**Must answer**: whether the migration interface is independent of the source system; whether the mapping between source-system IDs and new objects is persisted and can support increment; checkpoints for long imports; whether the import may overwrite existing history; how signatures and metadata are handled during migration; whether, during continuous bridging, external results first enter a private namespace.

**Most common traps**: losing the source-system ID after migration, making later reconciliation impossible (see `original-oid` in [[fast-import-interop]]); treating the import stream as trusted input (see [[fast-import-interop]]).

### 8. Common engineering foundation (every kind of system should read this)

**Reading order**: [[repository-layout]] → [[lockfile-discipline]] → [[error-handling-conventions]] → [[plumbing-porcelain]] → [[batch-interfaces-for-machines]] → [[test-harness]] → [[bisect-debugging-as-query]] → [[blame-line-attribution]] → [[portability-compat-layer]] → [[undo-safety-net]].

**Must answer**: what state exists on disk and who owns each part; which uniform way mutable files are updated; who reports an error and who decides the consequence, and what exit codes express; which outputs are stable interfaces for machines; how tests pin implicit inputs and cover the configuration matrix; which layer environment differences are collected into; what an operator relies on to recover after a mistake.

**Most common traps**: every module writes its own "write a file" logic, with different crash cleanup and retry (see [[lockfile-discipline]]); a library function terminates the process directly (see [[error-handling-conventions]]); parsing output meant for people as an interface (see [[plumbing-porcelain]]); breaking stale locks automatically (see [[lockfile-discipline]]).

## Reusable conclusions: how to use this dossier

- **Each page's fixed structure**: lede (the problem and the answer in one sentence) → "The problem it solves" → "Code map" (with `git@03b4152:path#Lx-Ly` references, line numbers checked against the pinned commit) → "Key design decisions" (each with: approach, why, cost) → "Reusable conclusions" and "When not to copy this" → "Comparison with AOSA" → "Related chapters". An agent can extract just the three columns "approach / cost / when not to copy this" and assemble its own design review material.
- **What the markers mean**: "verified against this source, not run" means the conclusion is derived step by step from the source logic, with a reference for every step, but has not been verified by compiling and running; "inferred, not measured" means a claim derived from an algorithm or definition that needs a benchmark to confirm, and the chapter states which measurement is missing; "inferred from the code" means a motive inferred from the code, not written down in the source; "outside this codebase" means an analogy or common knowledge from outside this source tree; "this dossier cannot check" means the fact lies outside the source tree. "To be verified" in early chapters was handled item by item on 2026-11-29 and replaced with the markers above. The two places where documentation and code disagree, found by reading code, are listed together in item 9 of "prices paid afterward" in [[git-inspired-architecture]].
- **Evidence boundary**: every code reference corresponds to a shallow clone of Git v2.56.1; this dossier cannot verify historical questions such as "when a mechanism was introduced".
- **Read "when not to copy this" first**: before copying a pattern, confirm that your system is not in its counterexamples.

**When not to copy this**:

- This chapter is navigation, not a conclusion; any design decision should go back to the corresponding chapter to read the full approach, evidence, and cost.
- If your system is not one of the eight kinds above, start from the 59-item review checklist in [[git-inspired-architecture]] and ask one by one; that is more reliable than applying some path.

## Comparison with AOSA

- V2-006-084: The AOSA author says every design decision is ultimately a trade-off. This chapter rearranges those trade-offs by target system so the reader first sees the part relevant to them.
- V2-006-082: AOSA holds that Git's "face" is already the repository format and protocol. Most of this dossier's conclusions also land at the format and protocol level, so they can migrate to systems unrelated to version control.

## Related chapters

- [[git-inspired-architecture]]: the overview and review checklist.
- [[auditability-checklist]]: the checklist dedicated to ledger auditing.
- The six pattern chapters: [[pattern-content-addressed-store]], [[pattern-causal-history-dag]], [[pattern-immutable-core-mutable-pointers]], [[pattern-derived-indexes]], [[pattern-set-reconciliation-sync]], [[pattern-format-as-contract]].
