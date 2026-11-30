---
id: evolution-overview
type: practice
topic: EVOL
genes: ["GIT-EVOL-001", "GIT-EVOL-002", "GIT-EVOL-003", "GIT-EVOL-004", "GIT-EVOL-005", "GIT-ARCH-002", "GIT-API-001"]
label: "Evolution: how Git's parts changed over twenty years"
description: "The rest of this book reads one pinned snapshot; this chapter reads the 82,454 commits behind it. It divides Git into thirteen functional parts, gives each part a timeline of births, rewrites, format and protocol changes, performance turns, and retirements, and asks what the evolution teaches about replacing a core design without a flag day."
---
Every other chapter in this book reads the same snapshot: Git v2.56.1 at commit `03b4152`. That snapshot shows what Git does now; it does not show what Git tried, what it replaced, or how long a change took to become the default. Those answers are in the repository's own history. This chapter reads that history: 82,454 commits from 2005-04-07 to 2026-10-17, grouped into the thirteen functional parts the rest of the book already uses.

The chapter has one overview page, this one, and one page per part. Each part page has the same shape: a short statement of the design problem, a timeline table with commit evidence, a few turning points grouped by the kind of state change, and a section on what the evolution teaches. The lessons are written to be reusable outside Git; the boundaries say when they are not.

## The problem this part solves

A design decision is easier to trust when you can see its history. The current code tells you that `merge-ort` is the default merge strategy; the history tells you that it began as an empty implementation behind the old interface in 2020, became the default in 2021, and the old `merge-recursive` implementation was deleted in 2025. That sequence is a reusable pattern: build the replacement behind the interface, switch the default as a separate step, keep the old path through a shadow period, then remove it.

The same question applies to every part of a long-lived system. When did the storage format change, and what compatibility layer paid for it? When did a performance feature arrive, and what validity protocol did it add? When was an old design retired, and what replaced it? A snapshot cannot answer these; a commit history can, if it is read with discipline.

## Method and evidence

The analysis uses a full-history clone of `git/git` at the pinned commit, with blobs fetched lazily. The source tree used by the rest of the book is a shallow clone; this chapter deliberately uses a second, full clone so that "the first commit that introduced this" is a real boundary, not the edge of a shallow fetch.

The thirteen parts are the dossier's subsystems, not source directories. A part is a set of paths that may span several directories and several historical file names. One commit can belong to more than one part; overlap affects counts, not conclusions.

The quantitative pass counts commits, authors, and per-year activity for each part, plus file counts at selected release tags. The counts are a map of attention, not a measure of importance: the engineering-practice part has 35,640 commits because it includes the test suite and the portability layer, not because it is the most important design area.

Turning points are chosen by state change, not by commit count. Six kinds qualify: a subsystem is born; a key refactor replaces an implementation behind the same interface; a format or protocol version changes; an old design is deleted; a performance turn changes the complexity or the stored representation; a feature is deprecated. Every turning point names a commit, its author date, and its subject. The hash is linked to `github.com/git/git/commit/<hash>`, and every hash in this chapter was checked to be an ancestor of the pinned commit.

For the proposed software-PN scheme, the history layer treats a release as a chapter and a commit as a paragraph. This chapter preserves that compatibility by recording the full commit hash, the author date, and the author for every turning point; the display form is the short hash, and it expands mechanically to the full hash.

## The thirteen parts at a glance

| Part | Span | Commits / authors | Defining turn |
|---|---|---|---|
| [[evolution-object-store]] | 2005–2026 | 2,575 / 165 | Content-addressed core; SHA-256 designed in 2017, still a migration; object store split into `odb/` in 2025 |
| [[evolution-refs]] | 2005–2026 | 2,878 / 152 | Loose refs → packed-refs (2006) → transactions (2014) → reftable backend (2024) |
| [[evolution-index-worktree]] | 2005–2026 | 4,100 / 253 | Index as staging area; sparse checkout (2009) → cone mode (2019) → sparse-index (2021) |
| [[evolution-dag-merge]] | 2005–2026 | 5,112 / 298 | `merge-recursive` in C (2006) → `merge-ort` (2020) → default (2021) → old code deleted (2025) |
| [[evolution-pack-gc]] | 2005–2026 | 2,858 / 171 | Delta and pack (2005); cruft packs (2022) and default (2023); geometric repacking (2026 default) |
| [[evolution-derived-indexes]] | 2013–2026 | 1,482 / 69 | Bitmap (2013), commit-graph and MIDX (2018), bloom (2020), incremental MIDX (2024–2025) |
| [[evolution-transport-interop]] | 2005–2026 | 11,274 / 600 | Protocol v2 (2018, default 2020); partial clone (2017) and promisor remotes (2019) |
| [[evolution-layout-config]] | 2005–2026 | 3,410 / 260 | Config and repository format (2005); conditional includes (2017); ownership and `safe.directory` (2022) |
| [[evolution-history-query]] | 2005–2026 | 4,107 / 289 | Revwalk libified (2006); blame (2006); bisect (2009); ref-filter (2015) |
| [[evolution-history-records]] | 2005–2026 | 1,681 / 157 | Tags and ident (2005); mailmap (2007), notes (2008), replace (2009), trailers (2014) |
| [[evolution-hooks-extensions]] | 2005–2026 | 783 / 113 | First hook (2005); credential API (2011); `git hook run` (2021); config-based hooks (2022) |
| [[evolution-security]] | 2005–2026 | 1,899 / 154 | SHA-1 collision response (2017); `safe.directory` (2022); CVE-driven hardening (2024–2025) |
| [[evolution-practice]] | 2005–2026 | 35,640 / 1,481 | Test harness (2005); trace2 (2019); CMake (2020); Meson (2024); Rust (2025) |

## Cross-cutting phases

| Phase | Years | What changed | Representative evidence |
|---|---|---|---|
| Bootstrap | 2005–2006 | Object store, index, refs, pack, receive/upload-pack, first tests | [git@e83c516331](https://github.com/git/git/commit/e83c516331) 2005-04-07 Initial revision |
| Plumbing stabilization | 2006–2010 | packed-refs, merge-recursive in C, fast-import, bundle, smart HTTP, attributes, notes and replace | [git@434cd0cd30](https://github.com/git/git/commit/434cd0cd30) 2006-09-14 Enable the packed refs file format |
| Caches and local scale | 2011–2015 | Credentials, sequencer, bitmaps, split index, ref transactions, untracked cache, worktrees | [git@fff42755e](https://github.com/git/git/commit/fff42755e) 2013-12-21 pack-bitmap |
| Protocol and derived data | 2016–2020 | Partial clone, protocol v2, commit-graph, MIDX, sparse checkout, reftable design, SHA-256 base | [git@ed10cb952](https://github.com/git/git/commit/ed10cb952) 2018-03-15 protocol v2 |
| Rewrites and new backends | 2021–2026 | merge-ort default, sparse-index, reftable backend, cruft packs, incremental MIDX, `odb/` split, Meson and Rust | [git@57db2a094](https://github.com/git/git/commit/57db2a094) 2024-02-07 reftable backend |

## What the whole timeline teaches

- **Stable core, replaceable edges.** Object identity, the commit DAG, and ref names stayed stable while storage, indexes, transports, and merge implementations were replaced around them.
- **Big changes are staged as opt-in, then default, then old-path deletion.** merge-ort (2020 → 2021 → 2025), protocol v2 (2018 → 2020), reftable (2020 → 2024), cruft packs (2022 → 2023), and sparse-index (2021 onward) follow the same shape.
- **Every performance feature buys speed with a validity protocol.** Split index, untracked cache, fsmonitor, sparse-index, commit-graph, and MIDX each answer "when is this cache stale?", and each answer is a new source of bugs.
- **Formats are contracts; add layers instead of rewriting them.** Pack v2, index extensions, commit-graph chunks, and reftable extended the ecosystem without a flag-day break.
- **Security is a sequence of boundary discoveries.** Repository ownership, hooks, credentials, bundle-URI, and path handling each became an explicit trust boundary after an incident.
- **The test harness and the portability layer are what make the rewrites possible.** The least glamorous part has the most commits.

## How to read a part page

Each part page is self-contained. If you are designing a system, start with the part whose problem you share, read its timeline once, then read "What the evolution teaches" and "Design lessons and boundaries". The timeline is evidence; the lessons are the transferable part. If you are reviewing a claim, follow the commit link and read the diff: the subject line is a pointer, not the proof.

The pages cross-reference the mechanism chapters. For example, the refs evolution page points to [[refs-and-index]] and [[refs-reftable-transactions]] for how the current design works; the evolution page explains when and why that design arrived.

## Boundaries and counterexamples

- **Commit counts are attention, not importance.** The engineering-practice part is 43% of the history because tests and portability are touched by almost every change. Do not rank parts by commit count.
- **A first commit is not a motive.** It proves when a mechanism entered the tree. The motive comes from a design document, a release note, or the diff; where none exists, the part page says so instead of inventing one.
- **A timeline is not a causal claim.** Two mechanisms appearing in the same year does not mean one caused the other. The pages say "in the same period" when the evidence is only chronological.
- **This chapter is the exception to the book's shallow-clone boundary.** The rest of the book cannot answer historical questions; this chapter can, because it uses a separate full clone. The evidence standard is the same: every commit hash is checked against the pinned endpoint.
- **The method has been validated on Git only.** Git has a twenty-year history, stable releases, a mailing-list culture, and an unusually strong compatibility constraint. Whether the same turning-point criteria fit a shorter-lived or differently governed project is an open question; the method gene records this as pending validation on Redis.

## Related chapters

- [[git-inspired-architecture]] — the six-layer architecture and the review checklist; row 60 is the staged-replacement lesson from this chapter.
- [[evolution-and-deprecation]] — the mechanism chapter for breaking changes, `WITH_BREAKING_CHANGES`, and `--i-still-use-this`.
- [[pattern-format-as-contract]] — why formats and protocols evolve compatibly.
- [[pattern-derived-indexes]] — why the derived layer can be replaced without touching facts.
- [[design-question-index]] — where to start if you have a design question rather than a part in mind.
