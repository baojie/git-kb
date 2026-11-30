---
id: GIT-SEC-001
topic: SEC
checklist_row: 10
title: "Validating external writes"
chapters: [transport-protocol, path-and-input-security, hooks]
description: "Put validation on the one road every external write must cross, reject filesystem aliases and option-shaped data, and quarantine incoming objects until policy has passed."
born: 2026-11-30
---

## The design question

A clone or push writes data a stranger constructed onto your disk: paths decide where files land, and configuration or hooks can name programs to run. Validating at each input source is easy to get wrong and easy to bypass when a new writer appears. Where should the check sit so that no path into the system escapes it, and what must be rejected before anything becomes visible?

## Git's answer

Path validation sits on the single road into the index. `add_index_entry_with_check` calls `verify_path_internal` before adding any entry and rejects it with `invalid path`; checkout, merge, `read-tree`, and `update-index` all pass through the index eventually. The test covers `.` and `..`, `.git` in any case, and the aliases a filesystem resolves to `.git`: NTFS trailing spaces and dots, `git~1`, alternate data streams, and the zero-width characters HFS+ ignores. Writing files never follows a symbolic link: `check_path` uses `has_dirs_only_path` to confirm every prefix level is a real directory.

Outbound capabilities are tiered: `GIT_ALLOW_PROTOCOL` wins, then `protocol.<name>.allow`, then `protocol.allow`; by default http, https, git, and ssh are always allowed, `ext` never, and other protocols only when the user invoked them directly. Strings from data that reach a subprocess are rejected if they start with `-`. A push is quarantined: `receive-pack` opens an object transaction, writes new objects into a temporary quarantine, lets `pre-receive` see them through an environment variable while other readers cannot, rejects any ref update inside the quarantine, and only after the hook passes migrates the objects into the real database.

## Evidence

- `git@03b4152:read-cache.c#L1312-L1315` — every index entry is validated before it is added, with `invalid path` on failure.
- `git@03b4152:path.c#L1378-L1449` — NTFS aliases (`git~1`, trailing spaces and dots, alternate data streams) are treated as `.git`.
- `git@03b4152:entry.c#L425-L440` — checkout confirms every path prefix is a real directory and never crosses a symbolic link.
- `git@03b4152:transport.c#L1092-L1184` — protocol tiers, with `ext` never allowed by default and unknown protocols only for direct user invocation.
- `git@03b4152:path.c#L1540-L1543` — a string from data that starts with `-` is treated as option injection.
- `git@03b4152:builtin/receive-pack.c#L2081-L2108` — after `pre-receive` passes, objects are migrated from quarantine into the real database.

## Cost

The alias check is a blacklist that must grow with every filesystem quirk, and its comment admits it is incomplete. A tree can still contain an illegal path; it simply cannot enter the index, so fsck is also needed when receiving. The symbolic-link check is cached, and the cache must be invalidated before each checkout or it makes stale decisions. "Invoked directly by the user" travels between processes as an environment variable, so an internal call that forgets to set it upgrades an indirect request. The option rule is crude and only covers known subprocess fields. Quarantine doubles I/O for a large push, and a hook cannot update a ref there, which breaks workflows that create tags in `pre-receive`.

## When not to

- Legal paths can be restricted to a small character set: an allowlist is far more reliable than enumerating dangerous aliases.
- All data is produced by trusted parties and never crosses a trust boundary: the alias machinery protects no one.
- The system never invokes subprocesses with data-derived strings: option injection is not a live risk.
- Content is pure data with no pathnames and no executable extension points: validate size and integrity instead.

## Related genes

- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — the same boundary generalized across input sources.
- [GIT-SEC-002](GIT-SEC-002-extension-code-trust.md) — who may turn on the hooks and configuration that execute code.
- [GIT-SEC-008](GIT-SEC-008-resource-limits.md) — the third dimension of untrusted input: volume and resource ceilings.
- [GIT-DATA-002](GIT-DATA-002-canonical-serialization.md) — rejecting alternate spellings is also what keeps a name unique.
