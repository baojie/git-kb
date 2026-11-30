---
id: plumbing-porcelain
type: practice
topic: API
genes: [GIT-API-001]
label: "Plumbing and Porcelain: Command Layering and the Library Boundary"
description: "Git splits its commands into plumbing, which promises a stable interface for scripts, and porcelain, which faces people and may be improved at any time; in v2.56.1 most of both are builtins in the same binary, sharing the same library functions, distinguished by a command table and a classification list."
---
Git began as a set of Unix-style small tools: Linus wrote low-level commands that could manipulate objects and the DAG, and other people stacked a user-friendly interface on top with shell scripts. That origin hardened into a contract that still exists: the input, output, options, and semantics of **plumbing** (low-level commands) must be stable, because scripts depend on them; **porcelain** (high-level commands) faces people and may change at any time to improve the experience. By v2.56.1, most commands have been rewritten from scripts into C builtins, compiled into the same `git` binary and sharing the same library functions. The layering is no longer a physical process boundary but an interface promise.

## The problem it solves

A tool serves two kinds of user at once: people typing commands in a terminal, and the scripts, IDEs, and hosting platforms that call it. The former want pretty output, smart defaults, and friendly error messages, all of which need constant adjustment; the latter want output formats and semantics that do not change for ten years. Cramming both needs into the same set of commands means either the interface cannot change, or an upgrade breaks scripts.

AOSA records another layer of the problem: the toolkit-style design is friendly to script authors, but application developers want a linkable library, whereas the Git binary calls `die()` and exits on error, is not reentrant, and cannot be embedded as a library in a long-running process (V2-006-039) (V2-006-076).

## Code map

- The layering contract: the user manual divides commands into porcelain and plumbing, and states explicitly that the plumbing interface "is much more stable" and the porcelain interface "will change to improve the user experience" ([`git@03b4152:Documentation/git.adoc#L235-L309`](https://github.com/git/git/blob/03b4152/Documentation/git.adoc#L235-L309)). A porcelain command can also offer a stable machine-readable output, for example `status --porcelain` ([`git@03b4152:Documentation/git-status.adoc#L39-L46`](https://github.com/git/git/blob/03b4152/Documentation/git-status.adoc#L39-L46)).
- The classification list: `command-list.txt` tags each command with a category, such as `mainporcelain`, `plumbingmanipulators`, `plumbinginterrogators` ([`git@03b4152:command-list.txt#L1-L30`](https://github.com/git/git/blob/03b4152/command-list.txt#L1-L30)). `git-add` is mainporcelain, `git-cat-file` is plumbinginterrogators, `git-update-ref` is plumbingmanipulators ([`git@03b4152:command-list.txt#L57-L57`](https://github.com/git/git/blob/03b4152/command-list.txt#L57-L57), [`git@03b4152:command-list.txt#L69-L69`](https://github.com/git/git/blob/03b4152/command-list.txt#L69-L69), [`git@03b4152:command-list.txt#L202-L202`](https://github.com/git/git/blob/03b4152/command-list.txt#L202-L202)).
- The command table: `struct cmd_struct` in `git.c` is a triple of "command name, function pointer, option bits" ([`git@03b4152:git.c#L33-L37`](https://github.com/git/git/blob/03b4152/git.c#L33-L37)), and all builtins are listed in `commands[]` ([`git@03b4152:git.c#L533-L689`](https://github.com/git/git/blob/03b4152/git.c#L533-L689)). The option bits declare the runtime environment a command needs ([`git@03b4152:git.c#L21-L31`](https://github.com/git/git/blob/03b4152/git.c#L21-L31)).
- Dispatch: `run_argv` tries aliases first and then looks for a builtin ([`git@03b4152:git.c#L842-L920`](https://github.com/git/git/blob/03b4152/git.c#L842-L920)), `handle_builtin` calls `run_builtin` ([`git@03b4152:git.c#L754-L791`](https://github.com/git/git/blob/03b4152/git.c#L754-L791)), and `run_builtin` uses the option bits to decide whether to look for a repository, whether a worktree is needed, and whether to start the chapterr ([`git@03b4152:git.c#L470-L532`](https://github.com/git/git/blob/03b4152/git.c#L470-L532)); when no builtin is found, it executes `git-<name>` from `PATH` ([`git@03b4152:git.c#L793-L834`](https://github.com/git/git/blob/03b4152/git.c#L793-L834)).
- Shared library functions: the porcelain `commit` and the plumbing `commit-tree` both call `commit_tree_extended` in `commit.c` ([`git@03b4152:builtin/commit.c#L1938-L1942`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L1938-L1942), [`git@03b4152:builtin/commit-tree.c#L147-L148`](https://github.com/git/git/blob/03b4152/builtin/commit-tree.c#L147-L148), [`git@03b4152:commit.c#L1549-L1561`](https://github.com/git/git/blob/03b4152/commit.c#L1549-L1561)).
- Error handling: `die()` is declared `NORETURN`, and the default implementation prints the message and then calls `exit(128)` ([`git@03b4152:git-compat-util.h#L419-L419`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L419-L419), [`git@03b4152:usage.c#L82-L88`](https://github.com/git/git/blob/03b4152/usage.c#L82-L88)).

## Key design decisions

### 1. The layering is an interface promise, not a code boundary

**Approach**: The manual defines the plumbing interface as having stable "input, output, sets of options and semantics", because they are mainly used by scripts; the porcelain interface, by contrast, may change to improve the user experience ([`git@03b4152:Documentation/git.adoc#L304-L309`](https://github.com/git/git/blob/03b4152/Documentation/git.adoc#L304-L309)). A single porcelain command can also open a stable machine-readable mode: `status --porcelain` promises to be stable across versions and unaffected by user configuration ([`git@03b4152:Documentation/git-status.adoc#L39-L46`](https://github.com/git/git/blob/03b4152/Documentation/git-status.adoc#L39-L46)).

**Why**: Stability is expensive, so it can be given only to the few interfaces that need it. Writing the promise into the documentation and classifying commands by it tells developers which output they may change and which they must not touch a single byte of. The machine-readable mode saves one feature from being duplicated into two commands.

**Cost**: The word "porcelain" is used self-contradictorily: the `--porcelain` option precisely means a stable machine-readable format. Facing hundreds of commands, new users cannot tell which are meant for them (V2-006-087).

### 2. One command table, with option bits declaring the runtime environment

**Approach**: Each builtin is registered in `commands[]` as `{ name, function, option bits }`, for example `{ "add", cmd_add, RUN_SETUP | NEED_WORK_TREE }` and `{ "hash-object", cmd_hash_object }` ([`git@03b4152:git.c#L533-L689`](https://github.com/git/git/blob/03b4152/git.c#L533-L689)). The option bits include `RUN_SETUP` (must be in a repository), `RUN_SETUP_GENTLY` (the repository is optional), `USE_PAGER`, `NEED_WORK_TREE`, `NO_PARSEOPT`, `DEPRECATED`, and others ([`git@03b4152:git.c#L21-L31`](https://github.com/git/git/blob/03b4152/git.c#L21-L31)). `run_builtin` handles these preconditions uniformly: finding the repository directory, setting up the worktree, deciding on the chapterr, and, after calling the command function, checking whether writing to standard output failed ([`git@03b4152:git.c#L470-L532`](https://github.com/git/git/blob/03b4152/git.c#L470-L532)).

**Why**: Almost every command does the same initialization: find `.git`, read the configuration, handle `-h`. Declaring these as bits lets a command function care only about its own logic, and keeps cross-cutting behavior (trace, paging, output error detection) in one place. `hash-object` does not require a repository, so it can compute an object ID outside one.

**Cost**: The combined semantics of the option bits rest on convention rather than the type system; for example, `NEED_WORK_TREE` implies `RUN_SETUP`, which is written only in a comment ([`git@03b4152:git.c#L24-L28`](https://github.com/git/git/blob/03b4152/git.c#L24-L28)). Global state (`the_repository`, `use_pager`) is shared between commands, which also makes "run several commands in a row in one process" hard to get right.

### 3. External subcommands plug in by a naming convention

**Approach**: When `git foo` finds no builtin, `execv_dashed_external` runs `git-foo` from `PATH` and passes the arguments and exit code through ([`git@03b4152:git.c#L793-L834`](https://github.com/git/git/blob/03b4152/git.c#L793-L834)). If alias expansion changes the environment, `run_argv` also re-executes `git` as a child process instead of calling the builtin directly ([`git@03b4152:git.c#L859-L900`](https://github.com/git/git/blob/03b4152/git.c#L859-L900)). A number of script-implemented commands remain in the source tree, such as `git-submodule.sh` and `git-filter-branch.sh` (not listed one by one on this chapter).

**Why**: A third-party tool only needs to be named `git-xxx` and put on `PATH` to become `git xxx`, with no registration or plugin API. This is a direct continuation of the Unix toolkit philosophy (V2-006-037) (V2-006-038).

**Cost**: An external command and a builtin can communicate only through processes, arguments, environment variables, and standard streams; they cannot share the in-memory object cache. AOSA points out that the many early shell-script implementations made Git hard to port to Windows (V2-006-086), which is also why most commands were later rewritten as C builtins.

### 4. Porcelain and plumbing share the same library functions

**Approach**: After preparing the message and author information, `git commit` calls `commit_tree_extended` directly, with the tree ID cached in the index (staging area) as the root tree ([`git@03b4152:builtin/commit.c#L1938-L1942`](https://github.com/git/git/blob/03b4152/builtin/commit.c#L1938-L1942)); the plumbing command `git commit-tree` calls `commit_tree` ([`git@03b4152:builtin/commit-tree.c#L147-L148`](https://github.com/git/git/blob/03b4152/builtin/commit-tree.c#L147-L148)), which is only a wrapper around `commit_tree_extended` ([`git@03b4152:commit.c#L1549-L1561`](https://github.com/git/git/blob/03b4152/commit.c#L1549-L1561)). Merging is the same: `merge-tree` and `merge` use the same merge-ort interface (see [[dag-and-merge]]).

**Why**: In the early days porcelain was implemented by forking plumbing child processes; the two layers were consistent by construction but slow. After the move to builtins, both layers call the same C function, which keeps consistency and removes the process overhead.

**Cost**: The library functions were written for "one command, exit when done", and use global variables and object flags everywhere (see the coloring flags in [[dag-and-merge]]); on error they call `die()` and exit the process directly ([`git@03b4152:usage.c#L82-L88`](https://github.com/git/git/blob/03b4152/usage.c#L82-L88)). This boundary is what keeps Git's C code from being used directly as a library.

### 5. Library use is left to independent implementations: libgit2 and JGit

**Approach**: The source tree contains no official linkable library. An application that needs to embed Git must either fork a child process and call plumbing, or use a reimplementation: AOSA describes libgit2 (C, with a more permissive license), started by Shawn Pearce, and JGit (pure Java, BSD-licensed, maintained by the Eclipse Foundation) (V2-006-077) (V2-006-078). Both projects live outside this source tree, and this chapter does not cite their code.

**Why**: Turning a codebase built on `die()` and global state into a reentrant library is almost a rewrite. Reimplementing "repository format plus protocol" is more realistic than refactoring the existing code, which also shows that Git's real stable interface is the on-disk format and the wire protocol, not C functions (V2-006-082).

**Cost**: Multiple implementations mean behavioral differences: new features (a new ref backend, a new protocol capability, SHA-256 repositories) must be followed up by each implementation, and how far each has followed is a fact outside this source tree that this book cannot check.

## Reusable conclusions

- **Draw a "script stability line" for a CLI tool**: a few commands or a few output modes promise stability, the rest can iterate freely, and the promise is written into the documentation.
- **Use a declarative command table with precondition bits** to centralize cross-cutting logic such as initialization, logging, paging, and output error detection.
- **External subcommands by naming convention** (`tool-foo` is `tool foo`) are a zero-cost extension mechanism.
- **The real long-term interface is the data format and the protocol**. As long as the format is stable, others can reimplement it in any language.

**When not to copy this**:

- When the tool is meant to be embedded in a long-running service from the start, do not use "exit on error" plus global state; retrofitting library use costs an enormous amount. Write the core as a library that returns error codes and passes context explicitly from day one, and keep the CLI as a thin shell.
- When the users are only people and there is no scripting ecosystem, maintaining two interface layers is not worth the cost.
- Integrating by parsing human-readable output is a stopgap for when the plumbing contract is missing; do not do it when a stable machine-readable mode or API exists.

**For ledger systems**: Splitting the interface into "a stable layer for machines" and "a mutable layer for people" matters especially for a ledger: reconciliation scripts, audit tools, and downstream systems should depend only on the stable layer, whose output format, exit codes, and error classification must not change casually once published (see [[error-handling-conventions]], [[pattern-format-as-contract]]); human-facing reports and interfaces may evolve freely. Snapshots exported to the outside must be reproducible byte for byte and carry a source identifier (see [[archive-reproducible-export]]).

## Comparison with AOSA

- V2-006-036, V2-006-037, V2-006-038: AOSA introduces the toolkit philosophy and the plumbing/porcelain split. In the source, the split is expressed both by the categories in `command-list.txt` and by the stability promises in the manual.
- V2-006-039, V2-006-076: AOSA points out that `die()` makes the Git binary non-reentrant and hard to turn into a library. In v2.56.1, `die()` is still `NORETURN` and still calls `exit(128)`.
- V2-006-077, V2-006-078, V2-006-082: AOSA introduces libgit2 and JGit and concludes that Git's "face" has become the repository format and the protocol.
- V2-006-085, V2-006-086, V2-006-087: AOSA lists the difficulty of IDE integration, the non-portability of shell scripts, and how the number of commands overwhelms beginners. v2.56.1 has turned most commands into C builtins (130 `.c` files under `builtin/`), but some script-implemented commands remain.

## Related chapters

- [[git-inspired-architecture]]: the overview of architecture patterns drawn from this chapter; the matching pattern chapter is [[pattern-format-as-contract]].
- [[object-model]]: the object layer that plumbing manipulates directly.
- [[refs-and-index]]: the ref transactions behind plumbing such as `update-ref`.
- [[dag-and-merge]]: `merge-tree` as the plumbing exit for in-memory merging.
- [[hooks]]: another extension method, in which Git calls back an external program at fixed moments.
- [[batch-interfaces-for-machines]]: the concrete shape of machine-facing interfaces for batching and transactions.
