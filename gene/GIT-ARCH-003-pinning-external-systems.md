---
id: GIT-ARCH-003
topic: ARCH
checklist_row: 56
title: "Pinning an external system"
chapters: [submodules-composition]
description: "Reference another independently evolving system by embedding its immutable commit ID as an entry in your own content, keeping its objects and metadata out of your store."
born: 2026-11-30
---

## The design question

A composed system needs a precise, historical dependency on another system that has its own history and remotes. Copying the other side's objects makes the dependency self-contained but duplicates storage and couples the lifecycles. Referencing a branch name tracks the other side but gives no reproducible state and no record of what was used in the past. How does one system reference another without owning it?

## Git's answer

A submodule is a special tree entry, a gitlink with mode `0160000` that holds the ID of a commit in the other repository. Because it is part of the parent tree, the dependency participates in the parent commit's hash and has a full, diffable, bisectable, signable history; because it is only an ID, the parent does not store, transfer, or validate the other side's objects, and object traversal skips it. When comparing the working tree, the index checks only that a directory exists there and what its repository points at. Metadata such as name, path, URL, branch, and update policy lives in the versioned `.gitmodules` file; the parsed `struct submodule` remembers which `.gitmodules` blob it came from, so historical commits that share the same blob reuse one parse. At initialization the URL is copied from `.gitmodules` only if local config has none, so a user can point at a mirror without changing repository content. The submodule's git directory lives under the parent's `modules/<name>`, with the working tree holding only a gitfile, so deleting the working tree does not destroy local history; a nesting check refuses a location inside another submodule. Recursive fetch computes which gitlinks changed among the newly fetched parent commits and pulls only those submodules in `on-demand` mode. Merging two changed submodule pointers accepts only a fast-forward, which needs no new submodule commit and loses no side; a fork is reported as a conflict for a human.

## Evidence

- `git@03b4152:object.h#L115-L131` — mode `0160000` is the gitlink, and object type inference maps it to a commit.
- `git@03b4152:list-objects.c#L134-L135` — object traversal skips a gitlink instead of looking for the referenced commit.
- `git@03b4152:submodule-config.h#L34-L45` — `struct submodule` carries path, name, URL, policy, and the blob it was parsed from.
- `git@03b4152:submodule-config.c#L694-L750` — historical submodule config is read by looking up the `.gitmodules` blob ID and caching by it.
- `git@03b4152:submodule.c#L1297-L1346` — recursive fetch derives the changed submodules from changed gitlinks in newly fetched commits.
- `git@03b4152:merge-ort.c#L1937-L1975` — a changed submodule pointer merges only by fast-forward, otherwise it conflicts.

## Cost

A gitlink may point at a commit that does not exist or was never pushed in the other repository, and the parent cannot detect this dangling dependency. Cloning the parent does not bring the submodule content. The same setting exists in both `.gitmodules` and local config, so an upstream URL change does not propagate until the user syncs. On-demand fetch guarantees only the commits the parent records, so the user's view of the submodule remote can be stale. Automatic merge is deliberately limited, so two branches that each advanced the submodule to forked commits need a manual merge, commit, and pointer update.

## When not to

- The dependency is modified together with the host, under the same review and release: a monorepo or package manager avoids the two-step commit.
- Version selection needs a semantic range rather than one exact commit: a package manager with version resolution fits better.
- The number of dependencies is huge and nesting is deep: recursive synchronization and checkout costs rise sharply.
- The other system has no immutable commit identity to pin: content-address it or snapshot it explicitly first.

## Related genes

- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — a dependency is another immutable pointer stored in the parent's content.
- [GIT-DIST-001](GIT-DIST-001-replica-set-difference-sync.md) — synchronization is driven by which recorded IDs the receiver lacks.
- [GIT-VER-002](GIT-VER-002-merge-semantics.md) — why merging an external pointer accepts only fast-forward.
- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — submodule names and URLs come from repository content and must be validated.
