---
id: GIT-API-001
topic: API
checklist_row: 14
title: "Stable interface, format, and protocol"
chapters: [plumbing-porcelain, pattern-format-as-contract]
description: "Promise stability only to the machine-facing commands and modes scripts depend on, and treat the on-disk format and wire protocol, not library functions, as the real long-term contract."
born: 2026-11-30
---

## The design question

Which parts of a long-lived tool may change freely, and which must never change a byte? People want friendlier output and smarter defaults, while scripts, IDEs, and independent implementations need a surface that stays fixed for years; freezing everything stops progress, and freezing nothing breaks every consumer on upgrade. The stable external interface is therefore not whatever API happens to exist, but a small documented promise about which parts are allowed to move.

## Git's answer

The manual draws an interface line: plumbing commands promise stable input, output, option sets, and semantics, while porcelain may change to improve the user experience. The classification is data, not folklore: `command-list.txt` tags every command (`mainporcelain`, `plumbinginterrogators`, `plumbingmanipulators`), and a porcelain command can open a stable machine mode, as `status --porcelain` does. Commands themselves are rows in `commands[]` of `struct cmd_struct` (name, function, option bits), and an unknown command name falls through to an external `git-<name>` on `PATH`.

The deeper contract is the data, not the code. The repository format carries a version and named extensions, and an unrecognized extension makes an old reader refuse the repository rather than corrupt it. The wire protocol advertises capabilities and lets the client select among them, and requesting an unadvertised capability is an error. The C core cannot be a library because it calls `die()` and keeps global state, so embedders reimplement the format and protocol (libgit2, JGit); that is evidence that the true external API is the byte format and the protocol, with the command layering as the human-facing half of the same promise.

## Evidence

- `git@03b4152:Documentation/git.adoc#L304-L309` — plumbing's input, output, options, and semantics are declared much more stable than porcelain's.
- `git@03b4152:command-list.txt#L1-L30` — every command is classified into a category, making the layering machine-readable.
- `git@03b4152:Documentation/git-status.adoc#L39-L46` — a porcelain command can offer a stable machine-readable mode independent of user configuration.
- `git@03b4152:git.c#L533-L689` — builtins are one table of name, function pointer, and option bits.
- `git@03b4152:setup.c#L888-L925` — an unrecognized repository extension makes Git refuse to open the repository.
- `git@03b4152:serve.c#L310-L315` — a v2 server rejects a capability the client requested but the server did not advertise.

## Cost

Stability is expensive, so it must be rationed: every command marked stable loses the freedom to improve its output, and the promise must be tested as a snapshot contract. The word porcelain becomes self-contradictory because `--porcelain` is precisely the stable mode. Refusing unknown extensions makes a new repository unreadable by old tools even when the new feature is harmless. Protocol v0 had to hide its capability list after a NUL because the original format reserved no extension slot, showing the price of patching a contract too late. And once others reimplement the format, each new capability or hash algorithm must be chased by every implementation.

## When not to

- A single deployed version where clients and server always upgrade together: capability negotiation and a layered stability promise are unnecessary; one version number is enough.
- An early prototype whose shape is still changing: freezing an interface too early locks in the design; mark everything unstable first and draw the line later.
- Purely presentational or optional metadata: do not refuse unknown fields; design them to be ignorable so old readers are not blocked for no reason.

## Related genes

- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — the version-and-extension machinery behind the on-disk half of the contract.
- [GIT-API-002](GIT-API-002-batch-machine-interface.md) — the concrete shape of a machine-facing interface once stability is promised.
- [GIT-SEC-002](GIT-SEC-002-extension-code-trust.md) — who may execute the extension points that sit beside the stable interface.
