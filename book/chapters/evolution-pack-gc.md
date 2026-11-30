---
id: evolution-pack-gc
type: practice
topic: STOR
genes: ["GIT-STOR-001", "GIT-ARCH-002", "GIT-PERF-001", "GIT-EVOL-003", "GIT-EVOL-005"]
label: "Evolution of packfiles, delta, and garbage collection"
description: "Delta and pack arrived in 2005, thin packs and a documented format in 2006, pack index v2 in 2007. The policy layer then evolved: geometric repacking (2021), cruft packs (2022) as the default (2023), cruft compaction (2025), and geometric maintenance as the default (2026). The base pack format stayed stable while side data and policy changed around it."
---
Git stores immutable objects, so deleting one is a policy decision rather than an edit. The pack layer is where storage density, transfer size, and deletion policy meet. The pack format itself stabilized early; most of the later evolution is about side data and about when to repack or delete. The history is a case study in keeping a base format stable while adding layers around it.

## The problem this part solves

A content-addressed store accumulates objects, many of which are similar. Storing each object separately wastes space and slows transfer. The system needs a compact representation (packs and deltas), a way to find objects inside it (indexes), and a policy for removing unreachable objects without breaking a concurrent reader. Each of these is a different problem, and each change to the base representation breaks every reader.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-05-20 | [git@d1af002dc6](https://github.com/git/git/commit/d1af002dc6) | Deltification library: objects can be stored as differences. |
| 2005-06-25 | [git@c323ac7d9](https://github.com/git/git/commit/c323ac7d9) | `git-pack-objects`: a packed representation becomes a first-class output. |
| 2006-02-19 | [git@7a979d99ba](https://github.com/git/git/commit/7a979d99ba) | Thin packs: a pack may omit delta bases that the receiver already has. |
| 2006-04-07 | [git@9760662f1](https://github.com/git/git/commit/9760662f1) | Pack-format design doc; the format becomes a documented contract. |
| 2007-04-09 | [git@c553ca25b](https://github.com/git/git/commit/c553ca25b) | Pack index v2: the `.idx` side file gets a new version. |
| 2021-02-22 | [git@0fabafd0b](https://github.com/git/git/commit/0fabafd0b) | `repack --geometric`: repack by geometric progression instead of all-or-nothing. |
| 2022-05-20 | [git@3d89a8c11](https://github.com/git/git/commit/3d89a8c11) | Cruft-packs design doc; unreachable objects get a durable pack instead of loose files. |
| 2022-05-20 | [git@94cd775a6](https://github.com/git/git/commit/94cd775a6) | Pack mtimes: cruft packs need per-object mtime side data. |
| 2023-04-18 | [git@e3e24de1bf](https://github.com/git/git/commit/e3e24de1bf) | `gc.cruftPacks` becomes the default. |
| 2025-03-19 | [git@484d7adcda](https://github.com/git/git/commit/484d7adcda) | `--combine-cruft-below-size`: cruft packs get their own compaction policy. |
| 2026-02-24 | [git@452b12c2e0](https://github.com/git/git/commit/452b12c2e0) | Geometric maintenance becomes the default strategy. |

## Turning points

### Delta, pack, and the documented contract (2005–2006)

Deltification and `git-pack-objects` arrive within a month of each other in 2005. A pack is a single file containing many objects, some stored as deltas against others. Thin packs (2006) let a sender omit delta bases that the receiver already has, which reduces transfer size but requires the receiver to complete the deltas locally. The pack-format design document (2006) turns the byte layout into a contract. From this point on, changing the base format would break every reader and every stored repository.

### Pack index v2 (2007)

The `.idx` side file maps object IDs to offsets inside the pack. Version 2 changes the index layout to support large offsets and faster lookup. The important pattern is that the index is a separate, versioned side file: the pack format did not have to change to improve lookup. Later indexes (multi-pack-index, bitmaps, reverse indexes) follow the same pattern.

### Geometric repacking (2021)

`repack --geometric` replaces the all-or-nothing repack with a geometric progression: packs are combined in a way that keeps the number and size of packs bounded. This is a policy change, not a format change. It makes repacking cheaper and more incremental, at the cost of a more complex pack layout and more files to manage.

### Cruft packs (2022–2023)

Unreachable objects used to be exploded into loose files before deletion, which created a burst of small files and lost the object's mtime. Cruft packs keep unreachable objects in a pack with per-object mtimes, so the grace period can be enforced without exploding them. The design needs new side data (`.mtimes`) and a new repack policy. It becomes the default in 2023, but remains configurable with `gc.cruftPacks`.

### Cruft compaction and geometric maintenance (2025–2026)

Once cruft packs exist, they need their own compaction policy. `--combine-cruft-below-size` (2025) combines small cruft packs, and geometric maintenance becomes the default strategy in 2026. The evolution shows a policy layer that keeps growing: the base pack format is stable, but the number of knobs and side files increases.

## What the evolution teaches

- **Keep the base format stable; add side data.** Bitmaps, multi-pack-index, cruft mtimes, and reverse indexes are separate files or entries. The pack itself changed far less than the ecosystem around it.
- **GC is policy, not format.** Prune, cruft packs, geometric repacking, and combine-below-size are different answers to "what should be deleted, and when?", implemented on the same pack machinery.
- **A grace period needs storage.** Cruft packs exist because "delete unreachable objects immediately" loses data that a concurrent reader may still want.
- **Each policy change has a default switch and a config knob.** `cruftPacks` became default in 2023 but remains configurable; geometric maintenance became default in 2026.
- **Side files multiply.** Every new index or side data adds a file that must be written, read, invalidated, and tested.

## Design lessons and boundaries

- **Do not change the base pack format casually.** It is read by every clone and every stored repository; add a side file or an optional chunk instead.
- **Make deletion a policy with a grace period.** A concurrent reader may still need an object that is unreachable from the current refs; cruft packs are one way to keep it.
- **When not to use cruft packs:** a repository with no long-lived readers and no need for a grace period can prune aggressively; cruft packs add files and policy for a problem it does not have.
- **When not to use geometric repacking:** a small repository with one pack does not benefit; the geometric layout is for repositories with many packs and frequent incremental fetches.

## Related chapters

- [[packfile-and-delta]] — the current pack format, delta chains, and bitmaps.
- [[gc-and-repack]] — the current garbage-collection and repacking policy.
- [[pattern-derived-indexes]] — why the side data is a derived layer.
- [[multi-pack-index]] — the index over many packs.
- [[evolution-derived-indexes]] — the other half of the side-data story.
