---
id: GIT-PRAC-001
topic: PRAC
checklist_row: 36
title: "Error reporting conventions"
chapters: [error-handling-conventions]
description: "Classify each failure by whose fault it is with a fixed prefix and exit code, let libraries report while the entry point decides the consequence, funnel every report through one filtered exit point, make the handler replaceable per runtime, and guard the error path against recursion."
born: 2026-11-30
---

## The design question

A low-level function is called both by a command that should exit on failure and by one that should try another path, a script needs exit codes that distinguish a usage mistake from a runtime failure and a crash, and messages may carry untrusted data. Who is allowed to report an error, who decides whether the process ends, and how do you keep messages safe and machine-filterable?

## Git's answer

Git classifies a failure by whose fault it is and fixes the outcome per class: `BUG` for an internal defect (carries file and line, aborts), `die` for a fatal application error (`fatal:`, exit 128), `usage` for a command-line mistake (exit 129), `error` for a non-fatal library error (prints, returns -1), `warning` for a workable-around anomaly, and `advice` as separately turn-off-able hints. Every level funnels through one exit point that assembles a fixed-size buffer, replaces control characters with `?`, records the same content into trace2, and writes once.

The handler is a replaceable function pointer, so a child between fork and exec or an asynchronous task can swap it for one suited to its environment. Libraries only report: functions return a negative value, and increasingly write the full message into a caller-supplied `struct strbuf *err`, leaving the caller to print it, pass it to `die`, or discard it. The error path itself is failure-proof: a `die` reached while a `die` is being handled is detected and exits directly. Message style is also written down: no period, lowercase start, the object in single quotes, translated for human-facing commands and not for machine output.

## Evidence

- `git@03b4152:Documentation/technical/api-error-handling.adoc#L1-L49` — the levels with their prefixes and exit codes, all recorded into trace2.
- `git@03b4152:usage.c#L12-L38` — one exit point replaces control characters with `?` and outputs with a single write.
- `git@03b4152:usage.c#L279-L299` — `error` prints the message and returns -1 so callers can propagate it.
- `git@03b4152:Documentation/technical/api-error-handling.adoc#L60-L103` — library functions return negative and may write the message into a caller-supplied buffer.
- `git@03b4152:run-command.c#L791-L797` — the error handler is replaced in the child process between fork and exec.
- `git@03b4152:usage.c#L104-L124` — re-entering `die` while a `die` is being handled is detected and exits directly.

## Cost

Every error site has to be classified, and a wrong classification misleads its audience. The library convention is not uniform: some functions return -1, others a more specific value, some print themselves, others leave it to the caller, and `errno` is often meaningless, so each must be read before use. The handler is process-wide global state, which sits badly with threading and embedding. The recursion message is terse and may mask the original error. Hints and their configuration keys keep growing, and hint text is not a stable interface.

## When not to

- A newly written library should not start from a global handler that exits; have every function return an error with context from the start and treat global replacement only as a transitional device.
- In a long-running service, "fatal error means exit the process" turns one request's problem into an outage; scope fatality to a single request or task.
- On a ledger write path, a bare "print and return -1" is not enough: state explicitly whether the write took effect and record the result in the audit log.

## Related genes

- [GIT-CONC-002](GIT-CONC-002-process-first-parallelism.md) — process isolation limits a child's `die` to itself.
- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — filtering untrusted content before output is why the exit point escapes control characters.
- [GIT-PRAC-003](GIT-PRAC-003-compile-time-discipline.md) — conventions such as these depend on review and mechanical enforcement.
- [GIT-STOR-002](GIT-STOR-002-durability-fsync.md) — a durable write must report whether it succeeded, which plain error returns cannot always express.
