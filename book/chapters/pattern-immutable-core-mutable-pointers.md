---
id: pattern-immutable-core-mutable-pointers
type: pattern
topic: ARCH
genes: [GIT-ARCH-001]
label: "Pattern: Immutable Core + Mutable Pointers (CAS and Append-Only Journal)"
description: "Compress all the state that \"changes\" into a small set of pointers from names to immutable IDs; every move is a compare-and-swap that declares the old value, followed by one appended journal line; make pointer storage a replaceable backend, and let the transaction layer provide hooks and quarantine checks uniformly."
---
This is the L2 layer of [[git-inspired-architecture]], and **the only place in the whole architecture that needs concurrency control**. The fact layer is immutable and can be copied and cached freely; "what the current state is" is concentrated in a few pointers: branches, tags, `HEAD`. Changing state = write a new immutable record first, then move a pointer from the old ID to the new ID. Pointer moves use compare-and-swap to avoid lost updates and an append-only journal to stay undoable. For Git's implementation, see [[refs-and-index]].

## The problem it solves

- How do concurrent writers avoid overwriting each other? A global lock is too coarse, and doing nothing loses updates.
- Can readers see a consistent state while a write is in progress, without being blocked?
- When a mistake puts the state wrong, can the previous state be recovered?
- When the number of pointers grows from dozens to hundreds of thousands, can storage be swapped without changing the upper layers?

## Code map: how Git does it

| Design point | Git's implementation |
|---|---|
| Pointer format | One OID, or a symbolic pointer `ref: <another pointer>` ([`git@03b4152:refs/files-backend.c#L668-L698`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L668-L698)) |
| Atomic replacement | Lock file `O_CREAT\|O_EXCL` + `rename`; readers are not blocked ([`git@03b4152:lockfile.h#L4-L30`](https://github.com/git/git/blob/03b4152/lockfile.h#L4-L30)) |
| Compare-and-swap | Reject when the declared old value differs from the actual value ([`git@03b4152:refs/files-backend.c#L2615-L2666`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2615-L2666)) |
| Append-only journal | One line per entry: `old new committer explanation` ([`git@03b4152:refs/files-backend.c#L1986-L2006`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1986-L2006)) |
| Journal retention and expiry | Journals are created automatically only for important prefixes ([`git@03b4152:refs.c#L1064-L1078`](https://github.com/git/git/blob/03b4152/refs.c#L1064-L1078)), and a maintenance task expires them periodically ([`git@03b4152:builtin/gc.c#L329-L335`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L329-L335)) |
| Replaceable backend | The `struct ref_storage_be` function table: files / packed / reftable ([`git@03b4152:refs/refs-internal.h#L567-L605`](https://github.com/git/git/blob/03b4152/refs/refs-internal.h#L567-L605)) |
| Unified checks in the transaction layer | Sort and deduplicate, forbid updates inside the quarantine, before/after hooks ([`git@03b4152:refs.c#L2702-L2730`](https://github.com/git/git/blob/03b4152/refs.c#L2702-L2730)) |
| Post-commit notification | Fire the `committed` hook after the backend succeeds ([`git@03b4152:refs.c#L2783-L2786`](https://github.com/git/git/blob/03b4152/refs.c#L2783-L2786)) |

## Key design decisions

### 1. The less mutable state the better, and it can only be pointers

In Git the only things that change are refs and the index (staging area) (the index is working state, discussed elsewhere). A branch is not in history; it is just a pointer file. This makes "switch state" an O(1) pointer write, and makes snapshots, branches, and rollback nearly free. If a system scatters "the current version number" through the fields of every record, it cannot switch the overall state atomically.

### 2. Updates are always compare-and-swap

The caller must say "I think it is X now; please change it to Y"; if it is not actually X, reject, and if the expectation is "does not exist" but it already exists, also reject ([`git@03b4152:refs/files-backend.c#L2615-L2666`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L2615-L2666)). This closes the race window of "read-modify-write". The non-fast-forward refusal on push and the safe update of a concurrent fetch are both built on this one primitive. After a failure the caller decides: re-read and retry, or report the conflict to the user.

### 3. Readers are lock-free: atomic replacement guarantees "either old or new"

The lock only blocks writers. The new value is first written to `X.lock`, then `rename`d to `X`; a reader at any moment sees either the complete old value or the complete new value ([`git@03b4152:lockfile.h#L4-L30`](https://github.com/git/git/blob/03b4152/lockfile.h#L4-L30)). When a process exits abnormally, atexit and the signal handlers delete the lock. On a single-machine filesystem this is an almost zero-cost transaction.

### 4. Append one journal line per move

As soon as the pointer moves, the old value disappears from "current state", but the old record is still in the fact layer. The append-only journal records every move when a log exists for that ref: by default Git creates one for `refs/heads/`, `refs/remotes/`, `refs/notes/`, and `HEAD`, not for arbitrary refs, and deleting a ref can delete its log ([`git@03b4152:refs/files-backend.c#L1986-L2006`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L1986-L2006), [`git@03b4152:refs/files-backend.c#L3389-L3400`](https://github.com/git/git/blob/03b4152/refs/files-backend.c#L3389-L3400)), so a mistake can be undone and an audit can answer "when, by whom, and from where to where this pointer moved" only within those conditions. The journal is also one of gc's sources of reachability, so it must expire over time ([`git@03b4152:builtin/gc.c#L329-L335`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L329-L335)).

### 5. Make pointer storage a backend, and put transaction semantics above it

The generic transaction layer handles storage-independent matters: deduplicate and sort, refuse updates inside the quarantine, and fire hooks at moments such as `preparing`, `prepared`, and `committed` ([`git@03b4152:refs.c#L2702-L2730`](https://github.com/git/git/blob/03b4152/refs.c#L2702-L2730), [`git@03b4152:refs.c#L2783-L2786`](https://github.com/git/git/blob/03b4152/refs.c#L2783-L2786)). The concrete backend only handles "how to store" ([`git@03b4152:refs/refs-internal.h#L567-L605`](https://github.com/git/git/blob/03b4152/refs/refs-internal.h#L567-L605)). Git started with "one pointer, one file" and later added packed-refs and reftable for scale. If this abstraction had existed from the start, replacing it would have cost far less.

## Implementation recipe

```
# pointer table: name -> oid, can live in a single file, a KV store, or a database
update(txn):                          # txn = [(name, expected_old, new)]
    txn = sort_and_dedup(txn)
    reject_if(in_quarantine())
    hook("preparing", txn)
    with backend.lock(names(txn)):    # lock in name order to avoid deadlock
        for name, old, new in txn:
            if backend.read(name) != old: raise Conflict(name)
        hook("prepared", txn)         # state is now locked but not yet effective
        backend.write_all(txn)        # atomic commit (single-file rename / DB transaction)
        journal.append_all(txn, who, why, now)
    hook("committed", txn)            # notification only; failure does not roll back
```

**Storage choice**: when there are few pointers (within a few hundred), one pointer per file is simple and transparent; when there are many pointers, or multi-pointer atomic updates are needed, use a single ordered file or an embedded database. Git's `files` backend can only lock and replace one at a time when doing multi-pointer updates, and a mid-way failure cannot be fully rolled back (see [[refs-and-index]]). A system that needs strict multi-key atomicity should choose storage that provides it directly.

## Tests and checks you must write

1. **Lost-update test**: two writers update concurrently starting from the same old value; exactly one succeeds and one gets a conflict.
2. **Read-consistency test**: read repeatedly during a write; the value read can only be the complete old value or the new value.
3. **Crash test**: kill the process before and after writing the temporary file and `rename`; after restart the state is either the old value or the new value, and a leftover lock can be detected and cleaned up.
4. **Journal integrity**: the "new" of two adjacent journal lines joins the "old" of the next; replaying the journal can rebuild every historical value of the pointer.
5. **Backend consistency**: run the same transaction test suite on every backend (Git's backend function table has an `fsck` item, precisely for each backend to do its own consistency check; see [`git@03b4152:refs/refs-internal.h#L600-L600`](https://github.com/git/git/blob/03b4152/refs/refs-internal.h#L600-L600)).

## Reusable conclusions

- Suitable for: a configuration center's "currently effective version", a release system's "production version pointer", a data lake's table snapshot pointer, a document system's "latest revision".
- Mutable state = a few pointers; update = CAS; undoable = append-only journal; scale = replaceable backend.
- Hooks hang on the transaction layer and cover every write path (see [[hooks]]).

**When not to copy this**:

- When the state itself is a large amount of fine-grained mutable data (inventory, balances, counters) updated extremely frequently, "write a new immutable record and move the pointer every time" has too much write amplification; use a database that supports in-place updates, and append a journal only where auditing is needed.
- When strong atomicity across multiple pointers is needed but the underlying storage can only replace them one at a time, do not use "one pointer, one file"; switch to a single file or transactional storage.
- On network filesystems where `rename` is not atomic or `O_EXCL` is unsupported, the lock-file protocol is unreliable.

## Comparison with AOSA

- V2-006-047, V2-006-051, V2-006-053: AOSA demonstrates `HEAD` pointing to a branch, `checkout` moving `HEAD`, and the branch not existing before the first commit. All of these show that a branch is just a mutable pointer and that history itself does not contain branch names.
- AOSA does not discuss concurrent ref updates and the reflog. This chapter's CAS, append-only journal, and replaceable backend are engineering details added from the source.

## Related chapters

- [[git-inspired-architecture]]: where the L2 layer sits in the whole.
- [[refs-and-index]]: Git's concrete implementation.
- [[pattern-content-addressed-store]]: the immutable facts the pointers point to.
- [[pattern-format-as-contract]]: the trust boundary of quarantine and hooks.
- [[hooks]]: ref transaction hooks.
- [[undo-safety-net]]: the recoverability this pattern brings.

## See also in other codebases

- [SQLAlchemy: Pattern: Identity Map and Unit of Work](https://sqlalchemy.memify.wiki/#/wiki/pattern-identity-map-and-unit-of-work) — SQLAlchemy keeps mutable object state in a session identity map and flushes it as a unit, an object-level analogue of mutable refs pointing at immutable rows.
- [React: The Fiber Reconciler](https://react.memify.wiki/#/wiki/fiber-reconciler) — React keeps a mutable tree of fiber nodes and swaps between current and work-in-progress trees, a UI-side analogue of mutable pointers over immutable records.

