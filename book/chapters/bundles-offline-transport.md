---
id: bundles-offline-transport
type: sync
topic: DIST
genes: [GIT-DIST-001]
label: "bundle and bundle-uri: turning synchronization into files that can be carried offline and put on a CDN"
description: "A bundle writes a set of refs, prerequisite commits, and one pack into a self-describing file: the header holds the signature line, optional capabilities, prerequisite commits starting with -, and refs, followed by the pack; before import it checks that the prerequisites are present and connected to local history, then hands the pack to index-pack. bundle-uri lets a server or user offer a bundle list so that a clone can download in bulk from static storage first and then top up through the normal protocol; only the new segment is downloaded according to creationToken, and progress is recorded in configuration."
---
[[transport-protocol]] describes a conversation between two online processes. But many situations have no conditions for a conversation at all: data must be carried on a USB stick into an isolated network; a huge repository is cloned thousands of times a day and computing the pack on the server every time is too expensive; CI wants to speed up clones with a cache. Git's answer is to **materialize the result of synchronization into a file**: a bundle. It is a self-describing delta package that says "which commits I need you to already have, and which refs I will give you"; it can be carried offline, and it can be placed on a CDN or object storage and downloaded repeatedly. bundle-uri adds a layer on top: the server (or the user) offers a bundle list, the client downloads most of the data from static storage first, and then uses the online protocol to fill in the last small segment. For a ledger system, this is a mature implementation of the "snapshot + incremental log" distribution model.

## The problem it solves

- Without a network connection, how do you reliably hand a segment of new history to another replica, and let the other side judge whether it can accept it?
- An incremental package must state what it depends on; if the receiver lacks a dependency, that should be discovered before import rather than failing halfway through.
- The format must be able to evolve (for example, to support SHA-256 or a partial-clone filter) while still letting older versions read it where possible.
- When cloning a large repository, pack computation on the server is the main cost; can that work be moved to cheap static storage?
- For regular incremental updates, how can the client know which bundles to download instead of downloading everything again each time?

## Code map

- File format: two signature lines, `# v2 git bundle` and `# v3 git bundle` ([`git@03b4152:bundle.c#L30-L38`](https://github.com/git/git/blob/03b4152/bundle.c#L30-L38)); header parsing: in v3, a line starting with `@` is a capability (`object-format=`, `filter=`), a line starting with `-` is a prerequisite commit, and the rest are "object ID space ref name"; a blank line ends the header, and the pack follows ([`git@03b4152:bundle.c#L83-L157`](https://github.com/git/git/blob/03b4152/bundle.c#L83-L157)); an unknown capability is an immediate error ([`git@03b4152:bundle.c#L53-L68`](https://github.com/git/git/blob/03b4152/bundle.c#L53-L68)).
- Writing: v3 is required only when the hash is not SHA-1 or a filter is used; otherwise v2 is written ([`git@03b4152:bundle.c#L513-L551`](https://github.com/git/git/blob/03b4152/bundle.c#L513-L551)).
- Verification before import: every prerequisite commit must exist, and it must be connected to the repository's existing history ([`git@03b4152:bundle.c#L224-L295`](https://github.com/git/git/blob/03b4152/bundle.c#L224-L295)); once verification passes, the pack is handed to `index-pack --fix-thin`, a bundle with a filter is written as a promisor pack, and object fsck is optional ([`git@03b4152:bundle.c#L617-L651`](https://github.com/git/git/blob/03b4152/bundle.c#L617-L651)).
- Bundle lists: each bundle has an id, a uri, a local file, whether it has been imported, and a creationToken ([`git@03b4152:bundle-uri.h#L20-L50`](https://github.com/git/git/blob/03b4152/bundle-uri.h#L20-L50)); list modes `all`/`any` and the `creationToken` heuristic ([`git@03b4152:bundle-uri.h#L55-L66`](https://github.com/git/git/blob/03b4152/bundle-uri.h#L55-L66)).
- Incremental download by creationToken: sort from newest to oldest, download nothing if the recorded maximum is not less than the list's maximum, and on success write the new maximum into `fetch.bundleCreationToken` ([`git@03b4152:bundle-uri.c#L540-L688`](https://github.com/git/git/blob/03b4152/bundle-uri.c#L540-L688)).
- The depth limit for recursive lists is 4 ([`git@03b4152:bundle-uri.c#L744-L768`](https://github.com/git/git/blob/03b4152/bundle-uri.c#L744-L768)).
- Entry points: when cloning, data specified by `--bundle-uri` is downloaded first and the normal fetch follows ([`git@03b4152:builtin/clone.c#L1449-L1476`](https://github.com/git/git/blob/03b4152/builtin/clone.c#L1449-L1476)); the client asks the server for a bundle list only when `transfer.bundleURI=true` is configured ([`git@03b4152:transport.c#L1686-L1691`](https://github.com/git/git/blob/03b4152/transport.c#L1686-L1691)).

## Key design decisions

### 1. One file states clearly "what it depends on, what it provides"

**Approach**: Every line of the bundle header has a precise meaning: the signature line declares the version; in v3, a line starting with `@` is a capability; a line starting with `-` is a prerequisite commit, meaning a commit the receiver must already have; every other line is "object ID + space + ref name", a ref this bundle provides; a blank line ends the header, and a pack follows ([`git@03b4152:bundle.c#L83-L157`](https://github.com/git/git/blob/03b4152/bundle.c#L83-L157)). A bundle of full history has no prerequisite commits; an incremental bundle does.

**Why**: A prerequisite commit is "I assume you already have history up to here", which freezes the "common commit" negotiated online in [[pattern-set-reconciliation-sync]] into a file. Because history is an immutable DAG (see [[pattern-causal-history-dag]]), having a prerequisite commit means having all its ancestors, so one set of prerequisite commits fully describes the dependency. The header is human-readable text, so one `head` shows what is in the bundle.

**Cost**: A bundle is made for "one specific known starting point"; if the receiver's history differs from the maker's assumption, it cannot be imported. The side making an incremental bundle must know roughly what the other side has.

### 2. Verify dependencies before import, and require them to be connected to local history

**Approach**: `verify_bundle` first checks whether each prerequisite commit exists in the local object database, listing every missing one; once all are present, it checks whether they are connected to the repository's existing ref history, and reports an error if an object merely "happens to be in the database but is not on the history of any ref" ([`git@03b4152:bundle.c#L224-L295`](https://github.com/git/git/blob/03b4152/bundle.c#L224-L295)). Only after verification passes is the pack handed to `index-pack --fix-thin`, which fills in the base objects referenced by the thin pack; a bundle with a filter is marked as a promisor pack (see [[partial-clone-promisor]]), and object fsck can optionally run ([`git@03b4152:bundle.c#L617-L651`](https://github.com/git/git/blob/03b4152/bundle.c#L617-L651)).

**Why**: The most dangerous failure mode for incremental data is "discovering something is missing halfway through the import". Verify first, import second, so a failure leaves local state completely unchanged (the same idea as the quarantine area for pushes in [[transport-protocol]]). Prerequisites are required to be connected to existing history because an object that lies loose in the object database but is unreachable from any ref can be collected by gc at any time (see [[gc-and-repack]]); treating it as a dependency is unreliable.

**Cost**: The connectivity check requires a traversal, which has a cost on very large repositories.

### 3. Write "the lowest version that can express the content"; read "reject what you do not understand"

**Approach**: When creating a bundle, v3 is mandatory only if the repository uses a non-SHA-1 hash or an object filter is specified; otherwise v2 is written by default so that older Git can read it ([`git@03b4152:bundle.c#L513-L551`](https://github.com/git/git/blob/03b4152/bundle.c#L513-L551)). When reading v3, an unknown capability is an error ([`git@03b4152:bundle.c#L53-L68`](https://github.com/git/git/blob/03b4152/bundle.c#L53-L68)).

**Why**: The writer picks the lowest usable version to maximize compatibility; the reader stops on an unknown capability because capabilities determine how to interpret the data that follows (for example, the length of object IDs, or which objects were filtered out), and guessing wrong corrupts the read. This is the same principle as "reject what you do not understand" for repository format extensions (see [[pattern-format-as-contract]]), applied to a file format.

**Cost**: A v3 bundle is entirely unreadable to older versions, even when they would only need to ignore one capability.

### 4. bundle-uri: give the heavy work of cloning to static storage

**Approach**: If `--bundle-uri` is given at clone time, Git initializes the repository first, downloads and imports the bundle (or bundle list) from that address, and then uses a normal fetch to fill in the rest ([`git@03b4152:builtin/clone.c#L1449-L1476`](https://github.com/git/git/blob/03b4152/builtin/clone.c#L1449-L1476)). The server can also recommend a list through the protocol v2 `bundle-uri` command, but the client requests it only when `transfer.bundleURI=true` is configured ([`git@03b4152:transport.c#L1686-L1691`](https://github.com/git/git/blob/03b4152/transport.c#L1686-L1691)). Each bundle in the list has an id and a uri; the list mode is `all` (take everything) or `any` (take any one, for example one of several mirrors); lists can nest, but recursion is at most 4 levels deep ([`git@03b4152:bundle-uri.h#L20-L66`](https://github.com/git/git/blob/03b4152/bundle-uri.h#L20-L66), [`git@03b4152:bundle-uri.c#L744-L768`](https://github.com/git/git/blob/03b4152/bundle-uri.c#L744-L768)).

**Why**: The cost of a clone is mainly the server computing the pack on the spot (see [[packfile-and-delta]]). Put a precomputed bundle on a CDN, and the vast majority of data arrives through a static download, leaving the server to handle only the small increment "after the bundle was made". A failed bundle download merely falls back to a normal clone and does not affect correctness. The client is required to opt in explicitly because a server-recommended URI sends the client to a third-party address; that is a trust decision that needs the user's consent.

**Cost**: An extra static store to operate and a process for regularly making bundles; when the bundle is too old, the increment to fill in is still large.

### 5. Use a monotonic creationToken for incremental download and remember progress

**Approach**: If the list declares the `creationToken` heuristic, each bundle carries a monotonically increasing token. The client sorts bundles by token from largest to smallest; if the maximum already recorded in `fetch.bundleCreationToken` is not less than the maximum in the list, nothing is downloaded. Otherwise it starts from the newest bundle: if a download fails to import because a prerequisite is missing, it moves on to an older one; once a bundle imports successfully, it goes back and imports the newer bundles that failed earlier. After everything succeeds, it writes the new maximum token back to configuration ([`git@03b4152:bundle-uri.c#L540-L688`](https://github.com/git/git/blob/03b4152/bundle-uri.c#L540-L688)). The comments describe two typical cases: a fresh clone downloads every bundle and imports them in order from oldest to newest; a repository that already has data may download only the newest one or two and stop.

**Why**: A bundle list is usually "one full bundle plus a series of increments that grow over time". A monotonic token lets the client decide "which ones are new since last time" without understanding bundle contents. The order "try newest first, fill in older ones on failure" minimizes the download for clients that already have data. Progress is written to configuration so the next update does not have to work it out again.

**Cost**: Monotonicity depends entirely on the maker; a bad token (a regression or a duplicate) causes the client to skip a bundle it needs, and only the normal fetch that follows can repair it.

## Reusable conclusions

- **Materialize the result of synchronization into a self-describing file**: the header states the "starting point it depends on" and the "endpoint it provides", and the body is the data. Offline transport, caching, and CDN distribution all follow from this.
- **Before import, verify that dependencies are present and connected to locally confirmed state**; on failure, leave no half-finished work.
- **The writer uses the lowest version that can express the content; the reader rejects capabilities it does not understand**.
- **Replace expensive on-the-spot computation with a static file download, and let the online protocol fill in only the final increment**; fall back to the online path when the static source fails.
- **Mark incremental batches with a monotonic token**, and have the client remember the token it has processed up to.
- **An external address recommended by the server is accessed only after the client explicitly agrees**.

**When not to copy this**:

- When data changes very frequently and each synchronization increment is tiny, precomputed bundles go stale quickly, and the cost of making and storing them is not worth it; direct online synchronization is simpler.
- When the receiver's state is unpredictable (you do not know which history it has), an incremental bundle easily fails to import because of missing prerequisites, leaving full bundles as the only option.
- In scenarios with tight timeliness requirements, the bundle on the CDN always lags behind the main repository; this approach suits only the "fetch most of it first, then top up the newest" model.

## Comparison with AOSA

- V2-006-028, V2-006-029: AOSA discusses several ways of distributing content. A bundle offers a fourth: file-based distribution that does not require both sides to be online at once.
- V2-006-067: AOSA says Git generates packs on the spot for remote communication. bundle-uri exists precisely to avoid generating a pack on the spot for every clone.
- Bundle files already existed when AOSA was written, but the book does not discuss them; the v3 format and bundle-uri are both post-book evolution.

## Related chapters

- [[git-inspired-architecture]]: bundles are the offline form of the L4 synchronization layer; the corresponding pattern chapter is [[pattern-set-reconciliation-sync]].
- [[transport-protocol]]: online negotiation and pack transfer.
- [[partial-clone-promisor]]: bundles with filters and promisor packs.
- [[gc-and-repack]]: why prerequisites must be connected to existing history.
- [[packfile-and-delta]]: the body of a bundle is a pack.
- [[archive-reproducible-export]]: export without history, as opposed to a bundle.
