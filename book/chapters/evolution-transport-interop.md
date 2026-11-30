---
id: evolution-transport-interop
type: practice
topic: COMM
genes: ["GIT-DIST-001", "GIT-DIST-002", "GIT-COMM-001", "GIT-API-001", "GIT-API-002", "GIT-PERF-001", "GIT-SEC-004"]
label: "Evolution of transport, protocol, bundles, and interop"
description: "Fetch and push began as receive-pack and upload-pack in 2005, gained a transport abstraction and bundles in 2007, remote helpers and smart HTTP in 2009, partial clone in 2017, protocol v2 in 2018 (default 2020), promisor remotes in 2019, and bundle-uri in 2022. The evolution shows protocol change by capability negotiation and a new transport feature that changed a core invariant."
---
Transport is how Git moves objects and refs between repositories. It is the largest part by author count because it includes fetch, push, clone, bundles, submodules, fast-import, archive, and remote helpers. The current protocol is version 2 by default; the history explains how v0 stayed alive, how v2 was introduced, and how partial clone changed the assumption that every object is local.

## The problem this part solves

Two repositories may have different subsets of history. A fetch must agree on what the receiver has and what the sender should send, efficiently and without trusting either side blindly. A push must update refs atomically and reject non-fast-forward updates by default. The protocol must evolve without breaking old clients, and it must support new modes (partial clone, bundles, CDN distribution) without redesigning the wire format each time.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-06-29 | [git@575f49745](https://github.com/git/git/commit/575f49745) | `git-receive-pack`: push gets a server-side protocol. |
| 2005-07-04 | [git@def88e9af](https://github.com/git/git/commit/def88e9af) | `git-fetch-pack` / upload-pack: fetch gets its own negotiation. |
| 2007-09-10 | [git@9b288516e](https://github.com/git/git/commit/9b288516e) | Transport library: push and fetch share a transport abstraction. |
| 2007-09-10 | [git@30415d50c](https://github.com/git/git/commit/30415d50c) | Bundle format: a pack plus refs in one file. |
| 2009-09-13 | [git@cd03eebbf](https://github.com/git/git/commit/cd03eebbf) | Remote helpers: foreign VCSes plug into the transport layer. |
| 2009-11-20 | [git@905bf7742](https://github.com/git/git/commit/905bf7742) | Smart HTTP: the protocol runs over HTTP without a dumb-file fallback. |
| 2017-11-21 | [git@25ec7bcac](https://github.com/git/git/commit/25ec7bcac) | List-objects filters: fetch can ask for a subset of objects. |
| 2017-12-14 | [git@637fc4467](https://github.com/git/git/commit/637fc4467) | Partial-clone design doc. |
| 2018-03-15 | [git@ed10cb952](https://github.com/git/git/commit/ed10cb952) | Protocol v2 (`git-serve`): command multiplexing and `ls-refs`. |
| 2019-06-25 | [git@48de31581](https://github.com/git/git/commit/48de31581) | Multiple promisor remotes: lazy object fetch becomes configurable. |
| 2019-12-23 | [git@684ceae32](https://github.com/git/git/commit/684ceae32) | Protocol v2 becomes the default for fetch. |
| 2022-08-09 | [git@53a50892b](https://github.com/git/git/commit/53a50892b) | Bundle-URI: a clone can bootstrap from pre-seeded bundles. |
| 2022-12-22 | [git@8b8d9a2298](https://github.com/git/git/commit/8b8d9a2298) | Bundle-URI over protocol v2. |
| 2025-02-18 | [git@d460267613](https://github.com/git/git/commit/d460267613) | `promisor-remote` capability in protocol v2. |

## Turning points

### Receive-pack, upload-pack, and the transport abstraction (2005–2007)

Push and fetch get separate server-side programs in 2005. The transport library (2007) unifies them behind an abstraction, so a new URL scheme or a new protocol can be added without rewriting every command. Bundles (2007) make a pack plus refs into a file, which turns synchronization into something that can be copied offline.

### Remote helpers and smart HTTP (2009)

Remote helpers let a foreign version-control system act as a remote by speaking a line protocol to a helper process. Smart HTTP runs the Git protocol over HTTP, so a server can support fetch and push without exposing a dumb file tree. Both are interop moves: Git's own protocol stays the same, but the transport can terminate in another system or in a web server.

### Partial clone (2017–2019)

List-objects filters let a fetch ask for a subset of objects (for example, blobs above a size, or blobs not needed for the current checkout). The partial-clone design document describes the consequences: the repository no longer contains every object, so a missing object must be fetched from a promisor remote on demand. Promisor remotes (2019) make the lazy fetch configurable, including multiple promisors. This is the clearest case of a transport feature changing a core invariant: "all objects are local" becomes "objects may be missing, and a read may trigger a network fetch".

### Protocol v2 (2018–2020)

Protocol v2 replaces the single `upload-pack` conversation with a command-oriented protocol: the client sends a command such as `ls-refs` or `fetch`, and the server replies with a capability advertisement and a response. The old v0 protocol remains supported. The default switches in 2020, after two years of dual support. The design lesson is capability negotiation: new behavior is advertised, not assumed by version number.

### Bundle-URI and promisor capability (2022–2025)

Bundle-URI lets a clone bootstrap from pre-seeded bundles, which is useful for large repositories and CDN distribution. It is added to protocol v2 as a server-side skeleton in 2022 and becomes a client capability later. The promisor-remote capability (2025) lets a v2 server tell the client which promisor remotes it can use. Both extend the protocol without breaking v0 or earlier v2 clients.

## What the evolution teaches

- **Evolve protocols by capability negotiation, not by breaking the version.** v0 stayed readable while capabilities and then v2 added behavior; v2 became default only after years of dual support.
- **A new transport feature can change a core invariant.** Partial clone breaks "all objects are local"; promisor remotes turn object access into a network operation.
- **Interop is a first-class design goal.** fast-import, remote helpers, bundles, and archive exist so Git can exchange data with systems that do not speak its protocol.
- **Bootstrap paths matter.** Bundle-URI exists because a full clone over a slow link is a different problem from an incremental fetch.
- **The transport layer is where old and new clients meet.** Every change has to answer "what does an old client do?" before it can be deployed.

## Design lessons and boundaries

- **Do not assume a partial clone is a normal repository.** Commands that walk all objects, check connectivity, or repack must know about promisors; otherwise they fail or fetch unexpectedly.
- **Keep the old protocol alive longer than you think.** A protocol v2-only client loses access to old servers that speak only v0.
- **When not to use partial clone:** a repository that fits on every client and has no slow-link problem does not need the extra promisor configuration and failure modes.
- **When not to add a new protocol version:** if the change can be expressed as a capability, add a capability; a version bump multiplies the compatibility matrix.

## Related chapters

- [[transport-protocol]] — the current pkt-line, capability, and have/want protocol.
- [[push-concurrency-control]] — the compare-and-swap semantics of push.
- [[partial-clone-promisor]] — the current partial-clone and promisor design.
- [[bundles-offline-transport]] — bundle and bundle-uri.
- [[pattern-set-reconciliation-sync]] — the reusable synchronization pattern.
