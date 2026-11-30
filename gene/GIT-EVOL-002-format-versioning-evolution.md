---
id: GIT-EVOL-002
topic: EVOL
checklist_row: 12
title: "Format versioning and evolution"
chapters: [pattern-format-as-contract, evolution-and-deprecation, repository-layout]
description: "Version the on-disk format with named extensions that old readers refuse, negotiate capabilities on the wire, grade the interface by stability, and register breaking changes long before they take effect."
born: 2026-11-30
---

## The design question

A ledger outlives the software that implements it, so today's bytes will be read by programs that do not yet exist, and today's programs will meet data from later versions. New fields, new algorithms, and new storage layouts must land without corrupting an old reader, yet some defaults and interfaces must eventually break. How does the format evolve while both old data and old readers remain in circulation?

## Git's answer

The on-disk format carries a version and named extensions. From repository format version 1, any unrecognized name under `extensions.*` makes Git refuse to open the repository, which is the safe failure: an old program stops instead of reading according to its own understanding. The object hash (`extensions.objectFormat`) and the ref storage (`extensions.refStorage`) are both introduced this way. Object type numbers leave slot 5 free because those numbers are part of the pack format. The wire protocol negotiates: capabilities are advertised and selected, with a v2 server erroring when the client requests something it did not advertise.

Stability is promised only where it is needed. Plumbing input, output, options, and semantics are much more stable than porcelain, and a porcelain command can offer a machine-readable mode whose output is promised across versions. The format, not the implementation, is the real interface, so an independent implementation can be written against it. For changes that must break, `Documentation/BreakingChanges.adoc` registers each one, including items decided not to deprecate; the implementation sits behind `WITH_BREAKING_CHANGES` and runs in CI; a command slated for removal refuses to run unless the user passes `--i-still-use-this`, which measures real usage; and `feature.experimental` and `feature.manyFiles` package future defaults for early adopters.

## Evidence

- `git@03b4152:setup.c#L888-L925` — an unrecognized extension under format version 1 makes Git refuse to open the repository.
- `git@03b4152:setup.c#L660-L710` — object hash and ref storage are introduced as named repository extensions.
- `git@03b4152:object.h#L95-L110` — object type numbers are part of the pack format, with slot 5 left for extension.
- `git@03b4152:serve.c#L310-L315` — requesting a capability the server did not advertise is an error.
- `git@03b4152:Documentation/BreakingChanges.adoc#L1-L60` — the register of breaking changes, including the ones decided not to do.
- `git@03b4152:usage.c#L381-L406` — a command slated for removal refuses to run unless `--i-still-use-this` is given.

## Cost

Fail-safe refusal makes adoption depend on the whole ecosystem catching up: a repository with a new extension cannot be opened by old versions or by other implementations that have not implemented it. A v3 bundle or a new format is entirely unreadable even when an old reader would only need to ignore one field. Keeping two behavior sets behind a compile-time switch doubles CI time and scatters conditionals through the code. Warnings before a default change appear in many terminals for a long time and must be maintained under both behaviors. The contents of a feature group drift from version to version, so "experimental is on" means different things in different releases.

## When not to

- A short-lived internal service where every caller upgrades with the service: one version number is enough, and capability negotiation is overhead.
- An early prototype still exploring its format: freezing a stable interface too early locks in the design; mark everything unstable first.
- Purely presentational fields or UI hints: design them to be ignorable rather than making old readers refuse the file.
- A security fix: it should not wait for a major-version boundary, which the breaking-change policy itself treats as an exception.

## Related genes

- [GIT-EVOL-001](GIT-EVOL-001-swappable-hash-algorithm.md) — the largest format change, carried out with the same refuse-what-you-do-not-know rule.
- [GIT-EVOL-003](GIT-EVOL-003-gradual-representation-change.md) — changing a representation without breaking old readers.
- [GIT-API-001](GIT-API-001-stable-interface-format-and-protocol.md) — which interface is promised stable, and to whom.
- [GIT-CFG-001](GIT-CFG-001-configured-defaults-delivery.md) — delivering future defaults through configuration groups.
