---
id: GIT-SEC-002
topic: SEC
checklist_row: 13
title: "Who may execute extension code"
chapters: [hooks, repository-discovery-trust]
description: "Keep extension code out of replicated data, enable it only from a trust layer above the discovered repository, and refuse to even parse configuration when the owner does not match."
born: 2026-11-30
---

## The design question

Hooks and configured commands make a tool extensible without changing it, but the same feature means that whatever names a program controls code execution. A command needs to find its repository by walking up from the current directory, and the repository it finds carries configuration. If data can bring code, then cloning or even entering a directory becomes execution. Who may execute extension code?

## Git's answer

Hooks are executables at `hooks/<name>`, or are declared in configuration by `hook.<name>.event` and `hook.<name>.command`; the two sources are combined into one list, with configuration-declared hooks first, and `core.hooksPath` can relocate the directory. Crucially, neither hooks nor configuration travel through the transport protocol, so a clone does not bring them. Repository discovery is split from trust: `ensure_valid_ownership` checks that the gitfile, the working tree, and the git directory are all owned by the current user before any configuration is read, and a mismatch ends discovery with a suspicious-ownership error rather than running anything.

Exceptions can only come from a layer the discovered repository cannot control. `safe.directory` is read from protected configuration, only system, user, and command-line scopes; an entry must be an absolute path, a `/*` suffix matches by prefix, `*` allows everything, and an empty value clears earlier entries. A bare repository hidden inside a worktree is a second path, because its files were cloned by the user and pass the ownership check, so `safe.bareRepository` can require bare repositories to be named explicitly. On the server, `pre-receive` can veto and `post-receive` can only notify, and a hook runs inside the quarantine where ref updates are rejected.

## Evidence

- `git@03b4152:hook.c#L388-L425` — `hook.<name>.event` and `hook.<name>.command` declare a hook in configuration, and a missing command aborts.
- `git@03b4152:hook.c#L535-L553` — configuration-declared hooks are listed before the traditional directory hooks.
- `git@03b4152:setup.c#L1423-L1461` — repository discovery checks ownership of the gitfile, worktree, and git directory before proceeding.
- `git@03b4152:Documentation/config/safe.adoc#L28-L44` — when the owner differs, Git refuses to parse configuration, let alone run hooks.
- `git@03b4152:setup.c#L1363-L1421` — `safe.directory` matching: exact, prefix with `/*`, `*` for everything, and a non-absolute path is ignored.
- `git@03b4152:setup.c#L1484-L1554` — the bare repository policy that can require explicit naming.

## Cost

Every hook invocation is a fork and exec, so a hook on a frequent event such as every ref update slows all operations that change refs. Whether a hook runs depends on the executable bit, which is confusing on filesystems that do not distinguish it. Ownership is a coarse proxy that misfires in containers, on network filesystems, and in CI caches, and the usual workaround is setting `safe.directory` to `*`, which turns the check off. Client hooks are a courtesy that `--no-verify` skips, so they cannot carry mandatory rules. Configuration-declared hooks add another execution surface to audit.

## When not to

- High-frequency, low-latency callbacks are needed: forking a process per event is too heavy; use in-process plugins or a resident service.
- A team wants to distribute mandatory rules: client hooks are skippable, so put the rules on the server or in CI.
- Extension code is distributed together with the data, such as document macros or in-repository scripts: do not adopt find-it-and-run-it.
- A multiuser server repository: ownership is neither applicable nor sufficient; run a dedicated account and use access control and auditing.

## Related genes

- [GIT-SEC-007](GIT-SEC-007-discovery-and-config-trust.md) — the full discovery and configuration trust boundary.
- [GIT-SEC-001](GIT-SEC-001-validate-external-writes.md) — validation of the data that arrives before policy runs.
- [GIT-CFG-001](GIT-CFG-001-configured-defaults-delivery.md) — configuration scopes are what make "protected" a meaningful trust layer.
- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — announcing a safer default before switching it.
