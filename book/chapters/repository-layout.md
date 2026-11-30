---
id: repository-layout
type: storage
topic: STOR
genes: [GIT-EVOL-002]
label: "Repository layout: the .git directory, configuration layering, alternates, and shallow/partial clones"
description: "Git uses a set of recognizable files to agree 'this is a repository', searching upward from the current directory and stopping at a ceiling, a filesystem boundary, or an owner mismatch; configuration layers five deep across system, global, repository, worktree, and command line; alternates, shallow, and promisor each loosen one hole in the assumption that 'the local copy owns all history', without changing the object model."
---
A Git repository on disk is just a directory: `HEAD`, `objects/`, `refs/`, `config`, plus auxiliary files such as the index (staging area), hooks, and logs (V2-006-045). This layout looks plain, but it carries several design responsibilities: letting a command in any subdirectory find the repository it belongs to; letting the same objects and refs serve multiple worktrees; letting configuration be overridden at the machine, user, and repository levels; and, on top of the distributed assumption that "every clone has all history", opening three controlled exceptions: shared objects (alternates), truncated history (shallow), and on-demand fetching (partial clone).

## The problem it solves

A command-line tool running in an arbitrary subdirectory must be able to reliably decide "which repository am I in", and it must not be fooled by an ordinary directory that happens to be called `.git`, nor hijacked by a repository another user placed in a parent directory (see the ownership check in [[hooks]]).

The distributed model requires every clone to be complete, but in reality many scenarios do not need completeness: CI only wants the latest commit; the thousands of forks on a hosting platform share most of their objects; a giant monorepo only wants the blobs it currently needs. How to support these "incomplete" cases without breaking [[object-model]] is the problem the layout layer solves.

## Code map

- Repository recognition: `is_git_directory` requires a valid `HEAD`, `objects/` (or the object directory named by an environment variable), and `refs/` ([`git@03b4152:setup.c#L402-L451`](https://github.com/git/git/blob/03b4152/setup.c#L402-L451)); whether `HEAD` is valid is decided by `validate_headref` ([`git@03b4152:setup.c#L350-L400`](https://github.com/git/git/blob/03b4152/setup.c#L350-L400)).
- Upward search: `repo_discovery_find_dir` tries, level by level, a `.git` file, a `.git` directory, and the directory itself as a bare repository, constrained by `GIT_CEILING_DIRECTORIES` and filesystem boundaries, and does the ownership check once found ([`git@03b4152:setup.c#L1569-L1724`](https://github.com/git/git/blob/03b4152/setup.c#L1569-L1724)).
- gitfile and commondir: `.git` can be a file whose content is `gitdir: <path>` ([`git@03b4152:setup.c#L1045-L1048`](https://github.com/git/git/blob/03b4152/setup.c#L1045-L1048)); a `commondir` file in the git directory points at the shared part ([`git@03b4152:setup.c#L321-L348`](https://github.com/git/git/blob/03b4152/setup.c#L321-L348)).
- Format version and extensions: parsing of `core.repositoryformatversion` and `extensions.*` ([`git@03b4152:setup.c#L718-L748`](https://github.com/git/git/blob/03b4152/setup.c#L718-L748)), with unrecognized extensions causing an outright refusal to open ([`git@03b4152:setup.c#L888-L925`](https://github.com/git/git/blob/03b4152/setup.c#L888-L925)).
- Configuration layering: `do_git_config_sequence` reads the system, XDG, user, repository, and worktree configuration in turn, and finally the command-line arguments ([`git@03b4152:config.c#L1556-L1622`](https://github.com/git/git/blob/03b4152/config.c#L1556-L1622)).
- alternates: reading and writing `objects/info/alternates` ([`git@03b4152:odb/source-files.c#L235-L262`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L235-L262)); the object database's source chain ([`git@03b4152:odb.h#L44-L57`](https://github.com/git/git/blob/03b4152/odb.h#L44-L57)).
- shallow: each line of the `shallow` file is registered as a graft with "parent count of -1" ([`git@03b4152:shallow.c#L32-L45`](https://github.com/git/git/blob/03b4152/shallow.c#L32-L45), [`git@03b4152:shallow.c#L61-L93`](https://github.com/git/git/blob/03b4152/shallow.c#L61-L93)), and parsing a commit discards its real parents accordingly ([`git@03b4152:commit.c#L554-L570`](https://github.com/git/git/blob/03b4152/commit.c#L554-L570)).
- partial clone: when an object read fails and a promisor remote is configured, fetch the object on demand once and retry ([`git@03b4152:odb.c#L588-L594`](https://github.com/git/git/blob/03b4152/odb.c#L588-L594)).

## Key design decisions

### 1. "Is this a repository?" is decided by a set of signatures, not by the directory name

**Approach**: `is_git_directory` first checks `HEAD`: it must be a symbolic link into `refs/`, a file whose content is `ref: refs/...`, or a valid object ID (detached HEAD) ([`git@03b4152:setup.c#L350-L400`](https://github.com/git/git/blob/03b4152/setup.c#L350-L400)). Then it checks whether `objects/` (or the directory `GIT_OBJECT_DIRECTORY` points to) and `refs/` are accessible ([`git@03b4152:setup.c#L402-L451`](https://github.com/git/git/blob/03b4152/setup.c#L402-L451)). When searching upward, each level tries, in turn, a `.git` file, a `.git` directory, and the current directory as a bare repository ([`git@03b4152:setup.c#L1626-L1712`](https://github.com/git/git/blob/03b4152/setup.c#L1626-L1712), the whole function at [`git@03b4152:setup.c#L1569-L1724`](https://github.com/git/git/blob/03b4152/setup.c#L1569-L1724)); on hitting the ceiling set by `GIT_CEILING_DIRECTORIES`, or crossing a filesystem boundary (unless `GIT_DISCOVERY_ACROSS_FILESYSTEM` is set), it stops searching ([`git@03b4152:setup.c#L1599-L1625`](https://github.com/git/git/blob/03b4152/setup.c#L1599-L1625), [`git@03b4152:setup.c#L1714-L1722`](https://github.com/git/git/blob/03b4152/setup.c#L1714-L1722)).

**Why**: Signature-based recognition lets a bare repository (no worktree; the repository is the directory itself) and an ordinary repository be identified by the same logic. The ceiling and the filesystem boundary make the search stop in time at expensive or untrusted locations such as automatically mounted network directories or above the home directory.

**Cost**: The decision is heuristic, so a directory that happens to have `HEAD`, `objects/`, and `refs/` is treated as a bare repository. This is exactly why the `safe.bareRepository` option exists: it can require that bare repositories be specified explicitly ([`git@03b4152:setup.c#L1700-L1708`](https://github.com/git/git/blob/03b4152/setup.c#L1700-L1708)), preventing an "embedded bare repository" hidden in a working tree from having its configuration and hooks run by accident.

### 2. gitfile and commondir: a repository can be split into a private part and a shared part

**Approach**: `.git` need not be a directory; it can be a text file beginning with `gitdir: ` that points at the real git directory ([`git@03b4152:setup.c#L1045-L1048`](https://github.com/git/git/blob/03b4152/setup.c#L1045-L1048)). If the git directory has a `commondir` file, its content (a relative or absolute path) is the location of the shared directory ([`git@03b4152:setup.c#L321-L348`](https://github.com/git/git/blob/03b4152/setup.c#L321-L348)). This is how `git worktree` is organized: each additional worktree's `.git` file points at `$commondir/worktrees/<id>/` ([`git@03b4152:worktree.c#L148-L156`](https://github.com/git/git/blob/03b4152/worktree.c#L148-L156)). Which paths go to the shared directory is decided by the `common_list` table in `path.c`: `objects`, `refs`, `config`, `hooks`, `packed-refs`, `shallow`, and others are marked shared, while `logs/HEAD`, `refs/bisect`, `refs/worktree`, and others are marked private, and `HEAD` and the index, which are not in the table, stay by default in each worktree's own git directory ([`git@03b4152:path.c#L89-L123`](https://github.com/git/git/blob/03b4152/path.c#L89-L123)).

**Why**: Multiple worktrees share one object database and set of branches, so switching tasks no longer requires another clone; but HEAD and the index naturally belong to "a particular worktree" and must be private. Using an indirection file rather than a symbolic link also works on platforms that do not support symbolic links; a submodule's `.git` can likewise be a gitfile.

**Cost**: "Which files are private and which are shared" becomes a table that must be memorized (the `common_list` above); a script that builds a `$GIT_DIR/refs/...` path by hand goes wrong in an additional worktree and should use `git rev-parse --git-path`. After a worktree directory is deleted by hand, dangling metadata is left in the commondir and needs `worktree prune` to clean up.

### 3. Configuration is layered five deep, and later reads override earlier ones

**Approach**: `do_git_config_sequence` reads in a fixed order: system configuration, XDG global configuration, `~/.gitconfig`, the repository's `$commondir/config`, `config.worktree` when the worktree configuration extension is enabled, and finally the command line `-c` and environment variables ([`git@03b4152:config.c#L1556-L1622`](https://github.com/git/git/blob/03b4152/config.c#L1556-L1622)). Every configuration entry is handed to the callback with its source scope. Some security-sensitive keys only accept "protected configuration", that is, they are read only from the system, global, and command-line levels, and the repository's own `config` cannot change them; `safe.directory` is one example (see [[hooks]]).

**Why**: Most settings need three levels: "machine default, user preference, project override"; the last level, the command line, lets a script change a setting temporarily without touching a file. Distinguishing trustworthiness by scope is needed because repository configuration can come from an untrusted source (such as someone else's directory).

**Cost**: The same key may appear in five places, and diagnosing "why is this the value" requires `git config --show-origin`. For multi-valued keys (such as `remote.*.fetch`), whether a new value is appended or overrides depends on the specific key's semantics and is not uniform.

### 4. A repository format version plus extensions that "reject what you do not understand"

**Approach**: When `core.repositoryformatversion` is 0, only a few historical extensions are recognized; when it is 1, any unrecognized extension in `extensions.*` makes Git refuse to open the repository ([`git@03b4152:setup.c#L718-L748`](https://github.com/git/git/blob/03b4152/setup.c#L718-L748), [`git@03b4152:setup.c#L888-L925`](https://github.com/git/git/blob/03b4152/setup.c#L888-L925)). Both the object format (`extensions.objectformat`, such as SHA-256) and the ref storage (`extensions.refstorage`, such as reftable) go through this mechanism ([`git@03b4152:setup.c#L660-L710`](https://github.com/git/git/blob/03b4152/setup.c#L660-L710)).

**Why**: Once the on-disk format changes, an old version of Git that "pretends it can read" may corrupt the repository. Making each incompatible feature a named extension means an old client safely fails when it sees a name it does not know, and new features can be turned on one by one.

**Cost**: A repository with the extension enabled can no longer be opened by an old version of Git, and may not be supported by other implementations (libgit2, JGit, see [[plumbing-porcelain]]). This is deliberate "fail safe", but it also makes the adoption of a new format depend on the whole ecosystem catching up.

### 5. Three controlled "incompletenesses": alternates, shallow, and promisor

**Approach**:

- **alternates**: each line of `objects/info/alternates` is an object directory path, parsed as a member of the object database's source chain after the main database ([`git@03b4152:odb/source-files.c#L235-L252`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L235-L252), [`git@03b4152:odb.h#L44-L57`](https://github.com/git/git/blob/03b4152/odb.h#L44-L57)). Writing a new alternate is protected by a lockfile ([`git@03b4152:odb/source-files.c#L254-L262`](https://github.com/git/git/blob/03b4152/odb/source-files.c#L254-L262)).
- **shallow**: the `shallow` file lists a number of commit IDs, each registered as a graft with a parent count of -1 ([`git@03b4152:shallow.c#L32-L45`](https://github.com/git/git/blob/03b4152/shallow.c#L32-L45), [`git@03b4152:shallow.c#L61-L93`](https://github.com/git/git/blob/03b4152/shallow.c#L61-L93)). When parsing these commits, even if the object contains `parent` lines, the real parents are no longer linked, and history is "truncated" here ([`git@03b4152:commit.c#L554-L570`](https://github.com/git/git/blob/03b4152/commit.c#L554-L570)).
- **promisor (partial clone)**: when none of the sources can find an object on read, and the repository has a promisor remote configured, fetch that object from the remote on demand and retry once ([`git@03b4152:odb.c#L588-L594`](https://github.com/git/git/blob/03b4152/odb.c#L588-L594)).

**Why**: None of the three changes object IDs or the object format; they only change "where to look" (alternates, promisor) or "where to treat as the end of history" (shallow). Hosting platforms use alternates to let forks share objects; CI uses shallow to pull only recent commits; giant repositories use partial clone to defer downloading blobs.

**Cost**: Each one weakens the distributed promise of "complete locally, available offline, self-verifiable". If the repository an alternate points at garbage-collects objects the local repository depends on, the local repository is silently corrupted (see the cost of "one source loses an object" in [[object-model]]). In a shallow repository, merge base computation, `log`, and `blame` give incomplete results at the truncation point; when pushing from a shallow clone, if the history the push brings requires the server to also record new truncation points, the receiving end by default rejects those refs with "shallow update not allowed", and only accepts them if the server sets `receive.shallowUpdate=true` ([`git@03b4152:builtin/receive-pack.c#L2393-L2408`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L2393-L2408), [`git@03b4152:builtin/receive-pack.c#L213-L214`](https://github.com/git/git/blob/03b4152/builtin/receive-pack.c#L213-L214)). Partial clone turns "reading an object" into a possible network request, which fails when offline and gives commands that used to be fast unpredictable latency.

## Reusable conclusions

- **Decide a resource's type by a "set of signature files"**, together with search boundaries (ceiling directories, filesystem boundaries, ownership checks), to safely "find the configuration root upward from the current location". Many tools (searching for `.editorconfig`, `package.json`, `pyproject.toml`) can borrow this.
- **Split private state from shared state with one indirection file**; this is more portable than copying the whole directory or using symbolic links.
- **Configuration layering must carry source scopes**, and security-sensitive switches accept only high-trust layers.
- **Give the on-disk format named extensions plus "reject what you do not understand"**, so an old version fails safely instead of silently corrupting.
- **Make "incomplete copies" explicit, enumerable exceptions**, and let the caller query whether it is in an exception state.

**When not to copy this**:

- Searching upward for a configuration root is very risky in multitenant or untrusted directory trees. If a tool executes code based on the configuration it finds, it must have ownership checks and an explicit allowlist, or simply require an explicit path.
- Sharing objects (the alternates style) suits only a group of repositories whose lifecycle is controlled by the same party. Sharing an object database across organizations means one party's cleanup can corrupt the other's.
- Scenarios that need a complete audit, offline availability, or strong consistency (compliance archives, offline development machines) should not use shallow or partial clone; the space and time they save are bought with verifiability.

**For ledger systems**: Treating the on-disk layout as a contract (which files are facts, which are rebuildable derived data, which are session-private state) is a practice you can copy directly: backup only needs to guarantee the fact part, and the derived part can be deleted and rebuilt at any time (see [[pattern-derived-indexes]], [[worktrees-shared-repo]]). What to avoid is several "non-self-sufficient" layouts: borrowing an object database from elsewhere, taking only part of history, and taking only part of the objects all leave the local copy unable to verify itself; an audit copy must be complete, self-sufficient, and verifiable offline (see [[partial-clone-promisor]]).

## Comparison with AOSA

- V2-006-044, V2-006-045, V2-006-046: AOSA lists HEAD, objects, refs, config, description, info/exclude, and so on under `.git`. The recognition logic in v2.56.1 treats only HEAD, objects, and refs as required signatures.
- V2-006-047, V2-006-049: AOSA says `.git` is by default a subdirectory of the working directory, and the paths of the three areas can be customized with environment variables. The source has two more layers of indirection, gitfile and commondir, supporting worktrees and submodules.
- V2-006-079, V2-006-080, V2-006-081: AOSA lists experimental projects that put the object database on other data stores. The source-chain abstraction (see [[object-model]]) is one step Git itself takes in that direction.
- At the time AOSA was written, partial clone, repository format extensions, `safe.directory`, and similar mechanisms did not exist; all are post-book evolution.

## Related chapters

- [[git-inspired-architecture]]: the architecture-pattern overview distilled from this chapter; the corresponding pattern chapter is [[pattern-format-as-contract]].
- [[object-model]]: the source chain and the attachment points for alternates and promisor.
- [[refs-and-index]]: the worktree-private HEAD and index.
- [[hooks]]: the ownership check in repository discovery and the hook trust boundary.
- [[transport-protocol]]: how shallow and partial clone are expressed during negotiation.
- [[worktrees-shared-repo]]: how multiple worktrees share the common directory while keeping their own private state.
- [[repository-discovery-trust]]: how Git finds this directory, and why it does not necessarily trust it once found.
