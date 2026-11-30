---
id: GIT-SEC-004
topic: SEC
checklist_row: 22
title: "Untrusted input boundaries"
chapters: [path-and-input-security, fast-import-interop]
description: "Put path validation on the single road into the index, validate for the strictest filesystem, never follow symlinks when writing, tier protocols by risk and caller, and make a data-driven stream request dangerous capabilities only from the command line."
born: 2026-11-30
---

## The design question

Cloning writes a stranger's directory tree onto local disk, and an import stream from a third-party tool can describe paths, refs, and file-touching features. Paths, URLs, and streams are data, yet they steer where bytes land and which programs run. Where should validation live so that no entry path, present or future, can bypass it, and how do you stop data from becoming code or options?

## Git's answer

Path validation sits on the one road every entry takes, not at each source. `add_index_entry_with_check` calls `verify_path_internal` before any entry enters the index, rejecting `.`, `..`, `.git` in any case, double slashes, drive letters, and overlong paths; building a cache entry from a path carries the same check. The `.git` test covers filesystem aliases, not just bytes: with NTFS protection on, `is_ntfs_dotgit` treats trailing spaces and dots, the `git~1` short name, and alternate-data-stream syntax as `.git`; with HFS protection on, zero-width and direction-control characters that HFS+ ignores are skipped before comparison. Checkout never follows a symlink in the path: `check_path` uses `has_dirs_only_path` to confirm every prefix level is a real directory, with an lstat cache that is invalidated per checkout.

Protocols are allowed in tiers: `GIT_ALLOW_PROTOCOL` first, then `protocol.<name>.allow`, then `protocol.allow`; by default http, https, git, and ssh are always allowed, `ext` is never allowed, and other protocols only when the request came from the user (`GIT_PROTOCOL_FROM_USER`), which the submodule entry point deliberately clears. A string from data that starts with `-` is treated as option injection by `looks_like_command_line_option`, and fsck checks `.gitmodules` names, URLs, paths, and update modes before they can propagate. An import stream is equally untrusted: features that read or write local files, such as marks files or submodule rewriting, are rejected unless `--allow-unsafe-features` is on the command line, `--done` requires an explicit end marker so a truncated stream is an error, and a crash writes a report with the recent command history.

## Evidence

- `git@03b4152:read-cache.c#L1312-L1315` — every entry is path-checked at the single point where it enters the index.
- `git@03b4152:path.c#L1378-L1449` — NTFS trailing-dot, short-name, and data-stream aliases of `.git` are recognized.
- `git@03b4152:transport.c#L1092-L1184` — protocol permission combines a built-in tier with who is making the request.
- `git@03b4152:path.c#L1540-L1543` — a data-derived string starting with a dash is treated as an option.
- `git@03b4152:builtin/fast-import.c#L3892-L3943` — file-touching stream features require command-line authorization.
- `git@03b4152:builtin/fast-import.c#L4299-L4300` — under `--done` a stream without the explicit end marker is treated as an interruption.

## Cost

The filesystem-alias rules are a blacklist that must grow with every newly discovered alias, and the source itself admits the HFS list is incomplete. Rejecting every leading dash also rejects legitimate names. The "request came from the user" bit travels between processes in an environment variable, so any internal caller that forgets to clear it upgrades an indirect request to a trusted one. An illegal path can still exist inside a tree object until fsck sees it, so receive-time checking is also needed. Import authorization adds a flag that incremental-import scripts must remember, and the crash report lands in the repository directory for a human to clean up.

## When not to

- An allowlist is possible: if legal paths fit a small character set, restricting to it is far more reliable than enumerating dangerous aliases.
- "Reject anything starting with a dash" as the only defense: still pass arguments as an array rather than a shell string, and put `--` before them.
- Data produced entirely by trusted parties inside one trust boundary: the full filesystem-alias and protocol-tier machinery is unnecessary.

## Related genes

- [GIT-SEC-008](GIT-SEC-008-resource-limits.md) — the third dimension of untrusted input: volume and resource ceilings.
- [GIT-SEC-007](GIT-SEC-007-discovery-and-config-trust.md) — the same question for configuration loaded from a containing directory.
- [GIT-COMM-001](GIT-COMM-001-foreign-system-import-and-bridge.md) — the import and bridging paths this validation must cover.
