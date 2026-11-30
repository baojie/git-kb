---
id: c-api-hygiene
type: practice
topic: PRAC
genes: [GIT-PRAC-003]
label: "Coding discipline: turning \"don't write it that way\" into compile errors and CI checks"
description: "Git constrains a large C codebase with a set of mechanical devices: banned.h turns easily misused standard functions into compile errors; strbuf replaces raw character arrays with explicit invariants; size arithmetic goes through the overflow-checked st_add/st_mult; a formatting buffer that would truncate is a BUG; BUG, die, and error each have a purpose and format rules; replacements for common idioms are expressed as Coccinelle semantic patches, and CI fails when a replaceable one is found; leak checking is a routine CI task as well."
---
A ledger or versioning system typically runs for many years and is modified by many people. One of the biggest long-term risks is "the same low-level mistake being written into the code over and over": buffer overflows, integer overflows, inconsistent error paths. Code review catches some of it, but reviewers get tired and miss things. Git's approach is to **mechanize team conventions as far as possible**: whatever can be caught at compile time is made to fail compilation, whatever a tool can detect is put into CI, and only the remainder is written into the coding guidelines. This chapter is not about one Git subsystem; it is about the engineering devices by which Git maintains code quality. Any large project in any language has counterparts.

## The problem it solves

- C standard functions such as `strcpy`, `sprintf`, and `strtok` add audit burden even when used correctly, and become security holes when used incorrectly.
- Code that manually manages character arrays (length, capacity, terminating NUL) is everywhere, and every site can go wrong.
- The size computation for a memory allocation (`n * sizeof(x) + header`) can overflow, and the allocation then comes out smaller than expected, followed by an out-of-bounds write.
- Errors come in many kinds: the user's input was wrong, the environment broke, or the program itself has a bug. Handling them all one way makes it impossible to distinguish "tell the user" from "fix the code".
- Some ways of writing things are not wrong but have a better idiom; pointing them out one by one in review is inefficient.

## Code map

- Banned functions: `banned.h` redefines `strcpy`, `strcat`, `strncpy`, `strncat`, `strtok`, `sprintf`, `vsprintf`, `gmtime`, `localtime`, `ctime`, `asctime`, `mktemp` and others as a nonexistent identifier, so any use fails to compile ([`git@03b4152:banned.h#L1-L45`](https://github.com/git/git/blob/03b4152/banned.h#L1-L45)); it is pulled in uniformly by `git-compat-util.h` ([`git@03b4152:git-compat-util.h#L1085-L1085`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L1085-L1085)).
- String buffers: the invariants of `strbuf` (`buf` is never NULL, at least `len + 1` bytes are allocated, it is always NUL-terminated but may contain embedded NULs) are written at the top of the header ([`git@03b4152:strbuf.h#L14-L50`](https://github.com/git/git/blob/03b4152/strbuf.h#L14-L50)); an unallocated one points at a shared empty buffer ([`git@03b4152:strbuf.h#L80-L81`](https://github.com/git/git/blob/03b4152/strbuf.h#L80-L81)).
- Size arithmetic: `st_add`, `st_mult`, and `st_sub` call `die` on overflow ([`git@03b4152:git-compat-util.h#L622-L664`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L622-L664)); the array-growth macros `REALLOC_ARRAY` and `ALLOC_GROW` both go through them ([`git@03b4152:git-compat-util.h#L761-L761`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L761-L761), [`git@03b4152:git-compat-util.h#L844-L897`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L844-L897)).
- Formatting: `xsnprintf` calls `BUG` directly when the buffer is too small; it does not truncate silently ([`git@03b4152:wrapper.c#L744-L758`](https://github.com/git/git/blob/03b4152/wrapper.c#L744-L758)).
- The three ways to fail: `BUG` prints the file and line number and then calls `abort()` ([`git@03b4152:usage.c#L334-L351`](https://github.com/git/git/blob/03b4152/usage.c#L334-L351)); several problems can first be accumulated with the lowercase `bug()` and then aborted together with `BUG_if_bug()` ([`git@03b4152:git-compat-util.h#L1029-L1043`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L1029-L1043)); `die` prints and then calls `exit(128)` ([`git@03b4152:usage.c#L82-L88`](https://github.com/git/git/blob/03b4152/usage.c#L82-L88)). The rules for writing error messages are in ([`git@03b4152:Documentation/CodingGuidelines#L768-L794`](https://github.com/git/git/blob/03b4152/Documentation/CodingGuidelines#L768-L794)).
- Semantic patches: the rules under `tools/coccinelle/` rewrite replaceable forms into the idiom, for example changing `memcpy(dst, src, n * sizeof(T))` to `COPY_ARRAY` ([`git@03b4152:tools/coccinelle/array.cocci#L1-L13`](https://github.com/git/git/blob/03b4152/tools/coccinelle/array.cocci#L1-L13)); the README states that "if `make coccicheck` produces a patch, that means a regression" ([`git@03b4152:tools/coccinelle/README#L1-L24`](https://github.com/git/git/blob/03b4152/tools/coccinelle/README#L1-L24)); the CI static-analysis script fails if it finds any suggested change, and also checks that headers are self-contained ([`git@03b4152:ci/run-static-analysis.sh#L1-L33`](https://github.com/git/git/blob/03b4152/ci/run-static-analysis.sh#L1-L33)).
- Leak checking: CI jobs such as `linux-leaks` build with `SANITIZE=leak` ([`git@03b4152:ci/lib.sh#L389-L392`](https://github.com/git/git/blob/03b4152/ci/lib.sh#L389-L392), [`git@03b4152:.github/workflows/main.yml#L423-L427`](https://github.com/git/git/blob/03b4152/.github/workflows/main.yml#L423-L427)).

## Key design decisions

### 1. Ban dangerous functions outright instead of persuading with guidelines

**Approach**: The comment in `banned.h` says these functions are banned because they are "too easy to misuse, and even correct use makes auditing harder"; the mechanism is to redefine each function name as `sorry_<name>_is_a_banned_function`, so any call reports that instantly understandable name at compile time ([`git@03b4152:banned.h#L1-L45`](https://github.com/git/git/blob/03b4152/banned.h#L1-L45)). The header is pulled in by `git-compat-util.h`, which every source file includes, so there is no way around it ([`git@03b4152:git-compat-util.h#L1085-L1085`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L1085-L1085)).

**Why**: Write "do not use strcpy" into the coding guidelines and someone will always forget, or decide "it is safe here"; once it is a compile error, the discussion is over. At the same time, banning functions such as the non-thread-safe `localtime` clears away a class of hazards for the later move to multithreading (see [[parallelism-model]]). Every banned function has a safe replacement (`strbuf`, `xsnprintf`, the `*_r` versions), so the ban does not leave people stuck.

**Cost**: A same-named macro in third-party code or system headers may conflict, so `banned.h` must be included after the other headers; adding a new function to the ban list requires cleaning up every existing call first.

### 2. Replace raw arrays with a buffer type that carries invariants

**Approach**: The top of the `strbuf` header lists its invariants: `buf` is never NULL; `buf` has at least `len + 1` bytes allocated, and the extra byte is always NUL, so it can be used directly as a C string, but the API itself does not depend on "there are no embedded NULs" ([`git@03b4152:strbuf.h#L14-L50`](https://github.com/git/git/blob/03b4152/strbuf.h#L14-L50)). A strbuf with no allocated memory points at a shared read-only empty buffer, `strbuf_slopbuf`, so an initialized strbuf needs no NULL check ([`git@03b4152:strbuf.h#L80-L81`](https://github.com/git/git/blob/03b4152/strbuf.h#L80-L81)).

**Why**: Encapsulating "length, capacity, terminating NUL" in one type, writing the invariants down, and having every API maintain them eliminates a whole class of manual string-handling bugs. The shared empty buffer lets "a freshly initialized strbuf" and "a strbuf with content" be handled by the same code, with no special branch.

**Cost**: The invariants hold only when the API is used; code that modifies `buf` and `len` directly can still break them. The shared empty buffer must not be written to, and a mistaken write corrupts every empty strbuf (the header has an assertion protecting it).

### 3. All size arithmetic goes through overflow checks

**Approach**: `st_add`, `st_mult`, and `st_sub` perform overflow checks on `size_t` arithmetic, and on overflow they call `die` and print both operands ([`git@03b4152:git-compat-util.h#L622-L664`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L622-L664)). The array-allocation macros hand the multiplication to `st_mult`: `REALLOC_ARRAY(x, alloc)` is `xrealloc(x, st_mult(sizeof(*x), alloc))` ([`git@03b4152:git-compat-util.h#L761-L761`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L761-L761)); `ALLOC_GROW` grows according to its growth policy when needed and goes through it as well ([`git@03b4152:git-compat-util.h#L844-L897`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L844-L897)). `st_mult` and `unsigned_add_overflows` turn up everywhere in the code shown on the dossier's chapters (for example, locating a commit record by position number in [[commit-graph-reachability]], and accumulating pack sizes in [[gc-and-repack]]).

**Why**: A versioning system mostly processes data from outside: the object count in a packfile, the entry count in a tree, the path length in the index (staging area). An attacker can construct values that make a multiplication overflow, so that the allocation is far smaller than the data subsequently written. Putting the check into the basic arithmetic and the allocation macros means callers do not have to remember it every time.

**Cost**: One extra comparison per operation; calling `die` directly on overflow is unfriendly to long-running processes (the same problem as `die()` in [[plumbing-porcelain]]).

### 4. Three kinds of failure: BUG, die, error, each with rules

**Approach**: `BUG` is for "an invariant of the program itself has been broken": it prints a `BUG: file:line:` prefix, records to trace2, and then calls `abort()` to produce a core dump; for testing purposes, only a test helper is allowed to set an alternative exit code ([`git@03b4152:usage.c#L334-L351`](https://github.com/git/git/blob/03b4152/usage.c#L334-L351)). To report several internal errors at once, one can first accumulate them by calling the lowercase `bug()` several times, then abort them together with `BUG_if_bug()` ([`git@03b4152:git-compat-util.h#L1029-L1043`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L1029-L1043)). `die` is for something caused by the user or environment that cannot be continued past; after printing it calls `exit(128)` ([`git@03b4152:usage.c#L82-L88`](https://github.com/git/git/blob/03b4152/usage.c#L82-L88)). `error` prints and returns -1, and the caller decides whether to continue. The coding guidelines specify how error messages are written: no period, no capital first letter, state the error before the object, and enclose the object in single quotes; porcelain messages are translated, plumbing messages may be parsed by machines and so are not translated, and `BUG` is meant for developers and is not translated either ([`git@03b4152:Documentation/CodingGuidelines#L768-L794`](https://github.com/git/git/blob/03b4152/Documentation/CodingGuidelines#L768-L794)).

**Why**: The three failures correspond to three different answers to "who should act": `BUG` means the code must change, so it needs a core dump and a precise location; `die` means the user must change the input or the environment, so it needs a clear, readable message; `error` gives the caller a chance to recover. A uniform message format lets error messages be matched reliably in scripts, and it agrees with "plumbing output must be stable" in [[plumbing-porcelain]].

**Cost**: `die` is unrecoverable and is one of the roots of why Git's core is hard to turn into a library; the boundary between `BUG` and `die` requires judgment, and review still argues about it.

### 5. Enforce idioms with semantic patches; CI fails on discovery

**Approach**: `tools/coccinelle/` holds a set of Coccinelle semantic patches, each describing "one form of writing should be replaced by one idiom", for example rewriting `memcpy(dst, src, n * sizeof(T))` uniformly as `COPY_ARRAY(dst, src, n)` ([`git@03b4152:tools/coccinelle/array.cocci#L1-L13`](https://github.com/git/git/blob/03b4152/tools/coccinelle/array.cocci#L1-L13)). The README states plainly: if `make coccicheck` produces a patch, that means the code has regressed ([`git@03b4152:tools/coccinelle/README#L1-L24`](https://github.com/git/git/blob/03b4152/tools/coccinelle/README#L1-L24)). The CI static-analysis job runs `make coccicheck` and fails as soon as any patch is non-empty, then checks whether the headers compile on their own ([`git@03b4152:ci/run-static-analysis.sh#L1-L33`](https://github.com/git/git/blob/03b4152/ci/run-static-analysis.sh#L1-L33)). There are also leak-check jobs built with `SANITIZE=leak` ([`git@03b4152:ci/lib.sh#L389-L392`](https://github.com/git/git/blob/03b4152/ci/lib.sh#L389-L392), [`git@03b4152:.github/workflows/main.yml#L423-L427`](https://github.com/git/git/blob/03b4152/.github/workflows/main.yml#L423-L427)).

**Why**: A semantic patch matches on syntactic structure rather than text, so it reliably finds "every variant of the same way of writing". Each time a common mistake or discouraged form is found, a rule is added, and that class of problem no longer needs human review. Putting it into CI turns the idiom from a "suggestion" into a "constraint".

**Cost**: Coccinelle itself has a learning curve, and a rule written too broadly produces false positives; CI time increases.

## Reusable conclusions

- **Whatever can be banned at compile time should not be written into the guidelines**: redefine a dangerous API as a nonexistent symbol whose name explains itself.
- **Replace raw data structures with a type that carries invariants**, and write the invariants next to the type definition.
- **All size arithmetic on external input goes through overflow checks**, and put the checks inside the allocation macros.
- **Classify failures**: "the code is wrong", "the input or environment is wrong", and "this operation failed but is recoverable" use different primitives, and share one error-message format.
- **Express idioms as structured code-rewrite rules, and make "there is something rewritable" a CI failure**; leak and memory-error checks are routine CI jobs too.

**When not to copy this**:

- A project using a memory-safe language (Rust, Go, Java) gets most of the C-specific discipline (banning strcpy, manual overflow checks) from the language itself; it should spend its effort on that language's risks instead (for example, Go's integer conversions or Rust's `unsafe` blocks).
- A small, short-lived project may find the maintenance cost of semantic patches and several CI checks higher than the benefit; start with "a ban list + compiler warnings as errors".
- Library code should not copy the `die()` style of "exit on error"; it should return the error to the caller (Git itself is gradually converting some code to return errors).

## Comparison with AOSA

- V2-006-039, V2-006-076: AOSA notes that the Git binary calls `die()` and is not reentrant, which makes it hard to turn into a library. This chapter shows v2.56.1's classification of failures (`BUG`/`die`/`error`) and the corresponding rules, but `die()`'s status as a core failure path has not changed.
- V2-006-086: AOSA mentions the portability problems of the early shell-script implementation. Today's C code handles platform differences and banned functions uniformly through the `git-compat-util.h` layer.

## Related chapters

- [[git-inspired-architecture]]: engineering discipline is a cross-cutting concern that runs through every layer, corresponding to the `die()` item under "costs paid after the fact".
- [[plumbing-porcelain]]: `die()` and the library-ification boundary.
- [[test-harness]]: the test system and the CI matrix.
- [[parallelism-model]]: banning non-thread-safe functions and the move to multithreading.
- [[observability-trace2]]: both `BUG` and `die` record errors into trace2.
- [[error-handling-conventions]]: error classification, libraries not exiting, and the convention that callers handle errors.
- [[portability-compat-layer]]: the umbrella header's day job as the platform compatibility layer.
