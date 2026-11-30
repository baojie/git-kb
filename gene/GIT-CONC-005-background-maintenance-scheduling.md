---
id: GIT-CONC-005
topic: CONC
checklist_row: 44
title: "Who starts background maintenance"
chapters: [background-maintenance-scheduling]
description: "Trigger tidying opportunistically when a foreground command finishes, detaching after the small synchronous part, then hand periodic triggering to the operating system scheduler through a backend table over one registry, keep one run per repository by skipping quietly on a held lock, and spread trigger times with a random minute."
born: 2026-11-30
---

## The design question

A system that makes writes cheap and defers tidying must be triggered by something, but if the trigger sits inside user commands it makes them slow, and if it fires only on use, idle repositories never get tidied while busy ones are interrupted repeatedly. A resident daemon would solve it but adds a component to install, monitor, and upgrade. The design question is who starts maintenance, and when, without owning a daemon.

## Git's answer

There are two triggers, and they are mutually exclusive. The first is a foreground check: commands such as commit and fetch call automatic maintenance when they finish, with an "auto" flag that makes each task first apply its own condition and do nothing in most cases. Each task has two halves: a small foreground half that must complete before the caller returns, and a bulk background half that runs after detaching from the terminal; if detaching fails the work continues in the foreground, so backgrounding is an optimization not a correctness requirement. Failures of the detached process are brought back through a log that the next automatic run reads and surfaces.

The second trigger registers with the operating system's scheduler through a backend table of cron, systemd timers, launchctl, and schtasks, each providing "is it available" and "update the schedule". Only three fixed trigger points are registered, hourly, daily, and weekly, and the actual tasks are decided at runtime by a policy table over every repository listed in one global configuration key. Registering scheduled maintenance turns the foreground trigger off and switches the policy to incremental. A per-repository lock keeps one run at a time, and because maintenance is best effort it returns success and skips quietly when the lock is held, which also cuts off recursive triggering. The trigger minute is random, and the cron backend replaces only the region between its own markers.

## Evidence

- `git@03b4152:run-command.c#L1956-L1985` — commands call automatic maintenance on exit and ask to detach by default.
- `git@03b4152:builtin/gc.c#L1270-L1287` — each task has a foreground half and a background half.
- `git@03b4152:builtin/gc.c#L1392-L1436` — a pass takes the repository lock and returns success when it cannot.
- `git@03b4152:builtin/gc.c#L2860-L2894` — the scheduler backend table with availability and update functions.
- `git@03b4152:builtin/gc.c#L1708-L1766` — registration turns off foreground auto maintenance and adds the path to the global registry.
- `git@03b4152:builtin/gc.c#L1974-L1981` — the trigger minute is chosen at random.
- `git@03b4152:builtin/gc.c#L2440-L2540` — the cron backend replaces only its marked region.

## Cost

Tidying cost is spread onto user commands, read-only operations never trigger it, and the condition check itself is not cheap on very large repositories. A detached failure is invisible to the user unless a log brings it back, and the detached process still consumes resources. Behavior depends on the reliability of the external scheduler, so when it is disabled or the user session is not logged in, maintenance stops silently. If registration succeeds but the scheduler never runs, a repository gets no maintenance and nothing warns. The registry can hold stale paths, and a hung run holding the lock silently skips all later runs. The random minute is fixed at registration.

## When not to

- A host with a centralized operations system: do not let every repository register itself; use a central job system with queueing, rate limiting, and monitoring.
- Missing maintenance affects correctness rather than performance: do not adopt silently-skip-when-locked and no warning when the scheduler did not run; monitor the time of the last successful run.
- Periodic ledger jobs such as archiving and reconciliation with compliance deadlines: use an audited job scheduler, not best-effort background tidying.

## Related genes

- [GIT-STOR-001](GIT-STOR-001-deletion-and-gc.md) — the task table and cadence policy this scheduling triggers.
- [GIT-CONC-004](GIT-CONC-004-lockfile-atomic-update.md) — the lock protocol and why best-effort work skips instead of failing.
- [GIT-CONC-002](GIT-CONC-002-process-first-parallelism.md) — the child-process and detach mechanics used for the background half.
- [GIT-PRAC-002](GIT-PRAC-002-portability-layer.md) — the define-interface-then-backends pattern reused for the schedulers.
