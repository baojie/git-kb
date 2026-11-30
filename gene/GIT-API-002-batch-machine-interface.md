---
id: GIT-API-002
topic: API
checklist_row: 51
title: "A batch interface for programs"
chapters: [batch-interfaces-for-machines]
description: "Turn the command-line program into a long-running reader of a command stream: one request one answer in order, misses as data, caller-chosen flush, and whole-batch atomic writes with an optional two-phase handshake."
born: 2026-11-30
---

## The design question

Scripts and services call the tool thousands of times, so starting one process per operation costs more than the operation itself and leaves no way to make several writes succeed or fail together. A library binding or a network service would fix speed, but neither fits a tool that must stay usable from any language and must not leak its internal state. What shape makes a program-facing interface both fast and transactionally composable?

## Git's answer

Git keeps the command-line program but lets it run as a small service over pipes. `cat-file --batch-command` reads one command per line, dispatches through a static command table (`contents`, `info`, `flush`, `mailmap`, `remote-object-info`), and writes one answer stretch per request in request order. The default frame is the object name, type, and size, then exactly that many bytes, so binary content needs no escaping; a miss is a normal answer in a fixed format rather than an error. Output is flushed after each request unless the caller chose buffering, in which case commands are queued and executed only on an explicit `flush`. `update-ref --stdin` adds the write side: every command may carry the expected old value and a `verify` command checks without modifying; the whole batch takes effect atomically only if all refs can be locked with matching old values, and a partial-failure mode must be chosen explicitly and tolerates only input-level errors. Transaction verbs `start`, `prepare`, `commit`, and `abort` form a four-state machine with an immediate `ok` receipt per step, so the caller can take part in a larger two-phase commit; a session that declared a transaction aborts when its input ends without a commit. Both commands offer a NUL-separated mode, used for input and output alike, for names containing arbitrary bytes.

## Evidence

- `git@03b4152:builtin/cat-file.c#L924-L987` — the loop reads commands, matches them against the table, and queues them in buffered mode.
- `git@03b4152:Documentation/git-cat-file.adoc#L358-L379` — the output frame gives the size before the content and returns one fixed missing line on a miss.
- `git@03b4152:builtin/cat-file.c#L888-L901` — `flush` is accepted only in the mode that queues commands.
- `git@03b4152:Documentation/git-update-ref.adoc#L42-L68` — all commands execute together, and partial failure is a separate explicit mode.
- `git@03b4152:builtin/update-ref.c#L695-L808` — the four-state machine commits in the open state and aborts a declared transaction when input ends.
- `git@03b4152:builtin/update-ref.c#L662-L693` — the command table records each command's argument count and target state.

## Cost

One process serves commands serially, so parallelism needs several processes, and the caller must get pipe buffering right or deadlock. Strict in-order answers rule out out-of-order completion. A prepared transaction holds locks and can block other writers until the caller decides; two-phase commit's partial-failure window is handed to the caller rather than removed. Forgetting to `flush` means no answer ever arrives, and a failed batch leaves no trace in this interface.

## When not to

- Concurrency, multiplexing, or out-of-order answers are required: use a protocol that carries request identifiers.
- Caller and callee are on different machines, or authentication and rate limiting are needed: a real service interface is required.
- The caller is untrusted or may lose contact for a long time: exposing the prepared state lets it hold locks; keep the transaction server-controlled or time it out.
- Audit is mandatory: add a durable record of every batch and its result, including rejected batches.

## Related genes

- [GIT-API-001](GIT-API-001-stable-interface-format-and-protocol.md) — the machine-facing interface this one scales from one call to a stream.
- [GIT-CONC-001](GIT-CONC-001-ref-cas-conflict-detection.md) — the expected-old-value check carried into every batch write.
- [GIT-TXN-001](GIT-TXN-001-resumable-multi-step-operations.md) — the session that can be interrupted and resumed, as seen from the client side.
- [GIT-PRAC-001](GIT-PRAC-001-error-reporting-conventions.md) — why the process boundary keeps exit-on-error out of the caller.
