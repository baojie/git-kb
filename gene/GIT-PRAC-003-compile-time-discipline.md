---
id: GIT-PRAC-003
topic: PRAC
checklist_row: 58
title: "Discipline enforced by the toolchain"
chapters: [c-api-hygiene]
description: "Turn team conventions into compile errors, invariant-carrying types, checked arithmetic, classified failures, and code-rewrite rules that fail CI."
born: 2026-11-30
---

## The design question

A long-lived codebase written by many people accumulates the same low-level mistakes: dangerous library calls, manual buffer bookkeeping, overflowing size arithmetic, inconsistent error paths. Review catches some of them, but reviewers tire and miss things, and a guideline that depends on memory is not a constraint. What enforces code-level discipline when review cannot?

## Git's answer

Git mechanizes the conventions. `banned.h` redefines `strcpy`, `strcat`, `strncpy`, `strncat`, `strtok`, `sprintf`, `vsprintf`, `gmtime`, `localtime`, `ctime`, `asctime`, and `mktemp` as `sorry_<name>_is_a_banned_function`, so any use is a compile error with a self-explaining name; the header is pulled in by `git-compat-util.h`, which every source file includes. Raw character arrays are replaced by `strbuf`, whose header states the invariants (`buf` never NULL, at least `len + 1` bytes allocated, always NUL-terminated but possibly containing embedded NULs) and whose unallocated form points at a shared empty buffer. Size arithmetic goes through `st_add`, `st_mult`, and `st_sub`, which call `die` on overflow, and the allocation macros route their multiplication through them. `xsnprintf` calls `BUG` rather than truncating. Failures are classified: `BUG` prints file and line, records to trace2, and aborts, with a lowercase `bug()` plus `BUG_if_bug()` for accumulating several; `die` prints and exits 128; `error` prints and returns so the caller decides. Coding guidelines fix the message format and which messages are translated. Idioms are enforced by Coccinelle semantic patches under `tools/coccinelle/`, whose README states that a produced patch means a regression; the CI static-analysis job fails on any suggested rewrite and also checks that headers are self-contained, and leak checking runs as a routine CI job.

## Evidence

- `git@03b4152:banned.h#L1-L45` — banned functions are redefined as a nonexistent identifier so misuse fails to compile.
- `git@03b4152:git-compat-util.h#L1085-L1085` — the ban header is included by the umbrella header every source file uses.
- `git@03b4152:strbuf.h#L14-L50` — the buffer type's invariants are written next to its definition.
- `git@03b4152:git-compat-util.h#L622-L664` — `st_add`, `st_mult`, and `st_sub` check `size_t` overflow and die with both operands.
- `git@03b4152:tools/coccinelle/README#L1-L24` — a patch produced by `make coccicheck` is defined as a regression.
- `git@03b4152:ci/run-static-analysis.sh#L1-L33` — CI fails when the semantic patches find anything and also checks header self-containment.

## Cost

The bans require safe replacements, so the migration must be complete before a function is added to the list. Same-named macros in third-party headers force `banned.h` to be included last. `st_mult` costs one comparison per operation, and dying on overflow is hostile to long-running processes. `die` is unrecoverable and is a main reason the core is hard to turn into a library, and the boundary between `BUG` and `die` still needs judgment. Semantic patches have a learning curve, broad rules produce false positives, and every CI check adds time.

## When not to

- The language is memory-safe (Rust, Go, Java): most of this C-specific discipline comes from the language; spend effort on that language's risks instead.
- The project is small and short-lived: semantic patches and many CI checks cost more than they save; start with a ban list and warnings as errors.
- The code is a library: do not copy the exit-on-error style; return errors to the caller.
- The checked invariant is semantic rather than syntactic (a business rule): a code-rewrite rule will not express it; use types or runtime validation.

## Related genes

- [GIT-PRAC-001](GIT-PRAC-001-error-reporting-conventions.md) — the caller-facing side of the same BUG, die, and error classification.
- [GIT-SEC-008](GIT-SEC-008-resource-limits.md) — checked size arithmetic is the last line of defense against hostile counts.
- [GIT-PRAC-002](GIT-PRAC-002-portability-layer.md) — the umbrella header that also carries the platform compatibility layer.
- [GIT-TEST-001](GIT-TEST-001-test-matrix-pinned-inputs.md) — tests and CI complete what compile-time checks cannot catch.
