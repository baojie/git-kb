---
id: ref-namespaces-multitenancy
type: security
topic: SEC
genes: [GIT-SEC-005]
label: "Multitenancy: ref namespaces, hidden refs, and the security boundary of a shared object database"
description: "One physical repository can be split into several logical repositories with `GIT_NAMESPACE`: each has its refs under `refs/namespaces/<name>/`, `upload-pack` and `receive-pack` see only their own namespace, and the object database is shared for deduplication. Hidden refs are excluded from advertisement by prefix rules, and objects that were not advertised are not directly requestable by default. But the official documentation says outright that namespaces cannot be used for read access control; with a shared object database plus have negotiation and delta transfer, a malicious party can induce the other side to send objects that should not be shared."
---

On a hosting platform, thousands of forks are mostly identical in content; in an enterprise, one large repository may need to be exposed as several logical repositories by team. Putting them into one physical repository and sharing one object database saves a lot of storage (see deduplication in [[pattern-content-addressed-store]]). Git provides **ref namespaces** for exactly this: refs in the same repository are divided into different prefixes, and each prefix appears externally as an independent repository. The most important conclusion of this chapter, however, is a negative lesson: **in a multitenant design with a shared object database, isolation at the ref level is not isolation at the data level**. Git's documentation states plainly that namespaces cannot be used for read access control, and lists the concrete techniques for leaking data. Anyone who wants to build a multitenant ledger from "shared content-addressed storage + logical partitions" must understand this first.

## The problem it solves

- Multiple logical repositories share many identical objects, and storing a copy for each is too wasteful.
- Each logical repository needs its own branches, tags, and HEAD, appearing externally as an independent repository.
- The server may have refs it does not want to advertise (internal ones, temporary ones, ones belonging to other tenants).
- May a client directly request an object by ID that was "not advertised"?
- Once the object database is shared, can one tenant obtain another tenant's data through the protocol?

## Code map

- Namespaces: `GIT_NAMESPACE=foo/bar` expands to `refs/namespaces/foo/refs/namespaces/bar/`, and the result is checked to be a valid ref name; `strip_namespace` removes the prefix ([`git@03b4152:environment.c#L171-L215`](https://github.com/git/git/blob/03b4152/environment.c#L171-L215)).
- Design description: each namespace has its own branches, tags, and HEAD, shares the object database, and gc sees all refs; the difference from alternates; the expansion rule for nesting; upload-pack and receive-pack rewrite ref names and ignore refs outside their own namespace ([`git@03b4152:Documentation/gitnamespaces.adoc#L15-L51`](https://github.com/git/git/blob/03b4152/Documentation/gitnamespaces.adoc#L15-L51)).
- Hidden refs: parsing of `transfer.hideRefs`, `uploadpack.hideRefs`, and `receive.hideRefs` ([`git@03b4152:refs.c#L1696-L1716`](https://github.com/git/git/blob/03b4152/refs.c#L1696-L1716)); the matching rules: scan from the end, the last matching rule wins, `!` negates, `^` means compare against the full ref name (including the namespace prefix) ([`git@03b4152:refs.c#L1718-L1746`](https://github.com/git/git/blob/03b4152/refs.c#L1718-L1746)); applied at advertisement time ([`git@03b4152:upload-pack.c#L1164-L1164`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1164-L1164), [`git@03b4152:ls-refs.c#L85-L85`](https://github.com/git/git/blob/03b4152/ls-refs.c#L85-L85)) and at push time ([`git@03b4152:builtin/receive-pack.c#L294-L294`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L294-L294), [`git@03b4152:builtin/receive-pack.c#L1824-L1849`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1824-L1849)).
- Requesting unadvertised objects: three tiers are allowed — "ref tips," "objects reachable from a ref," and "any object" ([`git@03b4152:upload-pack.c#L52-L60`](https://github.com/git/git/blob/03b4152/upload-pack.c#L52-L60)); by default a request for an unadvertised object is rejected with "not our ref" ([`git@03b4152:upload-pack.c#L644-L647`](https://github.com/git/git/blob/03b4152/upload-pack.c#L644-L647), [`git@03b4152:upload-pack.c#L757-L785`](https://github.com/git/git/blob/03b4152/upload-pack.c#L757-L785)).
- Security statement: the transfer protocol is not designed to stop one side from stealing another side's data; server-side namespaces are ineffective for read access control; and the known attack paths ([`git@03b4152:Documentation/transfer-data-leaks.adoc#L1-L30`](https://github.com/git/git/blob/03b4152/Documentation/transfer-data-leaks.adoc#L1-L30)).

## Key design decisions

### 1. A namespace is a ref name prefix; the object database is shared

**Approach**: setting `GIT_NAMESPACE=foo` puts refs under `refs/namespaces/foo/`; a name containing slashes is expanded into levels, so `foo/bar` becomes `refs/namespaces/foo/refs/namespaces/bar/`, and the expanded result must still pass ref name format validation ([`git@03b4152:environment.c#L171-L215`](https://github.com/git/git/blob/03b4152/environment.c#L171-L215)). The documentation explains: this way "clone using `foo/bar`" and "clone using `foo`, then clone from the result using `bar`" give the same result, and it also avoids odd namespace paths causing directory-versus-file conflicts; upload-pack and receive-pack rewrite ref names and present only the refs of their own namespace ([`git@03b4152:Documentation/gitnamespaces.adoc#L15-L51`](https://github.com/git/git/blob/03b4152/Documentation/gitnamespaces.adoc#L15-L51)).

**Why**: at the ref level, multitenancy only needs "each tenant has its own set of pointers," and objects are content-addressed and shareable by nature (see [[pattern-immutable-core-mutable-pointers]]). Implementing namespaces with prefixes needs no new storage structure, and all existing tools keep working; gc sees the refs of all namespaces and will not mistakenly delete objects that other tenants need. The documentation also contrasts alternates: alternates can share only "objects that already existed when the relationship was established," and newly added duplicate objects need continuous maintenance to deduplicate, whereas namespaces share all new objects naturally (the same section of documentation).

**Cost**: all tenants' objects are in the same database, so a large number of objects from one tenant affects packaging and maintenance costs for everyone; one tenant's data cannot be deleted separately — deletion requires gc only after it is unreachable from all namespaces (see [[gc-and-repack]]).

### 2. Hidden refs: exclude by prefix from advertisement, with the last rule winning

**Approach**: `transfer.hideRefs` (and `uploadpack.hideRefs` and `receive.hideRefs`, for fetch and push respectively) is a set of prefix rules; the decision scans from the last rule backward and the first match decides the result; `!` means "do not hide," and `^` means compare against the full ref name including the namespace prefix ([`git@03b4152:refs.c#L1696-L1746`](https://github.com/git/git/blob/03b4152/refs.c#L1696-L1746)). Hidden refs do not appear in a fetch advertisement ([`git@03b4152:upload-pack.c#L1164-L1164`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1164-L1164), [`git@03b4152:ls-refs.c#L85-L85`](https://github.com/git/git/blob/03b4152/ls-refs.c#L85-L85)), are not advertised at push time ([`git@03b4152:builtin/receive-pack.c#L294-L294`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L294-L294)), and update requests against them are rejected ([`git@03b4152:builtin/receive-pack.c#L1824-L1849`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1824-L1849)).

**Why**: a server often has refs it does not want clients to see or modify (for example, refs a hosting platform uses internally to track merge requests). "Later rules override earlier ones" combined with negation allows exceptions such as "hide `refs/foo`, but not `refs/foo/bar`"; the source comment also notes that precisely because later rules can override earlier ones, hidden-ref rules cannot simply be turned into an exclusion condition during traversal ([`git@03b4152:refs.c#L1750-L1772`](https://github.com/git/git/blob/03b4152/refs.c#L1750-L1772)).

**Cost**: hiding affects only "advertisement" and "update," not "whether the object exists in the database," which is the starting point for the next two decisions.

### 3. Unadvertised objects cannot be requested directly by default

**Approach**: an object a client requests in a want line must, by default, be the tip of a ref the server advertised; otherwise it is rejected with "not our ref" and the connection exits ([`git@03b4152:upload-pack.c#L644-L647`](https://github.com/git/git/blob/03b4152/upload-pack.c#L644-L647), [`git@03b4152:upload-pack.c#L757-L785`](https://github.com/git/git/blob/03b4152/upload-pack.c#L757-L785)). The server can relax this to one of three tiers: allow requesting the tip of any ref (including hidden refs), allow requesting objects reachable from a ref, or allow requesting any object ([`git@03b4152:upload-pack.c#L52-L60`](https://github.com/git/git/blob/03b4152/upload-pack.c#L52-L60)).

**Why**: once an object ID leaks (for example, appearing in a log, a link, or another repository), if the server allows fetching any object by ID, hidden refs and namespaces become meaningless. Allowing only "advertised" objects by default is the most conservative choice; relaxing to "reachable" or "any" is to support scenarios such as partial clones and on-demand fetching of missing objects (see [[partial-clone-promisor]]).

**Cost**: even the most conservative setting cannot stop the indirect leak described in decision 4.

### 4. An explicit admission: namespaces are not read access control

**Approach**: the security section of the documentation says: the fetch and push protocols are not designed to stop one side from stealing data it was not meant to share with the other; if there is private data that needs protection, the best approach is to put it in another repository; server-side namespaces are ineffective for read access control, and read permission for a namespace should be granted only to clients "you would also be willing to let read the whole repository" ([`git@03b4152:Documentation/transfer-data-leaks.adoc#L1-L30`](https://github.com/git/git/blob/03b4152/Documentation/transfer-data-leaks.adoc#L1-L30)). The documentation lists the known attacks: first, the attacker creates a ref pointing to the target object X inside a namespace it has access to, then fetches it, and the server, believing the attacker "already has" X, sends X back; second, the attacker falsely claims to already have X, inducing the other side to send another object Y as a delta against X, and the delta itself leaks the parts of X that resemble Y (the same section of documentation).

**Why**: this is not a defect of some implementation but a necessity at the design level: have/want negotiation (see [[transport-protocol]]) and delta compression (see [[packfile-and-delta]]) both rest on the assumption that "objects shared by both sides can be referenced and used as a base," and a shared object database makes it impossible to tell from the object database itself whether "the other side really has this object." Git chose to write this into the documentation rather than make a false promise of isolation.

**Cost**: scenarios that genuinely need read isolation between tenants cannot use a shared object database and must pay the cost of duplicated storage.

## Reusable conclusions

- **In multitenancy built from shared content-addressed storage plus logical partitions, the partition isolates only "pointers," not "data"**: as long as the protocol allows "referencing an object" or "diffing against an object," it can be used to probe or steal another tenant's data.
- **Tenants that need read isolation must have physically separate storage**; deduplication can be done only within the same trust domain.
- **Implementing logical partitions with name prefixes** is simplest, and requires that nested semantics compose ("partition, then partition again" is equivalent to "partition all the way at once").
- **Express exceptions in hidden-ref rules with "the last match wins + negation."**
- **By default allow only requests for advertised objects**, and make any relaxation an explicit tier.
- **Write into the documentation the security properties the system cannot provide**; that is more responsible than giving vague hints of isolation.

**When not to copy this**:

- Multiple mutually untrusted tenants (different customers' ledgers, different companies' code) should not share one object database, even with namespaces and hidden refs.
- In scenarios that need per-tenant data deletion (compliant deletion), a shared object database turns "delete one tenant" into "confirm that no other tenant references these objects, then gc," which is both costly and risky.
- For multiple repositories within the same organization that trust each other (for example, a large number of forks), namespaces are a suitable deduplication tool.

## Comparison with AOSA

- V2-006-060, V2-006-061: AOSA explains that identical content necessarily yields the same ID, which is the basis of deduplication and distributed replication. This chapter explains the other side of the same property: when objects with the same ID are shared among multiple tenants, "who owns it" cannot be determined from the object itself, and that is exactly the root of data leakage.
- V2-006-034: AOSA describes how Git requires users to explicitly distinguish local commits from pushed sharing. This chapter's security statement points out that the protocol level does not guarantee "share only what you intend to share."

## Related chapters

- [[git-inspired-architecture]]: multitenancy is the tension between partitioning at the L2 pointer layer and sharing at the L0 content layer; the corresponding pattern chapters are [[pattern-content-addressed-store]] and [[pattern-immutable-core-mutable-pointers]].
- [[transport-protocol]]: why have/want negotiation can be exploited.
- [[packfile-and-delta]]: why a delta leaks similar content.
- [[auditability-checklist]]: read isolation is one of the prerequisites for audit and compliance.
- [[repository-layout]]: a comparison of alternates and namespaces as two sharing methods.
