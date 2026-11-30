---
id: GIT-DIST-001
topic: DIST
checklist_row: 9
title: "Replica sync by set difference"
chapters: [transport-protocol, pattern-set-reconciliation-sync, bundles-offline-transport]
description: "Exchange heads, negotiate the missing set in growing batches with a give-up bound, let the sender pack only the difference, and offer a self-describing file for replicas that are never online together."
born: 2026-11-30
---

## The design question

Two replicas neither know the other's full state nor want to exchange an inventory. The link may be a stateful connection or a stateless request, and some replicas meet only through a file carried offline. How do replicas find the smallest set of records the other lacks, and how does the same model work without a live connection?

## Git's answer

The wire format is pkt-line: a four-hex-digit length prefix, with the impossible lengths `0000`, `0001`, and `0002` reserved as flush, delim, and response-end. Capabilities are advertised by the server and selected by the client, so a new feature is enabled per connection. Because history is a DAG, knowing that the other side has a head implies it has all that head's ancestors; the client sends `want`s and then reports `have`s in batches that start at 16 and double, more aggressively on stateless HTTP, staying one window ahead on a stateful link. If 256 haves pass with no new common commit, it gives up and sends `done`, accepting some extra objects as the price of a bounded negotiation. Which have to report next is a replaceable `fetch_negotiator`.

For replicas that are never online together, a bundle materializes the same result into a file: a version signature line, optional `@` capabilities, `-` prerequisite commits, and refs, followed by a pack. Before import, every prerequisite must exist and be connected to local history, so a failure leaves the local state unchanged. bundle-uri puts a precomputed bundle list on static storage; the client downloads from the CDN first and fills in only the newest increment through the online protocol, keyed by a monotonic `creationToken` remembered in configuration.

## Evidence

- `git@03b4152:pkt-line.c#L134-L162` — each packet starts with a four-hex-digit total length, so binary and text share one stream.
- `git@03b4152:fetch-pack.c#L272-L290` — the first have batch is 16 and then doubles, faster on stateless connections.
- `git@03b4152:fetch-pack.c#L598-L617` — after 256 haves with no progress the client gives up and sends `done`.
- `git@03b4152:fetch-negotiator.h#L20-L63` — the strategy for choosing the next have is a replaceable interface.
- `git@03b4152:bundle.c#L83-L157` — a bundle header carries capabilities, prerequisite commits, and refs, then the pack.
- `git@03b4152:bundle-uri.c#L540-L688` — bundles are sorted by creation token and only newer ones are downloaded.

## Cost

Negotiation approximates the minimal set rather than computing it exactly; a deep fork or many unrelated branches costs round trips or extra data. The v0 protocol advertises every ref on connect, so a repository with many refs sends megabytes on each fetch. Stateless HTTP must resend state every round. A bundle assumes a specific starting point, fails to import if the receiver's history differs, and the maker must know roughly what the receiver has. The creation token's monotonicity depends entirely on the maker. A bundle list needs an extra static store and a process that keeps making bundles, and a stale bundle leaves a large increment to fill in.

## When not to

- Both sides can compare a Merkle root or version vectors: drilling down is exact and simpler than have negotiation.
- The data has no causal structure, so "having X implies having X's ancestors" does not hold: negotiation loses its meaning.
- Only one or two new records appear per interaction and latency matters: negotiation round trips cost more than a direct push.
- Increments are tiny and frequent: precomputed bundles go stale immediately and direct online sync is simpler.

## Related genes

- [GIT-VER-001](GIT-VER-001-history-dag.md) — reachability is why a few head IDs replace a full inventory.
- [GIT-DIST-002](GIT-DIST-002-push-cas-over-network.md) — the receiver's final pointer update is a compare-and-swap across the network.
- [GIT-API-002](GIT-API-002-batch-machine-interface.md) — the same negotiation and transaction steps exposed to machine callers.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — bitmaps accelerate the set difference but are never the source of truth.
