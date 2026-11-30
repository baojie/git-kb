---
id: evolution-refs
type: practice
topic: STOR
genes: ["GIT-ARCH-001", "GIT-CONC-001", "GIT-CONC-003", "GIT-CONC-004", "GIT-STOR-001", "GIT-EVOL-002", "GIT-EVOL-005"]
label: "Evolution of refs, reflog, and reftable"
description: "Refs began as loose files, gained a packed format in 2006, atomic transactions in 2014, and a pluggable files backend in 2015; reftable was designed in 2020 and shipped as an optional backend in 2024. The evolution shows how to separate a namespace and transaction API from the storage backend that implements it, and how long a storage-format change takes."
---
Refs are the mutable layer of Git: names such as `refs/heads/main` or `HEAD` point to immutable object IDs, and moving a ref is how history advances. The current design has a namespace API, a transaction API, and two storage backends (files and reftable). The history explains why the backend boundary exists and why reftable took four years from design document to usable backend.

## The problem this part solves

A versioned system needs a small number of mutable names that can be read quickly, updated atomically, and shared between processes. The names must support symbolic indirection (`HEAD`), per-worktree values, and a log of past values (the reflog). The storage must handle repositories with millions of refs without making every update rewrite the world. The design problem is to keep the namespace and transaction semantics stable while the storage format changes underneath.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-06-06 | [git@95fc75129](https://github.com/git/git/commit/95fc75129) | Refs become an API: names point to object IDs. |
| 2005-09-25 | [git@ca8db1424](https://github.com/git/git/commit/ca8db1424) | Symbolic refs: a ref can point to another ref, enabling `HEAD`. |
| 2006-09-14 | [git@434cd0cd30](https://github.com/git/git/commit/434cd0cd30) | Packed-refs file format: many refs in one file, trading write cost for read speed. |
| 2006-11-19 | [git@cf0adba78](https://github.com/git/git/commit/cf0adba78) | Peeled refs stored in packed-refs: annotated tags no longer need an object lookup per read. |
| 2014-07-21 | [git@19a249ba8](https://github.com/git/git/commit/19a249ba8) | Ref transactions merged: multi-ref updates become atomic and lockable. |
| 2015-08-31 | [git@ce414b33e](https://github.com/git/git/commit/ce414b33e) | Per-worktree refs (`refs/bisect/*`), the first crack in "one ref namespace per repository". |
| 2015-11-09 | [git@7bd9bcf37](https://github.com/git/git/commit/7bd9bcf37) | Filesystem ref code splits into its own file; a backend boundary appears. |
| 2016-04-07 | [git@7048653a7](https://github.com/git/git/commit/7048653a7) | `files-backend` breaks out ref reading: the ref API and its storage backend are now separable. |
| 2020-05-20 | [git@35e6c4740](https://github.com/git/git/commit/35e6c4740) | Reftable file-format design doc. |
| 2020-07-30 | [git@3161cc6e6](https://github.com/git/git/commit/3161cc6e6) | Reftable library merged into master, still without a ref backend. |
| 2024-02-07 | [git@57db2a094](https://github.com/git/git/commit/57db2a094) | `refs: introduce reftable backend`; `--ref-format=reftable` becomes usable. |
| 2024-03-25 | [git@6dcffc68f](https://github.com/git/git/commit/6dcffc68f) | `pack-refs --auto`: the backend gets a maintenance hook. |

## Turning points

### Loose files and symbolic indirection (2005)

The first refs API is a set of files under `.git/refs`, plus `HEAD` as a symbolic ref. The design is simple and human-inspectable: each ref is a file whose content is an object ID, and a symbolic ref is a file whose content is `ref: <other-ref>`. This is enough for small repositories and remains the default backend. The cost appears at scale: reading all refs means walking a directory tree, and updating one ref means creating a lock file and renaming.

### Packed refs trade write cost for read speed (2006)

The packed-refs file puts many refs in one sorted file and stores peeled values for annotated tags. A read of one ref can now consult a single file; a bulk ref advertisement does not walk thousands of directories. The cost is update amplification: changing one ref may require rewriting the packed file or creating a loose override, and the two representations must be reconciled. The packed format is the first clear example in Git of a derived, compact representation layered over a simpler mutable one.

### Transactions and per-worktree refs (2014–2015)

Ref transactions make a set of ref updates atomic: either all succeed or none do, and the transaction fires prepare/commit/abort hooks. This is the API that `git push --atomic` and multi-ref updates need. Per-worktree refs then split the namespace: `refs/bisect/*` and similar refs belong to one working tree, while most refs are shared. The split is a namespace problem, not a storage problem, and it complicates both backends.

### The backend boundary (2015–2016)

Splitting the filesystem code into `refs/files-backend.c` is the structural prerequisite for reftable. The ref API now has a storage-independent layer, and a second backend can be written without changing every caller. The boundary took a year of refactoring and was not a user-visible feature, which is exactly why it is easy to miss in a timeline.

### Reftable: design, library, backend (2020–2024)

The reftable design document (2020) describes an immutable table stack with compaction and a log-structured update model, motivated by repositories with hundreds of thousands of refs. The library is merged in 2020, but the ref backend does not arrive until 2024. The four-year gap is the cost of a storage-format change: the format, the library, the integration, the tests, and the migration path all have to be ready before users can opt in. The backend is selected by a repository extension, so old repositories keep the files backend.

## What the evolution teaches

- **Separate the namespace and transaction layer from the storage backend.** Git could add reftable only after `files-backend` made the boundary real.
- **Storage-format changes need a long runway.** Reftable's format document is 2020; the backend is 2024; adoption is still opt-in.
- **Packed storage is a read/write trade.** It optimizes reads and bulk operations at the cost of update amplification; reftable is the next step in that trade, not a free improvement.
- **Some refs are per-worktree.** Once multiple working trees exist, "the ref namespace" is no longer one namespace; the design must say which refs are shared and which are private.
- **A backend boundary is invisible until you need it.** The 2015–2016 refactor looks like cleanup in the history, but it is what made the 2024 backend possible.

## Design lessons and boundaries

- **Give the storage format its own version and opt-in.** A repository should choose its ref backend explicitly, not be migrated by the binary alone.
- **Keep the transaction API independent of the backend.** Atomic multi-ref updates, hooks, and compare-and-swap semantics should not be reimplemented per backend.
- **Do not adopt reftable for a small repository.** The files backend is simpler, inspectable, and remains the default; reftable pays off at a scale most repositories never reach.
- **Do not change the ref storage format without a migration and fallback path.** A repository that cannot be read by the previous version is a compatibility break, and refs are too central to break casually.

## Related chapters

- [[refs-and-index]] — the current ref namespace, `HEAD`, and the index.
- [[refs-reftable-transactions]] — how the reftable backend implements transactions.
- [[repository-layout]] — where refs live on disk.
- [[lockfile-discipline]] — the atomic-update protocol used by the files backend.
- [[evolution-object-store]] — the immutable layer that refs point into.
