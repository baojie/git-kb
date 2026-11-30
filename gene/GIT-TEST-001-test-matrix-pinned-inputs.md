---
id: GIT-TEST-001
topic: TEST
checklist_row: 57
title: "A test matrix over pinned inputs"
chapters: [test-harness]
description: "Pin every implicit input so results are reproducible, isolate each script in its own sandbox, force rare paths and new formats on with switches over one suite, and check the tests themselves."
born: 2026-11-30
---

## The design question

A system with many formats, configurations, and failure paths cannot be tested by writing a separate suite per combination. Its results also depend on ambient inputs: time, time zone, locale, user identity, and the developer's configuration. And a shell test can silently check nothing while appearing to pass. How do you get reproducible results and cover a combinatorial state space without multiplying the suite?

## Git's answer

Reproducibility comes first. `test-lib.sh` fixes `LANG` and `LC_ALL` to `C`, `TZ` to UTC, `PAGER` to `cat`, `COLUMNS` to 80, and `EDITOR` to an empty command; it clears every `GIT_*` variable except the test controls and fixes author and committer identity and timestamp, with `test_tick` advancing time by 60 seconds when a test needs a newer commit. Each script runs in its own `trash directory.<name>`, system configuration and attributes are disabled, `GIT_CEILING_DIRECTORIES` stops the upward repository search at the trash directory's parent, and `HOME` points into the trash directory. The matrix is covered by switches rather than by new tests: `t/README` lists dozens of `GIT_TEST_*` variables that force rare paths (split index, more than 1024 packs, oversized objects, multithreaded index reads) and new formats (`GIT_TEST_DEFAULT_HASH=sha256`, `GIT_TEST_DEFAULT_REF_FORMAT=reftable`), while other switches force derived structures such as a commit-graph after every commit. Test data is decoupled from the algorithm: `test_oid` substitutes placeholders from data tables, so the same test works under either hash. The tests themselves are checked: `chainlint` rejects a broken `&&` chain, `test_must_fail` accepts only a wrapped git command and distinguishes a normal failure from a crash or a missing program, `test_when_finished` guarantees cleanup, and `--stress` reruns a script until an intermittent failure reproduces. CI runs selected diagonals of the matrix rather than every cell.

## Evidence

- `git@03b4152:t/test-lib.sh#L524-L572` — locale, time zone, pager, terminal width, editor, and identity are all pinned and `GIT_*` is cleared.
- `git@03b4152:t/test-lib.sh#L370-L374` — each script runs in its own trash directory named after the script.
- `git@03b4152:t/README#L368-L453` — the documented `GIT_TEST_*` switches force rare paths and alternate formats.
- `git@03b4152:t/test-lib.sh#L575-L579` — `GIT_TEST_DEFAULT_HASH` and `GIT_TEST_DEFAULT_REF_FORMAT` select the format under test.
- `git@03b4152:t/test-lib-functions.sh#L1788-L1800` — `test_oid` resolves placeholders from tables instead of hard-coded hashes.
- `git@03b4152:t/chainlint.pl#L5-L12` — the linter detects broken `&&` chains before the tests run.

## Cost

Pinned tests differ systematically from the real environment, so defects tied to real time zones, locales, or filesystem behavior are invisible and need separate unpinned tests. Every matrix cell means another full run, and full coverage is too expensive, so routine CI covers only a few diagonals and cross-combinations such as SHA-256 plus reftable plus split index are found later. Tests in one script share a trash directory and depend on earlier setup, so they cannot be run individually or reordered. Contributors must learn the chain, `test_must_fail`, and cleanup conventions.

## When not to

- The product is a library needing fine-grained assertions about internal state: shell end-to-end tests are the wrong tool; use unit tests for internals.
- Pinning masks the bug being chased (time zone, locale, filesystem differences): add unpinned integration tests or prerequisite branches.
- Resources are limited and the matrix explodes: run the default and the next-default format routinely and rotate the rest by risk.
- The system has no content-addressed identity to assert: exact-ID assertions buy less, though pinning inputs still helps.

## Related genes

- [GIT-DATA-001](GIT-DATA-001-content-hash-identity.md) — pinned identity and time are what let tests assert exact object IDs.
- [GIT-EVOL-002](GIT-EVOL-002-format-versioning-evolution.md) — format switches let one suite exercise old and new formats.
- [GIT-PRAC-003](GIT-PRAC-003-compile-time-discipline.md) — the other half of quality control: errors caught before tests run.
- [GIT-ARCH-002](GIT-ARCH-002-disposable-derived-layer.md) — running with a derived structure on and off verifies that it agrees with the slow path.
