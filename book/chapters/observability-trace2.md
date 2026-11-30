---
id: observability-trace2
type: practice
topic: OBS
genes: [GIT-OBS-001]
label: "Observability: trace2's event model, session lineage, and privacy boundary"
description: "Git replaces printf-style logging with a structured event API: the event types are fixed (start, exit, child, region, data, timer, counter), and the output format is supplied by pluggable targets (normal, perf, event JSON); every process has a session ID, and a child process prefixes its parent's ID, so a cross-process call chain can be reconstructed; configuration is read only from the system and global layers, configuration values and environment variables are emitted only by allowlist, passwords in URLs are redacted by default, and writing to a directory has a file-count cap and a sentinel file."
---
A single invocation of a command-line tool often spawns a chain of child processes: `git pull` calls `fetch`, `fetch` calls `index-pack` and the remote's `upload-pack`, and a hook calls yet another `git`. When a performance problem or a failure occurs, looking at one process's log is not enough. Git's trace2 is the structured observability layer designed for this, and several of its decisions are worth borrowing for any system that needs an "auditable runtime": **events have a fixed schema instead of free text**; **output format is separated from instrumentation**; **session IDs are inherited down the process tree**; **observability configuration is not controlled by the repository**, and **sensitive information does not appear in logs by default**.

## The problem it solves

- printf-style logging (the old `GIT_TRACE`) is friendly to people and unfriendly to machines: there are no fixed fields, so it cannot be reliably aggregated and analyzed.
- One set of instrumentation must serve different purposes: a developer debugging wants readable text, performance analysis wants timing and nesting, and enterprise telemetry wants JSON that programs can process in bulk.
- One user action spans several processes, and afterward they must be strung together into one tree.
- Some costs are spread over thousands of tiny calls (for example zlib), where recording each one is too expensive and only the total is needed.
- Logs get collected into a central system, so they must not contain passwords or tokens, and an untrusted repository must not be able to switch them on or redirect where they go.

## Code map

- Overview: trace2's positioning, event groups, configuration sources, and the rule of "do not read repository-local configuration, do not honor `-c`" ([`git@03b4152:trace2.h#L4-L56`](https://github.com/git/git/blob/03b4152/trace2.h#L4-L56)).
- Target (output format) function table: `struct tr2_tgt`, with one callback per event type ([`git@03b4152:trace2/tr2_tgt.h#L120-L153`](https://github.com/git/git/blob/03b4152/trace2/tr2_tgt.h#L120-L153)); the event format carries a version number ([`git@03b4152:trace2/tr2_tgt_event.c#L29-L29`](https://github.com/git/git/blob/03b4152/trace2/tr2_tgt_event.c#L29-L29)).
- Session ID: `<UTC time>-H<first 8 hex digits of the hostname hash>-P<pid>`, with the parent's SID as a prefix joined by `/`, exported to child processes through an environment variable ([`git@03b4152:trace2/tr2_sid.c#L9-L93`](https://github.com/git/git/blob/03b4152/trace2/tr2_sid.c#L9-L93)).
- Child events: `run_command` emits child_start/child_exit when starting and reaping a child ([`git@03b4152:run-command.c#L740-L740`](https://github.com/git/git/blob/03b4152/run-command.c#L740-L740), [`git@03b4152:run-command.c#L1007-L1007`](https://github.com/git/git/blob/03b4152/run-command.c#L1007-L1007)); the interface is described in [`git@03b4152:trace2.h#L230-L245`](https://github.com/git/git/blob/03b4152/trace2.h#L230-L245).
- Regions: for example, refreshing the index (staging area) is wrapped in a pair of region events ([`git@03b4152:read-cache.c#L1552-L1552`](https://github.com/git/git/blob/03b4152/read-cache.c#L1552-L1552), [`git@03b4152:read-cache.c#L1636-L1636`](https://github.com/git/git/blob/03b4152/read-cache.c#L1636-L1636)).
- Timers: a fixed set, accumulated thread-locally, summarized and output at exit ([`git@03b4152:trace2/tr2_tmr.h#L7-L35`](https://github.com/git/git/blob/03b4152/trace2/tr2_tmr.h#L7-L35)).
- Configuration source: `tr2_sysenv_load` reads with the "very early configuration" mechanism ([`git@03b4152:trace2/tr2_sysenv.c#L91-L97`](https://github.com/git/git/blob/03b4152/trace2/tr2_sysenv.c#L91-L97)); which configuration items and environment variables may be emitted is determined by the `trace2.configParams` and `trace2.envVars` allowlists ([`git@03b4152:trace2/tr2_sysenv.c#L32-L35`](https://github.com/git/git/blob/03b4152/trace2/tr2_sysenv.c#L32-L35), [`git@03b4152:trace2/tr2_cfg.c#L17-L36`](https://github.com/git/git/blob/03b4152/trace2/tr2_cfg.c#L17-L36)).
- Redaction: in command-line arguments the password part of `https://user:password@host` is replaced with `<REDACTED>`, and `GIT_TRACE2_REDACT=0` turns this off ([`git@03b4152:trace2.c#L230-L231`](https://github.com/git/git/blob/03b4152/trace2.c#L230-L231), [`git@03b4152:trace2.c#L252-L278`](https://github.com/git/git/blob/03b4152/trace2.c#L252-L278)).
- Protecting the directory target: when the file count exceeds `trace2.maxFiles`, it writes a sentinel file and stops writing until an external collector deletes the sentinel ([`git@03b4152:trace2/tr2_dst.c#L51-L66`](https://github.com/git/git/blob/03b4152/trace2/tr2_dst.c#L51-L66)).

## Key design decisions

### 1. A fixed event schema instead of free-text logs

**Approach**: trace2 defines a set of high-level messages with known fields, for example start carrying argv, and exit carrying the exit code and elapsed time; the public functions are grouped into initialization, command information, child processes, exec, threads, arguments, regions, data, timers, and counters, and the old printf-style message is kept only as one compatibility type ([`git@03b4152:trace2.h#L4-L56`](https://github.com/git/git/blob/03b4152/trace2.h#L4-L56)).

**Why**: Structured events can be aggregated directly by programs: "the average duration of all `fetch` calls" and "which region is slow at p99" are just queries. Fixed fields also mean that the person adding instrumentation does not have to write a separate log for each kind of analysis.

**Cost**: Adding a new event type requires changing every target's implementation (the function table in decision 2); structured events are less readable than carefully written text, which is why the human-facing normal target is kept.

### 2. Instrumentation separated from output format: a target is a function table

**Approach**: Each output format (normal, perf, event) is implemented as a `struct tr2_tgt`, with one callback each for version, start, exit, signal, error, child_start, child_exit, thread_start, region_enter, data, timer, and the other event classes ([`git@03b4152:trace2/tr2_tgt.h#L120-L153`](https://github.com/git/git/blob/03b4152/trace2/tr2_tgt.h#L120-L153)). The event target outputs JSON and carries the event format's version number in every event ([`git@03b4152:trace2/tr2_tgt_event.c#L29-L29`](https://github.com/git/git/blob/03b4152/trace2/tr2_tgt_event.c#L29-L29)).

**Why**: One instrumentation site drives three outputs at once: developers read normal, performance analysis reads perf, and central telemetry consumes event JSON. The header comment says explicitly that this is so more formats (for example a binary format) can be added later. A machine-read format carries a version number so consumers can recognize format evolution (consistent with [[pattern-format-as-contract]]).

**Cost**: The function table is wide, and every target must implement every callback or explicitly leave it empty.

### 3. Session IDs are inherited down the process tree

**Approach**: The last segment of each process's SID is `<UTC timestamp>-H<first 8 hex digits of the SHA-1 of the hostname>-P<pid>`, fixed-length and usable as a file name and a database key. At startup, if the environment variable `GIT_TRACE2_PARENT_SID` exists, the parent SID plus `/` is prepended, and the number of git ancestors is counted along the way; once computed, the process exports its own full SID to the environment for child processes to inherit ([`git@03b4152:trace2/tr2_sid.c#L9-L93`](https://github.com/git/git/blob/03b4152/trace2/tr2_sid.c#L9-L93)). `run_command` emits child_start and child_exit events when it starts and reaps a child, and the latter includes the child's number, elapsed time, and exit code ([`git@03b4152:run-command.c#L740-L740`](https://github.com/git/git/blob/03b4152/run-command.c#L740-L740), [`git@03b4152:run-command.c#L1007-L1007`](https://github.com/git/git/blob/03b4152/run-command.c#L1007-L1007), [`git@03b4152:trace2.h#L230-L245`](https://github.com/git/git/blob/03b4152/trace2.h#L230-L245)).

**Why**: Git uses child processes heavily (see [[plumbing-porcelain]], [[partial-clone-promisor]]), and one user action is a process tree. The SID prefix is the path through that tree, and even with a shell layer in between (for example a hook script), the relationship does not break as long as the environment variable is passed down (the source comment calls this out specifically). The host name is taken only as a hash prefix, which distinguishes machines without directly exposing the host name.

**Cost**: Propagation relies on environment variables, and any intermediate layer that clears the environment breaks the chain; an SID is not a strict global-uniqueness guarantee, only "unique enough".

### 4. Regions, data, timers, counters: choose granularity by cost

**Approach**: A piece of work with a clear beginning and end is wrapped in a region, for example refreshing the index (staging area) ([`git@03b4152:read-cache.c#L1552-L1552`](https://github.com/git/git/blob/03b4152/read-cache.c#L1552-L1552), [`git@03b4152:read-cache.c#L1636-L1636`](https://github.com/git/git/blob/03b4152/read-cache.c#L1636-L1636)); regions can nest and can carry key-value data (for example `haves_added` and `in_vain`, recorded per negotiation round in [[transport-protocol]]). For costs spread over a large number of calls, use timers: the set of timers is fixed at compile time, each thread accumulates lock-free in thread-local storage, and when a thread exits its totals are merged under a lock into the global sum, which is output all at once when the program exits ([`git@03b4152:trace2/tr2_tmr.h#L7-L35`](https://github.com/git/git/blob/03b4152/trace2/tr2_tmr.h#L7-L35)). Counters work the same way.

**Why**: Recording every zlib call would produce a flood of events, and the overhead of recording would distort the measurement. Regions suit "how long did this step take"; timers and counters suit "how long did this class of operation take in total, and how many times did it happen". Thread-local accumulation avoids taking a lock on every timing.

**Cost**: The set of timers and counters is fixed at compile time, so adding one means changing the code; output is deferred to exit, so this data is lost if the process crashes.

### 5. Observability configuration is not controlled by the repository, and sensitive information stays out of logs by default

**Approach**: trace2's configuration is read only from the system and global configuration, using the "very early configuration" mechanism; it does not read repository-local or worktree configuration, and does not honor the command-line `-c` ([`git@03b4152:trace2.h#L27-L30`](https://github.com/git/git/blob/03b4152/trace2.h#L27-L30), [`git@03b4152:trace2/tr2_sysenv.c#L91-L97`](https://github.com/git/git/blob/03b4152/trace2/tr2_sysenv.c#L91-L97)). Configuration values and environment variables are not emitted by default; only those listed in the `trace2.configParams` and `trace2.envVars` allowlists are recorded ([`git@03b4152:trace2/tr2_sysenv.c#L32-L35`](https://github.com/git/git/blob/03b4152/trace2/tr2_sysenv.c#L32-L35), [`git@03b4152:trace2/tr2_cfg.c#L17-L36`](https://github.com/git/git/blob/03b4152/trace2/tr2_cfg.c#L17-L36)). A password in a command-line argument of the form `https://user:password@host` is replaced with `<REDACTED>` unless `GIT_TRACE2_REDACT=0` is set explicitly ([`git@03b4152:trace2.c#L230-L231`](https://github.com/git/git/blob/03b4152/trace2.c#L230-L231), [`git@03b4152:trace2.c#L252-L278`](https://github.com/git/git/blob/03b4152/trace2.c#L252-L278)).

**Why**: Observability data leaves the local machine and enters the enterprise log system. If repository configuration could turn trace2 on or redirect it, cloning a malicious repository could write your command line and environment information to a location the attacker chooses; this is the same class of trust-boundary problem as the protected configuration in [[config-system]]. An allowlist rather than a blocklist, because new sensitive items can appear in configuration and the environment at any time; redaction on by default, because credentials in URLs are very common.

**Cost**: A repository cannot customize observability settings for itself; the allowlist has to be maintained by an administrator, or telemetry lacks key context. Redaction covers only known URL forms, and secrets in other forms can still leak.

### 6. Writing logs needs backpressure too

**Approach**: A target can be a directory, with each process writing one file named after its SID. If `trace2.maxFiles` is configured, the directory is checked before writing: if a sentinel file exists, do not write; if the file count exceeds the cap, create the sentinel file and write only that file, then stop writing until an external collector has processed the files and deleted the sentinel ([`git@03b4152:trace2/tr2_dst.c#L51-L66`](https://github.com/git/git/blob/03b4152/trace2/tr2_dst.c#L51-L66)).

**Why**: Telemetry data is carried away by an external program; if the collector stops, every git invocation creates a new file, which eventually fills the disk or exhausts inodes. The sentinel file is a minimal backpressure signal: the producer sees it and stops, the consumer deletes it and the producer resumes.

**Cost**: All data is lost while the sentinel is in effect; the cap is one global number and cannot be allocated per command type.

## Reusable conclusions

- **Logs are data**: define a fixed event schema (start, end, subtask, region, metric), and have instrumentation call only that API.
- **Separate instrumentation from output format**, and version the machine-read format.
- **Inherit the call-chain ID down the process tree**: a child prefixes its parent's ID, so the call tree can be reconstructed across shells and hooks.
- **Choose granularity by cost**: per-call events for coarse-grained steps, and thread-local accumulated timers and counters for high-frequency operations.
- **Observability configuration honors only high-trust layers**; sensitive fields are not emitted by default and pass only by allowlist; credentials are redacted by default.
- **A log producer needs backpressure**: check whether the consumer is keeping up before writing.

**When not to copy this**:

- A server-side system that needs real-time alerting and low-latency monitoring finds the "summarize at exit" timer model insufficient; it needs periodic reporting or push-based metrics.
- For call-chain tracing across distributed services, environment-variable inheritance only works within a local process tree; cross-network calls should carry the tracing context in request headers (this is common practice, an addition outside the codebase).
- For a small single-process tool with a short lifetime and nobody collecting logs, structured events and multiple output targets are over-engineering.

**For ledger systems**: Telemetry and the audit log are two different things; do not mix them. Telemetry may be dropped, may be sampled, and is configured by the operator, and the approach here (explicit enabling, configuration only from high-trust layers, sensitive content redacted by default, session lineage across child processes) is all worth copying; the audit log, by contrast, must be complete, append-only, and independently verifiable, and must not lose records because the telemetry pipeline failed (see [[auditability-checklist]]). Passing a session identifier down the call chain is very useful for debugging a ledger: every process a transaction passes through can be strung together.

## Comparison with AOSA

- V2-006-037, V2-006-038: AOSA describes Git as a set of small Unix-style tools, with plumbing and porcelain calling each other layer by layer. trace2's SID inheritance is designed precisely for this structure of "one operation = one process tree".
- trace2 did not exist when AOSA was written; at that time there was only the printf-style `GIT_TRACE`.

## Related chapters

- [[git-inspired-architecture]]: observability is a cross-cutting concern that runs through every layer; the configuration trust boundary corresponds to the pattern chapter [[pattern-format-as-contract]].
- [[config-system]]: protected configuration and very early configuration.
- [[plumbing-porcelain]]: command layering at the process level.
- [[transport-protocol]]: region and data instrumentation during negotiation.
- [[test-harness]]: how the test environment clears trace-related environment variables.
- [[diagnostics-supportability]]: the local diagnostic bundle for asking for help collects only shape by default.
