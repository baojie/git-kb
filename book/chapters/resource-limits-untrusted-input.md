---
id: resource-limits-untrusted-input
type: security
topic: SEC
genes: [GIT-SEC-008]
label: "Resource ceilings: syntactically valid input can still bring you down"
description: "Validating the format of input only answers \"is it legal\", not \"how much will it cost to process\". A perfectly legal input can have thousands of levels of nesting, tens of gigabytes of volume, or references that include each other. Git sets ceilings on \"quantity\" in many places: received packs have a configurable byte limit checked cumulatively during reading; tree traversal depth has a limit whose defaults are determined by measuring the stack on each platform; configuration includes, object database borrowing chains, and bundle listings each have a fixed depth limit; the server can restrict which filter kinds and depths a client may request; keepalive packets are sent during long silent phases; and whether an over-limit input is aborted or skipped depends on whether that input is necessary to complete the task."
---

[[path-and-input-security]] discusses whether the **content** of input is dangerous (path traversal, option injection); [[repository-discovery-trust]] discusses whether the **source** is trustworthy. There is a third dimension: **volume**. A directory tree nested fifty thousand levels deep, a pack that claims to hold four billion objects, two configuration files that include each other — all are impeccable in format, but processing them exhausts the stack, memory, disk, or time. For a system that accepts external input, this class of problem is harder to defend against than a format error, because there is no single "illegal" thing to reject; you can only decide in advance the ceiling for each quantity that can grow without bound. This chapter gathers the scattered ceilings in Git's source and looks at them together; they follow a few common practices. A ledger's entry API, import stream, and sync protocol all need the same list.

## The problem it solves

- A peer can send arbitrarily large data, and the receiver must stop before filling the disk.
- When processing nested structures recursively, the depth is decided by the data; when the depth is too large the process crashes with a stack overflow, a failure that cannot be handled gracefully.
- An indirect relationship where "A references B and B references A" causes an infinite loop.
- A client can ask the server to perform very expensive computation.
- When a phase produces no output for a long time, intermediate proxies and load balancers treat the connection as dead and cut it; conversely, a genuinely stuck connection must also be detectable.
- How large should a ceiling be, and after exceeding it should the input be aborted or skipped?

## Code map

- Received byte ceiling: reading the configuration item ([`git@03b4152:builtin/receive-pack.c#L241-L243`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L241-L243)), passing it to the two paths that write the pack ([`git@03b4152:builtin/receive-pack.c#L2296-L2308`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2296-L2308)); accumulating and checking it inside the read loop, while also checking that the accumulated value itself does not overflow ([`git@03b4152:builtin/index-pack.c#L345-L356`](https://github.com/git/git/blob/03b4152/builtin/index-pack.c#L345-L356), [`git@03b4152:builtin/unpack-objects.c#L97-L102`](https://github.com/git/git/blob/03b4152/builtin/unpack-objects.c#L97-L102)).
- Tree depth ceiling: the default is 512, 1280, or 2048 depending on the platform, with a comment explaining that this is so it exits with an error before a stack overflow occurs ([`git@03b4152:git-compat-util.h#L594-L616`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L594-L616)); the configuration item documentation ([`git@03b4152:Documentation/config/core.adoc#L793-L798`](https://github.com/git/git/blob/03b4152/Documentation/config/core.adoc#L793-L798)); checks at the various recursive traversals ([`git@03b4152:tree.c#L26-L27`](https://github.com/git/git/blob/03b4152/tree.c#L26-L27), [`git@03b4152:list-objects.c#L170-L171`](https://github.com/git/git/blob/03b4152/list-objects.c#L170-L171), [`git@03b4152:tree-walk.c#L447-L447`](https://github.com/git/git/blob/03b4152/tree-walk.c#L447-L447), [`git@03b4152:tree-diff.c#L440-L440`](https://github.com/git/git/blob/03b4152/tree-diff.c#L440-L440)).
- Fixed ceilings on indirection levels: configuration includes are limited to 10 levels, and when exceeded Git reports the two files on the include chain ([`git@03b4152:config.c#L135-L140`](https://github.com/git/git/blob/03b4152/config.c#L135-L140), [`git@03b4152:config.c#L177-L182`](https://github.com/git/git/blob/03b4152/config.c#L177-L182)); an object database borrowing chain deeper than 5 levels has the deeper part ignored ([`git@03b4152:odb.c#L227-L234`](https://github.com/git/git/blob/03b4152/odb.c#L227-L234)); the bundle listing recursion limit is 4 ([`git@03b4152:bundle-uri.c#L748-L748`](https://github.com/git/git/blob/03b4152/bundle-uri.c#L748-L748), [`git@03b4152:bundle-uri.c#L764-L768`](https://github.com/git/git/blob/03b4152/bundle-uri.c#L764-L768)).
- Limiting the computation a peer can request: filters are allowed by kind, and tree-depth filtering can have a maximum depth ([`git@03b4152:upload-pack.c#L1010-L1027`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1010-L1027)).
- Time: the overall timeout under the old protocol is implemented with a timer signal ([`git@03b4152:upload-pack.c#L177-L180`](https://github.com/git/git/blob/03b4152/upload-pack.c#L177-L180)); when there is no output for longer than the keepalive interval while generating a pack, an empty packet is sent over the sideband channel ([`git@03b4152:upload-pack.c#L377-L391`](https://github.com/git/git/blob/03b4152/upload-pack.c#L377-L391), [`git@03b4152:upload-pack.c#L440-L452`](https://github.com/git/git/blob/03b4152/upload-pack.c#L440-L452)); the default interval is 5 seconds ([`git@03b4152:upload-pack.c#L156-L156`](https://github.com/git/git/blob/03b4152/upload-pack.c#L156-L156), [`git@03b4152:builtin/receive-pack.c#L106-L106`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L106-L106)).
- Length of a single entry: an overlong tree entry name is a configurable fsck check, 4096 bytes by default ([`git@03b4152:fsck.c#L26-L26`](https://github.com/git/git/blob/03b4152/fsck.c#L26-L26), [`git@03b4152:fsck.c#L662-L662`](https://github.com/git/git/blob/03b4152/fsck.c#L662-L662)). For the limits on attribute files and attribute lines see [[attributes-per-path-policy]], and for the frame length limit see [[transport-protocol]].

## Key design decisions

### 1. The volume ceiling is checked cumulatively while reading, not after the fact

**Approach**: the receiving end can configure the maximum number of bytes allowed for one push ([`git@03b4152:builtin/receive-pack.c#L241-L243`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L241-L243)). The value is passed to the programs that actually read the data ([`git@03b4152:builtin/receive-pack.c#L2296-L2308`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2296-L2308)), which add up the byte count after each chunk read from the input and abort immediately once the ceiling is exceeded; the same place also checks whether the accumulated value itself would overflow the integer type used ([`git@03b4152:builtin/index-pack.c#L345-L356`](https://github.com/git/git/blob/03b4152/builtin/index-pack.c#L345-L356), [`git@03b4152:builtin/unpack-objects.c#L97-L102`](https://github.com/git/git/blob/03b4152/builtin/unpack-objects.c#L97-L102)).

**Why**: the size a peer declares is untrustworthy and often not declared at all; the only reliable number is the one you count yourself. Checking inside the read loop means over-limit data is truncated after at most one more buffer is read, and never lands on disk first. Together with the push quarantine (see [[transport-protocol]]), truncated data does not remain in the official object database. The overflow check on the accumulator is there because a counter wrap would disable the ceiling check itself (see the overflow-checking conventions in [[c-api-hygiene]]).

**Cost**: there is no ceiling by default; the operator must set one explicitly. The ceiling applies to transmitted bytes, and a highly compressed input can be much larger after decompression, which needs separate protection.

### 2. Recursion depth must have a ceiling, set before the stack overflows

**Approach**: the several recursions that traverse tree objects carry a depth parameter and return an error or abort when the repository's configured ceiling is exceeded ([`git@03b4152:tree.c#L26-L27`](https://github.com/git/git/blob/03b4152/tree.c#L26-L27), [`git@03b4152:list-objects.c#L170-L171`](https://github.com/git/git/blob/03b4152/list-objects.c#L170-L171), [`git@03b4152:tree-walk.c#L447-L447`](https://github.com/git/git/blob/03b4152/tree-walk.c#L447-L447), [`git@03b4152:tree-diff.c#L440-L440`](https://github.com/git/git/blob/03b4152/tree-diff.c#L440-L440)). The default varies by platform: generally 2048, but 512 or 1280 for Windows builds with certain compilers; the comment records why: those environments have less stack, and measurements show a stack overflow at deeper levels, so the value is set low enough that Git can exit with an error before the overflow ([`git@03b4152:git-compat-util.h#L594-L616`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L594-L616)). The documentation describes it as a failsafe that normally needs no adjustment ([`git@03b4152:Documentation/config/core.adoc#L793-L798`](https://github.com/git/git/blob/03b4152/Documentation/config/core.adoc#L793-L798)).

**Why**: a stack overflow is not a catchable error: the process crashes outright, with no cleanup and no error message, and on a server it can be used to repeatedly kill the process. Turning "recursion depth decided by data" into an explicit counter with a ceiling turns a crash into an ordinary, reportable failure. The value is not chosen by feel but by "how deep this platform's stack can actually bear," which is why it varies by platform. Normal project directory depth is far below these values, so the ceiling does not affect legitimate use.

**Cost**: every recursion site must remember to carry and check the depth; missing one leaves a gap. The ceiling relates to the stack actually used per recursion level, so if a code change makes the stack frame larger, the old ceiling may no longer be safe.

### 3. Every "can point to another" relationship has a level ceiling

**Approach**: a configuration file can include other configuration files, at most 10 levels deep; when exceeded, Git aborts and names which file is including which ([`git@03b4152:config.c#L135-L140`](https://github.com/git/git/blob/03b4152/config.c#L135-L140), [`git@03b4152:config.c#L177-L182`](https://github.com/git/git/blob/03b4152/config.c#L177-L182)). An object database can borrow from another, and the borrowed one can borrow again; beyond 5 levels Git reports an error and ignores the deeper part, while what has already been added is used as usual ([`git@03b4152:odb.c#L227-L234`](https://github.com/git/git/blob/03b4152/odb.c#L227-L234)). A bundle listing can point to another listing, with a recursion limit of 4; when exceeded, it warns and returns failure ([`git@03b4152:bundle-uri.c#L748-L748`](https://github.com/git/git/blob/03b4152/bundle-uri.c#L748-L748), [`git@03b4152:bundle-uri.c#L764-L768`](https://github.com/git/git/blob/03b4152/bundle-uri.c#L764-L768)).

**Why**: indirection is the source of cycles and exponential blowup. Detecting cycles requires remembering every visited node and comparing normalized forms (the same file can have many spellings), which is both complex and easy to get wrong; a small fixed level ceiling solves both cycles and excessive depth with nothing but a counter. Legitimate use rarely exceeds two or three levels, so a one- or two-digit ceiling is enough.

**Cost**: the fixed ceiling is hard-coded, so a user who genuinely needs more cannot adjust it; the level ceiling limits depth, but if each level can expand into many entries, the total can still be large.

### 4. Whether to abort or skip after exceeding a ceiling depends on whether that input is necessary

**Approach**: the same kind of overrun is handled differently. An over-deep configuration include aborts the whole command; push data exceeding the volume ceiling aborts the receive; a tree that is too deep aborts the traversal. But an over-deep object database borrowing chain merely ignores the deeper part and continues; an over-deep bundle listing recursion warns and gives up that optimization path (see the references above).

**Why**: the difference is "is the result still correct without this input?" If the configuration cannot be read completely, later behavior may differ completely from the user's intent, so it must stop; a tree that was not fully traversed cannot be treated as fully traversed. Borrowed object databases and bundles are merely ways to obtain objects: without them, if an object truly cannot be found, an error will naturally occur later; if it can be found, the result is still correct. This is the same judgment as "when the premise of an optimization does not hold, fall back to the correct but slower path" in [[sparse-checkout-and-cone]] and [[fsmonitor-and-untracked-cache]].

**Cost**: on the "warn and continue" path, the user may not notice the warning, and the error encountered later (object not found) is far from the real cause.

### 5. How much computation a peer can make you do also needs a ceiling

**Approach**: partial-clone filters are specified by the client and executed by the server. The server can allow or forbid each filter kind individually, with unconfigured kinds handled by an overall default; for the "filter by tree depth" kind it can also set the maximum allowed depth, returning an error to the client when exceeded ([`git@03b4152:upload-pack.c#L1010-L1027`](https://github.com/git/git/blob/03b4152/upload-pack.c#L1010-L1027)).

**Why**: different filters differ greatly in cost: some only need the type or size of an object, others require the server to traverse every tree level by level. Letting the client choose freely is letting anyone require the server to do the most expensive kind of computation, and it also prevents the use of precomputed bitmaps (see [[partial-clone-promisor]]). Allowing by kind and limiting the parameter range for kinds that have parameters turns "which computations we offer externally" into an explicit decision of the operator.

**Cost**: the filter allowlist is permissive by default and must be tightened by the operator; a rejected client can only fall back to a full clone.

### 6. Time: an overall timeout, and a heartbeat during quiet phases

**Approach**: under the old protocol the server can set an overall timeout, implemented with a timer signal and reset after each completed step ([`git@03b4152:upload-pack.c#L177-L180`](https://github.com/git/git/blob/03b4152/upload-pack.c#L177-L180)). Separately, the server may produce no output for a long time while computing which objects to send; then, every keepalive interval (5 seconds by default), if no data has been sent, it sends an empty data packet over the sideband channel; the source comment notes that a client that did not negotiate the sideband channel is out of luck, because the protocol has nowhere else to speak ([`git@03b4152:upload-pack.c#L377-L391`](https://github.com/git/git/blob/03b4152/upload-pack.c#L377-L391), [`git@03b4152:upload-pack.c#L440-L452`](https://github.com/git/git/blob/03b4152/upload-pack.c#L440-L452), [`git@03b4152:upload-pack.c#L156-L156`](https://github.com/git/git/blob/03b4152/upload-pack.c#L156-L156)). The receiving end of a push has a keepalive too, used during phases when hooks run for a long time ([`git@03b4152:builtin/receive-pack.c#L106-L106`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L106-L106)).

**Why**: time is the most easily overlooked resource. A timeout protects yourself: a peer that opens a connection and then says nothing would otherwise occupy a process forever. A keepalive protects the connection: clients and servers are usually separated by proxies and load balancers that cut long-idle connections, and "the server is computing hard" looks no different at the network level from "it is dead." An empty packet carries no information; it only proves the connection is alive, and it borrows the existing sideband channel without changing the protocol.

**Cost**: a keepalive makes "genuinely stuck" look the same to the client as "still computing," since packets keep arriving; so a keepalive is suitable only for phases where the sender really is making progress, and cannot replace monitoring of progress itself.

## Reusable conclusions

- **List every quantity that "is decided by input and can grow without bound"**: bytes, entry count, nesting depth, indirection levels, single-entry length, computation, time; decide a ceiling for each.
- **Check the volume ceiling cumulatively while reading**, without relying on the peer's declaration; protect the counter itself against overflow.
- **Count recursion depth explicitly**, set the ceiling before the crash, and derive the value from measurements of the runtime environment.
- **Give indirection a small fixed level ceiling**; it solves cycles and excessive depth at once, more simply and reliably than cycle detection.
- **Classify over-limit handling by "is this input necessary for a correct result"**: abort when necessary, warn and skip when it is only an optimization path.
- **Allow the computation a peer can trigger by tier**, and limit the parameter range for kinds that have parameters.
- **In time, have both a timeout and a voluntary heartbeat during long quiet phases.**
- **A ceiling should have a name, documentation, and a message that says which ceiling was exceeded.**

**When not to copy this**:

- When input comes entirely from an upstream you control and other layers already enforce quotas, setting a ceiling for each item is unnecessary complexity; just keep the ceilings that prevent crashes, such as recursion depth.
- A ledger's entry API is not suited to "warn and skip": if any record in a batch is discarded for exceeding a ceiling, the whole batch should fail and leave a record, or the accounts will quietly become incomplete (see [[auditability-checklist]]).
- Fixed hard-coded ceilings are unsuited to multitenant platforms whose scale varies enormously; those need per-tenant adjustable quotas plus usage metering and alerting.

## Comparison with AOSA

- AOSA's Git chapter does not discuss resource ceilings against untrusted input (an outside-the-book perspective); most of these limits were added gradually after Git became widely hosted.
- V2-006-033: AOSA describes how a public repository makes a push visible only after validating it. The volume ceiling on this chapter, together with the quarantine, ensures that "data that fails validation or exceeds a limit does not remain in the repository."

## Related chapters

- [[git-inspired-architecture]]: resource ceilings are a protection every layer that accepts external input needs.
- [[path-and-input-security]]: validation at the level of input content.
- [[repository-discovery-trust]]: trust at the level of input source.
- [[transport-protocol]]: frame length limit, sideband channel, and quarantine.
- [[attributes-per-path-policy]]: length limits for attribute files and attribute lines.
- [[partial-clone-promisor]]: filters and their cost on the server.
- [[config-system]]: configuration includes.
- [[c-api-hygiene]]: overflow checks in size arithmetic.
- [[portability-compat-layer]]: another example of a ceiling that varies by platform.
- Redis code-level dossier: [Pattern: Bounded Buffers and Backpressure](https://redis.memify.wiki/#/wiki/pattern-bounded-buffer-backpressure) — per-class output limits and client eviction under memory pressure.
