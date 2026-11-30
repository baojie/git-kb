---
id: GIT-SEC-008
topic: SEC
checklist_row: 46
title: "Resource ceilings for unbounded input"
chapters: [resource-limits-untrusted-input]
description: "Put a named ceiling on every quantity that input can grow without bound: count received bytes cumulatively while reading and guard the counter against overflow, give recursion an explicit depth limit derived from the platform's stack, give indirection a small fixed level limit, cap the computation a peer can request, and add a timeout plus a heartbeat."
born: 2026-11-30
---

## The design question

Validating that input is legal says nothing about what it costs to process. A perfectly legal input can nest tens of thousands of levels deep, claim gigabytes, or make two files include each other, exhausting the stack, memory, disk, or time. There is no single illegal thing to reject, so the only defense is to decide in advance a ceiling for each quantity that can grow without bound, and to decide whether an over-limit input aborts or is skipped.

## Git's answer

Each unbounded quantity has a named ceiling. The receiving side can set a maximum number of bytes per push, and the reader sums the bytes as it reads, aborting as soon as the ceiling is passed and also checking that the accumulator itself does not overflow. Recursive tree traversal carries an explicit depth and aborts when it exceeds a configured maximum; the default differs by platform, 512, 1280, or 2048, chosen by measurement so the process can exit with an error before a stack overflow. Every relationship that can point to another has a small fixed level limit: configuration includes at ten levels, an object database borrowing chain at five before the deeper part is ignored, a bundle listing recursion at four.

The server can restrict the computation a client triggers by allowing filter kinds individually and capping the maximum depth of tree-depth filtering. Time is covered both ways: an overall timeout, and an empty keepalive packet over the sideband channel during long silent phases so proxies do not cut the connection. Handling differs by necessity: an over-deep configuration include or an over-limit push aborts, a tree that is too deep aborts, but an over-deep borrow chain or bundle listing is skipped because the result stays correct through another path.

## Evidence

- `git@03b4152:builtin/receive-pack.c#L241-L243` — the maximum received bytes is a configuration item.
- `git@03b4152:builtin/index-pack.c#L345-L356` — bytes are summed during reading and the read aborts past the ceiling.
- `git@03b4152:git-compat-util.h#L594-L616` — the tree depth default varies by platform so it errors before the stack overflows.
- `git@03b4152:config.c#L135-L140` — configuration includes are limited to ten levels.
- `git@03b4152:odb.c#L227-L234` — an object database borrow chain deeper than five levels is ignored.
- `git@03b4152:upload-pack.c#L1010-L1027` — the server allows filter kinds individually and caps tree-depth filtering.
- `git@03b4152:upload-pack.c#L377-L391` — an empty keepalive packet is sent over sideband during a long silent phase.

## Cost

There is no byte ceiling by default; the operator must set one. The ceiling counts transmitted bytes, and a highly compressed input can be much larger after decompression. Every recursion site must remember to carry and check the depth, and a code change that enlarges the stack frame can make an old ceiling unsafe. Fixed level ceilings are hard-coded, so a user who genuinely needs more cannot adjust them, and a level limit does not bound total size when each level expands into many entries. On the warn-and-skip path the warning is easily missed, and the later error is far from the real cause. The filter allowlist is permissive by default.

## When not to

- Input comes entirely from a controlled upstream and other layers already enforce quotas: set only the ceilings that prevent crashes, such as recursion depth.
- A ledger entry API: warn-and-skip is wrong, because a discarded record quietly makes the books incomplete; fail the whole batch and leave a record.
- A multitenant platform whose scale varies enormously: fixed hard-coded ceilings do not fit; use per-tenant adjustable quotas with usage metering and alerting.

## Related genes

- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — the content-level validation this volume dimension complements.
- [GIT-SEC-007](GIT-SEC-007-discovery-and-config-trust.md) — the source-trust check, the other input dimension.
- [GIT-PRAC-002](GIT-PRAC-002-portability-layer.md) — ceilings derived by measuring each platform, the same portability practice.
- [GIT-PERF-001](GIT-PERF-001-sparse-subset-materialization.md) — the filter kinds whose server-side cost the caps limit.
