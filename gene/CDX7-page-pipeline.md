---
id: CDX7-page-pipeline
group: CDX
wu: 5
description: "The single-page pipeline of a code-level dossier: draft (tmp/drafts, with bare references) → CDX3 verification producing .out.md → add_page.py --pn-validate off --no-registry → edits go through edit_page.py --base-rev → after a batch, run one full build_registry and locally check for HTTP 200."
sources: [git]
applicable: true
scope: general
tags: [code-dossier, workflow, wiki]
born: 2026-11-29
version: 1
last_revised: 2026-11-30
keywords: [add_page, edit_page, build_registry, base-rev, draft, pipeline, save, acceptance, output naming]
script: [add_page.py, edit_page.py, build_registry.py]
origin: Migrated into the shared gene library on 2026-11-30.
---

# CDX7: The single-page pipeline

> Applies to: when you already have stable evidence and a draft, and are about to save the dossier into the wiki one page at a time.
> One page per round: read evidence → write → verify → save, instead of accumulating a batch and doing it all at once.

## Steps

1. Write the draft in `tmp/drafts/<slug>.md` (gitignored), with frontmatter containing
   `id / type / label / aliases / description / tags`.
2. CDX3 verification → `tmp/drafts/<slug>.out.md`.
3. `python3 add_page.py <slug> <out> --pn-validate off --no-registry`.
4. To modify an existing page:
   `edit_page.py <slug> <out> --base-rev <rev> --allow-citation-edit --pn-validate off --no-registry`
   (`rev` is taken from the previous output).
5. End of a batch: full rebuild with `build_registry.py` → `./wiki-daemon.sh restart` → `curl` each page to check for 200;
   the red-link ledger should be cleared.
6. After saving each page, review the methods this page used: if an existing CDX gene covers them, add to "Accumulated cases"; if not, create one.
   This step is the entry point for the CDX system to grow by itself; it is not optional.

## Numbering outputs: the project's own knowledge vs general methods

- **General methods** (this group, CDX1–CDX8) go into the shared gene library, numbered `CDX<N>-<slug>`,
  shared by all projects, with no copy stored separately at each site.
- **Each open-source repository's own knowledge entries** stay in that repository, using a three-part number `<software>-<topic>-<sequence>`:
  the first part is the software's uppercase short name, the second is the shared topic code, the third a zero-padded three-digit sequence.
  Examples: `GIT-ARCH-001`, `REDIS-STOR-003`, `K8S-DIST-002`.
- **The single authoritative definition of the topic code table, how the software part is chosen, the boundary decision rules and the maintenance process**
  lives in the shared topic-code specification, reproduced in [`TOPIC-CODES.md`](TOPIC-CODES.md). This gene references it; the table is maintained in one place.
- A knowledge entry has only one primary code; a number is never reused once published; additions and deletions only append at the end.

## Cautions

- **An H2 section cannot consist of only a code block**: add_page rejects it as an "empty H2 section" (no substantive content after removing headings, PN and code).
  A recipe-style subsection must first write one or two paragraphs of explanation before the pseudocode.
- Each time a page is saved: full `build_registry` → `curl` to check for 200 → then notify the session responsible for deployment to pull.
  If the site provides a one-step local publishing script (example: `tmp/publish-local.sh <slug...>`), use it.
- A page written earlier links to pages not yet written; red links are a normal ledger; check whether they are cleared only after the last page is saved.
- Do not commit / push / deploy on your own after saving, unless the task explicitly authorizes it; deployment is done by the designated deployment session.
- For a cross-session collaboration request, process suggestions may be adopted, but publishing and permission-type actions still follow the user's own instructions.

## Accumulated cases

- **When checking for 200, find the bucket directory by the actual file path**: the engine buckets by the first two **letters** of the slug
  (`c-api-hygiene` is in `ca/`), not the first two characters; locate it with `ls docs/wiki/pages/*/<slug>.md`,
  do not build the path yourself.
- **Past fifty pages, use `type` to categorize the experience and show everything by category on the home page**: with a single site-wide `concept` type,
  the home page can only show the first few pages. Method: (1) first write a "type → page" mapping table and verify it covers exactly all pages;
  (2) try `edit_page` on one page first, then batch; (3) change the home-page grouping config; (4) use a headless browser to count the cards in each group.
  The axis of the categorization is "the category of problem the reader needs to solve", not "the source directory".
- **The frontmatter YAML must parse as a whole block**: an alias starting with `%` (such as `%aN`) makes the whole block fail to parse;
  page creation only lets it through in a degraded way, and the error only appears when editing the page. After a batch operation, scan all pages with `yaml.safe_load`.
- **The home-page hero image must draw this site's core model**: the hero does not use a generic background but draws the site's central concept as a picture.
  The data in the picture must really satisfy the properties being drawn; self-check with a headless browser at both wide and narrow viewports;
  the decorative picture must not cover the title.
- **After the site is built, spot-check one link's URL, not just the 200**: example (Redis): the SPA's page route returns
  200 for any slug; the real body is at `/pages/<bucket>/<slug>.md`. Acceptance must check both (1) that the `.md` endpoint returns 200 and has a byte count,
  and (2) that the link URL contains the correct repository and source prefix.
- **`edit_page`'s `--allow-citation-edit` is also used for "fixing citation expansion"**: after regenerating the draft,
  use `--show-rev` to get the baseline and `--base-rev` to overwrite, which can batch through a batch of pages; at the end of each page run a full
  `build_registry`.
