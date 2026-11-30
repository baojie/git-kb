---
id: GIT-SEC-005
topic: SEC
checklist_row: 23
title: "Multitenant storage boundary"
chapters: [ref-namespaces-multitenancy]
description: "A ref namespace isolates pointers, not data: sharing one content-addressed object database saves space but cannot provide read isolation, because negotiation and delta transfer can be used to extract another tenant's objects."
born: 2026-11-30
---

## The design question

Many tenants store mostly identical content, so one shared content-addressed object database looks like free deduplication. Each tenant needs its own branches, tags, and HEAD, which ref prefixes can provide. But does isolating the pointers isolate the data, or does the shared store itself become a leak channel through which one tenant can probe or reconstruct another's records? The question is where the trust boundary must be physical rather than logical.

## Git's answer

`GIT_NAMESPACE=foo/bar` rewrites every ref under `refs/namespaces/foo/refs/namespaces/bar/`, validates the expanded name, and can be stripped again; nesting composes so that cloning `foo/bar` equals cloning `foo` and then `bar`. `upload-pack` and `receive-pack` present only the refs of their own namespace, while the object database is shared and gc sees refs from all namespaces. Hidden refs are prefix rules in `transfer.hideRefs`, `uploadpack.hideRefs`, and `receive.hideRefs`, scanned from the end with the last match winning, `!` for negation and `^` for a match against the full namespaced name; they are excluded at advertisement and at push, and updates against them are rejected. By default a client may request only an advertised ref tip, anything else getting "not our ref", with explicit opt-in tiers for any ref tip, objects reachable from a ref, or any object.

The decisive part is an explicit admission. The transfer documentation states that the protocol is not designed to stop one side from stealing data it was not meant to share, and that server-side namespaces are ineffective for read access control: read access to a namespace should be granted only to clients you would let read the whole repository. It names the attacks. An attacker creates a ref pointing at a target object inside a namespace it can write, fetches it, and the server, believing the attacker already has it, sends it; or the attacker falsely claims to have object X, inducing the server to send Y as a delta against X, and the delta leaks the parts of X that resemble Y.

## Evidence

- `git@03b4152:environment.c#L171-L215` — a namespace expands into nested `refs/namespaces/...` prefixes and is revalidated as a ref name.
- `git@03b4152:Documentation/gitnamespaces.adoc#L15-L51` — each namespace has its own refs and HEAD but shares the object database.
- `git@03b4152:refs.c#L1696-L1746` — hidden-ref rules are prefix matches with last-match-wins and negation.
- `git@03b4152:upload-pack.c#L52-L60` — the server defines three explicit tiers of what an unadvertised request may reach.
- `git@03b4152:upload-pack.c#L644-L647` — by default an unadvertised want is rejected with "not our ref".
- `git@03b4152:Documentation/transfer-data-leaks.adoc#L1-L30` — the documentation states namespaces cannot provide read access control and lists the leak techniques.

## Cost

All tenants share one object database, so one tenant's volume affects everyone's packing and maintenance. Per-tenant deletion becomes a global proof that no other namespace references the objects, followed by gc. Hiding a ref affects advertisement and updates, not whether the object exists, so a leaked ID remains a target. Even the most conservative request policy cannot stop the have and delta attacks, because the protocol and delta compression both assume that shared objects may be referenced as bases. Tenants that genuinely need read isolation must pay for duplicated storage.

## When not to

- Mutually untrusted tenants, such as different customers' ledgers or different companies' code: do not share one object database, even with namespaces and hidden refs.
- Per-tenant compliant deletion is required: a shared database turns "delete this tenant" into a costly and risky reachability proof followed by gc.
- A large number of forks inside one trust domain: this is the case namespaces were built for; deduplication is worth it there.

## Related genes

- [GIT-DIST-001](GIT-DIST-001-replica-set-difference-sync.md) — the have and want negotiation whose assumptions enable the leak.
- [GIT-STOR-001](GIT-STOR-001-deletion-and-gc.md) — why shared reachability makes per-tenant deletion expensive.
- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — the pointer layer that namespaces partition while content stays shared.
