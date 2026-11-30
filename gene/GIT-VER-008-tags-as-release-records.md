---
id: GIT-VER-008
topic: VER
checklist_row: 47
title: "Tags as release records"
chapters: [tags-as-release-records]
description: "Make setting a version an independent immutable record that carries its own responsible person, time, message, and signature with the name inside it, apply no-move update rules by namespace at creation, fetch, and push, correct a published name by voiding it for a new one, and propagate names by relevance."
born: 2026-11-30
---

## The design question

Every system with history needs to pin a moment: a release, a close of books, a rollout batch. Unlike the current state, a published name must keep meaning the same content for everyone, and it must record who declared it, when, why, and be signable. A bare pointer records none of that, and stuffing it into the tagged record makes that record's author foresee the release. The design question is how to give a moment a name that no longer moves and a record that travels with it.

## Git's answer

An annotated tag is a separate immutable object whose body is the tagged object's ID, its type, the tag name, the tagger identity and time, a message, and an optional signature. The ref points to this tag object rather than directly to a commit, so the same commit can be tagged several times by different people for different purposes, and because the tag name is written inside the object the signature covers the name. A lightweight tag is only a pointer, kept for private bookmarks; tooling that produces a readable version accepts only annotated tags by default.

The update rules are where a tag differs from a branch: at creation an existing name is refused without force, at fetch a remote tag pointing elsewhere is refused as would-clobber, and at push an existing name in the tag namespace is refused as already-exists without any fast-forward check. The rule applies by namespace, not object type, so lightweight tags are protected too. A wrongly made published tag should be voided and replaced by a new name rather than silently changed, because a silent change leaves some people holding the old content and some the new with no signal. Fetch auto-follows only tags whose target is already local or arriving in this fetch, and the tagged object may be any type with a warning when it is another tag.

## Evidence

- `git@03b4152:tag.c#L130-L204` — the tag object body: object ID, type, name, tagger and time, message, optional signature.
- `git@03b4152:builtin/tag.c#L660-L667` — creation refuses to replace an existing tag without force.
- `git@03b4152:builtin/fetch.c#L999-L1025` — fetch refuses to clobber an existing tag that points elsewhere.
- `git@03b4152:remote.c#L1752-L1761` — push refuses an existing name in the tag namespace as already exists.
- `git@03b4152:builtin/fetch.c#L344-L453` — auto-follow brings only tags whose target is local or obtained by this fetch.
- `git@03b4152:builtin/describe.c#L210-L229` — readable version naming considers annotated tags only by default.
- `git@03b4152:Documentation/git-tag.adoc#L266-L328` — changing a published tag is explained as a security problem, and a new name is recommended.

## Cost

There is one more layer of indirection, so consumers must dereference a tag chain to reach the commit, and the tag name inside the object can differ from the ref name and needs validation. Lightweight and annotated tags look the same at the ref level and are easily confused; pushing a lightweight tag as a release carries no provenance. All three stages keep a force option, so no-move is a default rather than a guarantee; true immovability needs server-side policy. The tag namespace is not isolated by source, so two same-named tags from different upstreams collide. Consumers must handle any tagged type and any depth of nesting.

## When not to

- A ledger closing point: do not keep a force-overwrite option; the server should enforce that once created it is neither updatable nor deletable, and log the creation itself in the audit trail.
- Several upstreams each with their own version numbering: a shared tag namespace will conflict; prefix tags by source or store them separately.
- A floating alias such as "latest stable": that is a branch, not a tag; making it a movable tag breaks everyone's expectation.

## Related genes

- [GIT-VER-003](GIT-VER-003-notes-and-errata.md) — correcting by voiding and re-issuing rather than editing, the same principle applied to tags.
- [GIT-SEC-003](GIT-SEC-003-signatures-and-trust.md) — the signature that makes a tag object verifiable.
- [GIT-DIST-002](GIT-DIST-002-push-cas-over-network.md) — the push-side rules that keep a tag from moving.
- [GIT-DATA-004](GIT-DATA-004-reproducible-export.md) — the reproducible export a release package is generated from.
