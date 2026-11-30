---
id: GIT-DATA-003
topic: DATA
checklist_row: 20
title: "Human-friendly hash IDs"
chapters: [human-friendly-ids]
description: "Grow the abbreviation with the store's size using the birthday bound, verify uniqueness at the moment of output, resolve short inputs by expected type, and list candidates when a human must choose."
born: 2026-11-30
---

## The design question

A full hash ID is exact for machines and unusable for people who must type it, paste it, or read it aloud. A fixed abbreviation either wastes characters in a small store or collides in a large one, and an abbreviation that is unique today can become ambiguous tomorrow as records are added. How short is safe, who checks uniqueness, and what should happen when a short string matches several records or also looks like a human-given name?

## Git's answer

`core.abbrev` defaults to `auto`. `odb_find_abbrev_len` estimates the total object count, takes the birthday bound (the bit length of the count divided by two, converted to hex characters), applies a lower bound of seven characters, then checks the candidate length for uniqueness against every object source and lengthens it until unique; `repo_find_unique_abbrev_r` is the entry point. The result is therefore unique at the moment it is printed, not forever.

Parsing a short ID is filtered by what the caller expects: commit, commit-ish, tree, tree-ish, or blob, with `core.disambiguate` supplying a default preference. If nothing matches, the object database is rescanned once in case the object was just written or repacked; if it is still ambiguous, Git errors and lists every candidate with a longer unique abbreviation, its type, and for a commit its date and title. Human names and machine IDs share one input box, so resolution has a fixed priority: as is, `refs/`, `refs/tags/`, `refs/heads/`, `refs/remotes/`, `refs/remotes/<name>/HEAD`; a full hex ID wins over a same-named ref, with a warning explaining how such a ref usually appears. `git describe` produces a readable and reversible name of the form tag, distance, and `g` plus an abbreviation.

## Evidence

- `git@03b4152:environment.c#L378-L392` — `core.abbrev` defaults to automatic sizing.
- `git@03b4152:odb.c#L905-L969` — the length is estimated from the object count and then checked for uniqueness.
- `git@03b4152:object-name.c#L507-L543` — an ambiguous short ID errors and lists the candidates rather than guessing.
- `git@03b4152:refs.c#L620-L630` — name resolution tries a fixed sequence of ref prefixes.
- `git@03b4152:object-name.c#L667-L700` — a full hex ID that is also a ref name produces an explanatory warning.
- `git@03b4152:builtin/describe.c#L322-L326` — describe builds a human anchor plus distance plus abbreviation.

## Cost

The abbreviation length changes as the store grows, so a short ID written into documentation or a ticket can become ambiguous later; long-lived references must use the full ID. Listing ambiguous candidates reads each candidate object, so the error itself can be slow. The name-resolution priority is an implicit rule users must remember, and a tag and branch with the same name can yield the one they did not want. A describe name depends on the tag set, so the same record has different names under different tags.

## When not to

- IDs that people copy by hand or read aloud, such as support ticket or payment reference numbers: hex abbreviations remain error-prone; use a check digit, a confusable-free alphabet, or a separate human serial mapped to the hash.
- An ID that must appear in legal or financial documents for years: use the full ID, because no abbreviation stays unique over time.
- A small, fixed set of a few hundred records: adaptive length adds complexity for no benefit; a fixed short length is easier to remember.

## Related genes

- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — the identity that abbreviations only abbreviate.
- [GIT-VER-008](GIT-VER-008-tags-as-release-records.md) — the human-named anchors that describe builds upon.
- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — the deprecation and hint style used when an old form must change.
