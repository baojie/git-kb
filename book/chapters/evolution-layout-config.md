---
id: evolution-layout-config
type: practice
topic: CFG
genes: ["GIT-CFG-001", "GIT-CFG-002", "GIT-SEC-007", "GIT-ARCH-001", "GIT-ARCH-003"]
label: "Evolution of repository layout, config, discovery, and attributes"
description: "Discovery and the config parser arrived in 2005, the repository format version gate in 2005, attributes in 2007, conditional includes and the repository object in 2017, ownership checks and safe.directory in 2022, and leading-path globs in 2024. The evolution shows configuration as a long-lived public API and discovery as a trust decision."
---
This part is the environment around the data: where the repository is, which config files apply, how paths are treated, and who is allowed to read the repository. It is easy to overlook because it has no dramatic algorithm, but it is where compatibility and trust boundaries are set. The history is a sequence of additions to a public contract that has to keep working for decades.

## The problem this part solves

A command run in a subdirectory must find the repository, layer global/system/local config, decide whether the repository is trusted, and apply per-path attributes. Each of these decisions is a policy that can change behavior without changing code. The design problem is to make configuration expressive enough for many environments while keeping old keys and old repositories working, and to decide when finding a repository is also a security decision.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-08-16 | [git@d288a7003](https://github.com/git/git/commit/d288a7003) | Setup/discovery: commands can run from a subdirectory. |
| 2005-10-10 | [git@17712991a](https://github.com/git/git/commit/17712991a) | `.git/config` parser: behavior becomes configurable without recompiling. |
| 2005-11-25 | [git@ab9cb76f6](https://github.com/git/git/commit/ab9cb76f6) | Repository format version check: the on-disk layout gets a compatibility gate. |
| 2007-04-12 | [git@d0bfd026a](https://github.com/git/git/commit/d0bfd026a) | Attributes: per-path policy (text/binary, merge driver, filters). |
| 2017-03-01 | [git@3efd0bedc](https://github.com/git/git/commit/3efd0bedc) | Conditional includes: config can depend on path or remote. |
| 2017-06-22 | [git@359efeffc](https://github.com/git/git/commit/359efeffc) | `struct repository`: the repo becomes an object, not a global. |
| 2022-03-02 | [git@8959555ce](https://github.com/git/git/commit/8959555ce) | Ownership check for the top-level directory (the `safe.directory` response). |
| 2022-04-13 | [git@0f85c4a30](https://github.com/git/git/commit/0f85c4a30) | `safe.directory=*` opt-out: the security check gets an explicit escape hatch. |
| 2024-05-29 | [git@313eec177](https://github.com/git/git/commit/313eec177) | `safe.directory` learns leading-path globs. |

## Turning points

### Discovery, config, and the format gate (2005)

Setup and the config parser arrive within two months of each other. Discovery lets a command run from a subdirectory; the config parser lets behavior be changed without recompiling. The repository format version check is the first compatibility gate: a repository declares a format version, and a reader that does not understand it refuses to open the repository. This is the same "refuse what you do not know" rule that later protects new extensions.

### Attributes (2007)

Attributes add per-path policy: whether a path is text or binary, which merge driver applies, which filter converts it, whether export ignores it. The rules are a stack: system, global, repository, and per-directory files, with the nearer file winning. Attributes are configuration for paths, and they travel with the repository, which makes them powerful and dangerous: a repository can change how its content is interpreted.

### Conditional includes and the repository object (2017)

Conditional includes let config depend on the path or remote, so one global config can have different settings for work and personal repositories. The `struct repository` refactor turns the repository from a global into an object that can be passed, which is a prerequisite for multi-repository operations and for testing. Both changes are about making context explicit.

### Ownership and safe.directory (2022)

A repository can be owned by a different user, and Git used to trust the config it found. The ownership check makes discovery a trust decision: if the repository is not owned by the current user, Git refuses to operate unless the path is explicitly allowed. The immediate opt-out (`safe.directory=*`) is a recognition that the check broke legitimate CI and container workflows. The later leading-path glob support narrows the escape hatch. The lesson is that a security default needs a diagnostic and a narrow, auditable exception.

### Leading-path globs (2024)

`safe.directory` learns to match a leading path with a wildcard, so an administrator can allow a directory tree without listing every repository. This is a small feature with a large lesson: a security exception tends to grow, and each growth has to be checked against the trust model.

## What the evolution teaches

- **Configuration is a public API with a long tail.** Keys added in 2005 are still read in 2026; new keys must be namespaced and backward compatible.
- **Format versions are gates, not suggestions.** `core.repositoryFormatVersion` let Git add extensions while refusing unknown layouts.
- **Trust belongs in discovery.** Finding a repository is also deciding whose repository it is; `safe.directory` is an ownership check, not a config feature.
- **Attributes are config for paths.** They generalize "how to treat this path" without adding per-file commands.
- **A security default needs an escape hatch.** The check that broke workflows gained an explicit opt-out; the hard part is keeping the opt-out narrow.

## Design lessons and boundaries

- **Put a version number on the on-disk layout from day one.** Without it, a new field or a new backend cannot be introduced safely.
- **Make discovery and trust two steps.** Locate the repository, then decide whether it is trusted; do not let a directory that happens to contain a `.git` file become a config source automatically.
- **When not to copy `safe.directory=*`:** it disables a security check; it is appropriate for a controlled CI account, not for a shared host.
- **When not to use conditional includes:** if the condition is business logic rather than environment, put it in the application, not in the config layer.

## Related chapters

- [[repository-layout]] — the current `.git` layout and config layers.
- [[config-system]] — the current config parser and precedence.
- [[attributes-per-path-policy]] — the current attribute stack.
- [[repository-discovery-trust]] — the trust boundary in discovery.
- [[evolution-security]] — the incident-driven side of the same history.
