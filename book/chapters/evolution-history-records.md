---
id: evolution-history-records
type: practice
topic: VER
genes: ["GIT-VER-003", "GIT-VER-004", "GIT-VER-006", "GIT-VER-007", "GIT-VER-008", "GIT-SEC-003"]
label: "Evolution of history records: identity, notes, replace, tags, trailers"
description: "Tags and ident arrived in 2005, mailmap in 2007, notes in 2008, replace refs in 2009, the GPG interface in 2011, trailers in 2014, and a trailer tightening in 2026. The evolution shows how to correct or annotate immutable history without rewriting it: overlays, display-time normalization, and structured metadata inside an unstructured field."
---
Git's history is immutable, but people need to correct identity, attach review comments, mark errata, replace a bad object, and add structured metadata. Git's answer is a set of layers around the immutable record: mailmap changes display, notes and replace refs attach data through refs, trailers parse structure out of the commit message, and tags give a name to a release. The history of this part is the history of those layers.

## The problem this part solves

A record must stay immutable for integrity, but the facts around it change: an author changes their email, a commit needs a review note, a bad object needs a replacement, a release needs a stable name. Rewriting the record would change its identity and break every reference to it. The design problem is to add corrections and annotations without changing the object, and to keep those additions shareable and auditable.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-04-28 | [git@2636f6143](https://github.com/git/git/commit/2636f6143) | Tag object parser: annotated tags become part of the object model. |
| 2005-07-12 | [git@6aa33f403](https://github.com/git/git/commit/6aa33f403) | `ident.c`: author/committer name, email, and date handling is factored out. |
| 2007-04-27 | [git@7c1c6782e](https://github.com/git/git/commit/7c1c6782e) | Mailmap: display-time identity normalization without rewriting history. |
| 2008-12-20 | [git@879ef2485](https://github.com/git/git/commit/879ef2485) | Commit notes: annotations stored outside the commit object. |
| 2009-01-23 | [git@680955702](https://github.com/git/git/commit/680955702) | Replace refs: an object can be shadowed by another at read time. |
| 2011-09-07 | [git@2f47eae2a](https://github.com/git/git/commit/2f47eae2a) | GPG interface split out: signatures get a helper layer. |
| 2014-10-13 | [git@9385b5d70](https://github.com/git/git/commit/9385b5d70) | Trailers: structured metadata inside commit messages gets a parser. |
| 2026-08-21 | [git@d122e37976](https://github.com/git/git/commit/d122e37976) | Trailers stop recognizing URLs: the parser is tightened after real-world ambiguity. |

## Turning points

### Tags and identity (2005)

Annotated tags are objects: they carry a tagger, a date, a message, and a target. They give a release a stable name that is separate from a branch. `ident.c` factors out the "name <email> date" format, so author and committer identity are handled in one place. The early design already separates the record's identity from the person's current identity: the commit stores what the author wrote, not what a later system thinks the author should be.

### Mailmap (2007)

Mailmap is a mapping file that normalizes names and emails at display time. It does not change the commit; it changes how `shortlog`, `blame`, and other commands present the author. The design is a deliberate overlay: the original value is still retrievable, and the mapping can be versioned and shared. The lesson is that identity normalization is a display concern unless the requirement is to change the record itself.

### Notes and replace refs (2008–2009)

Notes attach arbitrary text to an object, stored under a notes ref with its own commit history. Replace refs let an object be shadowed by another at read time, so a bad object can be replaced without rewriting history. Both are ref-based overlays: they can be fetched and pushed independently, and a reader who does not fetch them sees the original history. The cost is that the overlay is not universal: notes and replace refs are not transferred by every workflow, and a reader must know to look for them.

### GPG interface and trailers (2011–2014)

The GPG interface splits signature creation and verification into a helper layer, so the signature format can change without touching every caller. Trailers add structured key/value metadata to commit messages, parsed by a dedicated layer. Both are examples of extending the record's semantics without changing the object format: the signature is in a header, the trailer is in the message body.

### Trailer tightening (2026)

The trailer parser stops recognizing URLs as trailers after real-world ambiguity. This is a small change with a large lesson: a permissive parser accumulates edge cases, and a format that is "just text" eventually needs a stricter grammar. The cost of tightening is that some existing messages parse differently, so the change needs tests and a migration story.

## What the evolution teaches

- **Do not rewrite history to correct metadata.** Mailmap (display), notes (annotations), and replace (read-time shadowing) are three different non-destructive answers to "the recorded history is not what I want to show".
- **Annotations belong in refs, not in objects.** Notes and replace refs can be fetched and pushed independently; the commit object stays immutable.
- **Structured metadata can live in an unstructured field.** Trailers add key/value semantics to commit messages without changing the commit format.
- **Parsers need tightening over time.** A permissive format accumulates ambiguity; a parser is an evolving contract too.
- **Tags are records, not labels.** An annotated tag carries its own identity, time, and message, which is why it can serve as a release record.

## Design lessons and boundaries

- **Notes and replace refs are not transferred by default in every workflow.** A reader who does not fetch them sees the original history; an audit process must fetch and verify the overlays separately.
- **Mailmap changes display, not object identity.** Do not use it where the requirement is a corrected record; rewrite the record or add an explicit correction record.
- **When not to use replace refs:** they are local by default and can hide a bad object from a reader; for a shared correction, use a new commit or an explicit errata record.
- **When not to parse trailers:** business-critical fields should not live in heuristically parsed message text; put them in a structured record.

## Related chapters

- [[ident-and-time-recording]] — the current author/committer and time model.
- [[tags-as-release-records]] — the current tag design.
- [[notes-and-replace]] — the current overlay mechanisms.
- [[trailers-structured-metadata]] — the current trailer parser.
- [[mailmap-identity-normalization]] — the current identity mapping.
