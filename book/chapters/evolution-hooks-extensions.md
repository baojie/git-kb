---
id: evolution-hooks-extensions
type: practice
topic: EXT
genes: ["GIT-SEC-002", "GIT-SEC-006", "GIT-CFG-001"]
label: "Evolution of hooks, run-command, and credential helpers"
description: "Hooks began as ad-hoc child processes in 2005, gained a credential helper API in 2011, a hook subsystem and git hook run in 2021, config-based hooks in 2022, and stdin support in 2023. The evolution shows extension points moving from convention to a uniform runner, and credentials becoming a process protocol rather than a config value."
---
Git's extension points are not a plugin API in the usual sense. They are child processes at fixed lifecycle points (hooks), a line protocol for authentication helpers (credentials), and a process protocol for foreign transports (remote helpers). The history of this part is the history of turning conventions into a uniform API without breaking the old conventions.

## The problem this part solves

A long-lived tool needs to let other programs participate without linking them into the binary: run a check before a push, authenticate to a remote, fetch through a foreign system. The extension must be able to do arbitrary things, which means it is also a security boundary. The design problem is to provide stable invocation points and a stable protocol, while keeping the trust decision explicit.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-07-31 | [git@b1bf95bba](https://github.com/git/git/commit/b1bf95bba) | The first hook in `receive-pack`: server-side extension by child process. |
| 2011-12-10 | [git@abca927db](https://github.com/git/git/commit/abca927db) | Credentials API: authentication helpers get a uniform protocol. |
| 2021-09-26 | [git@5e3aba33d](https://github.com/git/git/commit/5e3aba33d) | `hook.c` splits out of `run-command.c`: hooks become their own subsystem. |
| 2021-12-22 | [git@96e7225b3](https://github.com/git/git/commit/96e7225b3) | `git hook run`: a uniform way to invoke a hook. |
| 2022-02-09 | [git@c70bc338e](https://github.com/git/git/commit/c70bc338e) | Config-based hooks merge: hook behavior can be declared in config. |
| 2023-02-08 | [git@917e08024](https://github.com/git/git/commit/917e08024) | Hook API supports stdin, converting `am`'s `post-rewrite`. |

## Turning points

### The first hook (2005)

`receive-pack` gains a hook that runs a child process at a lifecycle point. The model is simple: a script with a fixed name in `.git/hooks` is executed with arguments and environment, and its exit status decides whether the operation continues. The model is also powerful and dangerous: the hook is arbitrary code, and a repository that can control hook paths can execute code.

### Credentials API (2011)

The credential helper API turns authentication into a line protocol between Git and a helper process. Git asks for a credential by protocol/host, the helper answers with a username/password, and Git can approve or reject the result. The main program does not hold the secret; it delegates. This design outlived many authentication mechanisms because the protocol is narrow and the helper is replaceable.

### Hook subsystem and git hook run (2021)

`hook.c` splits hooks out of `run-command.c`, and `git hook run` gives a uniform invocation path. Before this, each hook call site had its own argument and environment conventions. The subsystem makes the conventions explicit and testable, and it gives a place to implement config-based hooks.

### Config-based hooks (2022)

Config-based hooks let a hook be declared in config rather than found at a fixed path. This is necessary for tool-managed and multi-tenant repositories, where the hook path may not be writable or may need to be composed from several sources. The cost is a more complex lookup and a larger configuration surface.

### stdin support (2023)

The hook API learns to pass stdin to a hook, and `am`'s `post-rewrite` is converted. This is a small change that shows the API is still growing: the uniform runner is not complete until it covers the ways hooks actually receive data.

## What the evolution teaches

- **Extension points start ad hoc and get a runner.** Hooks were shell conventions for 16 years before `hook.c` and `git hook run` gave them a uniform API.
- **Configuration can replace convention.** Config-based hooks let a hook be declared, not just found at a fixed path, which is necessary for tool-managed repositories.
- **Credentials are an extension protocol, not a config value.** The credential helper API outlived many authentication mechanisms because it is a process protocol.
- **Child-process boundaries are security boundaries.** Hooks and helpers run arbitrary code; the trust decision is separate from the invocation API.
- **A uniform API can arrive late without being useless.** The 2021 subsystem did not change what hooks do; it made them testable and configurable.

## Design lessons and boundaries

- **Do not treat hooks as a sandbox.** A repository that can control hook paths or helper commands can execute code; ownership and discovery checks exist because of that.
- **Keep the invocation protocol narrow and line-oriented.** A credential helper is replaceable because its protocol is small and documented.
- **When not to use hooks for business logic:** hooks are local to a repository and may not run on every server; a server-side policy belongs in the server's admission path.
- **When not to use config-based hooks:** a single trusted repository with a fixed hook script does not need the extra configuration layer.

## Related chapters

- [[hooks]] — the current hook lifecycle, isolation, and trust boundary.
- [[credential-helpers]] — the current credential protocol.
- [[remote-helpers]] — the transport-side process protocol.
- [[repository-discovery-trust]] — why running code from a repository is a trust decision.
- [[evolution-security]] — the incident-driven side of extension trust.
