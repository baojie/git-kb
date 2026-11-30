---
id: evolution-practice
type: practice
topic: PRAC
genes: ["GIT-TEST-001", "GIT-PRAC-001", "GIT-PRAC-002", "GIT-PRAC-003", "GIT-OBS-001", "GIT-API-001", "GIT-API-002"]
label: "Evolution of engineering practice: portability, build, tests, tracing"
description: "The test framework arrived in 2005, CodingGuidelines in 2007, trace2 in 2019, CMake in 2020, scalar in 2022, Meson in 2024, Rust infrastructure in 2025, and geometric maintenance as the default in 2026. This part has the most commits because it is the substrate every other part depends on; its evolution is about adding build systems and languages incrementally, not replacing them."
---
This part is the least glamorous and the most consequential. Tests, portability, build systems, tracing, and diagnostics are what allow the other parts to be rewritten. The commit count is 35,640, 43% of the history, because almost every change touches a test or a portability shim. The history is not a sequence of dramatic algorithms; it is a sequence of investments that made the dramatic changes possible.

## The problem this part solves

A long-lived C project has to build on many platforms, run tests in a reproducible sandbox, diagnose performance and failures in the field, and adopt new tools without a flag day. The design problem is to keep the substrate stable enough that the rest of the system can change, while adding new build systems, languages, and observability without doubling the maintenance burden.

## Timeline

| Date | Commit | Change |
|---|---|---|
| 2005-05-13 | [git@e1970ce43](https://github.com/git/git/commit/e1970ce43) | Test framework (take two): shell-based tests become the norm. |
| 2007-11-08 | [git@6d0618a82](https://github.com/git/git/commit/6d0618a82) | `CodingGuidelines`: conventions become a reviewed document. |
| 2019-02-22 | [git@ee4512ed4](https://github.com/git/git/commit/ee4512ed4) | trace2: a combined tracing facility for performance and diagnostics. |
| 2020-06-12 | [git@061c2240b](https://github.com/git/git/commit/061c2240b) | CMake support: a second build system is added, not substituted. |
| 2022-09-02 | [git@7b5c93c6c](https://github.com/git/git/commit/7b5c93c6c) | Scalar is included in the standard build: opinionated defaults for large repositories. |
| 2024-12-06 | [git@904339edb](https://github.com/git/git/commit/904339edb) | Meson build system. |
| 2025-10-02 | [git@c184795fc](https://github.com/git/git/commit/c184795fc) | Rust infrastructure, starting with a varint test balloon. |
| 2026-02-24 | [git@452b12c2e0](https://github.com/git/git/commit/452b12c2e0) | Geometric maintenance becomes the default strategy. |

## Turning points

### The test framework (2005)

The shell-based test framework arrives in May 2005, one month after the initial revision. It gives every change a reproducible sandbox and a way to encode a bug as a test. The framework grows into thousands of test scripts, and it is the reason Git can rewrite core algorithms (merge-ort, reftable, sparse-index) with confidence. The cost is a large, slow test suite and a test harness that is itself a program to maintain.

### CodingGuidelines (2007)

`CodingGuidelines` turns conventions into a reviewed document: naming, memory ownership, error handling, and portability rules. It is not enforced by the compiler, but it gives reviewers a shared reference. The evolution is a move from tacit style to explicit policy, which is necessary when the contributor base grows.

### trace2 (2019)

trace2 provides a structured event stream for performance and diagnostics, with a session lineage and multiple output targets. It replaces ad hoc tracing with a common facility. The lesson is that observability is a feature: a system this large cannot be debugged from the outside without a stable event model and privacy boundaries.

### Build systems: CMake, Meson, Rust (2020–2025)

CMake arrives in 2020 as an alternative to Make, Meson in 2024, and Rust infrastructure in 2025. None of them replaces Make immediately; they are added incrementally, with CI coverage. Rust begins as a varint test balloon, not a rewrite. The pattern is the same as the other parts: bring the new tool up beside the old one, prove it on a small surface, and only then expand.

### Scalar and geometric maintenance (2022–2026)

Scalar packages opinionated defaults for large repositories: partial clone, sparse checkout, fsmonitor, and background maintenance. Geometric maintenance becomes the default in 2026. These are product-level changes built on the mechanisms in other parts; they show that the practice layer is not only tests and build, but also the delivery of recommended defaults.

## What the evolution teaches

- **The test harness is a force multiplier.** Shell tests, test helpers, and a large `t/` suite let Git rewrite core algorithms with confidence.
- **Portability is an explicit layer.** `compat/` isolates platform differences; new platforms add code there, not scattered `#ifdef`s.
- **Build systems are added incrementally.** Make remained; CMake and Meson arrived as alternatives. Rust is being introduced as a test balloon, not a flag-day rewrite.
- **Observability is a feature.** trace2 made performance and failure diagnosis a first-class output, which is necessary for a system this large.
- **The substrate has the most commits because it is touched by everything.** Do not mistake volume for importance, but do not underestimate the substrate either.

## Design lessons and boundaries

- **Multiple build systems drift.** Every new build path must be kept in CI, or it becomes a stale second source. Git pays this cost with CMake, Meson, and Make in parallel.
- **A new language adds toolchain and portability cost.** Git's incremental Rust approach limits the cost but does not eliminate it.
- **When not to add a build system:** if the existing build works on all target platforms and the new system does not unlock a required platform or tool, it is maintenance without a payoff.
- **When not to rewrite in a new language:** a test balloon is cheap; a flag-day rewrite of a twenty-year-old C codebase is not.
- **When not to trust the test suite alone:** tests encode known cases; security and compatibility need adversarial review and real-world deployment.

## Related chapters

- [[test-harness]] — the current test framework and its checks.
- [[portability-compat-layer]] — the current compatibility layer.
- [[observability-trace2]] — the current tracing facility.
- [[c-api-hygiene]] — the current code-level discipline.
- [[scalar-opinionated-defaults]] — the current packaged defaults for large repositories.
