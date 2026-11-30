# Gene Index

Each *gene* is one design question from the review checklist in [An Architect's Guide](chapters/git-inspired-architecture.md), with Git's answer and the evidence for it. A gene ID has the form `GIT-<topic>-<NNN>`; the topic codes come from a shared topic-code scheme and the sequence counts within a topic. Chapters carry a `genes:` list in their frontmatter instead of owning an ID.

Every gene is also a Markdown file under [`gene/`](../gene/).

## ARCH — Architecture and layering (3)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-ARCH-001`](../gene/GIT-ARCH-001-where-current-state-lives.md) — Where the current state lives | 4 | [Refs, HEAD, and the staging area](chapters/refs-and-index.md), [Pattern: Immutable Core + Mutable Pointers (CAS and Append-Only Journal)](chapters/pattern-immutable-core-mutable-pointers.md) |
| [`GIT-ARCH-002`](../gene/GIT-ARCH-002-disposable-derived-layer.md) — The disposable derived layer | 8 | [Pattern: Disposable Derived Layer (Packing, Indexes, Caches, and gc)](chapters/pattern-derived-indexes.md), [commit-graph: a derived index for reachability queries](chapters/commit-graph-reachability.md), [Packfile, delta chains, bitmap, and gc](chapters/packfile-and-delta.md) |
| [`GIT-ARCH-003`](../gene/GIT-ARCH-003-pinning-external-systems.md) — Pinning an external system | 56 | [Submodules: composing repositories and pinning versions](chapters/submodules-composition.md) |

## DATA — Data model and representation (7)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-DATA-001`](../gene/GIT-DATA-001-content-hash-identity.md) — Content-hash identity | 1 | [Object Model and Object Database](chapters/object-model.md), [Pattern: Content-Addressed Immutable Storage](chapters/pattern-content-addressed-store.md) |
| [`GIT-DATA-002`](../gene/GIT-DATA-002-canonical-serialization.md) — Canonical serialization | 3 | [Object Model and Object Database](chapters/object-model.md), [Untrusted input: pathnames, protocols, and strings that "look like options"](chapters/path-and-input-security.md) |
| [`GIT-DATA-003`](../gene/GIT-DATA-003-human-friendly-hash-ids.md) — Human-friendly hash IDs | 20 | [Making hash IDs usable by people: adaptive abbreviation, ambiguity hints, and readable names](chapters/human-friendly-ids.md) |
| [`GIT-DATA-004`](../gene/GIT-DATA-004-reproducible-export.md) — Reproducible export | 48 | [Export: turning one version into a reproducible artifact without history](chapters/archive-reproducible-export.md) |
| [`GIT-DATA-005`](../gene/GIT-DATA-005-patch-interchange-format.md) — The patch as an interchange artifact | 52 | [Patches as an interchange format: making a change human-readable, mailable, and machine-replayable](chapters/patch-interchange-format.md) |
| [`GIT-DATA-006`](../gene/GIT-DATA-006-stored-vs-working-representation.md) — Stored and working representations | 53 | [Stored representation and working representation: conversion pipelines, long-running filter processes, and streaming large files](chapters/content-filters-streaming.md) |
| [`GIT-DATA-007`](../gene/GIT-DATA-007-staging-area-and-safe-checkout.md) — Staging area and safe checkout | 54 | [Index extensions, safe checkout, and multiple worktrees](chapters/index-and-worktree.md) |

## STOR — Storage and persistence (2)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-STOR-001`](../gene/GIT-STOR-001-deletion-and-gc.md) — Deletion and garbage collection | 11 | [gc, repack, and maintenance: reclaiming and reorganizing immutable storage](chapters/gc-and-repack.md) |
| [`GIT-STOR-002`](../gene/GIT-STOR-002-durability-fsync.md) — When a write counts as durable | 15 | [Durability: per-component fsync, batched flushing, and 'flush first, then visible'](chapters/durability-fsync.md) |

## TXN — Transactions and consistency (1)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-TXN-001`](../gene/GIT-TXN-001-resumable-multi-step-operations.md) — Resumable multi-step operations | 21 | [Interruptible, resumable multi-step operations: the sequencer's on-disk state machine](chapters/resumable-operations-sequencer.md) |

## VER — Versions and change history (8)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-VER-001`](../gene/GIT-VER-001-history-dag.md) — History as a DAG | 6 | [The commit DAG, merge bases, and ort merging](chapters/dag-and-merge.md), [Pattern: Causal History DAG and Compute-Then-Apply Merging](chapters/pattern-causal-history-dag.md) |
| [`GIT-VER-002`](../gene/GIT-VER-002-merge-semantics.md) — Merge semantics | 7 | [Merge drivers, conflict classification, and rerere](chapters/merge-and-conflict-resolution.md), [The commit DAG, merge bases, and ort merging](chapters/dag-and-merge.md) |
| [`GIT-VER-003`](../gene/GIT-VER-003-notes-and-errata.md) — Notes and errata on immutable history | 17 | [notes and replace: attaching mutable metadata to immutable history](chapters/notes-and-replace.md) |
| [`GIT-VER-004`](../gene/GIT-VER-004-structured-trailers.md) — Structured metadata inside a record | 18 | [trailer: structured metadata inside an immutable record](chapters/trailers-structured-metadata.md) |
| [`GIT-VER-005`](../gene/GIT-VER-005-change-identity-patch-id.md) — Change identity after rebasing | 19 | [Change identity: patch-id and range-diff](chapters/patch-id-change-identity.md) |
| [`GIT-VER-006`](../gene/GIT-VER-006-identity-normalization-mailmap.md) — Identity normalization with a mailmap | 29 | [mailmap: normalizing identities without changing history](chapters/mailmap-identity-normalization.md) |
| [`GIT-VER-007`](../gene/GIT-VER-007-author-and-time-recording.md) — Recording who and when for every record | 38 | [Recording "who, when": two identities, time plus zone, and refusing to guess](chapters/ident-and-time-recording.md) |
| [`GIT-VER-008`](../gene/GIT-VER-008-tags-as-release-records.md) — Tags as release records | 47 | [Tags: giving a moment a name that no longer moves](chapters/tags-as-release-records.md) |

## QRY — Query and indexing (5)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-QRY-001`](../gene/GIT-QRY-001-history-query-engine.md) — One history query engine for every command | 39 | [The history query engine: one traversal mechanism serving every command](chapters/revision-walk-and-pathspec.md) |
| [`GIT-QRY-002`](../gene/GIT-QRY-002-bisect-as-history-search.md) — Bisect as a binary search over history | 42 | [bisect: which change introduced the problem, as a binary search over history](chapters/bisect-debugging-as-query.md) |
| [`GIT-QRY-003`](../gene/GIT-QRY-003-unified-segment-catalog.md) — One catalog over many segments | 49 | [Multi-pack index: merge the catalog, not the data](chapters/multi-pack-index.md) |
| [`GIT-QRY-004`](../gene/GIT-QRY-004-line-attribution-blame.md) — Line attribution as a query | 50 | [blame: line-by-line attribution is computed, not stored](chapters/blame-line-attribution.md) |
| [`GIT-QRY-005`](../gene/GIT-QRY-005-infer-or-store-relations.md) — Infer or store relationships | 55 | [Rename detection: not stored, inferred afterwards, with limits on the inference](chapters/rename-detection.md), [blame: line-by-line attribution is computed, not stored](chapters/blame-line-attribution.md), [Change identity: patch-id and range-diff](chapters/patch-id-change-identity.md) |

## CONC — Concurrency and scheduling (5)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-CONC-001`](../gene/GIT-CONC-001-ref-cas-conflict-detection.md) — Detecting concurrent writes as conflicts | 5 | [Refs, HEAD, and the staging area](chapters/refs-and-index.md), [reftable: ref transactions on an immutable stack of tables](chapters/refs-reftable-transactions.md), [Lockfile discipline: one update protocol for all mutable files](chapters/lockfile-discipline.md) |
| [`GIT-CONC-002`](../gene/GIT-CONC-002-process-first-parallelism.md) — Process-first parallelism | 28 | [Parallelism Model: Processes First, Threads Only in Hot Spots](chapters/parallelism-model.md) |
| [`GIT-CONC-003`](../gene/GIT-CONC-003-multi-session-shared-store.md) — Multi-session shared store | 34 | [One repository, many working sessions: the shared and private boundary of worktrees](chapters/worktrees-shared-repo.md) |
| [`GIT-CONC-004`](../gene/GIT-CONC-004-lockfile-atomic-update.md) — Lockfile discipline for mutable files | 35 | [Lockfile discipline: one update protocol for all mutable files](chapters/lockfile-discipline.md) |
| [`GIT-CONC-005`](../gene/GIT-CONC-005-background-maintenance-scheduling.md) — Who starts background maintenance | 44 | [Who Triggers Background Maintenance: Do It Opportunistically, Borrow the System Scheduler, Never Stay Resident](chapters/background-maintenance-scheduling.md) |

## MEM — Memory management (1)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-MEM-001`](../gene/GIT-MEM-001-side-tables.md) — Side tables for runtime state | 59 | [Objects in memory: unique instances, side tables, and shared flag bits](chapters/side-tables-commit-slab.md), [The history query engine: one traversal mechanism serving every command](chapters/revision-walk-and-pathspec.md) |

## COMM — Protocols and communication (1)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-COMM-001`](../gene/GIT-COMM-001-foreign-system-import-and-bridge.md) — Importing and bridging foreign systems | 24 | [Moving history between systems: the fast-import / fast-export stream format](chapters/fast-import-interop.md), [remote helper: plug in any remote through a process protocol](chapters/remote-helpers.md) |

## DIST — Distribution and coordination (2)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-DIST-001`](../gene/GIT-DIST-001-replica-set-difference-sync.md) — Replica sync by set difference | 9 | [Transport protocol: pkt-line, capability negotiation, and have/want](chapters/transport-protocol.md), [Pattern: Replica Sync by Set-Difference Negotiation](chapters/pattern-set-reconciliation-sync.md), [bundle and bundle-uri: turning synchronization into files that can be carried offline and put on a CDN](chapters/bundles-offline-transport.md) |
| [`GIT-DIST-002`](../gene/GIT-DIST-002-push-cas-over-network.md) — Compare-and-swap across the network | 43 | [Push concurrency control: compare-and-swap across the network](chapters/push-concurrency-control.md) |

## PERF — Performance and scale (2)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-PERF-001`](../gene/GIT-PERF-001-sparse-subset-materialization.md) — Sparse subset materialization | 31 | [Materialize only part: sparse-checkout's cone mode and the sparse index](chapters/sparse-checkout-and-cone.md), [Partial clone: promisor and on-demand backfill](chapters/partial-clone-promisor.md) |
| [`GIT-PERF-002`](../gene/GIT-PERF-002-incremental-change-detection.md) — Incremental change detection | 32 | [Ask what changed instead of scanning everything: fsmonitor, the untracked cache, and racy git](chapters/fsmonitor-and-untracked-cache.md) |

## RELY — Reliability and fault tolerance (1)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-RELY-001`](../gene/GIT-RELY-001-undo-safety-net.md) — A safety net made of immutable facts | 40 | [The safety net: why almost everything in Git can be recovered](chapters/undo-safety-net.md) |

## SEC — Security and trust (8)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-SEC-001`](../gene/GIT-SEC-001-validate-external-writes.md) — Validating external writes | 10 | [Transport protocol: pkt-line, capability negotiation, and have/want](chapters/transport-protocol.md), [Untrusted input: pathnames, protocols, and strings that "look like options"](chapters/path-and-input-security.md), [Hooks: Lifecycle Callbacks, Isolation, and the Trust Boundary](chapters/hooks.md) |
| [`GIT-SEC-002`](../gene/GIT-SEC-002-extension-code-trust.md) — Who may execute extension code | 13 | [Hooks: Lifecycle Callbacks, Isolation, and the Trust Boundary](chapters/hooks.md), ["Which repository am I in" is also a trust decision](chapters/repository-discovery-trust.md) |
| [`GIT-SEC-003`](../gene/GIT-SEC-003-signatures-and-trust.md) — Signatures and trust | 16 | [Signatures and trust: adding "who wrote it" to immutable records](chapters/signatures-and-trust.md) |
| [`GIT-SEC-004`](../gene/GIT-SEC-004-untrusted-input-boundaries.md) — Untrusted input boundaries | 22 | [Untrusted input: pathnames, protocols, and strings that "look like options"](chapters/path-and-input-security.md), [Moving history between systems: the fast-import / fast-export stream format](chapters/fast-import-interop.md) |
| [`GIT-SEC-005`](../gene/GIT-SEC-005-multitenant-storage-boundary.md) — Multitenant storage boundary | 23 | [Multitenancy: ref namespaces, hidden refs, and the security boundary of a shared object database](chapters/ref-namespaces-multitenancy.md) |
| [`GIT-SEC-006`](../gene/GIT-SEC-006-credential-helpers.md) — Credential helpers | 25 | [Credential helpers: hand the secret to an external process over a line protocol](chapters/credential-helpers.md) |
| [`GIT-SEC-007`](../gene/GIT-SEC-007-discovery-and-config-trust.md) — Discovery and config trust | 45 | ["Which repository am I in" is also a trust decision](chapters/repository-discovery-trust.md) |
| [`GIT-SEC-008`](../gene/GIT-SEC-008-resource-limits.md) — Resource ceilings for unbounded input | 46 | [Resource ceilings: syntactically valid input can still bring you down](chapters/resource-limits-untrusted-input.md) |

## API — Interface design and layering (2)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-API-001`](../gene/GIT-API-001-stable-interface-format-and-protocol.md) — Stable interface, format, and protocol | 14 | [Plumbing and Porcelain: Command Layering and the Library Boundary](chapters/plumbing-porcelain.md), [Pattern: Format as Contract (Evolution, Layered Interfaces, and Trust Boundaries)](chapters/pattern-format-as-contract.md) |
| [`GIT-API-002`](../gene/GIT-API-002-batch-machine-interface.md) — A batch interface for programs | 51 | [Batch Interfaces for Machines: One Process, a Stream of Commands, Explicit Transaction Verbs](chapters/batch-interfaces-for-machines.md) |

## CFG — Configuration and policy (2)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-CFG-001`](../gene/GIT-CFG-001-configured-defaults-delivery.md) — Delivering and upgrading recommended defaults | 27 | [The Configuration System: Layering, Conditional Includes, and Protected Configuration](chapters/config-system.md), [scalar: Packaging the Best Practices for Large Repositories into One Tool](chapters/scalar-opinionated-defaults.md), [Evolution and deprecation: how a long-lived system changes defaults and retires old interfaces](chapters/evolution-and-deprecation.md) |
| [`GIT-CFG-002`](../gene/GIT-CFG-002-per-path-policy-stack.md) — Per-path policy stack | 30 | [Declaring Policy per Path: The gitattributes Rule Stack](chapters/attributes-per-path-policy.md) |

## OBS — Observability and debugging (1)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-OBS-001`](../gene/GIT-OBS-001-privacy-preserving-diagnostics.md) — Privacy-preserving diagnostics | 26 | [Supportability: collecting diagnostic information without leaking content](chapters/diagnostics-supportability.md), [Observability: trace2's event model, session lineage, and privacy boundary](chapters/observability-trace2.md) |

## TEST — Testing and verification (1)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-TEST-001`](../gene/GIT-TEST-001-test-matrix-pinned-inputs.md) — A test matrix over pinned inputs | 57 | [The test system: reproducible sandboxes, a switch matrix, and checks on the tests themselves](chapters/test-harness.md) |

## EVOL — Evolution and compatibility (5)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-EVOL-001`](../gene/GIT-EVOL-001-swappable-hash-algorithm.md) — Swappable hash algorithm | 2 | [Replacing the identity algorithm: a migration design from SHA-1 to SHA-256](chapters/hash-function-transition.md) |
| [`GIT-EVOL-002`](../gene/GIT-EVOL-002-format-versioning-evolution.md) — Format versioning and evolution | 12 | [Pattern: Format as Contract (Evolution, Layered Interfaces, and Trust Boundaries)](chapters/pattern-format-as-contract.md), [Evolution and deprecation: how a long-lived system changes defaults and retires old interfaces](chapters/evolution-and-deprecation.md), [Repository layout: the .git directory, configuration layering, alternates, and shallow/partial clones](chapters/repository-layout.md) |
| [`GIT-EVOL-003`](../gene/GIT-EVOL-003-gradual-representation-change.md) — Gradual representation change | 33 | [Materialize only part: sparse-checkout's cone mode and the sparse index](chapters/sparse-checkout-and-cone.md) |
| [`GIT-EVOL-004`](../gene/GIT-EVOL-004-weak-hash-migration.md) — Weak-hash migration | 37 | [Replacing the identity algorithm: a migration design from SHA-1 to SHA-256](chapters/hash-function-transition.md) |
| [`GIT-EVOL-005`](../gene/GIT-EVOL-005-staged-replacement.md) — Staged replacement of a core algorithm or storage backend | 60 | [Evolution of the commit DAG, merge, and sequencer](chapters/evolution-dag-merge.md), [Evolution of refs, reflog, and reftable](chapters/evolution-refs.md), [Evolution of packfiles, delta, and garbage collection](chapters/evolution-pack-gc.md) |

## PRAC — Engineering practice (3)

| Gene | Checklist row | Chapters |
|---|---|---|
| [`GIT-PRAC-001`](../gene/GIT-PRAC-001-error-reporting-conventions.md) — Error reporting conventions | 36 | [Error-handling conventions: whose fault it is, who decides, what the exit code says](chapters/error-handling-conventions.md) |
| [`GIT-PRAC-002`](../gene/GIT-PRAC-002-portability-layer.md) — Fencing environment differences into one layer | 41 | [Portability: fencing platform differences into one layer, and writing "support" as a reciprocal commitment](chapters/portability-compat-layer.md) |
| [`GIT-PRAC-003`](../gene/GIT-PRAC-003-compile-time-discipline.md) — Discipline enforced by the toolchain | 58 | [Coding discipline: turning "don't write it that way" into compile errors and CI checks](chapters/c-api-hygiene.md) |
