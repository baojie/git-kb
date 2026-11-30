---
id: test-harness
type: practice
topic: TEST
genes: [GIT-TEST-001]
label: "The test system: reproducible sandboxes, a switch matrix, and checks on the tests themselves"
description: "Git's test suite is more than a thousand shell scripts plus a set of C unit tests: each script runs in its own \"trash directory\", with identity, time, language, and configuration all pinned down; a batch of GIT_TEST_* environment variables forces rare paths and new formats (SHA-256, reftable, split index, commit-graph) to be on, letting the same suite cover the whole matrix; and the tests themselves are checked too: &&-chain lint, only git commands allowed to fail, and hash-independent OID placeholders."
---
Earlier chapters kept saying "this design needs what tests". This chapter looks at how Git tests itself. Its test system deserves separate study for three reasons: it makes a command-line tool whose inputs are the filesystem, timestamps, and environment variables **reproducible**; it uses a set of environment variables to force "optimizations that are off by default" and "new formats that are not yet the default" on across the whole suite, covering **the entire configuration matrix with one suite**; and it treats "the test is written wrong" as a class of defect that needs automatic detection. These three points apply directly to any system that needs ledger or version semantics: bugs in such systems often appear only under a particular format, a particular ordering, or a particular environment.

## The problem it solves

- A command's output depends on the current time, time zone, user name, language, the user's `~/.gitconfig`, the system configuration, terminal width, editor... How can a test get the same result on any machine?
- Many code paths trigger only under special conditions: more than 1024 packs, objects over 2 GB, multithreaded reading of the index (staging area), split index enabled. How can those be tested without creating those conditions?
- New formats such as SHA-256 and reftable are not yet the default. How can one guarantee that a thousand-plus tests hold for them as well?
- Shell tests easily turn into tests that "seem to pass but check nothing". How can that be found automatically?

## Code map

- Test scripts and assertion functions: `test_expect_success` ([`git@03b4152:t/test-lib-functions.sh#L924-L946`](https://github.com/git/git/blob/03b4152/t/test-lib-functions.sh#L924-L946)), `test_must_fail` ([`git@03b4152:t/test-lib-functions.sh#L1183-L1222`](https://github.com/git/git/blob/03b4152/t/test-lib-functions.sh#L1183-L1222)), `test_when_finished` ([`git@03b4152:t/test-lib-functions.sh#L1516-L1524`](https://github.com/git/git/blob/03b4152/t/test-lib-functions.sh#L1516-L1524)), `test_tick` ([`git@03b4152:t/test-lib-functions.sh#L136-L146`](https://github.com/git/git/blob/03b4152/t/test-lib-functions.sh#L136-L146)).
- Pinned environment: language, time zone, pager, terminal width, editor; the user's `GIT_*` variables are cleared, and author and committer identity and time are fixed ([`git@03b4152:t/test-lib.sh#L524-L572`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L524-L572)); the default hash and ref format are determined by `GIT_TEST_DEFAULT_HASH` and `GIT_TEST_DEFAULT_REF_FORMAT` ([`git@03b4152:t/test-lib.sh#L575-L579`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L575-L579)).
- Sandbox: one trash directory per script ([`git@03b4152:t/test-lib.sh#L370-L374`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L370-L374)); system configuration and attributes are ignored, and the upward repository search stops at the parent directory of the trash directory ([`git@03b4152:t/test-lib.sh#L1458-L1462`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L1458-L1462)); `HOME` points at the trash directory ([`git@03b4152:t/test-lib.sh#L1593-L1597`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L1593-L1597)).
- Prerequisites: `test_lazy_prereq`, probed on demand, for example probing whether the filesystem is case-insensitive ([`git@03b4152:t/test-lib.sh#L1817-L1821`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L1817-L1821)).
- Hash-independent test data: `test_oid` fetches a placeholder OID according to the current algorithm ([`git@03b4152:t/test-lib-functions.sh#L1788-L1800`](https://github.com/git/git/blob/03b4152/t/test-lib-functions.sh#L1788-L1800)); the data tables are in [`git@03b4152:t/oid-info/hash-info#L1-L11`](https://github.com/git/git/blob/03b4152/t/oid-info/hash-info#L1-L11).
- Switch matrix: the `GIT_TEST_*` descriptions in `t/README`, covering split index, commit-graph, multi-pack index, index version and thread count, hash algorithm, ref format, and so on ([`git@03b4152:t/README#L368-L453`](https://github.com/git/git/blob/03b4152/t/README#L368-L453)); where the commit-graph switch lands in the code ([`git@03b4152:commit-graph.c#L31-L42`](https://github.com/git/git/blob/03b4152/commit-graph.c#L31-L42)).
- Checks on the tests: chainlint checks for broken `&&` chains ([`git@03b4152:t/chainlint.pl#L5-L12`](https://github.com/git/git/blob/03b4152/t/chainlint.pl#L5-L12), [`git@03b4152:t/README#L196-L204`](https://github.com/git/git/blob/03b4152/t/README#L196-L204)); `--stress` runs in parallel repeatedly until something fails ([`git@03b4152:t/README#L206-L222`](https://github.com/git/git/blob/03b4152/t/README#L206-L222)).
- Unit tests: the C unit tests under `t/unit-tests/`, covering hashing, hash tables, priority queues, the OID structure, and reftable's blocks, records, stacks, and merge iterators (28 `u-*.c` files in the directory, for example [`git@03b4152:t/unit-tests/u-reftable-stack.c#L1-L20`](https://github.com/git/git/blob/03b4152/t/unit-tests/u-reftable-stack.c#L1-L20)).

## Key design decisions

### 1. Reproducible: pin down every implicit input

**Approach**: When `test-lib.sh` starts it sets `LANG` and `LC_ALL` to `C`, `TZ` to `UTC`, `PAGER` to `cat`, `COLUMNS` to 80, and `EDITOR` to an empty command; it clears every `GIT_*` environment variable except the test-control ones; author and committer are fixed to `A U Thor <author@example.com>` and `C O Mitter <committer@example.com>`, and the time is fixed to the same timestamp ([`git@03b4152:t/test-lib.sh#L524-L572`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L524-L572)). When time needs to advance, `test_tick` is called, adding 60 seconds each time ([`git@03b4152:t/test-lib-functions.sh#L136-L146`](https://github.com/git/git/blob/03b4152/t/test-lib-functions.sh#L136-L146)).

**Why**: A commit object's ID is determined by the author, the committer, the time, and the content (see [[object-model]]). As long as those inputs are fixed, the same test generates exactly the same object ID on any machine at any moment, and the test can assert specific hash values and output text directly. Time is advanced with an explicit `test_tick`, so the test author can control precisely "which commit is newer", which is essential for algorithms that depend on commit time (see [[dag-and-merge]]).

**Cost**: The tests differ systematically from the real environment: real users' time zones, languages, and configuration combinations are not covered, and related defects can only be found by dedicated tests or user reports.

### 2. Sandbox: one trash directory per script, cutting every connection to the local machine

**Approach**: Each script runs in `trash directory.<script name>` ([`git@03b4152:t/test-lib.sh#L370-L374`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L370-L374)); `GIT_CONFIG_NOSYSTEM` and `GIT_ATTR_NOSYSTEM` disable system-level configuration and attributes, and `GIT_CEILING_DIRECTORIES` is set to the parent directory of the trash directory, preventing an upward search from reaching the developer's own repository ([`git@03b4152:t/test-lib.sh#L1458-L1462`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L1458-L1462)); `HOME` points at the trash directory, so the user's `~/.gitconfig` is invisible ([`git@03b4152:t/test-lib.sh#L1593-L1597`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L1593-L1597)).

**Why**: Repository discovery searches upward (see [[repository-layout]]), and configuration is read in layers (see [[config-system]]); both would carry state from the developer's machine into the test. Using Git's own mechanisms (the ceiling directory, disabling system configuration) to keep them inside the sandbox makes the test result depend only on the test script itself.

**Cost**: Tests within one script share a trash directory, and later tests depend on the state left by earlier "setup" tests, so they cannot be run individually or reordered at will (`t/README` explains this specifically).

### 3. Switch matrix: force rare paths and new formats on with environment variables

**Approach**: `t/README` lists dozens of `GIT_TEST_*` variables ([`git@03b4152:t/README#L368-L453`](https://github.com/git/git/blob/03b4152/t/README#L368-L453)). One class forces rare code paths: use split index for the whole suite; pretend there are more than 1024 packs; pretend objects exceed some size; force multithreaded index reading. One class forces derived structures: write a commit-graph after every commit ([`git@03b4152:commit-graph.c#L31-L42`](https://github.com/git/git/blob/03b4152/commit-graph.c#L31-L42)), and write a multi-pack index after every repack. Another class switches the default format: `GIT_TEST_DEFAULT_HASH=sha256`, `GIT_TEST_DEFAULT_REF_FORMAT=reftable` ([`git@03b4152:t/test-lib.sh#L575-L579`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L575-L579)).

**Why**: A derived structure (see [[pattern-derived-indexes]]) must agree with the result of the slow path, and the most direct way to verify that is to run the same suite once with the derived structure and once without. The same goes for a new format (see [[pattern-format-as-contract]]): rather than writing a separate suite for SHA-256 or reftable, run the existing thousand-plus tests again under the new format. Rare paths are almost never triggered in real use; only by artificially lowering a threshold can they be tested.

**Cost**: Every cell of the matrix requires running the full suite separately, and full coverage takes a lot of CI resources; CI routinely runs only a few "diagonals" of the matrix: `linux-TEST-vars` turns on a batch of switches at once (split index, commit-graph and Bloom filters, multi-pack index, parallel checkout, an extremely small object size threshold); `linux-sha256` switches the hash on its own; jobs such as `linux-reftable` switch the ref format on their own ([`git@03b4152:ci/run-build-and-tests.sh#L25-L49`](https://github.com/git/git/blob/03b4152/ci/run-build-and-tests.sh#L25-L49)). That is, a cross-combination such as "SHA-256 plus reftable plus split index" is not in routine CI, and cross-cutting defects have to be found later.

### 4. Decouple test data from the hash algorithm

**Approach**: Tests do not hard-code 40-hex-digit object IDs; they write placeholders such as `$(test_oid 001)` and `$(test_oid zero)`, and `test_oid` fetches the corresponding value from the data table according to the current algorithm ([`git@03b4152:t/test-lib-functions.sh#L1788-L1800`](https://github.com/git/git/blob/03b4152/t/test-lib-functions.sh#L1788-L1800)). The `hash-info` data table lists the raw length, hex length, all-zero OID, and so on separately for SHA-1 and SHA-256 ([`git@03b4152:t/oid-info/hash-info#L1-L11`](https://github.com/git/git/blob/03b4152/t/oid-info/hash-info#L1-L11)).

**Why**: A replaceable hash algorithm (see [[pattern-content-addressed-store]]) holds only when the tests are equally replaceable. If hard-coded SHA-1 values are scattered through the tests, switching the algorithm means changing tens of thousands of places.

**Cost**: The tests become less readable, since the reader sees placeholders instead of concrete values; the placeholder tables must be maintained.

### 5. Check the tests themselves

**Approach**:
- **&&-chain check**: in a shell test every command must be chained with `&&`; otherwise a failure in some middle step is masked by a later success. chainlint scans all test bodies before running and reports an error when it finds a broken chain ([`git@03b4152:t/chainlint.pl#L5-L12`](https://github.com/git/git/blob/03b4152/t/chainlint.pl#L5-L12), [`git@03b4152:t/README#L196-L204`](https://github.com/git/git/blob/03b4152/t/README#L196-L204)).
- **Only git may fail**: `test_must_fail` accepts only a wrapped `git` command, and it distinguishes "a normal failure" from "killed by a signal", "the command does not exist", and "valgrind reported an error"; the latter kinds are always treated as test failure ([`git@03b4152:t/test-lib-functions.sh#L1183-L1222`](https://github.com/git/git/blob/03b4152/t/test-lib-functions.sh#L1183-L1222)).
- **Cleanup hook**: `test_when_finished` registers a cleanup action that always runs at the end of the test, and reports a `BUG` directly when called from a subshell, because cleanup registered that way would not take effect ([`git@03b4152:t/test-lib-functions.sh#L1516-L1524`](https://github.com/git/git/blob/03b4152/t/test-lib-functions.sh#L1516-L1524)).
- **Stress mode**: `--stress` runs the same script repeatedly with several parallel jobs until it fails, used to reproduce intermittent failures ([`git@03b4152:t/README#L206-L222`](https://github.com/git/git/blob/03b4152/t/README#L206-L222)).

**Why**: A test that always passes is more dangerous than no test at all, because it creates a false sense of safety. Turning the common forms of "the test is written wrong" (a broken chain, treating a crash as an expected failure, cleanup not running, an intermittent failure not reproduced) into automatic checks is quality control on the test suite itself.

**Cost**: Test authors have to learn a set of conventions (the `&&` chain, the restrictions of `test_must_fail`, how to write prerequisites), which raises the bar for new contributors.

## Reusable conclusions

- **Pin down every implicit input** (time, time zone, language, identity, configuration paths), and the tests of a content-addressed system can assert exact IDs.
- **Build the sandbox with the system's own isolation mechanisms** (configuration-layer switches, search boundaries, HOME redirection).
- **Use a set of switches to force optimizations that are off by default and new formats on, letting the same suite cover the whole matrix**; a derived structure is correct when "on" and "off" produce the same result.
- **Decouple test data from algorithms and formats** (placeholders + data tables).
- **Treat "the test is written wrong" as a defect to detect**: chain-integrity lint, distinguishing failure types, guaranteed cleanup, stress reproduction.

**When not to copy this**:

- End-to-end tests built mostly on shell scripts suit command-line tools, not library code that needs fine-grained assertions about internal state; Git itself also uses C unit tests to cover internal structures such as hash tables, priority queues, and reftable (`t/unit-tests/`).
- Pinning the environment masks defects related to the real environment (time zone, language, filesystem differences); you need a few additional "unpinned" integration tests or prerequisite branches to cover them.
- The switch matrix explodes when resources are limited; run the "default" and "new format about to become the default" cells routinely first, and rotate the rest according to risk.

## Comparison with AOSA

- AOSA's V2 Git chapter does not discuss testing. The closest is V2-006-084, "every design decision is ultimately a trade-off": the switch matrix on this chapter is exactly the engineering device that tests both sides of every trade-off.
- V2-006-086: AOSA mentions that the early shell-script implementation made Git hard to port. The test suite is still mostly shell to this day, which brings porting costs too; Git uses prerequisites (such as `SYMLINKS`, `CASE_INSENSITIVE_FS`) to skip inapplicable tests per platform ([`git@03b4152:t/test-lib.sh#L1817-L1821`](https://github.com/git/git/blob/03b4152/t/test-lib.sh#L1817-L1821)).

## Related chapters

- [[git-inspired-architecture]]: the engineering practices beyond the review checklist; the "tests and checks that must be written" section of each pattern chapter can all be implemented along the lines of this chapter's devices.
- [[commit-graph-reachability]]: the concrete use of `GIT_TEST_COMMIT_GRAPH`.
- [[config-system]]: how the tests disable system configuration and redirect HOME.
- [[repository-layout]]: `GIT_CEILING_DIRECTORIES` and repository discovery.
- [[refs-reftable-transactions]]: reftable is covered by both unit tests and a format switch.
- [[portability-compat-layer]]: the platform support policy's requirements on tests (compatibility tests must be labeled and carry an expiry date).
- [[bisect-debugging-as-query]]: hooking the test script up to a bisect over history to locate a regression automatically.
