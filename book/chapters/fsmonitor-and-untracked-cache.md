---
id: fsmonitor-and-untracked-cache
type: scale
topic: PERF
genes: [GIT-PERF-002]
label: "Ask what changed instead of scanning everything: fsmonitor, the untracked cache, and racy git"
description: "`git status` must answer \"how does the working area differ from the index (staging area)\", and the most naive way is to lstat every file and read every directory one by one. Git turns this into an incremental query with three cache layers: the index caches each file's stat information, with \"re-compare content if the timestamp equals the index file's\" solving racy git; the untracked cache stores the previous scan result per directory, invalidated by machine and path identity, the source of ignore rules, and display options; and fsmonitor asks an external monitor \"which paths changed since last time\" with an opaque token, where the monitor may answer \"I don't know\" (a single `/`), and any failure or unknown answer falls back to a full check."
---

"What changed since the last recorded state" is the core query of every synchronization-like system: backup tools need to know which files changed, build systems need to know which inputs changed, and ledger reconciliation needs to know which records were modified since the last check. A full scan is always correct, but its cost is proportional to the whole set. On `status`, its most frequently used path, Git layers three incremental mechanisms, and each layer answers the same question: **under what conditions can this cache's conclusion be trusted, and how do we safely fall back to a full scan when it cannot**. This chapter looks at the three layers separately, focusing on their invalidation conditions rather than their speedup.

## The problem it solves

- The working area has hundreds of thousands of files, and `lstat`-ing everything and reading every directory on each `status` is too slow.
- Using a file's modification time to decide "changed or not" misses modifications when timestamp precision is insufficient (two writes within the same time unit).
- The scan result for untracked files depends on ignore rules, display options, and even the machine and path where the repository lives; if any one of these changes, the old result cannot be used.
- The operating system can report file changes, but the monitor may have just started, may lose events, or may be running on an unsupported filesystem.
- The external monitor's protocol evolves, and the client and the monitor may not be the same version.

## Code map

- racy git: the stat information cached in the index (staging area) cannot be trusted when "the file modification time is not earlier than the index file itself," and the content must be re-compared; when writing the index, the cached size of such entries is zeroed ([`git@03b4152:Documentation/technical/racy-git.adoc#L60-L105`](https://github.com/git/git/blob/03b4152/Documentation/technical/racy-git.adoc#L60-L105)).
- Invalidation conditions of the untracked cache: command-line additional ignore rules are unsupported, only whole-tree scans are supported, the ignore file name changed, the machine or path identity does not match, the display options differ ([`git@03b4152:dir.c#L2977-L3102`](https://github.com/git/git/blob/03b4152/dir.c#L2977-L3102)); the identity is made of the working area path and the operating system name ([`git@03b4152:dir.c#L2887-L2910`](https://github.com/git/git/blob/03b4152/dir.c#L2887-L2910)).
- Per-directory decision: trust directly when fsmonitor is present and the directory is marked valid; otherwise `lstat` the directory, and treat it as invalid when the stat information may be in a racy state ([`git@03b4152:dir.c#L2528-L2574`](https://github.com/git/git/blob/03b4152/dir.c#L2528-L2574)).
- fsmonitor refresh: IPC mode and hook mode; query changes with the previous token; try protocol v2 first and fall back to v1 on failure; the first item of the answer is the new token, followed by the changed paths, with a lone `/` meaning "no information"; on failure or "no information," clear the valid mark of every entry ([`git@03b4152:fsmonitor.c#L506-L726`](https://github.com/git/git/blob/03b4152/fsmonitor.c#L506-L726)).
- Hook invocation and path callback: pass the version and token to the hook ([`git@03b4152:fsmonitor.c#L159-L189`](https://github.com/git/git/blob/03b4152/fsmonitor.c#L159-L189)); mark the reported paths (including directories) as needing re-checking, and invalidate the corresponding directories of the untracked cache ([`git@03b4152:fsmonitor.c#L435-L467`](https://github.com/git/git/blob/03b4152/fsmonitor.c#L435-L467)).
- Incompatible environments: bare repositories, remote filesystems, virtualized filesystems, filesystems that do not support sockets, and so on, are identified as incompatible with a one-time warning ([`git@03b4152:fsmonitor-settings.h#L16-L24`](https://github.com/git/git/blob/03b4152/fsmonitor-settings.h#L16-L24)).

## Key design decisions

### 1. Stat cache and racy git: when timestamps are not precise enough, fall back to comparing content

**Approach**: the index caches stat information (modification time, size, and so on) for each file, and if the stat is unchanged the content is assumed unchanged. The design document describes the flaw in this approach: after a file is recorded in the index, if it is modified in place again within the same timestamp unit without changing size, the stat information is identical and Git mistakenly believes the file is unchanged. Git has two countermeasures: when a file's modification time is the same as or later than the index file's own time, do not trust the stat and compare content instead; when writing a new index, zero the cached size of such "possibly racing" entries, forcing a re-check next time ([`git@03b4152:Documentation/technical/racy-git.adoc#L60-L105`](https://github.com/git/git/blob/03b4152/Documentation/technical/racy-git.adoc#L60-L105)).

**Why**: the index file is written only after all stat information has been collected, so its modification time is necessarily not earlier than the moment any of its entries was recorded; any later modification also cannot have a timestamp earlier than the index file. So "entries that could fool stat" are limited to those with the same timestamp as the index file. Using the index file's own time as the watermark pays the cost of reading content for only a few entries, and eliminates the whole class of error.

**Cost**: frequently modified files repeatedly land on the watermark and must have their content re-read every time; it depends on filesystem timestamps being monotonic and consistent with write order.

### 2. Untracked cache: write down every invalidation condition, and do not use it if any one fails

**Approach**: the untracked cache stores the previous scan result per directory. Before use it checks item by item: if an environment variable disables it, do not use it; if there are additional ignore rules on the command line, do not use it; it serves only whole-working-tree scans, so with a path limitation do not use it; when ignored files need to be collected, do not use it; if the ignore file's name differs from the time of caching, do not use it; if the machine and path identity (working area path plus operating system name) do not match, warn and do not use it; if the display options differ from the time of caching, rebuild according to configuration or bypass it this time ([`git@03b4152:dir.c#L2977-L3102`](https://github.com/git/git/blob/03b4152/dir.c#L2977-L3102), [`git@03b4152:dir.c#L2887-L2910`](https://github.com/git/git/blob/03b4152/dir.c#L2887-L2910)). The validity of each directory itself is decided by the directory's stat information, likewise subject to the racy rules ([`git@03b4152:dir.c#L2528-L2574`](https://github.com/git/git/blob/03b4152/dir.c#L2528-L2574)).

**Why**: the correctness of a cache depends on "all the inputs that produced it." The inputs to the untracked file list are not just the directory contents but also where the ignore rules come from, what is displayed, and on which machine and which path it was computed. The source comment says outright that it optimizes only the main scenario (a whole-tree `status`) and gives up on caching in other scenarios, because supporting them would make the invalidation conditions much more complex. The identity includes the path and the system name because the same index file may be moved to another location or used on another system (for example a shared disk), where the directory's stat information is meaningless.

**Cost**: the cache's correctness also depends on platform semantics. Scalar's recommended configuration disables the untracked cache on Windows, and the comment explains that a functional test found that a directory's modification time is not updated immediately after creating a new file, while the untracked cache relies on exactly that ([`git@03b4152:scalar.c#L164-L180`](https://github.com/git/git/blob/03b4152/scalar.c#L164-L180)). The cache takes effect in only one class of scenario; a slightly different configuration (for example, a habit of using `-uall`) gets no speedup, and the source comment lists this as an improvement opportunity.

### 3. fsmonitor: ask "what changed since last time" with an opaque token

**Approach**: the index stores a token given by the monitor. On refresh, the token is handed to the monitor (a hook or a built-in daemon), which answers with a new token and a list of paths that changed since the old token; Git marks only these paths (and the untracked cache of the directories containing them) as needing re-checking, and trusts the remaining entries directly ([`git@03b4152:fsmonitor.c#L506-L726`](https://github.com/git/git/blob/03b4152/fsmonitor.c#L506-L726), [`git@03b4152:fsmonitor.c#L435-L467`](https://github.com/git/git/blob/03b4152/fsmonitor.c#L435-L467)). When there is no old token, it assumes everything may have changed.

**Why**: the standard shape of a "change query" is "give me the changes since some cursor, and give me the new cursor," the same as incremental sync in [[pattern-set-reconciliation-sync]] and database change streams. The token is opaque to Git; the monitor can use a timestamp, a sequence number, or any internal identifier, and Git does not need to understand it, so the monitor can change its implementation without changing Git. The old v1 protocol used timestamps directly, and v2 switched to an opaque token; Git tries v2 first and falls back to v1 only on failure (the same section of code).

**Cost**: the monitor must keep running and keep correct accounts; the token is stored with the index, so after switching monitors or restarting the monitor, the old token loses meaning and a full check is needed.

### 4. The monitor can say "I don't know," and any failure falls back to a full scan

**Approach**: besides a list of paths, the monitor's answer can be a single `/`, meaning "no information, assume everything is invalid"; on a failed query, an empty token, or such an answer, Git clears the "confirmed valid by the monitor" mark of every entry and makes the untracked cache stop relying on the monitor, falling back to checking one by one ([`git@03b4152:fsmonitor.c#L506-L726`](https://github.com/git/git/blob/03b4152/fsmonitor.c#L506-L726)). When the monitor is unavailable (for example, the built-in daemon does not exist on that platform), a pseudo-token is used to avoid confusion with the timestamps of the old protocol (the same section of code). In incompatible environments such as bare repositories and remote filesystems, fsmonitor is identified as incompatible and warns only once ([`git@03b4152:fsmonitor-settings.h#L16-L24`](https://github.com/git/git/blob/03b4152/fsmonitor-settings.h#L16-L24)).

**Why**: the correctness of the incremental mechanism depends entirely on the monitor not missing events, but monitors restart, overflow their event queues, and receive no notifications on network filesystems. Giving it an explicit way to say "I lost my state," and making every failure path fall back to a full check, guarantees that "the speedup may fail, but the result will not be wrong." Notifications on remote filesystems are unreliable to begin with, so it is better to rule them out as incompatible than to take the risk.

**Cost**: one "I don't know" costs one full scan, and in environments where the monitor restarts frequently, the speedup is greatly reduced.

### 5. Incremental results must also be written back, to avoid repeating the work next time

**Approach**: when the number of changed entries the monitor reports exceeds a threshold (100 by default), the index is marked as changed, prompting Git to write the index back when the current command finishes, persisting the new token and the new valid marks ([`git@03b4152:fsmonitor.c#L504-L504`](https://github.com/git/git/blob/03b4152/fsmonitor.c#L504-L504), [`git@03b4152:fsmonitor.c#L506-L726`](https://github.com/git/git/blob/03b4152/fsmonitor.c#L506-L726)); after a full check, if valid marks really were cleared, it also writes back.

**Why**: a token is useful only if it is saved; if every command fails to write the index back, the next one starts querying from an even older token, and the change list grows longer and longer. The threshold avoids the cost of "rewriting the whole index just because one or two files changed."

**Cost**: even read-only commands may write the index; the threshold is an empirical value.

## Reusable conclusions

- **A cache needs an explicit watermark for validity**: use "the index file's own time" to distinguish trustworthy entries from those needing re-checking, and when timestamp precision is insufficient, pay the cost of reading content for only the few entries on the watermark.
- **List every input of the cache as an invalidation condition**: data, rule source, options, machine and path; cache only for the main scenario and bypass it directly in others.
- **Use an opaque cursor for change queries**: "give me the changes after the cursor and the new cursor," with the cursor's meaning decided by the provider.
- **Allow the provider to say "I don't know,"** and make every failure path fall back to a full check: the speedup may fail, the result must not be wrong.
- **Disable an incremental mechanism outright in known unreliable environments**, which is safer than taking the risk; verify the platform semantics a cache depends on (such as when a directory's modification time is updated) with functional tests rather than assuming them.
- **Try the new protocol version first and fall back to the old on failure**, and avoid mixing the cursors of the two protocols.

**When not to copy this**:

- When the data is small and a full scan takes only a few milliseconds, introducing a resident monitor and multiple cache layers only adds points of failure.
- When an audit or reconciliation must conclude "definitely no change," do not rely only on an external monitor's incremental report; do a full check periodically (Git's approach amounts to a check on every failure).
- On network filesystems and virtualized filesystems, file event notifications are unreliable; do not base correctness on them.

## Comparison with AOSA

- V2-006-068: AOSA describes the role of the index as a staging area. This chapter explains that the index is also a "working area state cache," and when that cache can be trusted.
- When AOSA was written, fsmonitor and the untracked cache did not yet exist (an outside-the-book perspective).

## Related chapters

- [[git-inspired-architecture]]: incremental refresh belongs to the L3 working-state layer; the corresponding pattern chapter is [[pattern-derived-indexes]] (a cache can be discarded and rebuilt).
- [[refs-and-index]]: the basic structure of the index.
- [[sparse-checkout-and-cone]]: another path to "make the cost proportional to the scope of attention."
- [[pattern-set-reconciliation-sync]]: cursor-style incremental synchronization.
- [[scalar-opinionated-defaults]]: the recommended configuration for large repositories enables the untracked cache on non-Windows platforms, and the built-in fsmonitor when the platform supports it ([`git@03b4152:scalar.c#L164-L180`](https://github.com/git/git/blob/03b4152/scalar.c#L164-L180), [`git@03b4152:scalar.c#L197-L197`](https://github.com/git/git/blob/03b4152/scalar.c#L197-L197)).
- [[observability-trace2]]: events such as "the monitor answered that it does not know" are recorded as trace2 data points.
