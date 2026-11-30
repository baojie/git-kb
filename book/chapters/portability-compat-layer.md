---
id: portability-compat-layer
type: practice
topic: PRAC
genes: [GIT-PRAC-002]
label: "Portability: fencing platform differences into one layer, and writing \"support\" as a reciprocal commitment"
description: "Git runs on Linux, macOS, Windows, and a batch of obscure systems, yet it requires that platform conditionals almost never appear in application code: the first include in every C file must be the same umbrella header, which hides the ordering of system headers and the feature macros, and application code does not include system headers directly; functions a platform lacks or implements badly get a same-named stand-in from the compat/ directory, renamed in one place with a macro; platform differences are expressed at build time by a set of NO_* / HAVE_* switches rather than guessed at run time; a feature that needs an entirely different implementation first gets a platform-independent interface, then one backend per platform; and \"supporting a platform\" is written as a tiered policy: the project promises as much as the platform's side provides in testing capability, and compatibility tests must be labeled and carry an expiry date."
---
A system meant to live for decades will certainly go through platform changes: operating systems are replaced, filesystem semantics differ, and the standard library lacks one thing or another. The usual failure mode is platform conditionals growing like mold into every corner of the application code until nobody dares touch it; another failure is at the community level: the project claims to "support" a long list of platforms that nobody can test, the support exists in name only, and it also slows down development on mainstream platforms. Git has an approach for each. At the code level it is **pressing every difference into a thin compatibility layer, so that code above the layer faces a uniform, idealized system interface**; at the governance level it is **defining "support" as a commitment matched to what the platform's side puts in**. Both can be used as-is for any system that must span environments, storage backends, or clouds.

## The problem it solves

- Different systems' headers must be included in different orders, and different feature macros must be defined to get the same functions.
- Some platforms lack a function (no `mmap`, no `pread`, no `memmem`); others have it but it behaves incorrectly.
- Some features are implemented in completely different ways on each platform (filesystem change notification, inter-process communication).
- Once platform conditionals are written all over the application code, adding one platform means auditing the whole codebase.
- Should platform differences be fixed at build time, or probed at run time?
- Users of obscure platforms want support, but the project's developers have no machines running those platforms.
- When can the workaround code added for compatibility with a platform be deleted?

## Code map

- The umbrella-header rule: the first `#include` in every C file must be `git-compat-util.h`, which is responsible for hiding the include order of system headers and the feature macros; therefore C files should not include system headers directly; the exceptions are the few directories whose entry headers already include them on their behalf ([`git@03b4152:Documentation/CodingGuidelines#L544-L579`](https://github.com/git/git/blob/03b4152/Documentation/CodingGuidelines#L544-L579)).
- Same-named stand-ins: when a platform does not have `mmap`, or cannot use it, the header renames `mmap` to `git_mmap` and declares the latter ([`git@03b4152:compat/posix.h#L278-L295`](https://github.com/git/git/blob/03b4152/compat/posix.h#L278-L295)); the stand-in is implemented by "allocate memory and read the contents in", and it reports an error directly for uses it does not support ([`git@03b4152:compat/mmap.c#L1-L39`](https://github.com/git/git/blob/03b4152/compat/mmap.c#L1-L39)); `pread`, `strcasestr`, and the rest work the same way ([`git@03b4152:compat/posix.h#L335-L337`](https://github.com/git/git/blob/03b4152/compat/posix.h#L335-L337), [`git@03b4152:compat/posix.h#L365-L367`](https://github.com/git/git/blob/03b4152/compat/posix.h#L365-L367)).
- Build switches: if a switch is defined in the Makefile, the build adds the compile flags and compiles in the stand-ins ([`git@03b4152:Makefile#L2024-L2030`](https://github.com/git/git/blob/03b4152/Makefile#L2024-L2030)); the switches are documented ([`git@03b4152:Makefile#L57-L57`](https://github.com/git/git/blob/03b4152/Makefile#L57-L57)); a set of switches is preset by system name ([`git@03b4152:config.mak.uname#L1-L7`](https://github.com/git/git/blob/03b4152/config.mak.uname#L1-L7), [`git@03b4152:config.mak.uname#L49-L61`](https://github.com/git/git/blob/03b4152/config.mak.uname#L49-L61)).
- Platform backends: the filesystem monitor's listener first defines four platform-independent functions, and the comment states that "every backend must implement them" ([`git@03b4152:compat/fsmonitor/fsm-listen.h#L1-L46`](https://github.com/git/git/blob/03b4152/compat/fsmonitor/fsm-listen.h#L1-L46)).
- The platform support policy: general principles and minimum requirements ([`git@03b4152:Documentation/technical/platform-support.adoc#L1-L39`](https://github.com/git/git/blob/03b4152/Documentation/technical/platform-support.adoc#L1-L39)); three tiers of commitment: fixed in the next release, main branch and releases not broken, integration branch not broken ([`git@03b4152:Documentation/technical/platform-support.adoc#L41-L165`](https://github.com/git/git/blob/03b4152/Documentation/technical/platform-support.adoc#L41-L165)); the requirements for submitting a platform fix ([`git@03b4152:Documentation/technical/platform-support.adoc#L167-L180`](https://github.com/git/git/blob/03b4152/Documentation/technical/platform-support.adoc#L167-L180)).

## Key design decisions

### 1. One umbrella header; application code does not touch system headers

**Approach**: The coding guidelines specify that, apart from a few exceptions such as the compatibility layer itself, the first thing every C file includes must be `git-compat-util.h`. The guidelines explain what it does: it isolates the other headers and the source files from platform differences, such as the order in which system headers must be included and which preprocessor feature macros must be defined to get the expected functions; from this it follows that C files should not include system headers themselves ([`git@03b4152:Documentation/CodingGuidelines#L544-L579`](https://github.com/git/git/blob/03b4152/Documentation/CodingGuidelines#L544-L579)).

**Why**: The most insidious class of platform difference is not "the function does not exist" but "the same header gives different declarations under different macro definitions": feature macros must be defined before any system header, and once the order is wrong, the same code may see different type sizes in different files. Concentrating this in one file and forcing it to come first eliminates that class of problem at the root. Application code then faces a tidied, platform-uniform interface, and does not need to know where it will be compiled while it is being written.

**Cost**: The header has grown large, and any change triggers a full rebuild; it also carries many responsibilities unrelated to portability (see the banned functions and overflow checks it pulls in, in [[c-api-hygiene]]), so its boundary of responsibility is not clear.

### 2. Give a missing function a same-named stand-in, renamed in one place with a macro

**Approach**: Take `mmap` as the example. When a platform lacks it (or its implementation is unusable), the build system defines the corresponding switch, and the header accordingly defines `mmap` as `git_mmap` and declares the latter ([`git@03b4152:compat/posix.h#L278-L295`](https://github.com/git/git/blob/03b4152/compat/posix.h#L278-L295)); `compat/mmap.c` provides the implementation: allocate a block of memory and read the file contents into it. The stand-in supports only the usage Git actually needs (read-only, private mapping), and reports an error and terminates on any other combination of arguments ([`git@03b4152:compat/mmap.c#L1-L39`](https://github.com/git/git/blob/03b4152/compat/mmap.c#L1-L39)). The Makefile compiles the file in when the switch is on ([`git@03b4152:Makefile#L2024-L2030`](https://github.com/git/git/blob/03b4152/Makefile#L2024-L2030)). Dozens of functions, including `pread`, `strcasestr`, and `memmem`, follow the same pattern ([`git@03b4152:compat/posix.h#L335-L337`](https://github.com/git/git/blob/03b4152/compat/posix.h#L335-L337), [`git@03b4152:compat/posix.h#L365-L367`](https://github.com/git/git/blob/03b4152/compat/posix.h#L365-L367)).

**Why**: Application code always writes the standard name, and reads like an ordinary POSIX program; the difference exists only in "who this name ultimately links to". A stand-in does not aim for a complete implementation of the standard; it implements only the subset the project uses, and fails explicitly on anything beyond that subset. This keeps it small and avoids "the stand-in quietly giving different semantics". When a new platform is added, the work is concentrated in the compatibility layer, filling in the missing functions, rather than changing the whole codebase.

**Cost**: The stand-in's performance and semantics differ from the native implementation (reading in instead of mapping uses real memory); the macro renaming interferes with debuggers and with function names in error messages; the stand-in covers only the usages already in use, so when application code starts using it a different way, that may surface only on some obscure platform.

### 3. Express differences with named switches at build time

**Approach**: At the top of the Makefile, comments explain the meaning of each of more than a hundred switches, for example "define NO_MEMMEM if there is no memmem" ([`git@03b4152:Makefile#L57-L57`](https://github.com/git/git/blob/03b4152/Makefile#L57-L57)). `config.mak.uname` presets a set of switches per platform according to the system name ([`git@03b4152:config.mak.uname#L1-L7`](https://github.com/git/git/blob/03b4152/config.mak.uname#L1-L7), [`git@03b4152:config.mak.uname#L49-L61`](https://github.com/git/git/blob/03b4152/config.mak.uname#L49-L61)). The switch names describe a "capability" rather than a "platform": `NO_MMAP`, `HAVE_CLOCK_MONOTONIC`, not "is it such-and-such a system".

**Why**: Switches named after capabilities compose independently: a new platform only has to declare what it has and what it lacks, with no need to add a new platform name in the code; old and new versions of the same platform can also have different values (a comment in the code says one switch can be turned off on newer C libraries). Deciding at build time means the final binary contains no probing logic, behavior is deterministic, and cross-compilation is easier. Each switch has a one-line description, so the set of switches itself becomes a list of "what assumptions this project makes about platforms".

**Cost**: The number of switches only grows over time, the combinations explode, and it is impossible to test them all; the defaults preset by system name go stale and packaging maintainers must override them; deciding at build time also means the same binary will not adapt when moved to a system that behaves differently.

### 4. When the implementation is entirely different: define the interface first, then write the backends

**Approach**: Filesystem monitoring relies on completely different kernel mechanisms on each system. The code first declares four listener functions in a header (initialize, clean up, main loop, asynchronous stop), with a comment stating that "every backend must implement them" ([`git@03b4152:compat/fsmonitor/fsm-listen.h#L1-L46`](https://github.com/git/git/blob/03b4152/compat/fsmonitor/fsm-listen.h#L1-L46)); then each platform has its own implementation file under `compat/fsmonitor/`, distinguished by platform name. Inter-process communication is likewise split into a shared part and two backends, Unix sockets and Windows.

**Why**: When the difference is so large that it is not "replace one function" but "the whole subsystem is implemented differently", a same-named stand-in is not enough; you need an abstraction the project defines itself, higher-level than the system interface. The interface should be determined by the needs of the layer above (what must be notified, when to stop), not accommodated to any platform's native interface, so that platform details do not leak upward. On a platform with no backend, the whole feature does not exist at build time, and the layer above falls back to a path that does not depend on it (see the incompatibility determination in [[fsmonitor-and-untracked-cache]]).

**Cost**: The interface can only be designed well after looking at at least two or three platforms; the behavioral details of the backends are hard to make fully consistent, and tests must be run separately on each platform.

### 5. "Support" is a tiered, reciprocal commitment

**Approach**: The platform support policy starts by acknowledging that in the past the project offered broad but undefined "support" for obscure and old platforms, and that a predictable commitment is possible only when the platform's side gives the developers enough means to test. It first lists minimum requirements (a C99 or C11 compiler, dependencies at a generally recognized stable version, security updates still available), then splits the commitment into three tiers, each matched to what the platform's side must do: to get a problem fixed in the next release, report it promptly and bisect to find the commit that introduced it; to keep the main branch and official releases unbroken, test the integration branch at least weekly, preferably daily, and provide access or cooperate quickly; to keep the integration branch unbroken as well, connect your platform to the project's continuous integration ([`git@03b4152:Documentation/technical/platform-support.adoc#L1-L165`](https://github.com/git/git/blob/03b4152/Documentation/technical/platform-support.adoc#L1-L165)). Adding support for a new platform is mainly the job of that platform's stakeholders, and it must not make life harder for other platforms or contributors.

**Why**: Compatibility is not a one-time property but an ongoing cost: every change may break some platform nobody can test. Only by aligning cost with benefit (whoever needs the platform provides the testing capability) can the project avoid being dragged down by commitments it cannot verify; the platform's side also knows exactly how much security its investment buys. This is [[evolution-and-deprecation]]'s "say it clearly first, then act" applied along the platform dimension.

**Cost**: Platforms with no active stakeholders effectively lose support; the policy relies on voluntary compliance, and enforcement depends on the maintainers' judgment.

### 6. What is added for compatibility must be labeled, and has an expiry date

**Approach**: The policy requires that if a platform depends on a particular configuration or behavior, tests be added for it, because "behavior without a test can break at any time"; those tests must be clearly marked as required for platform compatibility and placed in a separate test file so they can be deleted later; if the compatibility need stems from a defect in another project, link to that defect; and the comment must carry an expiry date of no more than one year, which can be renewed if the need remains ([`git@03b4152:Documentation/technical/platform-support.adoc#L123-L165`](https://github.com/git/git/blob/03b4152/Documentation/technical/platform-support.adoc#L123-L165)). When submitting a platform fix, state in the commit message which platform's problem it fixes, and use the test suite to confirm that no other platform is broken ([`git@03b4152:Documentation/technical/platform-support.adoc#L167-L180`](https://github.com/git/git/blob/03b4152/Documentation/technical/platform-support.adoc#L167-L180)).

**Why**: The biggest problem with a compatibility workaround is that "nobody knows whether it is still needed". A strange piece of code sits there for years and nobody dares delete it, because nobody knows who it was added for. Labeling the source, storing it separately, and attaching an expiry date turn "delete" into a question with a default answer: if nobody renews it when it expires, it can go. The act of renewal also proves that someone still cares.

**Cost**: Someone has to track the expiry dates; this is a relatively new policy, and most of the compatibility code accumulated earlier carries no such labels.

## Reusable conclusions

- **Collect every environment difference into one layer**, so that code above it faces a uniform, idealized interface; use the coding guidelines to forbid bypassing that layer.
- **Give a missing capability a same-named stand-in**, implementing only the subset in use, and failing explicitly beyond that subset.
- **Express differences with switches named after "capabilities"**, fixed at build or deployment time; give each switch one line of description, so the list of switches is the list of assumptions about the environment.
- **When the difference is large enough that the whole implementation differs, define your own higher-level interface first**, then write a backend for each environment; with no backend the feature is absent entirely, and the layer above has a way out.
- **Write "support" as a tiered commitment**, each tier matched to the testing capability the environment's stakeholders must provide.
- **A compatibility workaround must be labeled with its source, stored separately, and carry an expiry date**, and is deleted by default when it expires.

**When not to copy this**:

- An internal system aimed at only one or two controlled environments does not need a compatibility layer; using the target platform's native interface directly is simpler and faster.
- When environment differences change at run time (one process must access several storage backends or several clouds), build-time switches are not enough, and you need interfaces that can be replaced at run time (see the approach to ref backends in [[refs-reftable-transactions]]).
- If a stand-in cannot provide the same key guarantees as the native implementation (for example persistence semantics, see [[durability-fsync]]), it should not replace it silently; the layer above must be made clearly aware of the difference.

**For ledger systems**: A ledger usually outlives any single generation of operating system, database, or cloud service, so "fence environment differences into one layer" is not a nice-to-have: the storage backend, key management, and time source should all be accessed through interfaces you define, so that a replacement touches only that layer. If a stand-in cannot give the same key guarantees as the original (especially persistence and atomicity), it must not replace it silently; the layer above must know clearly (see [[durability-fsync]], [[lockfile-discipline]]). A workaround added for a particular environment must be labeled with its source and expiry date.

## Comparison with AOSA

- V2-006-086: AOSA mentions the portability problems caused by Git's early heavy use of shell scripts, especially on Windows. Rewriting the commands in C and handling platform differences uniformly through a compatibility layer was the main direction afterward.
- AOSA's Git chapter does not discuss the platform support policy (an outside-the-codebase view).

## Related chapters

- [[git-inspired-architecture]]: the compatibility layer sits beneath the six-layer architecture and is the common foundation of every layer.
- [[c-api-hygiene]]: the same umbrella header also carries responsibilities such as banning functions and overflow checks.
- [[fsmonitor-and-untracked-cache]]: the typical subsystem with one backend per platform, and the determination of incompatible environments.
- [[durability-fsync]]: how to express the differing flush semantics of each platform.
- [[evolution-and-deprecation]]: the general approach to commitments, deprecation, and expiry dates.
- [[test-harness]]: the same test suite run on several platforms.
- [[scalar-opinionated-defaults]]: an example of recommended configuration taking different values per platform.
