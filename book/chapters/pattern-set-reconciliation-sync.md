---
id: pattern-set-reconciliation-sync
type: pattern
topic: ARCH
genes: [GIT-DIST-001]
label: "Pattern: Replica Sync by Set-Difference Negotiation"
description: "Replicas do not compare timestamps or exchange full inventories; they swap a few head IDs and report \"what I have\" in batches that double, find their common ancestors, and let the sender pack the differences on the spot; the receiver quarantines first, then validates, then migrates, and finally CASes the pointer. The frame format is minimal, and capabilities are negotiated item by item."
---
This is the L4 layer of [[git-inspired-architecture]]. Content addressing (L0) plus causal history (L1) brings a powerful property: **knowing that the other side has a record tells you it has all of that record's ancestors**. So sync does not need to compare every record; it only needs to exchange a few head IDs to find "the most recent record both sides have", and the difference is the part reachable from our head but not from the common records. Git's wire protocol is the industrial implementation of this pattern; see [[transport-protocol]].

## The problem it solves

- Neither side knows the other's complete state; how do you find the difference with the fewest round trips?
- The network may be a long-lived connection or a stateless HTTP request; how does one protocol fit both?
- How does the sender pack the difference efficiently?
- How does the receiver ensure that data failing validation does not pollute local state?
- How do old and new versions of the protocol interoperate for over a decade?

## Code map: how Git does it

| Design point | Git's implementation |
|---|---|
| Frame format | A 4-digit hex length prefix ([`git@03b4152:pkt-line.c#L134-L162`](https://github.com/git/git/blob/03b4152/pkt-line.c#L134-L162)), with `0000`/`0001`/`0002` reserved as control packets ([`git@03b4152:pkt-line.c#L93-L112`](https://github.com/git/git/blob/03b4152/pkt-line.c#L93-L112)) |
| Multiplexing | sideband 1/2/3 are data, progress, and error respectively ([`git@03b4152:sideband.c#L349-L418`](https://github.com/git/git/blob/03b4152/sideband.c#L349-L418)) |
| Capability negotiation | v0 appends the capability list after a NUL behind the first ref ([`git@03b4152:upload-pack.c#L1196-L1232`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1196-L1232)); v2 is a command-style capability table ([`git@03b4152:serve.c#L110-L190`](https://github.com/git/git/blob/03b4152/serve.c#L110-L190)) |
| Batched haves | The first batch is 16, then doubles; on stateless connections the doubling is more aggressive ([`git@03b4152:fetch-pack.c#L272-L290`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L272-L290)) |
| Pipelining | Stay one window ahead on a stateful connection without waiting for an ACK ([`git@03b4152:fetch-pack.c#L537-L545`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L537-L545)) |
| Give-up condition | After 256 consecutive haves with no new progress, send `done` ([`git@03b4152:fetch-pack.c#L598-L617`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L598-L617)) |
| Replaceable strategy | `struct fetch_negotiator` ([`git@03b4152:fetch-negotiator.h#L20-L63`](https://github.com/git/git/blob/03b4152/fetch-negotiator.h#L20-L63)) |
| Packing the difference | Generate a pack on the spot (see [[packfile-and-delta]]); bitmaps accelerate set operations ([`git@03b4152:pack-bitmap.c#L38-L46`](https://github.com/git/git/blob/03b4152/pack-bitmap.c#L38-L46)) |
| Receiver quarantine | Object transaction, `pre-receive`, migration, ref update ([`git@03b4152:builtin/receive-pack.c#L2587-L2597`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2587-L2597), [`git@03b4152:builtin/receive-pack.c#L2081-L2108`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2081-L2108)) |

## Key design decisions

### 1. Use "heads + reachability" instead of "comparing record by record"

Because history is an immutable DAG (directed acyclic graph), "the other side has X" implies "the other side has all of X's ancestors". The client first lists the heads it wants, then reports the commits it already has in the order given by the negotiator ([`git@03b4152:fetch-pack.c#L516-L520`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L516-L520)). Once the server recognizes a common commit, it can compute the set of objects that need to be sent. The whole process transfers a few IDs rather than an object inventory.

### 2. Batch doubling + staying a window ahead + a give-up threshold

Haves are not one-question-one-answer; they are sent in batches: the first batch is 16, then doubles ([`git@03b4152:fetch-pack.c#L272-L290`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L272-L290)); on a stateful connection the client always stays one batch ahead of the server, hiding latency in the pipeline ([`git@03b4152:fetch-pack.c#L537-L545`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L537-L545)); if, after receiving `continue`, it sends more than 256 haves in a row with no progress, it abandons negotiation and accepts sending some extra data ([`git@03b4152:fetch-pack.c#L598-L617`](https://github.com/git/git/blob/03b4152/fetch-pack.c#L598-L617)). Together these guarantee: a nearby fork finishes in one round, a distant fork takes a logarithmic number of round trips, and the worst case has an upper bound.

### 3. The negotiation strategy is replaceable

"Which have to report next" is a policy question: in reverse time order, skipping, or not negotiating at all. Git abstracts it into a negotiator interface ([`git@03b4152:fetch-negotiator.h#L20-L63`](https://github.com/git/git/blob/03b4152/fetch-negotiator.h#L20-L63)), with three implementations: default, skipping, and noop. The protocol stays the same, and the strategy can be tuned to the repository's shape.

### 4. A minimal frame format, with control signals as reserved lengths

The length prefix lets binary data and text commands share one stream; hexadecimal text makes packet captures readable; lengths 0, 1, and 2 cannot be legal data packets, so they are exactly right for flush, delim, and response-end ([`git@03b4152:pkt-line.c#L93-L112`](https://github.com/git/git/blob/03b4152/pkt-line.c#L93-L112)). Errors and progress travel separately from data through sideband ([`git@03b4152:sideband.c#L349-L418`](https://github.com/git/git/blob/03b4152/sideband.c#L349-L418)), so the server can report progress while packing.

### 5. Receiver side: quarantine → validate → migrate → CAS

Objects received from a push are first written into a quarantine area; the `pre-receive` hook can see them, but other readers cannot; if the hook refuses, everything is discarded; only after passing are they migrated into the main repository, and only then are refs CAS-updated one by one ([`git@03b4152:builtin/receive-pack.c#L2081-L2108`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2081-L2108)). Any ref update inside the quarantine is refused ([`git@03b4152:refs.c#L2702-L2706`](https://github.com/git/git/blob/03b4152/refs.c#L2702-L2706)). This gives external data a clear admission gate, but it is not a single all-or-nothing commit point: after objects are migrated, each ref still runs its `update` hook, server policy, and CAS, so a late rejection can leave unreferenced objects behind; the migration itself moves files one at a time, and fetch has no quarantine at all ([`git@03b4152:builtin/receive-pack.c#L1592-L1656`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1592-L1656), [`git@03b4152:Documentation/config/transfer.adoc#L39-L60`](https://github.com/git/git/blob/03b4152/Documentation/config/transfer.adoc#L39-L60)).

## Implementation recipe

The sync flow has three stages: negotiate to find the common point, the sender packs the difference, the receiver quarantines and ingests. Below is transport-independent pseudocode (not Git source):

```
# puller
send(wants = remote_heads_i_need)
batch = 16
for haves in negotiator.batches(start=batch, grow=double, cap=...):
    send(haves); flush()
    acks = recv_nonblocking()                # stay one batch ahead
    if acks.ready: break
    if no_progress_count > MAX_IN_VAIN: break
send("done")
pack = recv_pack()
with quarantine() as q:
    q.ingest(pack); validate(q)              # canonicalization, integrity, policy
    q.commit()                               # migrate objects (per-file, not a multi-ref snapshot)
cas_update(pointers, expected_old, new)      # separate step; per-ref, may publish a subset
```

The sender's "difference" = the set of objects reachable from the wants but not from the common commits, computable by traversal or bitmap and then packed into one stream.

## Tests and checks you must write

1. **Minimality test**: under various fork shapes, measure the ratio of objects actually transferred to the theoretical difference, as a regression metric.
2. **Round-trip test**: the number of negotiation rounds when linearly behind by 1, 100, and 10000 commits should grow logarithmically with distance.
3. **Interruption-recovery test**: disconnect at any moment during negotiation, transfer, or ingestion; the receiver's state is unchanged, and a retry succeeds.
4. **Malicious-data test**: send a pack with non-canonical encoding, a hash mismatch, or a ref to a missing object; the receiver must refuse and leave no trace.
5. **Version-interop matrix**: run every pairing of new/old client and new/old server to verify the capability-negotiation degradation path.

## Reusable conclusions

- Suitable for: incremental sync for offline-first applications, data upload from edge nodes to the center, multi-replica configuration distribution, incremental transfer in backup systems.
- Sync = exchange heads + batched negotiation + sender packs + receiver quarantines and ingests.
- Keep frames simple, keep control signals out of band, and negotiate capabilities item by item.

**When not to copy this**:

- When the data has no causal structure (no property that "having X means having X's ancestors"), have negotiation loses its meaning; use layer-by-layer comparison of a Merkle tree or version vectors instead.
- In scenarios with high real-time requirements where only one or two new records appear each time (chat messages, telemetry), negotiation round trips cost more than the data itself; direct push is more suitable.
- In a system where the number of refs (heads) grows without bound, do not adopt the v0-style design of "advertise all heads on connect"; design it as prefix-based or on-demand queries from the start.

**For ledger systems**: "exchange each side's heads first, then transfer only what the other side lacks" suits sync and reconciliation between ledger replicas: if two replicas have the same head hash, all history is proven identical without comparing record by record (see [[pattern-content-addressed-store]]). The receiver's four steps — "quarantine, validate, migrate, compare-and-swap" — can be copied directly as the posting flow. What must change: ledger replicas usually may not write independently and then merge; writes should go through a single orderer (see [[pattern-causal-history-dag]]); every sync batch needs a size cap, and on failure the whole batch rolls back (see [[resource-limits-untrusted-input]]).

## Comparison with AOSA

- V2-006-032, V2-006-033, V2-006-034: AOSA describes local commits, explicit push, and visibility only after a public repository verifies them, and admits that under Git's model "there are more moving parts". This chapter expands the validation process into four steps: quarantine, validate, migrate, CAS.
- V2-006-067: AOSA summarizes in one sentence "compute the commits and content that need to be sent, and generate the pack on the spot". This chapter adds "how to compute": heads plus reachability plus batched negotiation.

## Related chapters

- [[git-inspired-architecture]]: where the L4 layer sits in the whole.
- [[transport-protocol]]: the details and costs of the Git protocol.
- [[pattern-causal-history-dag]]: why reachability can replace record-by-record comparison.
- [[pattern-derived-indexes]]: how bitmaps speed up difference computation.
- [[pattern-format-as-contract]]: capability negotiation and format evolution.
- [[push-concurrency-control]]: the full rules of the receiver's last compare-and-swap step.

## See also in other codebases

- [Kubernetes: Declarative Reconciliation](https://k8s.memify.wiki/#/wiki/declarative-reconciliation) — a Kubernetes controller compares observed against desired state instead of replaying events; Git's sync is the same set-difference move applied to a record graph rather than to declared resources.
- [Kubernetes: Pattern: Level-Triggered Reconciliation](https://k8s.memify.wiki/#/wiki/pattern-level-triggered-reconciliation) — level-triggered convergence tolerates lost and duplicated events, the same reason Git's want/have negotiation works over a lossy, stateless transport.

