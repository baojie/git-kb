---
id: scalar-opinionated-defaults
type: scale
topic: CFG
genes: [GIT-CFG-001]
label: "scalar: Packaging the Best Practices for Large Repositories into One Tool"
description: "scalar fixes a whole set of practices for very large repositories: a table of recommended configuration (each value written out explicitly, and the `feature.*` feature groups explicitly turned off), written only where the user has not set anything, updated in bulk after an upgrade with `reconfigure` and with individual entries marked as overridable; automatic gc is turned off and a system scheduler runs background maintenance instead; a clone defaults to a partial clone plus cone-mode sparse checkout, falling back to a full clone if that fails; every managed repository is registered in the global configuration so it can be reconfigured and diagnosed together."
---
Git has hundreds of configuration items, and several dozen of them matter enormously for very large repositories (a million files, a million commits): the index (staging area) format, the filesystem monitor, the commit-graph, background maintenance, partial clone, sparse checkout, and so on. An ordinary user cannot possibly know which to enable and how to combine them. scalar is a tool that ships with Git, and its design answers a general question: **when "the right configuration" is so complex that an ordinary user cannot assemble it, how do you package and deliver it without overriding the user's choices, and how do you keep it upgradeable across versions?** This applies to any system with many tuning knobs: a database's production configuration, a ledger node's recommended parameters, a CI platform's project template.

## The problem it solves

- A large repository needs a set of settings that work together; turning on just one of them often has no effect, or even hurts.
- The user may already have set some items by hand, and the packaged recommendations should not override them.
- The recommendations evolve with Git versions, and repositories already configured also need to move to the new recommendations.
- Foreground automatic gc can suddenly freeze a large repository for minutes, and maintenance needs to run some other way.
- Partial clone and sparse checkout are not available on some servers, so a reliable fallback is needed.

## Code map

- Recommended configuration table: each entry is a triple of "key, value, whether to override on reconfigure" ([`git@03b4152:scalar.c#L93-L97`](https://github.com/git/git/blob/03b4152/scalar.c#L93-L97)); the table includes the commit-graph Bloom filter, index v4 with multithreading, `gc.auto=0`, `fetch.unpackLimit=1`, turning off `feature.experimental` and `feature.manyFiles`, `pack.usePathWalk=true`, and more, plus per-platform differences (on Windows the untracked-file cache is turned off with a reason given) ([`git@03b4152:scalar.c#L133-L186`](https://github.com/git/git/blob/03b4152/scalar.c#L133-L186)); a comment requires the documentation to be updated in step with any change ([`git@03b4152:scalar.c#L135-L138`](https://github.com/git/git/blob/03b4152/scalar.c#L135-L138)).
- Only writing missing items: skip if the key already exists, unless this is a reconfigure and the item is marked as overridable; every decision is recorded in trace2 ([`git@03b4152:scalar.c#L109-L125`](https://github.com/git/git/blob/03b4152/scalar.c#L109-L125)); additionally enable fsmonitor when it is supported ([`git@03b4152:scalar.c#L190-L201`](https://github.com/git/git/blob/03b4152/scalar.c#L190-L201)).
- Background maintenance: `maintenance start` or `unregister` ([`git@03b4152:scalar.c#L222-L235`](https://github.com/git/git/blob/03b4152/scalar.c#L222-L235)); managed repositories are recorded in the multivalued global configuration key `scalar.repo`, added and removed idempotently ([`git@03b4152:scalar.c#L237-L257`](https://github.com/git/git/blob/03b4152/scalar.c#L237-L257)).
- Clone: configure the remote as a promisor and set the `blob:none` filter, initialize cone-mode sparse checkout by default, write the recommended configuration, then fetch; if the partial clone fails, drop the filter and fall back to a full clone ([`git@03b4152:scalar.c#L527-L567`](https://github.com/git/git/blob/03b4152/scalar.c#L527-L567)).
- Documentation: a list of commands ([`git@03b4152:Documentation/scalar.adoc#L1-L25`](https://github.com/git/git/blob/03b4152/Documentation/scalar.adoc#L1-L25)); the purpose of the `config` subcommand and `reconfigure --all` ([`git@03b4152:Documentation/scalar.adoc#L150-L175`](https://github.com/git/git/blob/03b4152/Documentation/scalar.adoc#L150-L175)).
- The effect of turning off automatic gc: when `gc.auto` is 0, the automatic gc check returns immediately that it is not needed ([`git@03b4152:odb/source-files.c#L522-L546`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L522-L546)).

## Key design decisions

### 1. The recommended configuration is an explicit table with each value written out

**Approach**: `set_recommended_config` holds a table with one configuration key and recommended value per row ([`git@03b4152:scalar.c#L133-L186`](https://github.com/git/git/blob/03b4152/scalar.c#L133-L186)). Notably, the table explicitly sets `feature.experimental` and `feature.manyFiles` to `false`, and at the same time writes out the key settings from those two feature groups item by item (such as `index.version=4`, `pack.usePathWalk=true`, `index.skipHash`) (the same table). A comment at the top of the table reminds that adding, removing, or changing any item requires updating the documentation in step ([`git@03b4152:scalar.c#L135-L138`](https://github.com/git/git/blob/03b4152/scalar.c#L135-L138)). Platform differences are written directly into the table with a reason: on Windows creating a new file does not immediately update the directory's modification time, which makes the untracked-file cache unreliable, so it is turned off there.

**Why**: The `feature.*` feature groups from [[evolution-and-deprecation]] are "a set of defaults that changes with the version", suitable for trying things out but not for a production environment that needs predictability: today's `experimental` and tomorrow's may not be the same set of settings. scalar chooses to write out every item explicitly and turn the feature groups off, so that "which configuration a scalar-managed repository has" is determined entirely by this table, and can be reviewed and documented. This also avoids depending on the cascade logic of the feature groups: for example `pack.usePathWalk` is set directly to `true` in the table rather than turned on indirectly through `feature.experimental`.

**Cost**: The table and the documentation must be kept in sync by hand; and the recommendations are one opinion and may not suit every large repository.

### 2. Write only missing items, and override selectively on upgrade

**Approach**: `set_config_if_missing` first checks whether the key already has a value: if not, it writes the recommended value; if so, it keeps the user's setting. Only in "reconfigure" mode, and only when the item is marked "override on reconfigure", is an existing value rewritten (in the table `index.skipHash` is marked "fix a previous setting"). Every "created" or "already exists" is written to trace2 ([`git@03b4152:scalar.c#L109-L125`](https://github.com/git/git/blob/03b4152/scalar.c#L109-L125)). The documentation explains that after upgrading scalar, running `scalar reconfigure --all` applies the new recommendations to all registered repositories ([`git@03b4152:Documentation/scalar.adoc#L162-L175`](https://github.com/git/git/blob/03b4152/Documentation/scalar.adoc#L162-L175)).

**Why**: The recommended configuration is a starting point, not a mandate: a value the user set explicitly represents their intent and should be respected. But the recommendations themselves get corrected when problems are found, so a mechanism is needed for "we recommended this wrongly before, please override it on upgrade", used for only a few items. Recording every decision in the trace log (see [[observability-trace2]]) makes it possible to find out, when something goes wrong, whether the recommended value or the user's value is in effect.

**Cost**: "Whether the user has set it" cannot distinguish "the user set it on purpose" from "some tool set it for the user earlier", so a stale value may be kept.

### 3. Move maintenance from the foreground to the background schedule

**Approach**: The recommended configuration sets `gc.auto=0`, `receive.autoGC=false`, `fetch.writeCommitGraph=false` ([`git@03b4152:scalar.c#L133-L186`](https://github.com/git/git/blob/03b4152/scalar.c#L133-L186)), which stops foreground commands from triggering automatic gc ([`git@03b4152:odb/source-files.c#L522-L546`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L522-L546)). Instead, registering the repository calls `git maintenance start`, and the operating system's scheduler runs tasks such as prefetch, commit-graph, and incremental packing periodically ([`git@03b4152:scalar.c#L222-L235`](https://github.com/git/git/blob/03b4152/scalar.c#L222-L235); for the maintenance tasks and policies see [[gc-and-repack]]).

**Why**: The problem with foreground automatic gc is not what it does but when it does it: it starts suddenly while the user is running an ordinary command, and on a large repository it may last a long time. Handing the same work to a background scheduler, done incrementally while the user is not working, removes the spike from the latency the user perceives.

**Cost**: It depends on the operating system's scheduler (cron, launchd, systemd, Windows Task Scheduler); when the machine is off for a long time or the scheduler is misconfigured, maintenance stops silently.

### 4. An aggressive default with a reliable fallback

**Approach**: `scalar clone` configures the remote as a promisor and sets the `blob:none` filter by default (a partial clone, see [[partial-clone-promisor]]), initializes sparse checkout in cone mode by default, and fetches only after writing the recommended configuration. If the partial clone's fetch fails (for example because the server does not support filters), it prints a warning, removes the promisor and filter settings, and does a fresh full fetch ([`git@03b4152:scalar.c#L527-L567`](https://github.com/git/git/blob/03b4152/scalar.c#L527-L567)).

**Why**: For very large repositories, partial clone and sparse checkout are an order-of-magnitude gain, so they should be the default; but not every server supports them, and if a failure simply reported an error, the user would have to work out which options to turn off. Falling back automatically to a mode that "always works" guarantees that in the worst case the tool is no worse than a plain `git clone`.

**Cost**: The fallback is a silent degradation (just one warning), so the user may not realize they got a full clone.

### 5. Managed repositories have a registry

**Approach**: Every repository managed by scalar is recorded in the multivalued global configuration key `scalar.repo`, and adding and removing are idempotent: if it is already there it is not added again, and if it is not there no error is raised ([`git@03b4152:scalar.c#L237-L257`](https://github.com/git/git/blob/03b4152/scalar.c#L237-L257)). `reconfigure --all`, background maintenance, and diagnostics all rely on this registry ([`git@03b4152:Documentation/scalar.adoc#L1-L25`](https://github.com/git/git/blob/03b4152/Documentation/scalar.adoc#L1-L25)).

**Why**: "Upgrade a set of repositories to the new recommended configuration" and "run maintenance for all repositories" require knowing which repositories exist. The registry makes these bulk operations possible, and idempotent add and remove make repeating registration and unregistration safe.

**Cost**: The registry may disagree with the actual state of the disk (a repository deleted by hand), requiring periodic cleanup.

## Reusable conclusions

- **Deliver complex tuning as an explicit table of recommended configuration**, with each value written out and documented; production recommendations should not depend on "feature groups that change with the version".
- **Write only missing items** and respect settings the user already has; for the few items proved to have been recommended wrongly, provide an "override on upgrade" marker; log every decision.
- **Move heavy maintenance from the foreground to the background schedule**, removing the latency spike the user perceives.
- **Pair an aggressive default with a reliable fallback**: on failure, fall back automatically to a conservative mode that always works, and say so.
- **Register managed instances in an idempotently maintained list** to serve as the basis for bulk upgrades and operations.

**When not to copy this**:

- With a small, homogeneous user base, writing the recommended configuration in the documentation is enough; there is no need for a dedicated tool.
- When the recommended configuration conflicts often with users' existing configuration and the "user values" are usually stale, "write only missing items" will never let the recommendation take effect, and a clearer migration process is needed (for example, list the differences for the user to confirm).
- Silent degradation does not suit correctness-sensitive situations: if "the partial clone failed" means some policy was violated (for example a bandwidth or compliance limit), it should be an error rather than a fallback.

## Comparison with AOSA

- V2-006-085, V2-006-087: AOSA mentions that Git is hard to integrate with IDEs and that new users get lost among the many commands and options. scalar is the Git project's answer to "an ordinary user cannot assemble the right configuration on their own", aimed at large repositories rather than beginners.
- scalar did not exist when AOSA was written.

## Related chapters

- [[git-inspired-architecture]]: the recommended configuration belongs to "default-value management" in the L5 contract layer; the matching pattern chapter is [[pattern-format-as-contract]].
- [[evolution-and-deprecation]]: `feature.*` feature groups and cascading defaults.
- [[config-system]]: configuration layering and multivalued keys.
- [[gc-and-repack]]: the maintenance task table and scheduling policy.
- [[partial-clone-promisor]]: partial clone and promisor.
- [[index-and-worktree]]: index extensions, sparse checkout, and fsmonitor.
- [[background-maintenance-scheduling]]: the scheduler backends and registry behind `maintenance start`.
