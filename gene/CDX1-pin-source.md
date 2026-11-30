---
id: CDX1-pin-source
group: CDX
wu: 5
description: "Before starting a code-level dossier, pin the version: pick the newest stable tag from the upstream tag list (never from memory), shallow-clone it into a read-only source/, record the short and full hash in SOURCE.md, and from then on every citation and link accepts only that commit."
sources: [git]
applicable: true
scope: general
tags: [code-dossier, evidence, wiki, versioning, source-pinning]
born: 2026-11-29
version: 1
last_revised: 2026-11-30
keywords: [pin, tag, commit, clone, shallow, SOURCE.md, short hash, full hash, line drift, pin version, source, dossier]
origin: Migrated into the shared gene library on 2026-11-30.
---

# CDX1: Pin the version and get the source in place

> Applies to: the first step when you want to use an open-source project's source code as evidence to write design knowledge.
> The deliverables are a read-only source tree plus a `SOURCE.md`; from then on every citation on the site accepts only this one commit.

## Practice

1. **List tags from the remote; never write the version number from memory**: `git ls-remote --tags <url>`, look at the raw shape first
   (some repositories use `vX.Y.Z`, others `X.Y.Z`; example (Redis): `8.12.0` has no `v`),
   then decide the regex, `sort -V | tail`, exclude `-rc` and `^{}`.
2. **Shallow-clone that tag**: `git clone --depth 1 --branch <tag> <url> source/<repo>`; put `source/` into `.gitignore` and treat it as read-only.
3. **Record it**: `SOURCE.md` holds the tag, the short hash (7 characters), the full hash, the commit time, the fetch date, the local path,
   the link template, and **the license of this version and the citation boundary** (how many lines may be excerpted, whether redistribution is allowed).
4. **The whole site accepts only this one commit**: pages cite `<repo>@<short>:path#Lx-Ly`; links use `blob/<short>/path#Lx-Ly` (the project convention uses short hashes only, which GitHub can resolve).

## Why

Line numbers are the most fragile evidence: the mainline moves every day, and without pinning a commit, every citation drifts apart within a few weeks.
The "latest version" in memory is often stale — for example, Git v2.56.1 was several minor versions newer than remembered,
and the directory layout had already changed (the `odb/` subdirectory, and `merge-recursive.c` had been deleted).

## Counterexample / Cautions

- Don't pin `master` / `main`: reproducibility is zero.
- Don't copy the source into the site's repository: licensing and size are both problems; snippets cited in pages stay under 20 lines.
- Upgrading the version = re-verifying the whole site (the CDX3 script can batch-list out-of-range refs, but "the line number is still in range while the content has already changed" can only be caught by manual spot checks).
- The read-only convention must be enforced in `.gitignore` and in file permissions, not left to discipline: no build or formatting tool should ever write to `source/`.
- **Do not copy another repository's tag regex**: first `git ls-remote --tags` to see the raw shape and then write `grep -E`,
  otherwise you will filter out all tags.
- **The license changes with the version**: example (Redis): from 8 it is a choice of three (RSALv2 / SSPLv1 / AGPLv3),
  7.2 and earlier are BSD; example (Git): GPLv2. `SOURCE.md` must state clearly "which license the pinned version chooses and
  whether citation is allowed"; a short excerpt plus a link can usually be handled under the license's citation terms, but whole-passage redistribution must be confirmed first.
