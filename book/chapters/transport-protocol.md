---
id: transport-protocol
type: sync
topic: COMM
genes: [GIT-DIST-001, GIT-SEC-001]
label: "Transport protocol: pkt-line, capability negotiation, and have/want"
description: "A Git remote sync is two processes talking in length-prefixed frames (pkt-line): the server advertises refs and capabilities, the client reports what it has in batches of want/have, and once the two sides find common commits the server builds a pack on the fly and sends it back; in the push direction receive-pack isolates the objects first, then runs hooks, and only then updates refs."
---
When two Git repositories synchronize, the real question to answer is which objects the other side lacks. Since objects are content-addressed and history is a DAG (see [[object-model]], [[dag-and-merge]]), this question can be solved by exchanging a few commit IDs: the client says I want these (want) and I already have these (have), and the server computes the minimal object set from that and builds a pack on the spot to send back (see [[packfile-and-delta]]). The protocol layer consists of three things: a minimal length-prefixed frame format, pkt-line; a list of capabilities that evolves with the version; and a have negotiation that grows in batches, with a give-up condition. The push direction is handled by `receive-pack`, which receives the pack, validates it, runs hooks, and updates refs.

## The problem it solves

AOSA lists distributing content and history to collaborators as one of the three major needs of version control (V2-006-017), and explains that Git computes the commits and content to send during remote communication, building the pack on the spot according to the protocol the client requests (V2-006-067). The difficulty is that neither side knows the other's full state; the network may be a stateful long connection (SSH, git://) or a stateless HTTP request; and the protocol must let old and new clients and servers interoperate for over a decade.

Push adds a security problem: objects the server accepts must not be visible to other readers before they pass the checks, and ref updates must be rejectable by server-side policy.

## Code map

- Frame format: the 4-hex-digit length header in `pkt-line.c` ([`git@03b4152:pkt-line.c#L134-L162`](https://github.com/git/git/blob/03b4152/pkt-line.c#L134-L162)), the three special packets `0000`/`0001`/`0002` ([`git@03b4152:pkt-line.c#L93-L112`](https://github.com/git/git/blob/03b4152/pkt-line.c#L93-L112)), the maximum packet length 65520 ([`git@03b4152:pkt-line.h#L232-L235`](https://github.com/git/git/blob/03b4152/pkt-line.h#L232-L235)).
- Multiplexing: sideband distinguishes three channels by the first byte, data (1), progress (2), and error (3) ([`git@03b4152:sideband.c#L349-L418`](https://github.com/git/git/blob/03b4152/sideband.c#L349-L418)).
- Protocol v0/v1 server: `upload-pack.c` separates the capability list with a NUL after the first ref ([`git@03b4152:upload-pack.c#L1196-L1232`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1196-L1232)), and parses the capabilities the client requests ([`git@03b4152:upload-pack.c#L1088-L1095`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1088-L1095)).
- Protocol v2 server: the capability table in `serve.c`, each entry can carry three callbacks `advertise`, `command`, and `receive` ([`git@03b4152:serve.c#L110-L190`](https://github.com/git/git/blob/03b4152/serve.c#L110-L190)).
- Client negotiation: the batch size in `fetch-pack.c` ([`git@03b4152:fetch-pack.c#L272-L290`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L272-L290)), the `find_common` main loop ([`git@03b4152:fetch-pack.c#L516-L612`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L516-L612)), the give-up threshold `MAX_IN_VAIN` ([`git@03b4152:fetch-pack.c#L67-L67`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L67-L67)); the strategy for choosing the next have is a replaceable `struct fetch_negotiator` ([`git@03b4152:fetch-negotiator.h#L20-L63`](https://github.com/git/git/blob/03b4152/fetch-negotiator.h#L20-L63)), with three implementations: default, skipping, and noop.
- Push server: `builtin/receive-pack.c` receives the pack inside an object transaction ([`git@03b4152:builtin/receive-pack.c#L2587-L2597`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2587-L2597)), runs `pre-receive` first, and only after it passes migrates the objects into the real database ([`git@03b4152:builtin/receive-pack.c#L2081-L2108`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2081-L2108)).

## Key design decisions

### 1. pkt-line: a 4-hex-digit length prefix, plus three reserved values

**Approach**: Each packet starts with 4 hexadecimal characters giving the total length including those 4 characters, followed by the payload ([`git@03b4152:pkt-line.c#L134-L162`](https://github.com/git/git/blob/03b4152/pkt-line.c#L134-L162)). The total length cannot exceed 65520 bytes ([`git@03b4152:pkt-line.h#L232-L235`](https://github.com/git/git/blob/03b4152/pkt-line.h#L232-L235)). The length `0000` is flush (the end of a message), `0001` is delim (separates sections in v2), `0002` is response-end (marks the end of a response in v2 stateless mode), see [`git@03b4152:pkt-line.c#L93-L112`](https://github.com/git/git/blob/03b4152/pkt-line.c#L93-L112).

**Why**: A length prefix lets the receiver cut frames without scanning for a delimiter, so binary pack data and text commands can travel in the same stream. Using hexadecimal text rather than a binary integer makes it human-readable when capturing packets or running `GIT_TRACE_PACKET`. The few reserved small length values (a valid packet is at least 4 long) naturally become out-of-band control signals without taking payload space.

**Cost**: Each packet is at most about 64 KiB, so a large pack must be cut into many small packets and relies on sideband for another layer of encapsulation. The frame format has no checksum field, so integrity depends on the hash at the end of the pack and on the transport layer.

### 2. Capability list: the server advertises, the client picks, unknown ones are ignored

**Approach**: In v0/v1, the first ref the server sends is followed by a NUL, and after that space-separated capability names: `multi_ack thin-pack side-band side-band-64k ofs-delta shallow ...`, plus optional capabilities decided by configuration, and `object-format=` and `agent=` ([`git@03b4152:upload-pack.c#L1196-L1232`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1196-L1232)). An old client reads a C string and stops at the NUL, never seeing the capability list at all. The client reports the capabilities it chose in the first `want` line, and the server judges them one by one ([`git@03b4152:upload-pack.c#L1088-L1095`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1088-L1095)). v2 turns this mechanism into an explicit table: each capability can be advertisement only (such as `agent`), can be a command (such as `ls-refs`, `fetch`), or can take parameters, see [`git@03b4152:serve.c#L110-L190`](https://github.com/git/git/blob/03b4152/serve.c#L110-L190).

**Why**: The protocol must keep working when the two sides' versions differ. Capability negotiation lets each new feature be enabled on its own: a new server with an old client simply has the new feature unused. The NUL trick sneaks metadata in without breaking the v0 ref advertisement format.

**Cost**: The v0 capability list hangs after the first ref, so an empty repository with no refs must send a fake `capabilities^{}` ref ([`git@03b4152:upload-pack.c#L1390-L1394`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1390-L1394)). A bigger problem is that v0 advertises all refs as soon as it connects, so a repository with many refs sends several MB of ref list on every fetch. v2 solves this by having the client state its command first and then filter refs by prefix.

### 3. have negotiation: doubling batches, one window ahead, with a give-up condition

**Approach**: The client first sends all `want`s, then the negotiator produces local commits as `have`s one by one according to its strategy ([`git@03b4152:fetch-pack.c#L516-L520`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L516-L520)). haves are not sent one at a time waiting for a reply but accumulated into a batch before flushing: the first batch is 16, then on a stateful connection it doubles each time up to 32 and then adds 32 each time; on stateless HTTP it doubles up to 16384 and then multiplies by 1.1 each time ([`git@03b4152:fetch-pack.c#L272-L290`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L272-L290)). On a stateful connection the client, after sending the first batch, sends the second without waiting for an ACK, always staying one window ahead of the server ([`git@03b4152:fetch-pack.c#L537-L545`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L537-L545)). After a `continue`, if more than 256 haves have been sent in a row with no new common commit, it gives up the negotiation and sends `done` ([`git@03b4152:fetch-pack.c#L598-L617`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L598-L617)).

**Why**: Ideally the server recognizes a common commit in the first batch of haves and the negotiation ends in one round. Doubling batches is a compromise between history forked not long ago and history forked long ago: cheap for the former, logarithmic in round trips for the latter. Staying one window ahead hides network latency in the pipeline. The give-up threshold guarantees the negotiation has an upper bound; the worst case is sending some extra objects.

**Cost**: Negotiation can only approximate the minimal set, not compute it exactly; with a deep fork or many unrelated local branches, it either takes many round trips or gives up and sends extra data. The strategy for choosing haves is therefore made a replaceable negotiator interface ([`git@03b4152:fetch-negotiator.h#L20-L63`](https://github.com/git/git/blob/03b4152/fetch-negotiator.h#L20-L63)), and the `skipping` implementation sends ancestors in jumps to reduce rounds. Stateless HTTP must resend the existing state every round, which is one of the motivations for redesigning the fetch command in v2.

v2's `fetch` command makes each round an independent request-response: the server is a small state machine that first parses the parameters; if the request has only wants it sends the pack directly; if there are haves it replies with an `acknowledgments` section (an ACK list or NAK), and if it can already determine what to send (or the client has sent `done`) it immediately replies `ready` and sends the `packfile` in the same response, otherwise the round ends and it waits for the client to send the next request with the accumulated state ([`git@03b4152:upload-pack.c#L1651-L1672`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1651-L1672), [`git@03b4152:upload-pack.c#L1745-L1792`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1745-L1792)). Every round is a complete request, which naturally suits stateless HTTP.

### 4. Push: isolate first, then run hooks, and only then update refs

**Approach**: Before receiving the pack, `receive-pack` opens an object transaction ([`git@03b4152:builtin/receive-pack.c#L2587-L2597`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2587-L2597)), and new objects are written into a temporary quarantine directory. The `pre-receive` hook can see these objects through an environment variable when it runs ([`git@03b4152:builtin/receive-pack.c#L944-L945`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L944-L945)), but other readers cannot. When the hook rejects, all commands are marked `pre-receive hook declined` and returned; only after it passes is `odb_transaction_commit` executed to migrate the objects into the real database, and on failure it reports `unable to migrate objects to permanent storage` ([`git@03b4152:builtin/receive-pack.c#L2081-L2108`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2081-L2108)). A process inside the quarantine that tries to update a ref is rejected outright ([`git@03b4152:refs.c#L2702-L2706`](https://github.com/git/git/blob/03b4152/refs.c#L2702-L2706)).

**Boundary**: `pre-receive` is not the last gate. After the objects are already in the real object database, each ref still runs its `update` hook, server policy, and old-OID CAS, and any of them can reject ([`git@03b4152:builtin/receive-pack.c#L1592-L1656`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1592-L1656)). A late rejection therefore leaves unreachable objects behind (they are harmless and gc eventually removes them, but the "rejected push leaves no trace" claim holds only for a `pre-receive` rejection). Migration itself is per file, not one atomic rename of the whole set. The fetch direction has no quarantine: downloaded objects are checked by the normal object-reading path and `check_connected`, but they are not hidden from readers the way a push quarantine is ([`git@03b4152:connected.c#L70-L120`](https://github.com/git/git/blob/03b4152/connected.c#L70-L120)).

**Why**: A rejected push should leave no visible trace on the server, or it would take up space and might even be accidentally referenced by another ref. By putting both objects visible and ref update after the hooks, the policy check becomes a real gate (hook details in [[hooks]]).

**Cost**: The quarantine must be migrated as a whole, so a large push incurs extra I/O. The hooks run in the quarantined environment, so a hook that tries to change refs (for example creating a tag automatically in `pre-receive`) fails and must move to `post-receive`.

## Reusable conclusions

- **The minimum usable framing for a custom binary protocol**: a fixed-length text length header, with a few impossible length values reserved as control packets. It is debugging-friendly, and the implementation takes only a few dozen lines.
- **Evolve the version through capability negotiation**: the server lists capabilities, the client picks them, and unknown capabilities are ignored. A new feature can be launched and rolled back on its own.
- **Negotiate set differences with doubling batches plus a give-up threshold**: it applies to any scenario that synchronizes the state of two sides but does not want to send the full list (backup increments, cache synchronization).
- **External writes go into a quarantine first**, and the objects become visible only after the admission hook passes. That gate covers object admission, not the ref decision: per-ref policy and CAS run after migration and can still reject, leaving unreachable objects; a design that needs the whole request to be all-or-nothing must commit objects and pointers together, and must give fetch the same isolation if it wants that guarantee in both directions.

**When not to copy this**:

- When both sides' state can be represented as a Merkle tree or version vectors, comparing root hashes directly and drilling down level by level is usually simpler than have negotiation and gives an exact result. Git's negotiation is tailored to the constraint that history is a DAG and one can only start from commits.
- For latency-sensitive RPC scenarios with small messages, pkt-line plus sideband's multiple layers of encapsulation are too heavy, and a mature RPC framework is more suitable.
- The v0-style advertise all refs on connect is not advisable in a system where the number of refs grows without bound; design for on-demand queries from the start.

**For ledger systems**: receive into a quarantine first, migrate into the real database only after validation can be used as is for a posting interface; it guarantees that every record in the database has passed the admission check. Three things must be added: a rejected request leaves no trace here, whereas audit usually needs to know who tried to submit what, so record it actively at the admission step (see [[auditability-checklist]]); set upper limits on the volume the peer can send and the computation it can trigger, and fail the whole batch rather than skipping when a limit is exceeded (see [[resource-limits-untrusted-input]]); and write requests must carry the expected previous state, with no form of overwrite provided (see [[push-concurrency-control]]).

## Comparison with AOSA

- V2-006-028, V2-006-029: AOSA summarizes three distribution models, and Git belongs to the distributed one. This chapter is the wire-level implementation of distributed distribution.
- V2-006-032, V2-006-033, V2-006-034: AOSA describes local commits, explicit push, and public repositories visible only after validation. These correspond to receive-pack's order of isolation, hooks, and object migration.
- V2-006-067: AOSA sums it up in one sentence: compute what needs to be sent and build the pack on the spot. The source expands it into want/have negotiation plus pack-objects.
- When AOSA was written only the v0/v1 protocol existed; v2 (the command-style capability table in `serve.c`) is an evolution after the book.

## Related chapters

- [[git-inspired-architecture]]: the overview of architectural patterns distilled from this chapter; the corresponding pattern chapter is [[pattern-set-reconciliation-sync]].
- [[packfile-and-delta]]: what travels on the wire is the pack.
- [[dag-and-merge]]: the reachability computation that negotiation depends on.
- [[hooks]]: when `pre-receive`, `update`, and `post-receive` are called.
- [[repository-layout]]: how shallow and partial clone change negotiation.
- [[bundles-offline-transport]]: offline and static distribution that does not use online negotiation.
- [[remote-helpers]]: bridging to external systems outside the protocol.
- [[push-concurrency-control]]: how push prevents concurrent overwrites (fast-forward rules, leased force, atomic push).
- [[resource-limits-untrusted-input]]: receive size limits, keep-alive, and timeouts.
- [[patch-interchange-format]]: the other path, sending changes as text without the protocol.
