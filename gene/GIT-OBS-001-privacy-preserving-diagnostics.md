---
id: GIT-OBS-001
topic: OBS
checklist_row: 26
title: "Privacy-preserving diagnostics"
chapters: [diagnostics-supportability, observability-trace2]
description: "Collect environment and data shape by default, widen only by an explicit choice with a written warning, keep output local for the user to review, and redact secrets from structured telemetry by default."
born: 2026-11-30
---

## The design question

Support needs a failing deployment's version, environment, configuration, and data size, but those facts sit next to the content the user must protect: source files, ledger entries, credentials. A collector that takes too little forces rounds of questions; one that takes too much becomes a leak, and users disable it. How much should a diagnostic tool gather by default, and who decides to widen it?

## Git's answer

Two commands split the job. `bugreport` writes a local text file with version and build options, `uname`, compiler, libc, and `$SHELL`; enabled hooks are listed by name only, never by content; the template tells the user to review the report and delete any line they do not want to share, and the file is created with `O_CREAT | O_EXCL` so it never overwrites older evidence. `diagnose` writes a zip whose default `stats` mode holds only shape: pack names and sizes including alternates, loose-object counts and their per-directory distribution, disk space, and the repository root. Only an explicit `--mode=all` adds top-level `.git` files and a few directories, with documentation warning that these can reconstruct the repository; the archive is packed against an empty tree, so working-tree content cannot slip in. Neither command uploads anything.

The structured telemetry path, trace2, applies the same boundary to logs that leave the machine: events have a fixed schema and a versioned machine format, configuration is read only from the system and global layers so an untrusted repository cannot turn it on or redirect it, configuration values and environment variables are emitted only when listed on an allowlist, and a password embedded in a URL argument becomes `<REDACTED>` unless redaction is explicitly disabled.

## Evidence

- `git@03b4152:builtin/bugreport.c#L65-L86` — the template asks the user to review the report and delete lines they do not want to share.
- `git@03b4152:builtin/bugreport.c#L40-L55` — hooks are listed only by name, not by script content.
- `git@03b4152:diagnose.c#L181-L239` — default `stats` mode collects version, root, disk space, pack names and sizes, and loose-object counts.
- `git@03b4152:diagnose.c#L253-L262` — the diagnostic archive is built on an empty tree, so no working-tree content is included.
- `git@03b4152:trace2/tr2_cfg.c#L17-L36` — configuration and environment values are emitted only when on an allowlist.
- `git@03b4152:trace2.c#L252-L278` — a password in a URL argument is replaced with `<REDACTED>` by default.

## Cost

The default shape report cannot locate every problem, so some incidents still need `--mode=all`. That wider mode can carry the repository configuration, including a credential embedded in a remote URL, and it relies on the user reading the warning. Even shape leaks business conditions through pack counts, sizes, and paths. On the telemetry side the allowlist must be maintained by an administrator or the logs lose context, and redaction covers only known URL forms, so secrets in other forms still leak.

## When not to

- In a controlled hosted environment where the operator is the user, explicitly configured telemetry and central logging can be used directly instead of asking the user to send a bundle.
- For extremely sensitive data (ledgers, healthcare), even counts, sizes, and path names can leak, so the report needs further de-identification such as order-of-magnitude rounding and removed paths.
- Never make the full `--mode=all` collection the default, even though it would make support easier.

## Related genes

- [GIT-SEC-006](GIT-SEC-006-credential-helpers.md) — credentials are exactly the content a diagnostic tool must never carry.
- [GIT-PRAC-001](GIT-PRAC-001-error-reporting-conventions.md) — the error reports that diagnostics collect also pass through one filtered output point.
- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — repository content is untrusted input, which is why the report collects shape rather than content.
