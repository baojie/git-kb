# Knowledge Entry Index

Each chapter carries a knowledge-entry ID `GIT-<topic>-<sequence>` and a `topic` code. The topic codes and boundary rules are defined in [`../gene/TOPIC-CODES.md`](../gene/TOPIC-CODES.md). Sequence numbers follow chapter order within a topic. The frontmatter key is `kb_id`; `id` remains the chapter slug.

## GUID — Overview and reading guide (1)

| ID | Chapter | Source |
|---|---|---|
| `GIT-GUID-001` | An Architect's Guide: Designing Ledgers and Versioned Systems Inspired by Git | `chapters/git-inspired-architecture.md` |

## ARCH — Architecture and layering (7)

| ID | Chapter | Source |
|---|---|---|
| `GIT-ARCH-001` | Pattern: Content-Addressed Immutable Storage | `chapters/pattern-content-addressed-store.md` |
| `GIT-ARCH-002` | Pattern: Causal History DAG and Compute-Then-Apply Merging | `chapters/pattern-causal-history-dag.md` |
| `GIT-ARCH-003` | Pattern: Immutable Core + Mutable Pointers (CAS and Append-Only Journal) | `chapters/pattern-immutable-core-mutable-pointers.md` |
| `GIT-ARCH-004` | Pattern: Disposable Derived Layer (Packing, Indexes, Caches, and gc) | `chapters/pattern-derived-indexes.md` |
| `GIT-ARCH-005` | Pattern: Replica Sync by Set-Difference Negotiation | `chapters/pattern-set-reconciliation-sync.md` |
| `GIT-ARCH-006` | Pattern: Format as Contract (Evolution, Layered Interfaces, and Trust Boundaries) | `chapters/pattern-format-as-contract.md` |
| `GIT-ARCH-007` | Submodules: composing repositories and pinning versions | `chapters/submodules-composition.md` |

## DATA — Data model and representation (9)

| ID | Chapter | Source |
|---|---|---|
| `GIT-DATA-001` | Object Model and Object Database | `chapters/object-model.md` |
| `GIT-DATA-002` | Replacing the identity algorithm: a migration design from SHA-1 to SHA-256 | `chapters/hash-function-transition.md` |
| `GIT-DATA-003` | Making hash IDs usable by people: adaptive abbreviation, ambiguity hints, and readable names | `chapters/human-friendly-ids.md` |
| `GIT-DATA-004` | Refs, HEAD, and the staging area | `chapters/refs-and-index.md` |
| `GIT-DATA-005` | Index extensions, safe checkout, and multiple worktrees | `chapters/index-and-worktree.md` |
| `GIT-DATA-006` | Patches as an interchange format: making a change human-readable, mailable, and machine-replayable | `chapters/patch-interchange-format.md` |
| `GIT-DATA-007` | Export: turning one version into a reproducible artifact without history | `chapters/archive-reproducible-export.md` |
| `GIT-DATA-008` | Stored representation and working representation: conversion pipelines, long-running filter processes, and streaming large files | `chapters/content-filters-streaming.md` |
| `GIT-DATA-009` | Moving history between systems: the fast-import / fast-export stream format | `chapters/fast-import-interop.md` |

## STOR — Storage and persistence (4)

| ID | Chapter | Source |
|---|---|---|
| `GIT-STOR-001` | Repository layout: the .git directory, configuration layering, alternates, and shallow/partial clones | `chapters/repository-layout.md` |
| `GIT-STOR-002` | Durability: per-component fsync, batched flushing, and 'flush first, then visible' | `chapters/durability-fsync.md` |
| `GIT-STOR-003` | Packfile, delta chains, bitmap, and gc | `chapters/packfile-and-delta.md` |
| `GIT-STOR-004` | gc, repack, and maintenance: reclaiming and reorganizing immutable storage | `chapters/gc-and-repack.md` |

## TXN — Transactions and consistency (2)

| ID | Chapter | Source |
|---|---|---|
| `GIT-TXN-001` | reftable: ref transactions on an immutable stack of tables | `chapters/refs-reftable-transactions.md` |
| `GIT-TXN-002` | Interruptible, resumable multi-step operations: the sequencer's on-disk state machine | `chapters/resumable-operations-sequencer.md` |

## VER — Versions and change history (8)

| ID | Chapter | Source |
|---|---|---|
| `GIT-VER-001` | The commit DAG, merge bases, and ort merging | `chapters/dag-and-merge.md` |
| `GIT-VER-002` | Merge drivers, conflict classification, and rerere | `chapters/merge-and-conflict-resolution.md` |
| `GIT-VER-003` | Recording "who, when": two identities, time plus zone, and refusing to guess | `chapters/ident-and-time-recording.md` |
| `GIT-VER-004` | Tags: giving a moment a name that no longer moves | `chapters/tags-as-release-records.md` |
| `GIT-VER-005` | notes and replace: attaching mutable metadata to immutable history | `chapters/notes-and-replace.md` |
| `GIT-VER-006` | trailer: structured metadata inside an immutable record | `chapters/trailers-structured-metadata.md` |
| `GIT-VER-007` | mailmap: normalizing identities without changing history | `chapters/mailmap-identity-normalization.md` |
| `GIT-VER-008` | Change identity: patch-id and range-diff | `chapters/patch-id-change-identity.md` |

## QRY — Query and indexing (6)

| ID | Chapter | Source |
|---|---|---|
| `GIT-QRY-001` | Multi-pack index: merge the catalog, not the data | `chapters/multi-pack-index.md` |
| `GIT-QRY-002` | commit-graph: a derived index for reachability queries | `chapters/commit-graph-reachability.md` |
| `GIT-QRY-003` | The history query engine: one traversal mechanism serving every command | `chapters/revision-walk-and-pathspec.md` |
| `GIT-QRY-004` | Rename detection: not stored, inferred afterwards, with limits on the inference | `chapters/rename-detection.md` |
| `GIT-QRY-005` | blame: line-by-line attribution is computed, not stored | `chapters/blame-line-attribution.md` |
| `GIT-QRY-006` | bisect: which change introduced the problem, as a binary search over history | `chapters/bisect-debugging-as-query.md` |

## CONC — Concurrency and scheduling (4)

| ID | Chapter | Source |
|---|---|---|
| `GIT-CONC-001` | Lockfile discipline: one update protocol for all mutable files | `chapters/lockfile-discipline.md` |
| `GIT-CONC-002` | One repository, many working sessions: the shared and private boundary of worktrees | `chapters/worktrees-shared-repo.md` |
| `GIT-CONC-003` | Parallelism Model: Processes First, Threads Only in Hot Spots | `chapters/parallelism-model.md` |
| `GIT-CONC-004` | Who Triggers Background Maintenance: Do It Opportunistically, Borrow the System Scheduler, Never Stay Resident | `chapters/background-maintenance-scheduling.md` |

## MEM — Memory management (1)

| ID | Chapter | Source |
|---|---|---|
| `GIT-MEM-001` | Objects in memory: unique instances, side tables, and shared flag bits | `chapters/side-tables-commit-slab.md` |

## COMM — Protocols and communication (1)

| ID | Chapter | Source |
|---|---|---|
| `GIT-COMM-001` | Transport protocol: pkt-line, capability negotiation, and have/want | `chapters/transport-protocol.md` |

## DIST — Distribution and coordination (3)

| ID | Chapter | Source |
|---|---|---|
| `GIT-DIST-001` | Push concurrency control: compare-and-swap across the network | `chapters/push-concurrency-control.md` |
| `GIT-DIST-002` | Partial clone: promisor and on-demand backfill | `chapters/partial-clone-promisor.md` |
| `GIT-DIST-003` | bundle and bundle-uri: turning synchronization into files that can be carried offline and put on a CDN | `chapters/bundles-offline-transport.md` |

## PERF — Performance and scale (2)

| ID | Chapter | Source |
|---|---|---|
| `GIT-PERF-001` | Materialize only part: sparse-checkout's cone mode and the sparse index | `chapters/sparse-checkout-and-cone.md` |
| `GIT-PERF-002` | Ask what changed instead of scanning everything: fsmonitor, the untracked cache, and racy git | `chapters/fsmonitor-and-untracked-cache.md` |

## RELY — Reliability and fault tolerance (1)

| ID | Chapter | Source |
|---|---|---|
| `GIT-RELY-001` | The safety net: why almost everything in Git can be recovered | `chapters/undo-safety-net.md` |

## SEC — Security and trust (7)

| ID | Chapter | Source |
|---|---|---|
| `GIT-SEC-001` | "Which repository am I in" is also a trust decision | `chapters/repository-discovery-trust.md` |
| `GIT-SEC-002` | Untrusted input: pathnames, protocols, and strings that "look like options" | `chapters/path-and-input-security.md` |
| `GIT-SEC-003` | Resource ceilings: syntactically valid input can still bring you down | `chapters/resource-limits-untrusted-input.md` |
| `GIT-SEC-004` | Signatures and trust: adding "who wrote it" to immutable records | `chapters/signatures-and-trust.md` |
| `GIT-SEC-005` | Credential helpers: hand the secret to an external process over a line protocol | `chapters/credential-helpers.md` |
| `GIT-SEC-006` | Multitenancy: ref namespaces, hidden refs, and the security boundary of a shared object database | `chapters/ref-namespaces-multitenancy.md` |
| `GIT-SEC-007` | Auditable ledger checklist: what Git provides and what it lacks | `chapters/auditability-checklist.md` |

## API — Interface design and layering (2)

| ID | Chapter | Source |
|---|---|---|
| `GIT-API-001` | Plumbing and Porcelain: Command Layering and the Library Boundary | `chapters/plumbing-porcelain.md` |
| `GIT-API-002` | Batch Interfaces for Machines: One Process, a Stream of Commands, Explicit Transaction Verbs | `chapters/batch-interfaces-for-machines.md` |

## EXT — Extension and plugins (2)

| ID | Chapter | Source |
|---|---|---|
| `GIT-EXT-001` | remote helper: plug in any remote through a process protocol | `chapters/remote-helpers.md` |
| `GIT-EXT-002` | Hooks: Lifecycle Callbacks, Isolation, and the Trust Boundary | `chapters/hooks.md` |

## CFG — Configuration and policy (3)

| ID | Chapter | Source |
|---|---|---|
| `GIT-CFG-001` | scalar: Packaging the Best Practices for Large Repositories into One Tool | `chapters/scalar-opinionated-defaults.md` |
| `GIT-CFG-002` | The Configuration System: Layering, Conditional Includes, and Protected Configuration | `chapters/config-system.md` |
| `GIT-CFG-003` | Declaring Policy per Path: The gitattributes Rule Stack | `chapters/attributes-per-path-policy.md` |

## OBS — Observability and debugging (2)

| ID | Chapter | Source |
|---|---|---|
| `GIT-OBS-001` | Observability: trace2's event model, session lineage, and privacy boundary | `chapters/observability-trace2.md` |
| `GIT-OBS-002` | Supportability: collecting diagnostic information without leaking content | `chapters/diagnostics-supportability.md` |

## TEST — Testing and verification (1)

| ID | Chapter | Source |
|---|---|---|
| `GIT-TEST-001` | The test system: reproducible sandboxes, a switch matrix, and checks on the tests themselves | `chapters/test-harness.md` |

## EVOL — Evolution and compatibility (1)

| ID | Chapter | Source |
|---|---|---|
| `GIT-EVOL-001` | Evolution and deprecation: how a long-lived system changes defaults and retires old interfaces | `chapters/evolution-and-deprecation.md` |

## PRAC — Engineering practice (5)

| ID | Chapter | Source |
|---|---|---|
| `GIT-PRAC-001` | Design Question Navigator: I Want to Build X, Which Pages Should I Read | `chapters/design-question-index.md` |
| `GIT-PRAC-002` | Error-handling conventions: whose fault it is, who decides, what the exit code says | `chapters/error-handling-conventions.md` |
| `GIT-PRAC-003` | Coding discipline: turning "don't write it that way" into compile errors and CI checks | `chapters/c-api-hygiene.md` |
| `GIT-PRAC-004` | Portability: fencing platform differences into one layer, and writing "support" as a reciprocal commitment | `chapters/portability-compat-layer.md` |
| `GIT-PRAC-005` | Ledger design playbook: reading Git's lessons through the ledger's own process | `chapters/ledger-design-playbook.md` |

