---
id: evolution-object-store
type: practice
topic: DATA
genes: ["GIT-DATA-001", "GIT-DATA-002", "GIT-EVOL-001", "GIT-EVOL-004", "GIT-ARCH-002"]
label: "Evolution of the object model and object database"
description: "Git's immutable content-addressed core was born with the first commit in 2005 and has never changed its identity rule; everything around it changed instead: alternates, packed objects, a runtime hash algorithm, the SHA-256 migration, and a late physical split into an odb/ subsystem. The evolution shows how to keep identity stable while storage and algorithms move."
---
The object store is Git's oldest part and its most stable contract. A blob, tree, commit, or tag is named by a hash of its type and content, and that name never changes once the object is written. Everything else in this part changed around that rule: where objects live, how they are packed, which hash computes the name, and which layer owns the lookup. The current code shows the endpoint; the history shows how many different storage arrangements the same identity rule survived.

## The problem this part solves

A versioned system needs a name for a piece of content that every copy can compute independently and verify without trusting a server. Git's answer is content addressing: the name is the hash of the canonical bytes, so equal content has one name, different content has a different name, and a reader can recompute the name to detect corruption. The hard part is not the first version of that rule; it is keeping the rule while the storage layout, the hash algorithm, and the object sources change underneath it.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-04-07 | [git@e83c516331](https://github.com/git/git/commit/e83c516331) | Initial revision: blobs, trees, commits, tags, and the object database are the first data model. |
| 2005-04-18 | [git@0fcfd160b](https://github.com/git/git/commit/0fcfd160b) | `read-cache.c` is split; `sha1_file.c` becomes the object-store file. The name tracks the hash, not the abstraction. |
| 2005-05-07 | [git@ace1534d6](https://github.com/git/git/commit/ace1534d6) | `SHA1_FILE_DIRECTORIES`: multiple object databases (alternates), so "the object store" is a search path, not one directory. |
| 2005-06-27 | [git@1f688557c0](https://github.com/git/git/commit/1f688557c0) | Read objects from packs: loose and packed objects become two sources behind one read API. |
| 2017-09-27 | [git@752414ae4](https://github.com/git/git/commit/752414ae4) | Design doc for a hash-function transition; migration is planned as a decade-scale project, not a flag. |
| 2017-11-12 | [git@f50e766b7b](https://github.com/git/git/commit/f50e766b7b) | `struct git_hash_algo`: the hash becomes a runtime object, not a compile-time assumption. |
| 2018-08-04 | [git@0ed8d8da37](https://github.com/git/git/commit/0ed8d8da37) | SHA-256 is picked as the new hash. |
| 2018-11-14 | [git@13eeedb5d](https://github.com/git/git/commit/13eeedb5d) | Base SHA-256 implementation lands; dual-hash code paths begin. |
| 2020-12-31 | [git@e5afd4449](https://github.com/git/git/commit/e5afd4449) | `sha1-file.c` becomes `object-file.c`: the file name finally stops naming the hash. |
| 2025-11-23 | [git@1599b68d5](https://github.com/git/git/commit/1599b68d5) | Streaming moves into an `odb/` subsystem: object sources become an explicit layer. |
| 2026-01-09 | [git@84f0e60b2](https://github.com/git/git/commit/84f0e60b2) | The packfile store moves under the object source; packs are one source among several. |

## Turning points

### The core arrives whole (2005)

The initial revision already contains the four object types and the content-addressed identity rule. Two weeks later the storage code is split out of `read-cache.c` into `sha1_file.c`, and the name of the file is tied to the hash. Within two months, alternates (`SHA1_FILE_DIRECTORIES`) and packed objects arrive. The important point is the order: identity first, then multiple storage sources. The object store is a search path over sources from very early, even though the interface looks like a single database.

### Alternates make "one store" false (2005)

`SHA1_FILE_DIRECTORIES` lets a repository read objects from another directory. From that commit onward, an object lookup is a search across a list of object databases, not a read of one directory. The later `odb/` split (2025–2026) is the explicit form of a distinction that was implicit for twenty years. The cost is that every operation which assumes "the object is here" has to be audited: fsck, repack, pruning, and connectivity checks all need to understand multiple sources.

### The hash becomes a runtime object (2017–2018)

The hash transition design doc (2017) does not add SHA-256; it adds a plan. The runtime `struct git_hash_algo` (2017) makes the algorithm a value that can be passed and compared, instead of a compile-time type. The base SHA-256 implementation (2018) follows. This sequence is the reusable move: first make the algorithm an explicit parameter, then add a second algorithm, then migrate repositories one at a time. The migration is still not a free switch: repositories do not interoperate across hashes, and the transition remains an opt-in repository format.

### The abstraction catches up with the name (2020–2026)

`sha1-file.c` was renamed to `object-file.c` in 2020, fifteen years after packed objects made the name inaccurate. The rename is not a functional change; it is a signal that the file is about objects, not about SHA-1. Five years later, the object store is split into `odb/`, and the packfile store moves under it. The naming lag is a useful warning: a file name can outlive the assumption it encodes, and the eventual rename is usually a cleanup, not a design event.

## What the evolution teaches

- **Identity is the stable contract; storage is replaceable.** Loose objects, packs, alternates, and the `odb/` layer changed without changing an object name.
- **Multiple sources need one read API.** Alternates forced the object store to be a search path in 2005; `odb/` is the late, explicit version of the same idea.
- **A hash migration is a compatibility program, not a feature.** It needs a design doc, a runtime algorithm object, a base implementation, and a repository format extension, and it still does not make repositories interoperable across hashes.
- **Names lag abstractions.** Renaming `sha1_file.c` took fifteen years; expect the same lag in any long-lived codebase, and treat the rename as a cleanup rather than a milestone.
- **The physical layout follows the conceptual layer, not the other way around.** The `odb/` split came after the object-source abstraction was already real in the code.

## Design lessons and boundaries

- **Put the algorithm identifier in the format from day one.** If the object format does not say which hash produced the name, a later migration has to infer it from repository metadata and cannot be staged per repository.
- **Make the storage source list explicit before you need alternates or packs.** A single-directory assumption is cheap now and expensive to remove later.
- **Do not make the object format pluggable unless every reader, writer, wire capability, and on-disk format can carry the algorithm.** Git's transition took years and still does not give cross-hash interoperability.
- **When not to copy the full migration:** a young system with one hash and one storage backend should keep one hash and one backend. The cost of a dual-hash code path is only justified when the installed base cannot be rewritten.

## Related chapters

- [[object-model]] — the current design: four object types and the content-addressed name.
- [[hash-function-transition]] — the mechanism chapter for SHA-1 to SHA-256.
- [[pattern-content-addressed-store]] — the reusable pattern.
- [[repository-layout]] — where loose objects, packs, and alternates live.
- [[evolution-refs]] — the mutable pointer layer that sits on top of this immutable store.
