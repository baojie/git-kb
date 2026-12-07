---
id: GIT-DIST-002
topic: DIST
checklist_row: 43
title: "Compare-and-swap across the network"
chapters: [push-concurrency-control]
description: "Guard a shared pointer written over the network with a default that only fast-forwards, a request that carries the old value the client believes, a server-side ref transaction that compares and swaps it, a conditional rather than unconditional force, a negotiated atomic mode, server policy the client cannot override, and a reason per rejected ref."
born: 2026-11-30
---

## The design question

When the writer and the shared pointer are separated by the network, with minutes or days between the client's last read and the server's write, how do you decide whether a write trampled someone else's work? The client's knowledge is stale, so its check cannot be authoritative. Unconditional force lets a legitimate rewrite destroy commits just pushed by someone else. The design question is how to extend optimistic concurrency control to an interface with no session and no distributed lock.

## Git's answer

The default rule needs only a property verifiable from the data: a branch update is allowed only if the new value is a descendant of the old one, so no published commit is dropped, and tags are not allowed even a fast-forward. The client applies this rule to each ref using the remote state it has seen and does not send updates bound to fail, but the server decides: every update command carries the old value, the new value, and the ref name, and the server hands old and new to a ref transaction that compares the current value under a lock and fails on mismatch. That CAS detects a different value at commit time; it cannot see an intermediate `A → B → A`, so detecting every transition needs a monotonic version or transaction sequence.

An unconditional force is replaced by a leased force whose expected old value is the remote state the user last saw; a further check requires that the tracking tip ever appeared in the local branch's reflog, closing the hole left by background fetches that renew the remote-tracking value. The lease is a client-side guard, not an invariant against an explicit `--force` or `+` refspec: those set the force switch before the lease test, so a stale lease is recorded as a forced update instead of a rejection. The old OID still reaches the server, whose CAS and policy remain the last line of defence. Atomicity across several refs is a capability the server advertises and the client must request, refusing rather than degrading when unsupported. On the `files` backend commit publishes refs one by one, so readers may see a subset and a commit-time I/O error can leave a published prefix; atomicity is a transaction decision, not a multi-file snapshot. The server keeps policy the client cannot override, such as rejecting non-fast-forwards, deletions, or the checked-out branch, and each ref gets its own status code with a reason that points to a clear next step.

## Evidence

- `git@03b4152:remote.c#L1682-L1773` — the client rejects on an expected-value mismatch, then applies the fast-forward rule; because `--force` sets the force switch before the lease test, it overrides both, and only `--force-with-lease` without `--force` enforces the lease.
- `git@03b4152:builtin/receive-pack.c#L1478-L1656` — the server runs its policy checks and hands the old and new value to the ref transaction.
- `git@03b4152:remote.c#L2911-L2963` — leased force sets the expected old value to an explicit value or the tracking branch's value.
- `git@03b4152:remote.c#L2845-L2909` — the extra check asks whether the tracking tip ever appeared in the local branch reflog.
- `git@03b4152:send-pack.c#L574-L577` — atomic push refuses to start when the server does not advertise the capability.
- `git@03b4152:remote.h#L197-L212` — one status code per ref covering the distinct rejection reasons.

## Cost

On a busy branch the client cycles through fetch, merge, and push again. The fast-forward rule guarantees only that no commit is lost, not that the merged content is correct. The client and server each have a check and the rules must agree, and when the server rejects the data has often already been uploaded. A leased force is renewed by any background fetch, which is why the additional reflog check exists. Atomic push ties all refs together, so one conflict forces a retry of the whole batch. Server policy is invisible until a push fails, and the many status kinds must be updated together whenever a rejection is added.

## When not to

- A ledger posting interface should have no form of force overwrite, not even a conditional one; corrections are appended. What transfers is the expected-previous-state in the request and per-item rejections.
- Very frequently written hot objects with a high conflict rate: fetch-and-retry livelocks; use server-side queuing, commutative operations, or finer splitting.
- Resources that cannot be merged, such as binary blobs or exclusive configuration: use explicit locking instead of the fast-forward rule.

## Related genes

- [GIT-CONC-001](GIT-CONC-001-ref-cas-conflict-detection.md) — the local compare-and-swap primitive the server ultimately executes.
- [GIT-ARCH-001](GIT-ARCH-001-where-current-state-lives.md) — why concurrency is concentrated on the pointer layer.
- [GIT-VER-008](GIT-VER-008-tags-as-release-records.md) — tags apply a stricter rule on the same mechanism, refusing even a fast-forward.
- [GIT-RELY-001](GIT-RELY-001-undo-safety-net.md) — whether an overwritten pointer can be recovered afterwards.
