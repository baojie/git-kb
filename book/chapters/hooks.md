---
id: hooks
type: practice
topic: EXT
genes: [GIT-SEC-001, GIT-SEC-002]
label: "Hooks: Lifecycle Callbacks, Isolation, and the Trust Boundary"
description: "Git calls external programs at fixed moments: a hook votes with its exit code and receives batch data on standard input; a pre- hook can veto, and a post- hook can only watch. In v2.56.1 a hook can be an executable file in the hooks/ directory or be declared in configuration; when the repository owner is not the current user, Git does not even read the configuration, let alone run hooks."
---
Hooks are the event callbacks Git leaves to users: at key moments such as commit, push, and ref update, Git looks for an external program with an agreed name, passes arguments in an agreed way, and uses the exit code to decide whether to continue. Hooks take "policy" out of Git itself: code-format checks, commit-message conventions, server-side branch protection, and CI triggers can all be implemented without changing Git. The cost is that arbitrary code runs in the context of the Git process, so half of the design of hooks is drawing the trust boundary.

## The problem it solves

Every team served by a version-control tool has its own rules, and it is impossible to build all those rules in as options. An extension point is needed that meets several requirements: it can veto an action before it happens (for example rejecting a non-compliant push); it can be notified after an action happens (for example triggering a deployment after a push); the interface is simple enough to write in any language; and a malicious repository must not be able to use hooks to execute code on someone else's machine.

The server side has one special difficulty: a single push may update several refs, and a hook must both see the whole of "this batch" and be able to say no to an individual ref; and a rejected push should leave nothing behind on the server (see [[transport-protocol]]).

## Code map

- Lookup and execution: `find_hook` in `hook.c` looks for an executable file at `hooks/<name>` ([`git@03b4152:hook.c#L26-L64`](https://github.com/git/git/blob/03b4152/hook.c#L26-L64)); `list_hooks` adds the hooks declared in configuration first, then the traditional hooks in the directory ([`git@03b4152:hook.c#L535-L553`](https://github.com/git/git/blob/03b4152/hook.c#L535-L553)); `run_hooks_opt` runs the list with the parallel process pool ([`git@03b4152:hook.c#L783-L839`](https://github.com/git/git/blob/03b4152/hook.c#L783-L839)).
- Configuration-declared hooks: `hook.<name>.event` names the event and `hook.<name>.command` names the command, and a missing command aborts at once ([`git@03b4152:hook.c#L388-L425`](https://github.com/git/git/blob/03b4152/hook.c#L388-L425)); the degree of parallelism is set by `hook.jobs` and `hook.<event>.jobs`, serial by default ([`git@03b4152:hook.c#L735-L782`](https://github.com/git/git/blob/03b4152/hook.c#L735-L782)).
- Redirecting the hooks directory: `core.hooksPath` replaces the `hooks/` prefix during path resolution ([`git@03b4152:repo-settings.c#L189-L194`](https://github.com/git/git/blob/03b4152/repo-settings.c#L189-L194), [`git@03b4152:path.c#L400-L401`](https://github.com/git/git/blob/03b4152/path.c#L400-L401)).
- Client call sites: `git commit` calls `pre-commit`, `prepare-commit-msg`, and `commit-msg` in turn, and `--no-verify` skips two of them ([`git@03b4152:builtin/commit.c#L780-L781`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L780-L781), [`git@03b4152:builtin/commit.c#L1116-L1116`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L1116-L1116), [`git@03b4152:builtin/commit.c#L1132-L1133`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L1132-L1133), [`git@03b4152:builtin/commit.c#L1750-L1750`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L1750-L1750)).
- Server call sites: `pre-receive` in `receive-pack` ([`git@03b4152:builtin/receive-pack.c#L2081-L2087`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2081-L2087)), the per-ref `update` ([`git@03b4152:builtin/receive-pack.c#L1592-L1596`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1592-L1596)), and the later `post-receive` and `post-update` ([`git@03b4152:builtin/receive-pack.c#L2604-L2606`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2604-L2606)).
- The ref layer: each ref transaction fires `reference-transaction` once in each of the four states `preparing`, `prepared`, `committed`, `aborted` ([`git@03b4152:refs.c#L2663-L2679`](https://github.com/git/git/blob/03b4152/refs.c#L2663-L2679), [`git@03b4152:refs.c#L2712-L2727`](https://github.com/git/git/blob/03b4152/refs.c#L2712-L2727), [`git@03b4152:refs.c#L2783-L2786`](https://github.com/git/git/blob/03b4152/refs.c#L2783-L2786)).
- Trust boundary: during repository discovery the directory owner is checked ([`git@03b4152:setup.c#L1423-L1461`](https://github.com/git/git/blob/03b4152/setup.c#L1423-L1461)), and the documentation says that when the owner does not match, Git does not parse configuration and does not run hooks ([`git@03b4152:Documentation/config/safe.adoc#L28-L35`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L28-L35)).

## Key design decisions

### 1. The interface is the process: arguments, standard input, exit code

**Approach**: A hook is an ordinary executable file. `find_hook` builds the path `hooks/<name>` and uses `access(X_OK)` to decide whether it is executable; a file that is not executable is ignored, with a one-time hint telling the user how to turn off that advice ([`git@03b4152:hook.c#L26-L64`](https://github.com/git/git/blob/03b4152/hook.c#L26-L64)). Batch data goes over standard input: `pre-receive` and `post-receive` receive one line `<old OID> <new OID> <ref name>` per ref ([`git@03b4152:builtin/receive-pack.c#L856-L866`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L856-L866)); push options are passed through the environment variables `GIT_PUSH_OPTION_COUNT` and `GIT_PUSH_OPTION_<i>` ([`git@03b4152:builtin/receive-pack.c#L934-L942`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L934-L942)). A nonzero exit code is a veto.

**Why**: A process interface is language-agnostic; shell, Python, and compiled binaries can all be hooks. Standard input suits passing "a batch" of data and is not limited by command-line length; the exit code is the plainest boolean return value in the Unix world. This is the same philosophy as "external subcommands plug in by naming convention" in [[plumbing-porcelain]].

**Cost**: Every call means a fork and exec, so hooks that fire often (such as `reference-transaction`, which runs on every ref update) slow operations down. Whether a hook takes effect depends on the executable bit, which is confusing on filesystems that do not distinguish it. Error messages can only come from the hook printing to stderr itself.

### 2. pre- can veto, post- can only notify

**Approach**: In `git commit`, a failing `pre-commit` prevents the commit, and `commit-msg` can reject or rewrite the commit message; both can be skipped with `--no-verify` ([`git@03b4152:builtin/commit.c#L780-L781`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L780-L781), [`git@03b4152:builtin/commit.c#L1132-L1133`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L1132-L1133), [`git@03b4152:builtin/commit.c#L1750-L1750`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L1750-L1750)). The server vetoes on two levels: `pre-receive` sees all refs at once, and if it fails, all commands are marked `pre-receive hook declined` ([`git@03b4152:builtin/receive-pack.c#L2081-L2087`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2081-L2087)); after it passes, each ref goes through `update`, which can reject it individually ([`git@03b4152:builtin/receive-pack.c#L1592-L1596`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L1592-L1596)). `post-receive` runs only after the ref updates are done and reported to the client, so its exit code can no longer change the result ([`git@03b4152:builtin/receive-pack.c#L2604-L2606`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2604-L2606)). The manual describes the semantics of `pre-receive` in full ([`git@03b4152:Documentation/githooks.adoc#L262-L300`](https://github.com/git/git/blob/03b4152/Documentation/githooks.adoc#L262-L300)).

**Why**: Separating "can veto" from "only notifies" lets them carry different reliability expectations: a vetoing hook must be fast and deterministic, while a notifying hook may be slow and may fail without affecting the main flow. Two-level vetoing lets the server check "is this whole push compliant" (for example atomic branch protection) and also apply fine-grained per-ref policy.

**Cost**: Client hooks are only a courtesy check: the user can skip them with `--no-verify` or delete them, so team rules cannot rely on them alone and must be checked again on the server. A failing `post-` hook does not roll anything back, so it must retry or alert on its own.

### 3. Server-side hooks run in an isolation area

**Approach**: Objects received by a push are first placed in a temporary isolation directory under `$GIT_DIR/objects`, and are moved into the real repository only after `pre-receive` finishes; if the push fails before that, the temporary directory is deleted as a whole ([`git@03b4152:Documentation/git-receive-pack.adoc#L240-L264`](https://github.com/git/git/blob/03b4152/Documentation/git-receive-pack.adoc#L240-L264)). The hook process can reach the objects in the isolation area through an environment variable ([`git@03b4152:builtin/receive-pack.c#L944-L945`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L944-L945)), but any ref update it initiates inside the isolated environment is rejected ([`git@03b4152:refs.c#L2702-L2706`](https://github.com/git/git/blob/03b4152/refs.c#L2702-L2706)).

**Why**: A rejected push leaves no trace, and a push that fails repeatedly does not fill the disk; a hook can read the new objects for content checks (for example scanning for secrets) but cannot make a ref point at an object that has not officially entered the repository, because if the hook then failed, the ref would be corrupted.

**Cost**: Debugging inside the isolation area is hard, and after a failure the objects are gone. A hook that wants to create a tag or write notes inside `pre-receive` will fail and must be moved to `post-receive`.

### 4. The reference-transaction hook: attach the hook at the lowest layer

**Approach**: Whether it is `commit`, `fetch`, `push`, or `update-ref`, every ref update goes through a ref transaction, and the transaction calls `reference-transaction` once at each of four moments: `preparing` (before locking), `prepared` (after locking, before committing), `committed`, and `aborted` ([`git@03b4152:refs.c#L2663-L2679`](https://github.com/git/git/blob/03b4152/refs.c#L2663-L2679), [`git@03b4152:refs.c#L2712-L2727`](https://github.com/git/git/blob/03b4152/refs.c#L2712-L2727), [`git@03b4152:refs.c#L2783-L2786`](https://github.com/git/git/blob/03b4152/refs.c#L2783-L2786)). A hook failure at either of the first two moments aborts the transaction and calls `die`; `committed` is called only after the backend has succeeded, and its return value is ignored.

**Why**: Command-level hooks always have gaps: adding a new command that changes refs means remembering to add the hook call inside it. Attaching the hook at the transaction layer that every path must pass through makes coverage a property of the architecture (for ref transactions see [[refs-and-index]]). In the `prepared` state the refs are already locked, so what the hook sees is the final state about to take effect, which suits checks such as cross-replica replication voting.

**Cost**: It is called very often, so any slow hook slows down every operation that changes refs. The hook receives the low-level ref changes and cannot see which high-level command caused them, so its semantics are more primitive than those of `pre-receive`.

### 5. Hooks are local configuration, and trust follows the owner

**Approach**: Hooks come from two places: the `hooks/` directory (which `core.hooksPath` can move elsewhere, see [`git@03b4152:repo-settings.c#L189-L194`](https://github.com/git/git/blob/03b4152/repo-settings.c#L189-L194), [`git@03b4152:path.c#L400-L401`](https://github.com/git/git/blob/03b4152/path.c#L400-L401)), and `hook.<name>.event` and `hook.<name>.command` in configuration ([`git@03b4152:hook.c#L388-L425`](https://github.com/git/git/blob/03b4152/hook.c#L388-L425)). The two are combined into one list, with the configuration-declared ones first ([`git@03b4152:hook.c#L535-L553`](https://github.com/git/git/blob/03b4152/hook.c#L535-L553)). The transport protocol carries only objects and refs (see [[transport-protocol]]), and neither hooks nor configuration propagate through a clone. During repository discovery, `ensure_valid_ownership` checks whether the owner of the worktree, the git directory, and the gitfile is the current user, and if not, accepts only the `safe.directory` allowlist from the protected configuration ([`git@03b4152:setup.c#L1423-L1461`](https://github.com/git/git/blob/03b4152/setup.c#L1423-L1461)); the manual states that when the owner does not match, Git refuses even to parse configuration, let alone run hooks ([`git@03b4152:Documentation/config/safe.adoc#L28-L35`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L28-L35)).

**Why**: A hook is equivalent to arbitrary code execution. If a clone brought hooks along, cloning a strange repository would be the same as running strange code. Even though hooks do not propagate through a clone, on a shared machine a repository directory created by someone else (or a repository unpacked from an archive) could still have its `hooks/` and `config` executed by the current user's Git, and the ownership check is there to close that path.

**Cost**: A team that wants to distribute client hooks uniformly has to find another way: commit the hook scripts into the repository and have everyone set `core.hooksPath`, or use a third-party hook manager. The ownership check also hurts legitimate situations (a different UID in a container, a network drive, a CI cache directory), so users have to configure `safe.directory`, and some, for convenience, set it to `*`, which turns the protection off.

## Reusable conclusions

- **Build extension points from "an external process with an agreed name plus an exit code"**: language-agnostic, zero dependencies; batch data goes on standard input and metadata through environment variables.
- **Separate vetoing callbacks from notifying callbacks**, and state clearly which kind of failure rolls back.
- **On the server, isolate before publishing**: write external input into a temporary area, migrate it atomically once validation passes, and discard it entirely on failure.
- **Attach the hook at the layer that every write path must pass through** (the transaction layer), rather than patching command by command.
- **An executable extension point must be bound to a trust boundary**: decide whether to execute by owner or by explicit allowlist, and the allowlist itself may come only from protected configuration.

**When not to copy this**:

- When high-frequency, low-latency callbacks are needed (thousands per second), forking external processes is too heavy; use in-process plugins or a resident service with RPC.
- Do not put a team's mandatory rules only in client hooks, which can be skipped with `--no-verify`. Put them in the server's `pre-receive`, the hosting platform's protection rules, or CI.
- In a system where extension code is distributed with the data (document macros, templates, in-repository scripts), do not copy "find it and run it". Git itself deliberately keeps hooks from propagating through a clone.

**For ledger systems**: Admission rules must be attached to a mandatory stage on the server; a client hook is only an early reminder and can be bypassed, so it cannot serve as a control point. The switch that enables execution of extension code should come only from administrator- or user-level configuration, not from content distributed with the data, nor from the current working directory (see [[repository-discovery-trust]]). The phase notifications of a ref transaction are good for synchronously writing every state change into a separate audit log; rejected requests should also leave a trace in the hook (see [[auditability-checklist]]).

## Comparison with AOSA

- The V2 Git chapter of AOSA does not discuss hooks specifically. The narrative base for this chapter can only borrow the toolkit philosophy: V2-006-037 and V2-006-038 say Git is designed in the tradition of Unix command-line tools, and hooks are that tradition extended to "event callbacks".
- V2-006-033: AOSA mentions that a public repository makes commits visible only after validating a push. In the source, the validation chain is the isolation area, `pre-receive`, `update`, object migration, ref update, and finally `post-receive`.
- Configuration-declared hooks (`hook.<name>.*`), parallel execution, `reference-transaction`, and `safe.directory` are all evolutions that came after the book.

## Related chapters

- [[git-inspired-architecture]]: the overview of architecture patterns drawn from this chapter; the matching pattern chapter is [[pattern-format-as-contract]].
- [[transport-protocol]]: the push flow and the isolation area.
- [[refs-and-index]]: prepare/finish in a ref transaction.
- [[plumbing-porcelain]]: another extension method, "plug in an external program by naming convention".
- [[repository-layout]]: the `hooks/` directory, `core.hooksPath`, and the ownership check during repository discovery.
- [[repository-discovery-trust]]: the full rules for the ownership check, `safe.directory`, and embedded bare repositories.
- [[batch-interfaces-for-machines]]: the same transaction state machine exposed to an external coordinator.
