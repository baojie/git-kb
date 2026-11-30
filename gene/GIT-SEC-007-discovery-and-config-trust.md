---
id: GIT-SEC-007
topic: SEC
checklist_row: 45
title: "Discovery and config trust"
chapters: [repository-discovery-trust]
description: "Separate finding a repository from trusting it: bound the upward search by a ceiling and a filesystem boundary, check ownership before reading any configuration, recognize allowances only from protected configuration, tighten implicit discovery of a bare repository, handle privilege elevation precisely, and give the narrowest allowance in the refusal."
born: 2026-11-30
---

## The design question

A tool that finds its project by the current directory is convenient, but a repository carries configuration that can name programs to execute, so discovering a repository and reading its configuration amounts to running instructions someone else wrote. Trusting the current directory because the user ran the command there is wrong when the directory came from someone else, for example a shared directory, a mounted disk, or a cloned tree. The design question is how to keep discovery convenient while drawing the basis for trust from a fact the discovered party cannot control.

## Git's answer

Discovery and trust are two steps. When no repository is given, Git walks up from the current directory probing, at each level, a `.git` file, a `.git` directory, and the directory itself as a bare repository, and stops at a ceiling directory or a filesystem boundary unless crossing is explicitly allowed. After finding a candidate, before reading any of its configuration, it checks that the gitfile, the working tree, and the repository directory are all owned by the current user; if not, discovery ends.

An allowance is recognized only from protected configuration, meaning system, user, and command-line configuration, never the repository's own. The matching rules are exact path, a prefix for entries ending in `/*`, `*` for everything, an empty value that clears earlier entries, and rejection of a non-absolute path with a warning. A separate switch can require a bare repository to be named explicitly, closing the path where a cloned working tree contains a bare-repository-shaped subdirectory. When running through a privilege-elevation command, Git reads the environment variable it left and treats the original user as another trusted owner. Each refusal names the reason and gives the copy-pasteable narrowest command that would allow it.

## Evidence

- `git@03b4152:setup.c#L1569-L1724` — the upward search probes in a fixed order and stops at a ceiling or filesystem boundary.
- `git@03b4152:setup.c#L1423-L1461` — ownership of the gitfile, working tree, and repository directory is checked, and `safe.directory` is looked up in protected configuration.
- `git@03b4152:setup.c#L1363-L1421` — the allowance matching rules, from exact through prefix and star to empty-clears.
- `git@03b4152:setup.c#L1484-L1513` — the bare repository policy is read from protected configuration.
- `git@03b4152:setup.c#L1968-L2002` — refusal messages state the reason and print the allow command.
- `git@03b4152:git-compat-util.h#L272-L339` — the privilege-elevation environment variable treated as another trusted owner.

## Cost

Ownership is a coarse proxy: different user numbers in containers, ownership mapping on network filesystems, caches restored by continuous integration, and repositories shared by several people all trip the check. Users often cannot figure out why a setting placed in the repository does not take effect, and the star option gets used as a way to turn the check off. The bare repository default is still permissive, with a safer value announced for a future major version. The elevation variable is itself trusted. Putting the allowance command in the error message makes thoughtless copy-paste easy.

## When not to

- A server-side repository maintained by several users together: the ownership check is neither applicable nor sufficient; run the service under a dedicated account and define access control and auditing.
- Containers and continuous integration where user numbers themselves are meaningless: judge by origin, such as the image, a read-only mount, or whether the pipeline created it.
- A ledger client: do not auto-load from the working directory any configuration that can affect signing, connection targets, or the approval flow; such configuration should come only from user-level or administrator-distributed locations.

## Related genes

- [GIT-SEC-002](GIT-SEC-002-extension-code-trust.md) — configuration and hooks amount to executable code, which is why discovery is a trust decision.
- [GIT-SEC-004](GIT-SEC-004-untrusted-input-boundaries.md) — the other boundary, untrusted paths arriving from repository content.
- [GIT-PRAC-001](GIT-PRAC-001-error-reporting-conventions.md) — how a refusal message names a clear next step.
