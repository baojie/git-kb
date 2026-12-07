---
id: push-concurrency-control
type: sync
topic: DIST
genes: [GIT-DIST-002]
label: "Push concurrency control: compare-and-swap across the network"
description: "A push writes my side's new state onto a pointer shared by many people. Git has three layers of rules against overwriting each other: by default only fast-forwards are allowed (the new value must be a descendant of the old), and the client checks this before sending with clearly classified rejection reasons; every update command carries the old value I believe in, and the server compares and swaps inside a ref transaction; when history must be rewritten, force-with-lease turns an unconditional overwrite into overwrite only if the remote is still what I last saw, and force-if-includes plugs the hole opened by background fetches; several refs can be made all-or-nothing; the server has policy switches the client cannot override; and results are reported per ref."
---
[[refs-and-index]] explained how local ref updates use compare-and-swap to avoid lost updates, and [[transport-protocol]] explained how push data is isolated and then stored. This chapter fills in the part between them: **when the writer and the pointer being written are separated by the network, with minutes or even days in between, how do you decide whether this write trampled someone else's work**. This is the question every multi-writer system must answer at its interface layer: a ledger's posting interface, a configuration center's publish interface, a document's save interface — they are all the same. Git's approach is clearly layered: one default rule blocks the vast majority of accidents, an old value carried with the request lets the server make the final decision, a conditional force overwrite replaces unconditional force, and on top of that come atomicity across several pointers and the server's own bottom line.

## The problem it solves

- Two people start from the same state and work separately, then push one after the other; the later pusher must not silently erase the earlier pusher's commits.
- The client's knowledge of the remote state is stale: others may have pushed since the last sync.
- Sometimes history that has already been pushed really must be rewritten (after a rebase), but unconditional force would overwrite what others just pushed along with it.
- A push that updates several refs may need to either all succeed or all stay unchanged.
- The server's operator needs rules that clients cannot bypass.
- When a push fails, the user needs to know which ref, why it was rejected, and what to do next.

## Code map

- All values of a ref's push status: success, up to date, and rejection reasons such as non-fast-forward, already exists, fetch first, needs force, stale, remote updated, and atomic push failure ([`git@03b4152:remote.h#L197-L212`](https://github.com/git/git/blob/03b4152/remote.h#L197-L212)).
- The client's pre-send decision: if a lease is armed (`expect_old_sha1`), an old-value mismatch is rejected as stale, and `--force-if-includes` adds the reflog reachability check; then the fast-forward rules run. The final switch is `force_ref_update = ref->force || force_update || lease-matched`: an explicit `--force` or a `+` refspec sets it before the lease test, so it defeats the client-side lease rejection as well as the fast-forward rule (the documentation says `--force` disables "the checks in `--force-with-lease`"). Only `--force-with-lease` without `--force` actually enforces the lease ([`git@03b4152:remote.c#L1682-L1773`](https://github.com/git/git/blob/03b4152/remote.c#L1682-L1773)).
- Leased force: set the expected old value to an explicitly given value or to the local remote-tracking branch's value ([`git@03b4152:remote.c#L2911-L2963`](https://github.com/git/git/blob/03b4152/remote.c#L2911-L2963)); an additional check: whether the tip of the remote-tracking branch ever appeared in the local branch's reflog ([`git@03b4152:remote.c#L2845-L2909`](https://github.com/git/git/blob/03b4152/remote.c#L2845-L2909)).
- Server: the capability advertisement includes `report-status`, `atomic`, `push-options`, and so on ([`git@03b4152:builtin/receive-pack.c#L268-L277`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L268-L277)); handling of a single update: reject updating the checked-out branch, optionally reject non-fast-forwards, run the update hook, and finally hand new value and old value to the ref transaction ([`git@03b4152:builtin/receive-pack.c#L1478-L1656`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1478-L1656)); the non-atomic and atomic execution modes ([`git@03b4152:builtin/receive-pack.c#L1886-L2013`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1886-L2013)).
- The client's atomic push: refuse to start if the server does not support it; if the local check finds any ref that would be rejected, abandon the whole batch ([`git@03b4152:send-pack.c#L574-L577`](https://github.com/git/git/blob/03b4152/send-pack.c#L574-L577), [`git@03b4152:send-pack.c#L616-L633`](https://github.com/git/git/blob/03b4152/send-pack.c#L616-L633)).

## Key design decisions

### 1. The default rule: only fast-forwards are allowed

**Approach**: When pushing a branch, if the remote has an old value, the new value must be its descendant, otherwise the push is rejected as non-fast-forward. The source comment lists four cases that are allowed: the remote ref does not exist; the remote ref is being deleted; the target is not under the tag namespace and the new commit is a descendant of the old commit; an explicit force. Once a tag exists, an ordinary push cannot overwrite it ([`git@03b4152:remote.c#L1682-L1773`](https://github.com/git/git/blob/03b4152/remote.c#L1682-L1773)).

**Why**: The new value is a descendant of the old value means the new history contains everything in the old history, and no published commit is dropped. This rule needs no lock and does not need to know who else is writing: it only checks a property that can be verified from the data itself (see [[pattern-causal-history-dag]]). A later pusher who is rejected must first fetch and merge the other's work, then push a new state that contains both. Tags are treated specially because a tag's meaning is give a version a permanent name, and moving it is tampering with the release record.

**Cost**: On a busy branch there is a repeated cycle of fetch, merge, push again; the rule only guarantees that no commit is lost, not that the merged content is correct.

### 2. The client checks first, but the server decides

**Approach**: Before sending, the client applies the above rules to each ref using the remote state it has seen, marks updates that are bound to be rejected with a specific status code, and does not send them ([`git@03b4152:remote.c#L1682-L1773`](https://github.com/git/git/blob/03b4152/remote.c#L1682-L1773)). Every update command sent is a triple of old value, new value, ref name; the server hands the old value and new value together to the ref transaction, and the ref layer compares the current value with the old value under a lock and fails if they differ ([`git@03b4152:builtin/receive-pack.c#L1478-L1656`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1478-L1656), mechanism in [[refs-and-index]] and [[lockfile-discipline]]).

**Why**: The client-side check exists to give a clear error early and avoid sending data for nothing, but it relies on knowledge that may already be stale. What really prevents a lost update is the server's compare-and-swap on the old OID the client sent: the ref transaction compares the current value with that expected value and fails on any difference. This is optimistic concurrency control extended to a network interface; it needs no session and no distributed lock. Its guarantee is narrower than "no other write happened": an OID-level CAS sees only that the value at commit time differs from the expected one. If another writer moved the ref `A → B → A` between the client's read and the server's commit, the old value matches again and the CAS cannot tell that an intermediate state was skipped. A system that must detect every state change needs a monotonic version or transaction sequence, not just a value comparison. Server policy can also reject after the CAS ([`git@03b4152:builtin/receive-pack.c#L1478-L1656`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1478-L1656)).

**Cost**: The client and server each have a check, and the rules on both sides must agree; when the server rejects, the data has often already been uploaded.

### 3. Leased force: make overwrite conditional

**Approach**: An ordinary force push skips the fast-forward check and overwrites with the new value. A leased force sets an expected old value for each ref: it can be given explicitly, otherwise it is the current value of the local remote-tracking branch, that is, the remote state I last saw ([`git@03b4152:remote.c#L2911-L2963`](https://github.com/git/git/blob/03b4152/remote.c#L2911-L2963)). At decision time, if the actual remote old value does not match the expected one, the push is rejected as stale; only if it matches is it treated like a force. The lease check runs before the fast-forward rule, and `--force-with-lease` alone is what makes the lease binding. It is not a hard invariant against `--force`: an explicit `--force` or `+` refspec sets `force_ref_update` up front, so a stale lease no longer rejects the ref; the case is recorded as a forced update instead ([`git@03b4152:remote.c#L1682-L1773`](https://github.com/git/git/blob/03b4152/remote.c#L1682-L1773)). The protocol still carries the old OID to the server, so the server-side CAS and policy remain the last line of defence.

**Why**: After a rebase it is legitimate to push a non-fast-forward new history, but an unconditional force would erase commits I did not know about that someone just pushed. A lease states the intent completely: what I want to overwrite is the state I have seen; if it has already changed, there is something I have not seen, so stop. This is still compare-and-swap, except the expected value comes from the user's last sync rather than a fresh read.

**Cost**: The expected value comes from the remote-tracking branch, so any action that updates the remote-tracking branch renews the lease: if a background program fetches periodically (editors and GUIs often do), the tracking branch already points to someone else's new commit while the user's local work does not contain it, yet the lease check passes. This is exactly the hole the next decision fills.

### 4. One more check: has my local history seen it

**Approach**: With the additional check turned on, a leased force also requires that the commit the remote-tracking branch currently points to appears within the reach of some historical position recorded in the local branch's reflog, that is, the local branch once worked on top of it; otherwise the push is rejected as remote updated ([`git@03b4152:remote.c#L2845-L2909`](https://github.com/git/git/blob/03b4152/remote.c#L2845-L2909), [`git@03b4152:remote.c#L1682-L1773`](https://github.com/git/git/blob/03b4152/remote.c#L1682-L1773)).

**Why**: The lease checks whether the remote is still what my tracking branch records, but the real question is whether I have taken the remote's content into account. Background fetches make the answers to these two questions diverge. The reflog records every step the local branch took (see [[undo-safety-net]]), and can answer whether I was ever on top of this commit. This tightens the condition using a local log that already exists, without changing the protocol.

**Cost**: It depends on the local reflog, so when the log has expired or been cleared the check leans toward rejecting; the rule becomes unintuitive, and a rejection needs extra explanation.

### 5. All-or-nothing across several refs is a negotiated capability

**Approach**: The server advertises in its capability list whether it supports atomic push ([`git@03b4152:builtin/receive-pack.c#L268-L277`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L268-L277)). When the client requests atomic push and the server does not support it, it reports an error rather than degrading ([`git@03b4152:send-pack.c#L574-L577`](https://github.com/git/git/blob/03b4152/send-pack.c#L574-L577)); when the client's own check finds any ref that would be rejected, it marks the whole batch as failed and sends nothing ([`git@03b4152:send-pack.c#L616-L633`](https://github.com/git/git/blob/03b4152/send-pack.c#L616-L633)). In atomic mode the server puts all updates into the same ref transaction; any command that fails its checks aborts the batch, and the otherwise fine commands are marked with a failure reason too. In non-atomic mode it uses a transaction that allows partial failure, and each command succeeds or fails independently ([`git@03b4152:builtin/receive-pack.c#L1886-L2013`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1886-L2013)). The all-or-nothing promise is a decision about the transaction, not a multi-file snapshot: on the `files` backend, commit publishes each ref with its own atomic rename, so a concurrent reader may observe a subset, and an I/O error partway through commit can leave an already-published prefix ([`git@03b4152:refs/files-backend.c#L3377-L3405`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L3377-L3405), [`git@03b4152:Documentation/git-update-ref.adoc#L145-L160`](https://github.com/git/git/blob/03b4152/Documentation/git-update-ref.adoc#L145-L160)).

**Why**: The default of independent success or failure per ref suits most cases: pushing ten branches, one rejection should not drag down the other nine. But some updates are semantically a unit (moving a release branch and creating a tag at the same time), and partial success would leave an inconsistent state. Atomicity is made a capability that must be requested explicitly and supported by both sides because its meaning is strong: silently degrading to non-atomic when the server does not support it is far more dangerous than refusing outright (see the capability-negotiation principle in [[pattern-format-as-contract]]).

**Cost**: Atomic push ties all refs together, so if any one of them has a conflict the whole batch must be retried; in non-atomic mode the source comment admits that directory/file conflicts between a deletion and a creation are not yet resolved inside the transaction, so they are handled in two batches.

### 6. The server has a bottom line the client cannot override

**Approach**: The receiving end has its own configuration: reject all non-fast-forward updates (even if the client forces), reject deleting branches, reject updating the currently checked-out branch (rejected by default, because that would disconnect the server's working tree from its `HEAD`), and a hook that runs before each ref update ([`git@03b4152:builtin/receive-pack.c#L1478-L1656`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1478-L1656)).

**Why**: The client's force flag expresses that I confirm I want to do this, but it cannot represent the repository owner. Protected branches, immutable release history, and compliance requirements must be enforced by the server; any client option only chooses within what the server allows. This is the same principle as switches only obey the high-trust layer in [[hooks]]: whoever owns the data sets the bottom line.

**Cost**: Server policy is invisible to the client, so users often learn the rules only when rejected; the built-in switches are coarse, and fine-grained rules (by user, by branch) need hooks or a hosting platform.

### 7. Rejections are per ref and carry a reason

**Approach**: Each ref has an independent status code, distinguishing success, up to date, and several rejection reasons: non-fast-forward, tag already exists, fetch first (the remote has objects the local side lacks), needs force, lease stale, remote updated, rejected by remote, and failed as part of an atomic push ([`git@03b4152:remote.h#L197-L212`](https://github.com/git/git/blob/03b4152/remote.h#L197-L212)). Through the negotiated status-report capability, the server sends back each command's result together with the reason text ([`git@03b4152:builtin/receive-pack.c#L268-L277`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L268-L277)).

**Why**: These rejection reasons point to different next steps: a non-fast-forward needs a merge first, fetch first needs a sync first, a stale lease means look at what others pushed first, and a rejection by server policy means go to the administrator. Mixing them into one push failed makes the user's most natural reaction add a force and try again, which is exactly what the rules try to prevent. Fine-grained status codes also let higher-level tools give targeted hints (see [[error-handling-conventions]]).

**Cost**: There are many status kinds, and adding a new rejection requires changing the decision, the display, and the hint in several places at once.

## Reusable conclusions

- **A request that writes a shared pointer must carry the old value I believe in**, and the party that owns the data compares and swaps in an atomic operation; the client's pre-check exists only to fail fast. A value CAS detects a different value at commit time, not every intermediate transition: to detect `A → B → A`, carry a monotonic version or transaction sequence instead.
- **Choose a default rule with a nothing is lost property verifiable from the data itself** (the new state contains the old state), without depending on locks or sessions.
- **Do not offer unconditional overwrite as a normal tool**; offer a conditional overwrite, with the state I have seen as the condition.
- **I have seen it must ask whether the content has been taken into account, not whether the cache is current**; background sync makes the two diverge.
- **Make atomicity across several objects an explicitly negotiated capability**, and refuse rather than degrade when it is not supported.
- **The data owner keeps policy that the caller cannot bypass**.
- **Reject per object and classify by reason**, with each reason pointing to a clear next step.

**When not to copy this**:

- A ledger's posting interface should not have any form of force overwrite, not even a conditional one; a correction can only be appended (see [[auditability-checklist]]). What can be borrowed is the request carries the expected previous state and rejections per item with a reason.
- On shared objects written very frequently with a high conflict rate (counters, hot rows), fetch and retry after failure causes livelock; switch to server-side queuing, commutative operations, or fine-grained splitting.
- The fast-forward rule assumes history can be merged; resources that cannot be merged (binary files, exclusive configuration) are better handled with explicit locking.

## Comparison with AOSA

- V2-006-033: AOSA describes a public repository making a commit visible only after the push is validated. This chapter explains how the step that makes the commit visible, after validation, prevents concurrent overwrites.
- V2-006-034: AOSA notes that a local commit and a push to share are two separate steps. Precisely because there is a time gap between the two steps, a push must carry an expectation about the remote's old state.

## Related chapters

- [[git-inspired-architecture]]: push concurrency control is the compare-and-swap of the L2 pointer layer extended to the L5 sync layer's interface.
- [[refs-and-index]], [[refs-reftable-transactions]]: the ref transaction the server finally executes.
- [[transport-protocol]]: isolation, validation, and migration of pushed data.
- [[pattern-immutable-core-mutable-pointers]]: why concurrency problems are concentrated on pointers.
- [[pattern-set-reconciliation-sync]]: the receiving end's overall flow of isolate, validate, migrate, compare and swap.
- [[signatures-and-trust]]: a push certificate records who pushed.
- [[hooks]]: the hooks before and after update, and server policy.
- [[undo-safety-net]]: whether a force-pushed overwrite can be recovered.
- [[worktrees-shared-repo]]: why updating the checked-out branch is rejected by default.
- [[tags-as-release-records]]: why tags do not even allow fast-forwards.
