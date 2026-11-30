---
id: diagnostics-supportability
type: practice
topic: OBS
genes: [GIT-OBS-001]
label: "Supportability: collecting diagnostic information without leaking content"
description: "Git offers two commands for asking for help: bugreport generates a text report and automatically attaches the version, system, compiler, libc, shell, and the names of enabled hooks, and the template tells the user to review it line by line and delete anything they do not want to share; diagnose generates a zip diagnostic bundle that by default contains only size and shape information (pack names and sizes, loose object counts, disk space), and only an explicit --mode=all adds some directories under .git, with the documentation warning that these are enough to reconstruct the whole repository; the bundle is packed against an empty tree and contains no working tree content; report files are created with O_EXCL and never overwrite an older report; everything writes only local files, and the user decides whom to send them to."
---
A system deployed at scale will certainly have problems, and the scene of the problem is at the user's site. The information a support engineer needs (version, environment, data size, configuration) is exactly mixed together with the information the user wants to protect (code, ledger contents, credentials). If the tool that collects information cannot be trusted, users will not use it, and support is reduced to back-and-forth questions; if the tool collects too much, it becomes a leak. Git's `bugreport` and `diagnose` offer a restrained approach: **by default collect only "shape" and not "content", widen the scope only by explicit choice with a warning attached, and put what is generated on the local machine for the user to review and decide whether to send**. A ledger system's support tools need to follow the same boundary.

## The problem it solves

- When users report a problem they often cannot describe the environment: which version, what system, which extensions are enabled.
- Performance problems are closely tied to data size and storage shape (how many packs, how large, how many loose objects), but the repository contents themselves are the user's asset.
- Some problems can be located only by inspecting the repository's internal files, but those files may be enough to reconstruct the whole repository.
- The collection tool itself must not cause accidents: it must not overwrite an earlier report the user generated, and must not automatically send data somewhere else.

## Code map

- bugreport's automatic information: version and build options, uname, compiler, libc, `$SHELL` ([`git@03b4152:builtin/bugreport.c#L17-L38`](https://github.com/git/git/blob/03b4152/builtin/bugreport.c#L17-L38)); enabled hooks are listed by name only, without their contents ([`git@03b4152:builtin/bugreport.c#L40-L55`](https://github.com/git/git/blob/03b4152/builtin/bugreport.c#L40-L55)); the template asks the user to fill in reproduction steps and expected versus actual behavior, and says "please review the report below and delete any lines you do not want to share" ([`git@03b4152:builtin/bugreport.c#L65-L86`](https://github.com/git/git/blob/03b4152/builtin/bugreport.c#L65-L86)); the report file is created with `O_CREAT | O_EXCL` ([`git@03b4152:builtin/bugreport.c#L176-L177`](https://github.com/git/git/blob/03b4152/builtin/bugreport.c#L176-L177)).
- bugreport documentation: the list of what is collected, and the note that "if it cannot start, please collect it manually" ([`git@03b4152:Documentation/git-bugreport.adoc#L15-L44`](https://github.com/git/git/blob/03b4152/Documentation/git-bugreport.adoc#L15-L44)).
- diagnose's two levels: `stats` and `all` ([`git@03b4152:diagnose.h#L9-L13`](https://github.com/git/git/blob/03b4152/diagnose.h#L9-L13), [`git@03b4152:diagnose.c#L26-L30`](https://github.com/git/git/blob/03b4152/diagnose.c#L26-L30)); by default it collects the version, repository root path, disk space, the name and size of each pack (including alternates), the total number of loose objects and their distribution by directory ([`git@03b4152:diagnose.c#L181-L239`](https://github.com/git/git/blob/03b4152/diagnose.c#L181-L239)); only `all` mode adds `.git` (non-recursive), `.git/hooks`, `.git/info`, `.git/logs` (recursive), and `.git/objects/info` to the archive ([`git@03b4152:diagnose.c#L190-L196`](https://github.com/git/git/blob/03b4152/diagnose.c#L190-L196), [`git@03b4152:diagnose.c#L240-L251`](https://github.com/git/git/blob/03b4152/diagnose.c#L240-L251)).
- No working tree content: the archive is based on an empty tree and contains only the explicitly added virtual files and directories ([`git@03b4152:diagnose.c#L253-L262`](https://github.com/git/git/blob/03b4152/diagnose.c#L253-L262)).
- Directory traversal: a missing directory only produces a warning, and non-regular files are skipped ([`git@03b4152:diagnose.c#L128-L179`](https://github.com/git/git/blob/03b4152/diagnose.c#L128-L179)).
- diagnose documentation: the list of what is collected by default, and the risk warning for `--mode=all`: this information "can be used to reconstruct the complete contents of the diagnosed repository", so be careful before sharing it ([`git@03b4152:Documentation/git-diagnose.adoc#L21-L61`](https://github.com/git/git/blob/03b4152/Documentation/git-diagnose.adoc#L21-L61)).

## Key design decisions

### 1. Collect "shape" by default, not "content"

**Approach**: The default `stats` mode of `diagnose` writes only a few virtual files: version and build options, repository root path, available disk space; the file name and size of each pack (including those in alternates); the total number of loose objects and their distribution by `.git/objects` subdirectory ([`git@03b4152:diagnose.c#L181-L239`](https://github.com/git/git/blob/03b4152/diagnose.c#L181-L239)). The documentation lists this explicitly and explains that what distinguishes it from bugreport is that it "focuses more on the size and data shape of the repository contents" ([`git@03b4152:Documentation/git-diagnose.adoc#L21-L35`](https://github.com/git/git/blob/03b4152/Documentation/git-diagnose.adoc#L21-L35)).

**Why**: Most performance and storage problems (too many packs, accumulated loose objects, a full disk) can be diagnosed from size and distribution alone (compare the thresholds in [[gc-and-repack]]). These numbers are very useful for locating a problem, yet they reveal almost nothing about what is written in the repository. Defining "default" as "safe enough to share casually" is what makes users willing to use it.

**Cost**: Some problems cannot be located from shape alone, and need further interaction or `all` mode.

### 2. Widening the scope requires an explicit choice, and the risk must be spelled out

**Approach**: `--mode=all` adds, on top of `stats`, the top-level files of `.git`, `.git/hooks`, `.git/info`, `.git/logs` (recursive), and `.git/objects/info` to the archive ([`git@03b4152:diagnose.c#L190-L196`](https://github.com/git/git/blob/03b4152/diagnose.c#L190-L196), [`git@03b4152:diagnose.c#L240-L251`](https://github.com/git/git/blob/03b4152/diagnose.c#L240-L251)); the source comment here says "include only when explicitly requested". The documentation warns: this extra information may be sensitive and can be used to reconstruct the complete contents of the diagnosed repository, so be careful when sharing such an archive ([`git@03b4152:Documentation/git-diagnose.adoc#L52-L61`](https://github.com/git/git/blob/03b4152/Documentation/git-diagnose.adoc#L52-L61)).

**Why**: Collection scope is a trade-off between "usefulness" and "exposure", and the owner of the information should decide it with full knowledge. Splitting it into two levels and writing the risk into the documentation makes it easier to choose correctly than offering a long list of fine-grained switches.

**Cost**: The top-level files of `.git` include the configuration file, so if a remote URL embeds a token, it enters the archive; this depends on the user reading and understanding the warning (this is a risk derived from the collection scope; the documentation's warning is general).

### 3. The archive contains no working tree content

**Approach**: When `diagnose` invokes the archiving feature, it uses an empty tree as the tree being archived and attaches only the explicitly specified virtual files and directories ([`git@03b4152:diagnose.c#L253-L262`](https://github.com/git/git/blob/03b4152/diagnose.c#L253-L262)).

**Why**: This reuses the existing zip archiving implementation while guaranteeing that "the source files in the repository" can never be carried in by oversight: the base is empty, so only what is explicitly added appears. It is a "deny by default" way of packing.

**Cost**: If a working tree file really is needed to reproduce the problem, the user has to attach it manually.

### 4. Reports are written only to local files; the user reviews and decides

**Approach**: `bugreport` writes the report into a local text file; besides asking the user to fill in reproduction steps, expected behavior, and actual behavior, the template explicitly says "please review the report below and delete any lines you do not want to share" ([`git@03b4152:builtin/bugreport.c#L65-L86`](https://github.com/git/git/blob/03b4152/builtin/bugreport.c#L65-L86)). The automatically collected part contains only version, system, compiler, libc, and shell ([`git@03b4152:builtin/bugreport.c#L17-L38`](https://github.com/git/git/blob/03b4152/builtin/bugreport.c#L17-L38)); for hooks it lists only which ones are enabled, not the contents of the hook scripts ([`git@03b4152:builtin/bugreport.c#L40-L55`](https://github.com/git/git/blob/03b4152/builtin/bugreport.c#L40-L55)). Neither command has any upload or send function.

**Why**: Once a support tool can report automatically, it becomes a potential data-leak channel, and in enterprise environments it is often disabled outright. Writing only locally and sending only after a human has reviewed it keeps the final decision with the data owner. Hooks are listed by name and not by content because hook scripts may contain internal addresses, credentials, or business logic.

**Cost**: The user has to complete the sending step themselves, which adds a stage to the support process; automated large-scale problem collection cannot be built on these two commands (that needs explicitly configured telemetry such as [[observability-trace2]]).

### 5. The collection tool itself must not cause accidents

**Approach**: bugreport creates the report file with `O_CREAT | O_EXCL`, failing if a file of the same name already exists rather than overwriting it ([`git@03b4152:builtin/bugreport.c#L176-L177`](https://github.com/git/git/blob/03b4152/builtin/bugreport.c#L176-L177)). When diagnose traverses directories, a missing directory only produces a warning and it continues, while an entry that is neither a file nor a directory (for example a symbolic link or a socket) is skipped with a notice ([`git@03b4152:diagnose.c#L128-L179`](https://github.com/git/git/blob/03b4152/diagnose.c#L128-L179)). The documentation also notes that bugreport goes through the normal Git startup path, and may simply be unable to run when, for example, the configuration file is unreadable; in that case the same information must be collected manually ([`git@03b4152:Documentation/git-bugreport.adoc#L15-L44`](https://github.com/git/git/blob/03b4152/Documentation/git-bugreport.adoc#L15-L44)).

**Why**: A diagnostic tool is usually invoked when the system is already in an abnormal state, so it must be more conservative than normal functionality: it must not destroy existing evidence (by overwriting an earlier report), must not fail as a whole just because the environment is incomplete, and must be honest about when it cannot be used.

**Cost**: When the file name collides the user has to specify a new suffix; skipping special files may miss clues related to the problem.

## Reusable conclusions

- **By default, diagnostic information collects only "size and shape"**: version, environment, counts, sizes, distribution, which is enough to locate most problems without exposing content.
- **Widening the collection scope requires an explicit choice, and the risk must be written in the documentation**; two levels are often more usable than dozens of switches.
- **When packing diagnostic data, use "empty" as the base**, adding only what is explicitly listed.
- **Support tools write only local files, and prompt the user to review, trim, and send them personally**; do not build in automatic reporting.
- **Extension components report only "whether enabled", not content**.
- **A diagnostic tool must be more conservative than normal functionality**: do not overwrite old evidence, do not abort on a partial failure, and be honest about its own preconditions.

**When not to copy this**:

- In a controlled hosted environment (a server, an internal platform), the user is the operator, so explicitly configured telemetry and central logging can be used directly, without relying on "the user sends it manually".
- In scenarios that are extremely sensitive about data (ledgers, healthcare), even "shape" information (file counts, sizes, path names) can leak business conditions and needs further de-identification, for example reporting only orders of magnitude and removing paths.
- Do not make full collection in the style of `--mode=all` the default, even if it would make support work easier.

## Comparison with AOSA

- V2-006-087: AOSA mentions that Git's error messages are unfriendly to new users, who find low-level problems hard to understand. bugreport and diagnose are the tools the Git project offers on the side of "how the user describes the problem clearly".
- Neither command existed when AOSA was written.

## Related chapters

- [[git-inspired-architecture]]: supportability is an operational concern that runs through every layer.
- [[observability-trace2]]: explicitly configured structured telemetry with redaction by default.
- [[gc-and-repack]]: the maintenance thresholds corresponding to the pack and loose object statistics in the diagnostic bundle.
- [[hooks]]: why only hook names are reported.
- [[credential-helpers]]: credentials should not appear in any diagnostic output.
- [[archive-reproducible-export]]: the archiving implementation that the diagnostic bundle reuses.
