---
id: evolution-and-deprecation
type: practice
topic: EVOL
genes: [GIT-CFG-001, GIT-EVOL-002]
label: "Evolution and deprecation: how a long-lived system changes defaults and retires old interfaces"
description: "Git manages breaking changes with a documented, switched, tested process: every pending break is registered in the BreakingChanges document (even the \"decided not to deprecate\" ones), the implementation is written ahead behind the compile-time switch WITH_BREAKING_CHANGES and continuously verified by dedicated CI jobs; a command slated for removal first refuses to run and asks the user to confirm explicitly, in order to measure real usage; a default about to change is announced in advance through advice; and a new default is first packaged into feature.* for users to try."
---
[[pattern-format-as-contract]] covers how formats and protocols evolve **compatibly**. But a long-lived system always accumulates a batch of things that **must** break: outdated defaults (`master`, SHA-1, the `files` ref storage), mechanisms superseded by a better design (grafts), and commands almost nobody uses that cannot be fixed. This is especially true of ledgers and versioning systems: data must be kept for decades, but the interfaces cannot stay unchanged for decades. Git v2.56.1 demonstrates a systematic approach: a breaking change is **registered first, implemented next, tested for a long time behind a switch, and takes effect uniformly at a major-version boundary**; before deletion, **measure whether anyone still uses it**; before changing a default, **tell the user while the old default is still in effect**.

## The problem it solves

- A breaking change usually takes many years to accumulate into a major release; how do you avoid forgetting it, and avoid re-arguing it, in the meantime?
- The implementation of a change must be written long before the major release, yet must not affect users early; how do you guarantee that it can be "switched on with one move" when the time comes, and has not rotted?
- How do you know whether a command slated for removal is still used? No bug reports may mean nobody uses it, or that everyone uses it and it happens not to be broken.
- A changed default silently changes user behavior; how do you let users know in advance and choose deliberately?
- How can a group of new settings "that will become the default" be turned on all at once by users willing to try them early?

## Code map

- Policy and registration: `Documentation/BreakingChanges.adoc` explains the principle of backward compatibility, the three sources of breaking changes, the major releases in history, and the fact that "this document also records items decided not to deprecate" ([`git@03b4152:Documentation/BreakingChanges.adoc#L1-L60`](https://github.com/git/git/blob/03b4152/Documentation/BreakingChanges.adoc#L1-L60)); the execution process requires every breaking change to sit behind the compile-time switch `WITH_BREAKING_CHANGES`, with a CI job running continuously ([`git@03b4152:Documentation/BreakingChanges.adoc#L62-L78`](https://github.com/git/git/blob/03b4152/Documentation/BreakingChanges.adoc#L62-L78)).
- Git 3.0's pending changes: the default hash changes to SHA-256, the default ref storage to reftable, the default branch name to `main`, and so on ([`git@03b4152:Documentation/BreakingChanges.adoc#L89-L123`](https://github.com/git/git/blob/03b4152/Documentation/BreakingChanges.adoc#L89-L123)); pending removals such as grafts and `pack-redundant` ([`git@03b4152:Documentation/BreakingChanges.adoc#L243-L262`](https://github.com/git/git/blob/03b4152/Documentation/BreakingChanges.adoc#L243-L262)); items that have a replacement but will not be deprecated, such as `checkout` continuing to coexist with `switch`/`restore` ([`git@03b4152:Documentation/BreakingChanges.adoc#L342-L356`](https://github.com/git/git/blob/03b4152/Documentation/BreakingChanges.adoc#L342-L356)).
- Where the compile-time switch lands in the code: commands marked `DEPRECATED` in the command table disappear outright when the switch is on ([`git@03b4152:git.c#L625-L627`](https://github.com/git/git/blob/03b4152/git.c#L625-L627), [`git@03b4152:git.c#L684-L686`](https://github.com/git/git/blob/03b4152/git.c#L684-L686)); bare-repository discovery changes from "all allowed" to "must be specified explicitly" ([`git@03b4152:setup.c#L1504-L1513`](https://github.com/git/git/blob/03b4152/setup.c#L1504-L1513)); the default branch name hint has two versions, depending on the switch ([`git@03b4152:refs.c#L665-L687`](https://github.com/git/git/blob/03b4152/refs.c#L665-L687)).
- CI: the `linux-breaking-changes` and `fedora-breaking-changes-meson` jobs ([`git@03b4152:.github/workflows/main.yml#L418-L422`](https://github.com/git/git/blob/03b4152/.github/workflows/main.yml#L418-L422)), which turn the switch on at build time ([`git@03b4152:ci/run-build-and-tests.sh#L20-L24`](https://github.com/git/git/blob/03b4152/ci/run-build-and-tests.sh#L20-L24)).
- Measuring usage: `you_still_use_that` prints "will be removed", gives a path for finding the replacement, and then refuses to run unless `--i-still-use-this` is given ([`git@03b4152:usage.c#L381-L406`](https://github.com/git/git/blob/03b4152/usage.c#L381-L406)).
- Gradual new defaults: `feature.experimental` and `feature.manyFiles` change a group of related settings at once ([`git@03b4152:repo-settings.c#L48-L64`](https://github.com/git/git/blob/03b4152/repo-settings.c#L48-L64)).
- The hint system: each advice has a name and a level, can be turned off globally with an environment variable ([`git@03b4152:advice.c#L133-L148`](https://github.com/git/git/blob/03b4152/advice.c#L133-L148)), and each hint is accompanied by the command that turns it off ([`git@03b4152:advice.c#L97-L99`](https://github.com/git/git/blob/03b4152/advice.c#L97-L99)).

## Key design decisions

### 1. Register breaking changes first, including the ones "decided not to do"

**Approach**: The BreakingChanges document states at the outset: minor releases do not break compatibility unless there is a very strong reason (for example a security hole); but as the project gets older it inevitably accumulates a batch of incompatible changes, of three kinds: a change to a long-standing default, a concept superseded by a better design, and something with a serious flaw that cannot be fixed and is therefore removed outright. It records the two major releases in history (1.6.0 and 2.0), and states that from now on an incremented major version number means a breaking release. Most importantly, the document also records **rejected deprecations**, each with its reason written out and a link to the mailing-list discussion, so that the same discussion does not happen over and over ([`git@03b4152:Documentation/BreakingChanges.adoc#L1-L60`](https://github.com/git/git/blob/03b4152/Documentation/BreakingChanges.adoc#L1-L60)).

**Why**: The cycle of a breaking change is measured in years, decision-makers change, and discussions are forgotten. A "list of pending breaks + reasons + where they were discussed" makes decisions traceable and re-examinable, and tells users in advance what will happen. Recording "decided not to do it" is equally important: `checkout` has replacements in `switch` and `restore`, but because it is used so widely all three will be kept ([`git@03b4152:Documentation/BreakingChanges.adoc#L342-L356`](https://github.com/git/git/blob/03b4152/Documentation/BreakingChanges.adoc#L342-L356)); this record alone saves countless future discussions of "why not remove checkout".

**Cost**: Maintaining such a document takes discipline; the document itself declares that it is alive and "being listed here does not mean it is settled", so it cannot replace the real decision process.

### 2. Write the change in advance, hide it behind a compile-time switch, and test it continuously

**Approach**: Every breaking change must be guarded by the compile-time switch `WITH_BREAKING_CHANGES`; a Git built with the switch on, and its documentation, behave as if the next major release had already shipped ([`git@03b4152:Documentation/BreakingChanges.adoc#L62-L78`](https://github.com/git/git/blob/03b4152/Documentation/BreakingChanges.adoc#L62-L78)). This shows up all over the code: `pack-redundant` and `whatchanged` disappear from the command table when the switch is on ([`git@03b4152:git.c#L625-L627`](https://github.com/git/git/blob/03b4152/git.c#L625-L627), [`git@03b4152:git.c#L684-L686`](https://github.com/git/git/blob/03b4152/git.c#L684-L686)); bare-repository discovery changes from "all allowed" to "must be specified explicitly" ([`git@03b4152:setup.c#L1504-L1513`](https://github.com/git/git/blob/03b4152/setup.c#L1504-L1513)). CI has dedicated jobs that build with this switch and run the full suite ([`git@03b4152:.github/workflows/main.yml#L418-L422`](https://github.com/git/git/blob/03b4152/.github/workflows/main.yml#L418-L422), [`git@03b4152:ci/run-build-and-tests.sh#L20-L24`](https://github.com/git/git/blob/03b4152/ci/run-build-and-tests.sh#L20-L24)).

**Why**: If every breaking change is saved up and written together just before a major release, the risk is concentrated and the time is tight, and mistakes are inevitable. Written in advance and placed behind a switch, each change can be reviewed and merged at the normal development pace; CI continuously runs the "future version", ensuring that this code does not quietly rot while waiting. At the major-version boundary, the switch is simply turned on by default (the documentation calls this "can be deployed trivially at a version boundary").

**Cost**: Two sets of behavior exist in the code at once, with `#ifdef`s scattered around, which adds reading and maintenance cost; both sets must be tested, doubling CI time.

### 3. Measure before deleting: refuse to run, but leave a way out

**Approach**: A command slated for removal (such as `git whatchanged` and `git pack-redundant`) already cannot run directly in the current version: `you_still_use_that` prints "will be removed", gives a way to find the replacement (the BreakingChanges page, a mailing-list search link, asking the mailing list for help), and then refuses to run unless the user explicitly adds `--i-still-use-this` ([`git@03b4152:usage.c#L381-L406`](https://github.com/git/git/blob/03b4152/usage.c#L381-L406)). The BreakingChanges document states the motivation: `pack-redundant` is too slow to be usable, yet nobody reported a performance problem, which was taken to mean nobody was using it, so a user-visible warning was issued first to "measure usage" ([`git@03b4152:Documentation/BreakingChanges.adoc#L243-L262`](https://github.com/git/git/blob/03b4152/Documentation/BreakingChanges.adoc#L243-L262)).

**Why**: "Nobody complains" may mean nobody uses it, or that the people using it are happy. Making the command fail by default forces those still using it to react: either add a flag and keep using it (which shows it still has users), or come to the mailing list and explain the need (which exposes the real use case). This is how to measure usage in an open-source project that has no telemetry. The `DEPRECATED` mark in the command table also lets a user override the deprecated command with an alias of the same name, giving a seamless transition path (see [[plumbing-porcelain]]).

**Cost**: Refusing to run outright interrupts scripts that still use it; it applies only to the few commands slated for removal and cannot be used often, or it wears down users' trust.

### 4. Before changing a default, announce it on the old default

**Approach**: The default branch name is still `master` in the current version, but when a repository is created and the user has not configured one, it hints "this default will change to `main` in Git 3.0; configure `init.defaultBranch` to silence this hint" and gives the rename command; in a build with the breaking switch on, the hint changes to "as of Git 3.0 the initial branch name is `main`; if you expected `master` you can change it back like this" ([`git@03b4152:refs.c#L665-L687`](https://github.com/git/git/blob/03b4152/refs.c#L665-L687)). The hint belongs to the advice system: each has a name, can be turned off individually, and can also be turned off globally with an environment variable ([`git@03b4152:advice.c#L133-L148`](https://github.com/git/git/blob/03b4152/advice.c#L133-L148)); at the end of each hint is "turn off this hint with `git config set advice.<name> false`" ([`git@03b4152:advice.c#L97-L99`](https://github.com/git/git/blob/03b4152/advice.c#L97-L99)).

**Why**: A changed default is the most insidious kind of break: the user changed nothing, yet the behavior changed. Telling users "it is about to change, and you can choose explicitly right now" while the old default is still in effect means that when the change actually happens, the great majority of users who care have already configured it explicitly and are no longer affected by the default. Hints can be turned off one by one, which keeps useful information from becoming noise.

**Cost**: The hint shows up in a great many users' terminals for a long time, and some find it annoying; the hint text itself becomes content that must be maintained under two sets of behavior.

### 5. Package new defaults into "feature groups" for people to try

**Approach**: `feature.experimental=true` turns on a group of settings considered worth becoming the default in the future, such as leapfrog fetch negotiation, bitmap boundary traversal, multi-pack reuse, and path-walk packing; `feature.manyFiles=true` turns on a group of settings aimed at very large working trees: index (staging area) v4, skipping the index checksum, and the untracked files cache ([`git@03b4152:repo-settings.c#L48-L64`](https://github.com/git/git/blob/03b4152/repo-settings.c#L48-L64)). Items configured individually still take precedence over the defaults given by a feature group.

**Why**: A new default often makes sense only when several related settings change together. A feature group lets users willing to try things early get "the future default" with one line of configuration, and the project thereby collects feedback in the real world without having to change everyone's default behavior immediately.

**Cost**: The contents of a feature group change from version to version, so "I turned on experimental" means different things in different versions, and you have to know the exact version when troubleshooting.

Cascading defaults have another place that is easy to get wrong: a feature group rewrites the settings first, and when a specific configuration item is read afterward, the "default value when it is not configured" must be the current value (possibly already changed by the feature group), not a hard-coded constant. `index.skiphash` is written this way, using the current value as the default ([`git@03b4152:repo-settings.c#L81-L81`](https://github.com/git/git/blob/03b4152/repo-settings.c#L81-L81)); but the read of `pack.usePathWalk` hard-codes the default 0 ([`git@03b4152:repo-settings.c#L78-L78`](https://github.com/git/git/blob/03b4152/repo-settings.c#L78-L78)). The reading function's logic is "if the configuration has no such key, set the target variable to the given default value" ([`git@03b4152:repo-settings.c#L9-L14`](https://github.com/git/git/blob/03b4152/repo-settings.c#L9-L14)), so when the user has not configured `pack.usePathWalk` individually, the 1 that the two feature groups set earlier ([`git@03b4152:repo-settings.c#L54-L64`](https://github.com/git/git/blob/03b4152/repo-settings.c#L54-L64)) is overwritten back to 0; the packing command reads exactly this final value ([`git@03b4152:builtin/pack-objects.c#L5282-L5291`](https://github.com/git/git/blob/03b4152/builtin/pack-objects.c#L5282-L5291)). This is inconsistent with the documentation's statement that "`feature.experimental` enables `pack.usePathWalk`" ([`git@03b4152:Documentation/config/feature.adoc#L7-L26`](https://github.com/git/git/blob/03b4152/Documentation/config/feature.adoc#L7-L26)). The above is a conclusion derived line by line from the logic of this version of the code (reviewed 2026-11-29), without compiling and running it for verification, and without checking whether upstream is already aware of it or has fixed it.

Whatever the conclusion, it illustrates a general trap of cascading defaults: **a layered default must serve as the input to the next layer, not be overwritten by the next layer's constant default**, and it is best to have a test asserting the final value when "the feature group is on and the specific item is not configured".

## Reusable conclusions

- **Maintain a "register of breaking changes"**: each entry states the reason, the replacement, and where it was discussed; also record the items "decided not to do".
- **Implement breaking changes in advance, put them behind a switch, and have CI run continuously in "future version" mode**, so that at the version boundary you only flip the switch.
- **Measure before deleting**: refuse to run by default, require an explicit confirmation flag to continue, and tell users where to look for a replacement or to give feedback.
- **Warn before changing a default**: while the old default is in effect, remind users to choose explicitly; the hints must be individually turn-off-able.
- **Package new defaults into feature groups** so early adopters can try them with one setting; when reading configuration item by item, use "the currently cascaded value" as the default, and write tests for the cascaded result.

**When not to copy this**:

- In an internal service where every caller upgrades together with the service, a multi-year deprecation cycle is unnecessary; change directly and migrate the callers in one go, which is cheaper.
- A security fix should not wait for a major-version boundary; the BreakingChanges document itself lists security problems as an exception where a minor release may break compatibility.
- "Refuse to run until confirmed" can only be used for a few features slated for removal; doing it to a feature that still has many users amounts to breaking compatibility early.

## Comparison with AOSA

- V2-006-084, V2-006-085, V2-006-086, V2-006-087: in the "lessons learned" section, the AOSA author lists problems such as IDE integration being hard, shell scripts being non-portable, and too many commands leaving newcomers lost. This chapter shows how Git later handled this kind of historical baggage: register, switch, measure, hint, rather than rewriting all at once.
- V2-006-053: in AOSA's example the default branch is `master`. v2.56.1 already announces in a hint that Git 3.0 will change it to `main`, and a build with the breaking switch on already does so.

## Related chapters

- [[git-inspired-architecture]]: evolution belongs to the L5 contract layer; it corresponds to the pattern chapter [[pattern-format-as-contract]].
- [[plumbing-porcelain]]: the `DEPRECATED` mark in the command table and alias override.
- [[test-harness]]: another use of the switch matrix in CI.
- [[notes-and-replace]]: the concrete mechanism by which grafts were replaced by replace.
- [[repository-layout]]: the change in bare-repository discovery policy.
