---
id: background-maintenance-scheduling
type: scale
topic: CONC
genes: [GIT-CONC-005]
label: "Who Triggers Background Maintenance: Do It Opportunistically, Borrow the System Scheduler, Never Stay Resident"
description: "Git has no daemon, yet it needs to pack, collect garbage, and refresh indexes periodically. It covers this with two kinds of trigger: a foreground command checks once as it finishes (doing the small part that must complete synchronously, then detaching from the terminal to do the rest in the background), or records a job with the operating system's own scheduler (launchd, systemd timers, cron, Windows Task Scheduler), which fires hourly, daily, and weekly and runs over every registered repository; enabling scheduled maintenance turns off the foreground trigger; a per-repository lock file keeps only one maintenance run at a time and silently skips when the lock is held; the trigger minute is chosen at random to spread the peak; when writing into someone else's schedule configuration, Git touches only the section it marked."
---
[[gc-and-repack]] explains what maintenance does (a task table) and how often each task runs (a policy table). This chapter answers the remaining question: **who starts these tasks, and when**. Any system that makes writes cheap and defers tidying up (log-structured storage, content-addressed storage, databases with tombstones) has this problem, and the answer often decides the system's operational shape: whether it needs a resident process, whether idle repositories ever get attention, and whether tidying competes for resources when the user is busiest. Git's choice is distinctive: it never introduces a daemon of its own; instead it first relies on "foreground commands doing it opportunistically", and once the scale grows it outsources the periodic trigger to the operating system's existing scheduler.

## The problem it solves

- Tidying must be triggered by something, but Git is a set of commands that exit when done and has no resident process.
- Putting the trigger inside user commands makes a commit or a fetch inexplicably slow.
- Triggering only on user action means repositories that are not used for a long time never get tidied; and large repositories with frequent user activity get interrupted over and over.
- A machine has many repositories and each one needs attention.
- The same repository must not run two maintenance processes at once.
- Many machines starting maintenance on the hour and hitting the same server form a spike.
- Every operating system's scheduling mechanism is different.

## Code map

- Foreground trigger: several commands call automatic maintenance when they finish; it can be turned off by configuration; by default it asks to detach from the terminal and run in the background ([`git@03b4152:run-command.c#L1956-L1985`](https://github.com/git/git/blob/03b4152/run-command.c#L1956-L1985)).
- The foreground and background halves of a task: the work that must complete before detaching and the work done only after detaching are two functions of the task ([`git@03b4152:builtin/gc.c#L1270-L1287`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1270-L1287)).
- Running one maintenance pass: take the repository-level lock first, skip if it cannot be taken; run the foreground half of each task in turn, detach from the terminal, run the background halves, and finally release the lock ([`git@03b4152:builtin/gc.c#L1392-L1436`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1392-L1436)).
- Registering a repository: turn off that repository's foreground automatic maintenance, set the default policy, and add the repository path to the multivalued global configuration key `maintenance.repo` ([`git@03b4152:builtin/gc.c#L1708-L1766`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1708-L1766)).
- Scheduler backend table: cron, systemd timers, launchctl, schtasks, each with two functions, "is it available" and "update the schedule" ([`git@03b4152:builtin/gc.c#L2860-L2894`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2860-L2894)); the automatic selection rules ([`git@03b4152:builtin/gc.c#L2932-L2954`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2932-L2954)).
- Updating the schedule: take the lock; first remove its own entries from every other available scheduler, then register with the chosen one ([`git@03b4152:builtin/gc.c#L2968-L3006`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2968-L3006)).
- The cron backend: replace only the region between the start and end markers, writing three commands for hourly, daily, and weekly, whose content is "run scheduled maintenance for all registered repositories" ([`git@03b4152:builtin/gc.c#L2440-L2540`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2440-L2540)); the trigger minute is random ([`git@03b4152:builtin/gc.c#L1974-L1981`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1974-L1981)).

## Key design decisions

### 1. The first trigger: a quick check as a foreground command finishes

**Approach**: Commands such as commit, fetch, merge, rebase, and receive-push call automatic maintenance after finishing their own work. It starts a maintenance child process with an "auto" flag; that flag makes each task first use its own condition function to decide whether running is necessary. Configuration can turn it off entirely ([`git@03b4152:run-command.c#L1956-L1985`](https://github.com/git/git/blob/03b4152/run-command.c#L1956-L1985)).

**Why**: This scheme needs no installation step and no resident process: as long as a repository is being used it gets tidied, and the rate at which a repository produces garbage is proportional to how often it is used, so the trigger frequency matches the need naturally. Checking the condition before doing the work means that in the vast majority of cases the call costs only a little checking.

**Cost**: The cost of tidying is spread onto user commands; read-only operations do not trigger it, so repositories that have been read-only or idle for a long time get no attention; and the condition check itself is not cheap in very large repositories.

### 2. Do the small synchronous part first, then detach from the terminal for the rest

**Approach**: Each maintenance task can have two functions: a foreground half and a background half. The source comment explains that the foreground half should not contain work that may run for a long time, because it blocks the caller; the background half runs after the process has detached from the terminal, and runs in the foreground when detaching is not done ([`git@03b4152:builtin/gc.c#L1270-L1287`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1270-L1287)). The order of execution is: the foreground half of all tasks, then detach, then the background half of all tasks; if detaching fails that is fine, and the work continues in the foreground ([`git@03b4152:builtin/gc.c#L1392-L1436`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1392-L1436)). Automatic maintenance asks to detach by default ([`git@03b4152:run-command.c#L1956-L1985`](https://github.com/git/git/blob/03b4152/run-command.c#L1956-L1985)).

**Why**: The user's command should give the terminal back as soon as possible, but some tidying steps, if not completed before returning, could let the very next command see an inconsistent state or wait on the background work. Splitting the task into "the little bit that must be done now" and "the bulk that can be done slowly later" satisfies both ends: the user barely feels a delay, and the heavy work happens in the background. "Continue in the foreground if detaching fails" shows that backgrounding is only an optimization, not a precondition for correctness.

**Cost**: Users do not see failures of the background process, so another mechanism must bring errors back to the next command: a background gc leaves its error output in `gc.log`, and the next automatic gc reads it first, refuses to run again while the retention period lasts, and shows the contents to the user ([`git@03b4152:builtin/gc.c#L492-L533`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L492-L533)); and the detached process still consumes machine resources, possibly competing with what the user does next.

### 3. The second trigger: register with the system scheduler instead of staying resident

**Approach**: `maintenance start` registers periodic jobs with the operating system's own scheduling mechanism. The backends are a table: cron, systemd timers, macOS launchctl, Windows schtasks, each providing "is it available" and "update the schedule" ([`git@03b4152:builtin/gc.c#L2860-L2894`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2860-L2894)). When none is specified, one is chosen automatically by platform: launchctl on macOS, schtasks on Windows, systemd timers first and then cron on Linux ([`git@03b4152:builtin/gc.c#L2932-L2954`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2932-L2954)). What is registered is three trigger points, hourly, daily, and weekly, each running the same command with a frequency argument ([`git@03b4152:builtin/gc.c#L2440-L2540`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2440-L2540)).

**Why**: Periodic execution is a problem operating systems solved long ago: start at boot, catch up after sleep and wake, logging, permissions, resource limits, all handled maturely by each platform's scheduler. Writing a resident process by hand would mean redoing all of that and adding one more component to monitor and upgrade. Outsource "when to run" and keep only "what to run": what gets triggered is still an ordinary command that exits when done. Registering only three fixed trigger points, with the actual tasks decided at runtime by the policy table (see [[gc-and-repack]]), means the scheduler configuration rarely needs to change. Making the backends a table is another example of "define the interface first, then write the backends" from [[portability-compat-layer]].

**Cost**: Behavior depends on the reliability and configuration of the external scheduler; when the machine is off for a long time, the user session is not logged in, or the scheduler is disabled, maintenance stops silently (see [[scalar-opinionated-defaults]]); and the four backends do not have exactly the same semantics.

### 4. The two triggers are mutually exclusive: registering scheduled maintenance turns off the foreground trigger

**Approach**: When a repository is registered for scheduled maintenance, the first thing is to turn its foreground automatic maintenance off, then to set the policy to the incremental one if it is not already set, and only then to write the path into the registry ([`git@03b4152:builtin/gc.c#L1708-L1766`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1708-L1766)).

**Why**: The two triggers serve different scales. A small repository is served well by the foreground opportunistic check; on a large repository a full maintenance pass can take minutes, and putting it after a user command both interrupts the work and wastes it (having just finished, it is triggered again by the next command's check). Since scheduled background maintenance already exists, the foreground trigger brings only downsides, so it is turned off as well, rather than making the user remember to change another setting. The default policy switches accordingly to an incremental way that favors "small steps, frequent, cheap".

**Cost**: If the scheduler is not actually running after registration, the repository gets no maintenance at all, and nothing warns about it.

### 5. One global registry, one command that walks all repositories

**Approach**: The paths of maintained repositories live in the user-level global configuration key `maintenance.repo`, a multivalued key, and registration is idempotent: if it is already there it is not added again ([`git@03b4152:builtin/gc.c#L1708-L1766`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1708-L1766)). The command registered with the scheduler does not target one repository; it is "run scheduled maintenance for every repository under this key", and if one repository fails it continues with the rest ([`git@03b4152:builtin/gc.c#L2440-L2540`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2440-L2540)).

**Why**: The number of entries in the scheduler is fixed at three, independent of the number of repositories; adding or removing a repository changes one line of configuration and never touches the scheduler again. The repository list lives in an ordinary configuration file, which users can inspect and edit by hand and which other tools can read (Scalar reuses it that way). Continuing after a failure ensures that one broken or deleted repository does not block the others.

**Cost**: Paths in the list can go stale (a repository moved or deleted) and need periodic cleanup; all repositories are processed one after another at the same moment, so with many repositories a single round can be long.

### 6. One maintenance run per repository at a time; skip quietly when the lock is held

**Approach**: A maintenance pass takes a lock file in the object directory at its start; if it cannot take it, it returns success immediately and gives a warning only in non-auto, non-quiet mode. The source comment explains that in auto mode a failure to take the lock is most likely caused by a recursive call, so no error is reported ([`git@03b4152:builtin/gc.c#L1392-L1436`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1392-L1436)). Updating the schedule uses a different lock, and when it cannot be taken the message says it may be left over from an earlier crash and needs manual deletion ([`git@03b4152:builtin/gc.c#L2968-L3006`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2968-L3006)).

**Why**: Maintenance is best-effort work; if it is not done this time, it will be done at the next trigger. Rather than queueing and waiting, it gives up this round. This contrasts with operations that modify data: those must fail clearly when they cannot take the lock (see [[lockfile-discipline]]). A maintenance process itself invokes other Git commands, and those commands try to trigger automatic maintenance when they finish; "quietly return when the lock is held" cuts off exactly this recursion.

**Cost**: If one maintenance run hangs and the lock stays, all later maintenance is silently skipped; a stale lock also needs manual handling.

### 7. Trigger times are spread randomly, and someone else's configuration only gets its own section changed

**Approach**: When registering the scheduled job, the trigger minute is chosen at random between 0 and 59 (fixed in the test environment) ([`git@03b4152:builtin/gc.c#L1974-L1981`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L1974-L1981)). The cron backend reads the user's existing crontab, drops the old region between the start and end marker lines, keeps the rest as it is, and appends the new region together with a comment that "this section is generated by Git and changes may be overwritten" ([`git@03b4152:builtin/gc.c#L2440-L2540`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2440-L2540)). Before enabling a scheduler, its own entries are removed from every other available scheduler ([`git@03b4152:builtin/gc.c#L2968-L3006`](https://github.com/git/git/blob/03b4152/builtin/gc.c#L2968-L3006)).

**Why**: Maintenance tasks include prefetching, which contacts a remote. If every machine triggered on the hour, the hosting service would face a spike every hour; a random minute per machine spreads the load, and no coordination is needed. The crontab is a file shared with the user and other programs, and Git is only one of its users: marking out its own region explicitly and replacing only that region on update makes the operation idempotent and leaves other entries untouched. Cleaning up the other schedulers first avoids the same task being triggered twice by two mechanisms after a backend switch.

**Cost**: The random minute is fixed at registration and never changes afterwards; manual edits inside the marked region are overwritten.

## Reusable conclusions

- **The trigger for tidying shifts with scale**: at small scale the foreground operation triggers it opportunistically; at large scale it moves to a scheduled background trigger, and the two are mutually exclusive.
- **A foreground trigger should check necessity first and split the work into "what must finish before returning" and "what can be done after detaching"**; if backgrounding fails, fall back to the foreground without affecting correctness.
- **Leave scheduling to the platform's existing scheduler** and provide only a command that exits when done; put only a few fixed trigger points in the scheduler, and let a runtime policy decide what to do.
- **List managed objects in an ordinary, editable registry**; the number of schedule entries is independent of the number of objects, and one object's failure does not affect the others.
- **Best-effort background work skips when it cannot take the lock**, without queueing or reporting an error; this also cuts off recursive triggering.
- **Stagger the periodic tasks of many clients with a random offset**.
- **When writing into a shared external configuration, mark out your own region**, replace only that region, and note that it is generated automatically.

**When not to copy this**:

- When the server has a unified operations system, do not let every repository register itself with the scheduler; a centralized job system for queueing, rate limiting, and monitoring is more appropriate.
- When missing maintenance affects correctness (not just performance), do not adopt "silently skip when the lock is held" and "nobody knows if the scheduler did not run"; you need monitoring and alerting on "the time of the last successful maintenance".
- Periodic jobs of a ledger system, such as archiving and reconciliation, usually have compliance deadlines and must complete on time with a record; use a job scheduler with auditing, not best-effort background tidying.

## Comparison with AOSA

- The AOSA chapter on Git does not discuss the triggering and scheduling of maintenance; at that time there was only manual gc and the foreground automatic trigger (an outside-the-codebase view).
- V2-006-080: AOSA mentions Git's toolbox-style design. Scheduled maintenance continues that style: there is no daemon, and what the scheduler triggers is still an ordinary command.

## Related chapters

- [[git-inspired-architecture]]: background maintenance is the operational landing point of the tidying work of the L0 content layer and the derived indexes.
- [[gc-and-repack]]: the maintenance task table and policy table, and what each task does.
- [[scalar-opinionated-defaults]]: the delivery of "turn off the foreground, turn on the schedule" in the recommended configuration for large repositories.
- [[lockfile-discipline]]: the lock file protocol used by the maintenance lock, and how its trade-offs differ from those of modifying data.
- [[parallelism-model]]: child processes and detaching from the terminal.
- [[portability-compat-layer]]: the four scheduler backends and "define the interface first, then write the backends".
- [[fsmonitor-and-untracked-cache]]: another feature that needs a resident process, and why it is the exception.
- [[observability-trace2]]: how failures of background tasks become visible.
