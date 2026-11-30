---
id: GIT-PRAC-002
topic: PRAC
checklist_row: 41
title: "Fencing environment differences into one layer"
chapters: [portability-compat-layer]
description: "Concentrate every platform difference in one compatibility layer behind an umbrella header, give missing capabilities same-named stand-ins that fail explicitly beyond the used subset, express differences as capability switches fixed at build time, define subsystem interfaces with per-platform backends, and write support as a tiered reciprocal commitment."
born: 2026-11-30
---

## The design question

A long-lived system must run on many operating systems, storage backends, and clouds, but platform conditionals grow like mold into application code until adding one environment means auditing the whole codebase. Probing at run time hides behavior; probing at build time hard-codes assumptions that go stale. At the community level, claiming to support a long list of untestable platforms is a commitment with no verification. The design question is how to press every difference into a thin layer and how to define support honestly.

## Git's answer

The first include in every C file must be the umbrella header `git-compat-util.h`, which hides the ordering of system headers and the feature macros that must be defined before them; application code does not include system headers directly. A function a platform lacks or implements badly gets a same-named stand-in: the header renames the symbol with a macro, and a file under `compat/` implements only the subset Git actually uses, erroring explicitly on anything beyond it. Differences are expressed as `NO_*` and `HAVE_*` capability switches fixed at build time, each with a one-line description, and `config.mak.uname` presets a set per system name, so a new platform declares what it has and lacks rather than adding a new name in the code.

When the whole subsystem differs, the code first defines a platform-independent interface and then writes one backend per platform; with no backend the feature is absent at build time and the layer above falls back. Support is a tiered, reciprocal commitment: the project promises as much as the platform's side provides in testing, and a compatibility workaround must be labeled with its source, placed in a separate test file, and carry an expiry date of at most one year.

## Evidence

- `git@03b4152:Documentation/CodingGuidelines#L544-L579` — every C file must include `git-compat-util.h` first and must not include system headers itself.
- `git@03b4152:compat/posix.h#L278-L295` — `mmap` is renamed to `git_mmap` where the platform lacks it.
- `git@03b4152:compat/mmap.c#L1-L39` — the stand-in implements the read-only subset and errors on unsupported uses.
- `git@03b4152:config.mak.uname#L1-L7` — a set of capability switches is preset by system name.
- `git@03b4152:compat/fsmonitor/fsm-listen.h#L1-L46` — four platform-independent listener functions that every backend must implement.
- `git@03b4152:Documentation/technical/platform-support.adoc#L41-L165` — the three support tiers, each matched to the testing the platform's stakeholders provide.
- `git@03b4152:Documentation/technical/platform-support.adoc#L123-L165` — compatibility tests must be labeled and carry an expiry date.

## Cost

The umbrella header has grown large, any change triggers a full rebuild, and it also carries responsibilities unrelated to portability, so its boundary is unclear. A stand-in differs from the native implementation in performance and semantics, the macro renaming confuses debuggers and error messages, and it covers only the usages already in use. The number of capability switches only grows, combinations explode and cannot all be tested, and the per-system presets go stale. A platform-independent interface can be designed well only after looking at two or three platforms, and backend behavior is hard to make fully consistent. The support policy relies on voluntary compliance.

## When not to

- An internal system aimed at one or two controlled environments: use the native interface directly.
- Environment differences that change at run time, such as one process reaching several storage backends: build-time switches are not enough; use runtime-replaceable interfaces.
- A stand-in that cannot provide the same key guarantees, especially persistence and atomicity: do not replace the native call silently; make the layer above aware of the difference.

## Related genes

- [GIT-PRAC-003](GIT-PRAC-003-compile-time-discipline.md) — the same umbrella header also carries the banned-function and overflow discipline.
- [GIT-STOR-002](GIT-STOR-002-durability-fsync.md) — where each platform's differing flush semantics are expressed.
- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — the general commitment and deprecation approach the expiry policy applies.
- [GIT-CONC-005](GIT-CONC-005-background-maintenance-scheduling.md) — the scheduler backend table reuses the define-interface-then-backends pattern.
