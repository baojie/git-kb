---
id: partial-clone-promisor
type: sync
topic: DIST
genes: [GIT-PERF-001]
label: "Partial clone: promisor and on-demand backfill"
description: "Partial clone opens a controlled hole in the assumption that every copy has the full history: at clone time a filter skips some objects, the packs fetched from the promisor remote carry a .promisor marker, and everything referenced by objects in those packs is treated as the remote promises to provide it; reading a missing object starts a child process that backfills in a batch, and fsck, rev-list and others treat promised objects differently."
---
Distributed version control assumes by default that every clone is complete (see [[object-model]]). That suits source code well and hurts badly on giant repositories with tens of GB of binary assets or millions of files. The goal of partial clone is: **download only the objects needed now, and fetch the rest when they are actually read**, without changing the object format, the object IDs, or the semantics of upper-layer commands. The core is one concept: the **promisor** (the one that promises). Packs received from a promisor remote are marked, and objects referenced by objects in those packs that are missing locally are all treated as the remote promises to provide them at any time, so missing is split into a legitimate, backfillable absence and real corruption.

## The problem it solves

- When cloning a giant repository, most historical blobs will never be looked at by the user, yet all must be downloaded.
- When an object is missing locally, many code paths in Git (checkout, diff, blame, fsck, gc) treat it as repository corruption. How can they distinguish never downloaded from lost?
- Backfilling an object is a network operation, and fetching one at a time produces a huge number of round trips.
- The server must be able to control which filters a client may request, so that expensive queries do not bring the server down.

## Code map

- Filter kinds: `blob:none`, `blob:limit`, `tree:<depth>`, `sparse:oid`, `object:type`, `combine`, and so on ([`git@03b4152:list-objects-filter-options.h#L10-L23`](https://github.com/git/git/blob/03b4152/list-objects-filter-options.h#L10-L23)).
- promisor marker: after receiving a pack from pack-objects, index-pack writes an empty `.promisor` file ([`git@03b4152:builtin/index-pack.c#L1872-L1876`](https://github.com/git/git/blob/03b4152/builtin/index-pack.c#L1872-L1876)).
- The promised object set: traverse all promisor packs and add to the set each object in them plus the tree entries, parent commits, root tree, and tagged object it directly references ([`git@03b4152:packfile.c#L2006-L2079`](https://github.com/git/git/blob/03b4152/packfile.c#L2006-L2079)).
- On-demand backfill: when an object read fails and a promisor is configured, backfill once and retry ([`git@03b4152:odb.c#L588-L594`](https://github.com/git/git/blob/03b4152/odb.c#L588-L594)); backfill = start a `git fetch` child process with negotiation off, fetching only blob-filtered objects, with the OIDs passed in as a batch on standard input ([`git@03b4152:promisor-remote.c#L24-L68`](https://github.com/git/git/blob/03b4152/promisor-remote.c#L24-L68)); with several promisors, try the one the server recommends first, then the rest, and on partial failure pass the remainder to the next ([`git@03b4152:promisor-remote.c#L273-L329`](https://github.com/git/git/blob/03b4152/promisor-remote.c#L273-L329)).
- Turning backfill off: commands such as `fsck`, `index-pack`, `fetch-pack`, and `pack-objects` set `fetch_if_missing` to 0 so they do not recursively trigger network requests ([`git@03b4152:builtin/fsck.c#L885-L885`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L885-L885), [`git@03b4152:builtin/index-pack.c#L1914-L1914`](https://github.com/git/git/blob/03b4152/builtin/index-pack.c#L1914-L1914)); an environment variable can turn lazy loading off entirely ([`git@03b4152:promisor-remote.c#L34-L41`](https://github.com/git/git/blob/03b4152/promisor-remote.c#L34-L41)).
- Treating promised objects differently: fsck no longer traverses into promised objects ([`git@03b4152:builtin/fsck.c#L135-L149`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L135-L149)); rev-list's `--exclude-promisor-objects` skips them ([`git@03b4152:list-objects.c#L70-L80`](https://github.com/git/git/blob/03b4152/list-objects.c#L70-L80)).
- Batch prefetch: before checkout, prefetch the files to be written in one batch ([`git@03b4152:unpack-trees.c#L476-L482`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L476-L482)).
- Server-side control: the filter capability is advertised only after `uploadpack.allowFilter` is turned on; after that all filters are available by default ([`git@03b4152:upload-pack.c#L151-L151`](https://github.com/git/git/blob/03b4152/upload-pack.c#L151-L151)), `uploadpackfilter.allow` can change the default, `uploadpackfilter.<name>.allow` toggles each one, and `uploadpackfilter.tree.maxDepth` limits tree depth ([`git@03b4152:upload-pack.c#L1266-L1290`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1266-L1290)); a request for a forbidden filter errors out directly ([`git@03b4152:upload-pack.c#L1006-L1028`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1006-L1028)).

## Key design decisions

### 1. Use promise to distinguish a legitimate absence from corruption

**Approach**: A pack received from a promisor remote has an empty `.promisor` file next to it ([`git@03b4152:builtin/index-pack.c#L1872-L1876`](https://github.com/git/git/blob/03b4152/builtin/index-pack.c#L1872-L1876)). On its first call, `is_promisor_object` traverses all promisor packs and adds their objects to a set; for a tree it adds each entry, for a commit the root tree and all parents, for a tag the tagged object ([`git@03b4152:packfile.c#L2006-L2079`](https://github.com/git/git/blob/03b4152/packfile.c#L2006-L2079)). The source comment gives the reason: if a tree, commit, or tag came from a promisor, the objects it references are promisor objects too.

**Why**: A missing object has only two possible explanations: the remote promised it but it was not downloaded, or it really was lost. The promise is derived from who references it: if the referrer came from a promisor pack, the referent is legitimately missing. This rule needs no extra metadata list, only a marker on the pack.

**Cost**: The first judgement scans all promisor packs and parses the trees, commits, and tags in them, at a cost proportional to the volume of promisor data. The promised set looks only at direct references, and the inference of object provenance depends on the pack markers being correct: manually turning a non-promisor pack into a promisor one disguises real corruption as a legitimate absence.

### 2. Backfill at the very bottom of object reads, and retried only once

**Approach**: After `do_oid_object_info_extended` fails to find the object in every source, if four conditions hold — backfill is allowed, a promisor is configured, this round has not retried yet, and the caller did not ask to skip — it backfills this object and looks again ([`git@03b4152:odb.c#L588-L594`](https://github.com/git/git/blob/03b4152/odb.c#L588-L594)).

**Why**: Putting backfill on the one mandatory path of read an object by OID (the object database is a chain of sources, see [[object-model]]) means upper-layer `log -p`, `blame`, and `checkout` need not know partial clone exists. Retrying only once avoids an infinite loop: if the remote does not have it either, handle it as an ordinary missing object.

**Cost**: Any object read can turn into a network request, and a command that used to finish instantly may suddenly hang; offline, these commands fail. Performance problems show up as one object backfilled at a time, which must be rescued by batch prefetch at the upper layer (decision 4).

### 3. Backfill is a constrained `git fetch` child process

**Approach**: `fetch_objects` starts a `git fetch` child process with fixed arguments: negotiation algorithm set to `noop` (send no haves), no tag fetching, no writing `FETCH_HEAD`, no recursing into submodules, filter `blob:none`, and the OID list read from standard input ([`git@03b4152:promisor-remote.c#L24-L68`](https://github.com/git/git/blob/03b4152/promisor-remote.c#L24-L68)). With several promisors configured, it tries the remotes the server recommended through the protocol and that were accepted, then the rest; on partial failure it removes the OIDs already obtained and gives the remainder to the next remote ([`git@03b4152:promisor-remote.c#L273-L329`](https://github.com/git/git/blob/03b4152/promisor-remote.c#L273-L329)). If everything fails and the object really is a promised object, it calls `die`.

**Why**: Reusing the existing fetch implementation means backfill naturally supports all transport protocols and authentication methods (see [[transport-protocol]]). Negotiation is off because the client knows exactly which OIDs it wants and need not look for a common ancestor. `blob:none` prevents backfilling a tree from bringing back all the blobs beneath it.

**Cost**: Every backfill is one process start plus one network round trip, a fixed and not small expense. A failed backfill calls `die` directly, which is unfriendly to long-running processes (the same root as the `die()` problem in [[plumbing-porcelain]]).

### 4. Commands that would recursively trigger backfill must turn it off

**Approach**: `fsck`, `index-pack`, `fetch-pack`, `pack-objects`, and so on set `fetch_if_missing` to 0 at startup ([`git@03b4152:builtin/fsck.c#L885-L885`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L885-L885), [`git@03b4152:builtin/index-pack.c#L1914-L1914`](https://github.com/git/git/blob/03b4152/builtin/index-pack.c#L1914-L1914)); the environment variable `GIT_NO_LAZY_FETCH` turns it off entirely ([`git@03b4152:promisor-remote.c#L34-L41`](https://github.com/git/git/blob/03b4152/promisor-remote.c#L34-L41)). These commands instead recognize promised objects explicitly: fsck stops traversing when it meets a promised object ([`git@03b4152:builtin/fsck.c#L135-L149`](https://github.com/git/git/blob/03b4152/builtin/fsck.c#L135-L149)), and rev-list's `--exclude-promisor-objects` skips them outright ([`git@03b4152:list-objects.c#L70-L80`](https://github.com/git/git/blob/03b4152/list-objects.c#L70-L80)).

**Why**: fetch backfilling itself would recurse infinitely; if fsck fetched back every missing object, partial clone would lose its point; index-pack backfilling while receiving a pack would turn one fetch into thousands of fetches. Lazy loading must have a master switch that can be turned off, and once it is off each command needs its own promised object semantics.

**Cost**: Every new command must decide whether it needs to turn backfill off and whether to recognize promised objects; an omission causes recursive backfill or a false corruption report. This structure of a global switch plus per-command exemptions is hard to check statically.

### 5. Batch prefetch and server-side admission

**Approach**: Before checkout, `check_updates` collects the blobs of all files to be written and prefetches them in one batch ([`git@03b4152:unpack-trees.c#L476-L482`](https://github.com/git/git/blob/03b4152/unpack-trees.c#L476-L482)), merging thousands of backfills into one. The server can disable filters item by item and limit the maximum depth of `tree:<depth>`, and when a client requests a disabled filter the server errors out ([`git@03b4152:upload-pack.c#L1006-L1028`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1006-L1028)).

**Why**: The natural weakness of lazy loading is fetch one at a time, and performance is acceptable only where it is known in advance which objects are needed, so the code prefetches them actively in a batch. The server can admit filters item by item because different filters differ greatly in computational cost (`sparse:oid` must judge path by path against the rules), and the hosting provider must be able to control it.

**Cost**: Prefetch covers only the known batch scenarios (checkout, partial diff), and other commands may still backfill one by one. Allowing everything by default means an expensive filter is also accepted if the hosting provider does not configure anything actively. Server-side admission also means the same client command may succeed on one host and fail on another.

## Reusable conclusions

- **Open a partial copy hole in a system that assumes a complete local copy**: mark data batches from the remote with a promise; derive from references which absences are legitimate; backfill on demand once at the very bottom of reads.
- **Lazy loading must come with three things**: a master switch, exemptions for paths that would trigger recursion, and batch prefetch for high-frequency scenarios.
- **Reuse the existing sync channel for backfill**, do not build a second protocol.
- **Admit expensive query types item by item on the server**, and decide clearly whether the default is all on or all off.

**When not to copy this**:

- In environments that must work fully offline or have an unstable network, partial clone turns reading history into unpredictable failures.
- A copy that needs a full local audit and a full backup (a mirror, an archive) must not use partial clone, otherwise the objects missing from the backup are only promised, and once the promisor disappears they are lost forever.
- In workloads whose read pattern cannot be predicted and where almost every operation touches a large number of historical objects (full blame, full statistics), lazy loading only turns one download into countless small downloads.

**For ledger systems**: fetch on demand, ask a designated source for what is missing suits a query-only working copy, not a copy that carries audit or disaster recovery: a partial copy cannot verify its integrity independently, and its correctness depends on that source being online and trustworthy all the time. If it is used, clearly distinguish the two kinds of copies and mark them: complete, self-sufficient, offline-verifiable, and dependent on upstream; audit, reconciliation, and archiving run only on the former (see [[auditability-checklist]]). The server should also limit which filters a client may specify (see [[resource-limits-untrusted-input]]).

## Comparison with AOSA

- V2-006-012, V2-006-034: AOSA lists offline access to repository history as one of the benefits of distribution. Partial clone deliberately gives up part of it in exchange for clone speed and disk space.
- V2-006-079, V2-006-080: AOSA introduces experimental projects that put the object database on other storage. The promisor remote is the mechanism in Git proper that comes closest to a remote object database.
- Partial clone, filters, and promisor did not exist when AOSA was written.

## Related chapters

- [[git-inspired-architecture]]: partial clone is a controlled exception to the L0 content layer and the L4 sync layer; the corresponding pattern chapters are [[pattern-content-addressed-store]] and [[pattern-set-reconciliation-sync]].
- [[repository-layout]]: a comparison of the three kinds of incompleteness: alternates, shallow, and promisor.
- [[index-and-worktree]]: batch prefetch at checkout.
- [[gc-and-repack]]: how gc treats promisor packs.
- [[transport-protocol]]: the fetch channel that backfill reuses.
- [[resource-limits-untrusted-input]]: how the server limits the filters a client may request.
