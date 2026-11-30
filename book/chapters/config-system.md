---
id: config-system
type: practice
topic: CFG
genes: [GIT-CFG-001]
label: "The Configuration System: Layering, Conditional Includes, and Protected Configuration"
description: "Git's configuration is a series of INI-style files read in a fixed order plus command-line arguments, with single-valued keys taking the last one seen and every value carrying its origin; include and includeIf assemble configuration by directory, branch, and remote URL conditions; security-sensitive keys are read only from the protected configuration; when writing back, a lock file plus an event parser replaces only the target lines and preserves the user's comments and layout."
---
[[repository-layout]] already lists the five layers in the order configuration is read. This chapter is about the design of the configuration system itself: how values are merged, how each value's origin is kept, how configuration is assembled by condition, which keys a repository may not decide for itself, and how "a program rewriting a hand-written configuration file" avoids destroying the layout. A configuration system is infrastructure that no long-running tool can avoid, and Git's trade-offs here are highly general.

## The problem it solves

- The same setting can appear in five places (system, user, repository, worktree, and command line); who wins on a conflict?
- A user wants a different identity or parameters by directory (work projects and personal projects), by branch, and by remote, without repeating the configuration in every repository.
- Repository configuration may come from an untrusted source (someone else's directory, an unpacked archive), so it must not control switches such as "whether to trust this repository".
- Configuration a parent process changed temporarily with `-c` must also be seen by child processes (hooks, internally invoked git).
- When a program rewrites a configuration file, it must not wipe out the comments, blank lines, and indentation the user wrote.

## Code map

- Read order: system, then XDG, then user, then repository, then worktree, then command line ([`git@03b4152:config.c#L1556-L1622`](https://github.com/git/git/blob/03b4152/config.c#L1556-L1622)).
- Single-value semantics: `git_configset_get_value` is explicitly "last one wins" ([`git@03b4152:config.c#L1848-L1868`](https://github.com/git/git/blob/03b4152/config.c#L1848-L1868)).
- Key normalization: section names and variable names are lowercased, the subsection is kept as is, and the first character of a variable name must be a letter ([`git@03b4152:config.c#L548-L611`](https://github.com/git/git/blob/03b4152/config.c#L548-L611)).
- include: a relative path is resolved against "the file that includes it", and non-file sources such as the command line may not use relative paths; the maximum nesting depth is 10 ([`git@03b4152:config.c#L135-L175`](https://github.com/git/git/blob/03b4152/config.c#L135-L175)).
- Conditional includes: `gitdir:`, `gitdir/i:`, `worktree:`, `onbranch:`, `hasconfig:remote.*.url:`, and any unknown condition is false ([`git@03b4152:config.c#L393-L417`](https://github.com/git/git/blob/03b4152/config.c#L393-L417)); a file included by a `hasconfig:remote.*.url` condition may not itself define a remote URL ([`git@03b4152:config.c#L348-L362`](https://github.com/git/git/blob/03b4152/config.c#L348-L362)); the include directive itself is also passed to the callback ([`git@03b4152:config.c#L419-L440`](https://github.com/git/git/blob/03b4152/config.c#L419-L440)).
- Protected configuration: read only system, global, and command line, ignoring repository and worktree configuration ([`git@03b4152:config.c#L2458-L2478`](https://github.com/git/git/blob/03b4152/config.c#L2458-L2478)).
- Passing across processes: the key-value of `-c` is quote-escaped and appended to `GIT_CONFIG_PARAMETERS` ([`git@03b4152:config.c#L453-L467`](https://github.com/git/git/blob/03b4152/config.c#L453-L467)); `GIT_CONFIG_COUNT` with pairs of `GIT_CONFIG_KEY_<i>`/`GIT_CONFIG_VALUE_<i>` is also supported ([`git@03b4152:config.c#L734-L775`](https://github.com/git/git/blob/03b4152/config.c#L734-L775), [`git@03b4152:environment.h#L20-L21`](https://github.com/git/git/blob/03b4152/environment.h#L20-L21)).
- Writing back: lock `config.lock` first, use a parser to find the position to replace, copy the text before and after, change only the target part, then `rename` ([`git@03b4152:config.c#L3003-L3028`](https://github.com/git/git/blob/03b4152/config.c#L3003-L3028)); the parser reports the byte offsets of sections, entries, whitespace, and comments as it parses ([`git@03b4152:config.h#L66-L87`](https://github.com/git/git/blob/03b4152/config.h#L66-L87)).

## Key design decisions

### 1. Layered reading, single-valued keys "last one wins", and origins kept

**Approach**: All sources are handed to the same callback in a fixed order ([`git@03b4152:config.c#L1556-L1622`](https://github.com/git/git/blob/03b4152/config.c#L1556-L1622)), and every value carries a `key_value_info` (file name, line number, scope). Looking up a single-valued key takes the last value of that key ([`git@03b4152:config.c#L1848-L1868`](https://github.com/git/git/blob/03b4152/config.c#L1848-L1868)); a multivalued key (such as `remote.origin.fetch`) keeps all its values, and the caller decides the semantics.

**Why**: "Later reads override earlier reads", combined with "more specific is read later", is the plainest and most predictable override rule: the command line overrides the repository, the repository overrides the user, and the user overrides the system. Keeping the origin lets `git config --show-origin` answer "where did this value come from", which is decisive information when troubleshooting configuration problems.

**Cost**: There is no uniform rule between multivalued and single-valued use of the same key; it depends on the code that reads it. To "cancel" a multivalued key set at a higher layer, one often has to write an empty value to reset it, and that is agreed key by key.

### 2. Key normalization: case-insensitive, except for the subsection

**Approach**: The form of a key is `section.subsection.variable`. When parsing, the section name and the variable name are validated character by character and lowercased, and the first character of the variable name must be a letter; the subsection part, after the first dot and before the last dot, is kept as is, with only newlines forbidden ([`git@03b4152:config.c#L548-L611`](https://github.com/git/git/blob/03b4152/config.c#L548-L611)).

**Why**: Section names and variable names are identifiers defined by the program, and case-insensitivity lets `core.autoCRLF` and `core.autocrlf` both work. The subsection is usually user data (a remote name, a branch name, a URL), and it must keep its case, or `branch.Main` and `branch.main` would be conflated.

**Cost**: The same key is "case-insensitive in two of its parts and case-sensitive in the middle", which users and tool authors alike easily forget.

### 3. Conditional includes: assemble configuration by context, with unknown conditions false

**Approach**: `include.path` includes another file unconditionally; a relative path is resolved against the including file, and a non-file source such as the command line may not use a relative path; nesting beyond 10 levels is an error that suggests a possible include cycle ([`git@03b4152:config.c#L135-L175`](https://github.com/git/git/blob/03b4152/config.c#L135-L175)). `includeIf.<condition>.path` includes only when the condition is true; the conditions cover the git directory, the worktree path (each with a case-insensitive version), the current branch, and "whether a remote URL matching some pattern exists"; a condition that is not recognized is always treated as false ([`git@03b4152:config.c#L393-L417`](https://github.com/git/git/blob/03b4152/config.c#L393-L417)). The include directive itself is also passed to the callback, so tools can query "what was included" ([`git@03b4152:config.c#L419-L440`](https://github.com/git/git/blob/03b4152/config.c#L419-L440)).

**Why**: Needs such as "use the company email in repositories under the work directory and the personal email under the personal directory" can be configured once globally with conditional includes. "Unknown conditions are false" ensures that a condition type added by a newer version is not mistaken for true by an older version, the same fail-safe idea as "reject what you do not recognize" in [[pattern-format-as-contract]].

**Cost**: The `hasconfig:remote.*.url` condition raises a self-reference problem: the condition depends on remote URLs, while the included file may define remote URLs and thereby change the condition itself. Git handles this by first collecting all remote URLs without expanding that condition, then forbidding files included by such a condition from defining remote URLs, and calling `die` directly if one does ([`git@03b4152:config.c#L348-L362`](https://github.com/git/git/blob/03b4152/config.c#L348-L362)). This shows that when "configuration can affect the reading of configuration", the cycle must be cut explicitly.

### 4. Protected configuration: the trust switch is not decided by the repository

**Approach**: `read_protected_config` reads once with the options "honor includes, ignore repository configuration, ignore worktree configuration", and caches the result in a separate config set; code that needs it queries `git_protected_config` ([`git@03b4152:config.c#L2458-L2478`](https://github.com/git/git/blob/03b4152/config.c#L2458-L2478)). Security-related keys such as `safe.directory` are read only from here (see [[hooks]], [[repository-layout]]).

**Why**: A repository's `config` file is part of the repository content and may be supplied by an untrusted person. If it could declare "trust me", the trust check would be meaningless. Splitting configuration into a trusted layer and an untrusted layer by origin, and accepting security switches only from the trusted layer, closes that hole.

**Cost**: Users find it hard to understand "why does `safe.directory` set inside the repository not take effect"; documentation and error messages must explain it specially (see [`git@03b4152:Documentation/config/safe.adoc#L28-L44`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L28-L44), which also explains what the protected configuration means).

### 5. Passing across processes: configuration in environment variables

**Approach**: `git -c k=v` quote-escapes the key and value and appends them to the environment variable `GIT_CONFIG_PARAMETERS` ([`git@03b4152:config.c#L453-L467`](https://github.com/git/git/blob/03b4152/config.c#L453-L467)); the other format is `GIT_CONFIG_COUNT=N` followed by N pairs of `GIT_CONFIG_KEY_<i>`/`GIT_CONFIG_VALUE_<i>`, with an error for an invalid count or a missing item ([`git@03b4152:config.c#L734-L775`](https://github.com/git/git/blob/03b4152/config.c#L734-L775), [`git@03b4152:environment.h#L20-L21`](https://github.com/git/git/blob/03b4152/environment.h#L20-L21)). In the read order, the command-line layer comes last ([`git@03b4152:config.c#L1556-L1622`](https://github.com/git/git/blob/03b4152/config.c#L1556-L1622)).

**Why**: Git invokes itself through child processes a lot (hooks, `fetch` calling `index-pack`, the promisor starting a `fetch` to fill in objects, see [[partial-clone-promisor]]). The environment is the only channel that is inherited automatically by all descendant processes. The paired KEY/VALUE format avoids the escaping problem when a value contains spaces or quotes.

**Cost**: Environment variables are visible to all child processes, including user hooks; passing a sensitive value with `-c` leaks it to hook processes. Two formats coexist, so the parsing logic has to be maintained twice.

### 6. A program writing back a human's file: change only the target lines

**Approach**: When writing configuration, lock `config.lock` first, scan the original file with a parser that has an event callback and record the byte ranges of each section, entry, whitespace run, and comment ([`git@03b4152:config.h#L66-L87`](https://github.com/git/git/blob/03b4152/config.h#L66-L87)); then copy the original text before the matching position into the lock file as is, write the changed part, copy the rest of the original, and finally `rename` ([`git@03b4152:config.c#L3003-L3028`](https://github.com/git/git/blob/03b4152/config.c#L3003-L3028)).

**Why**: A configuration file is edited by both people and programs. If a program "read it in, modify it, reserialize the whole thing", the user's comments, blank lines, key order, and case would all be lost. Local replacement based on byte offsets is the least costly way to preserve human layout, and a lock file plus `rename` ensures the file is not corrupted by concurrent writes or a crash (for the lock file protocol see [[refs-and-index]]).

**Cost**: The parser must report the offset of every stretch precisely, and the write-back logic must handle a large number of edge cases such as "the key does not exist so a section must be created" and "deleting the last key in a section"; the code is complex.

## Reusable conclusions

- **A configuration value = (value, origin)**: any multi-layer configuration system should keep the origin on every value and offer a query for "where did this value come from".
- **Use only one override rule: more specific is read later, and later wins**; define the semantics of multivalued keys explicitly.
- **Assemble configuration conditionally by context**, with unknown conditions false; when configuration can affect how configuration is read, cut the cycle explicitly.
- **Security switches accept only the trusted layer**; configuration inside a repository or project may not declare "trust me".
- **When a tool rewrites a human-edited file, do only local replacement**, preserving comments and layout.

**When not to copy this**:

- When configuration needs strong type validation, schema evolution, or version migration (large server-side configuration), INI style plus "last one wins" is too loose; use a schema-bearing format with an explicit merge strategy.
- When configuration is synchronized across several machines and needs conflict merging, per-file layering cannot express "both sides changed at once"; a configuration service or versioned storage is needed (see [[pattern-immutable-core-mutable-pointers]]).
- Do not pass sensitive configuration (credentials, tokens) through environment variables; they are inherited by every child process.

**For ledger systems**: Hierarchical configuration and "the later overrides the earlier" can be copied directly, but first draw the line around which settings belong to security and compliance (whether signing is mandatory, which server to connect to, the approval flow, the durability level). These accept only the administrator or user level protected layer, and may not be overridden by configuration distributed with the data or configuration in the working directory (see [[repository-discovery-trust]]). Settings decided by a cascade of defaults need tests that assert the final value, or the documentation and the actual behavior will drift apart (see [[evolution-and-deprecation]]); a default such as the durability level especially needs explicit review (see [[durability-fsync]]).

## Comparison with AOSA

- V2-006-046: AOSA mentions `.git/config`, `.git/description`, and `.git/info/exclude` as configuration for a local repository. This chapter expands that into five-layer reading, conditional includes, and protected configuration.
- V2-006-049: AOSA mentions that the paths of the three areas can be customized with environment variables. The configuration system likewise relies on environment variables to pass settings to child processes.
- Conditional includes and protected configuration did not exist when AOSA was written.

## Related chapters

- [[git-inspired-architecture]]: configuration is part of the L5 contract layer; the matching pattern chapter is [[pattern-format-as-contract]].
- [[repository-layout]]: the configuration read order and worktree configuration.
- [[hooks]]: `safe.directory` and the trust boundary of hooks.
- [[refs-and-index]]: the lock file protocol.
- [[test-harness]]: how tests isolate configuration with environment variables.
- [[attributes-per-path-policy]]: a "per path" policy layer orthogonal to configuration, which is layered by who sets it.
- [[repository-discovery-trust]]: the two users of the protected configuration during repository discovery.
