---
id: repository-discovery-trust
type: security
topic: SEC
genes: [GIT-SEC-002, GIT-SEC-007]
label: "\"Which repository am I in\" is also a trust decision"
description: "Git commands take no \"which repository to operate on\" argument; they search upward from the current directory for .git. A repository found this way carries its own configuration and hooks, and reading them amounts to executing instructions someone else wrote, so \"found\" and \"trusted\" must be separated: the upward search by default does not cross filesystems and can be given a ceiling directory; once found, the repository owner is checked against the current user, and if it differs the command refuses even to read the configuration; exceptions can only be written in protected configuration the repository itself cannot control; a bare repository hidden inside a working tree is another attack path, so bare repositories can be required to be named explicitly; when refusing, the reason and the command that would allow it are given together."
---
Most security discussion focuses on the boundary where "data comes in from the network" (see [[path-and-input-security]]). There is a more hidden boundary: **the tool automatically decides, from the current directory, which configuration to load**. The user merely `cd`s into a directory and runs a command that looks read-only (or even just lets a shell prompt with status display run it on their behalf), and the tool reads the configuration of the repository that directory belongs to, and that configuration can specify programs to run. If that repository was placed there by someone else, this is arbitrary code execution. Any tool that "automatically loads project-level configuration based on location" (build systems, editors, environment managers, the local configuration of a ledger client) has the same problem. Git's approach is to split "discovery" and "trust" into two steps, and to draw the basis for trust from somewhere the discovered repository cannot control.

## The problem it solves

- A command needs to know which repository it is in, but should not require the user to specify it every time.
- The upward search may walk all the way into a directory someone else owns: a shared directory on a multi-user machine, an external disk mounted in, a host directory mapped into a container.
- A repository's configuration can specify programs to execute (hooks, pagers, filesystem monitors, credential helpers), so reading it may mean executing it.
- A cloned repository can contain, inside its working tree, a directory structure that looks like a bare repository; a user who enters that subdirectory and runs a command will have it treated as the repository.
- Legitimate cases also exist where "the repository does not belong to the current user": shared repositories, installation via a privileged command, cache directories in continuous integration.
- When refused, the user needs to know the reason and the solution.

## Code map

- Discovery process: if a repository directory is given explicitly, no search is done; otherwise starting from the current directory, each level tries in turn a `.git` file, a `.git` directory, and treating the current directory as a bare repository, then moves up one level; it stops at a ceiling directory or when crossing a filesystem ([`git@03b4152:setup.c#L1569-L1724`](https://github.com/git/git/blob/03b4152/setup.c#L1569-L1724)).
- Ownership check: it checks whether the gitfile, the working tree, and the repository directory are all owned by the current user; if not, it looks in protected configuration for a `safe.directory` allowance ([`git@03b4152:setup.c#L1423-L1461`](https://github.com/git/git/blob/03b4152/setup.c#L1423-L1461)); allowance matching: an empty value clears earlier entries, `*` allows everything, an entry ending in `/*` matches by prefix, otherwise it matches exactly, and a non-absolute path is ignored with a warning ([`git@03b4152:setup.c#L1363-L1421`](https://github.com/git/git/blob/03b4152/setup.c#L1363-L1421)).
- Bare repository policy: read from protected configuration, with the value "allow all" or "must be named explicitly" ([`git@03b4152:setup.c#L1484-L1513`](https://github.com/git/git/blob/03b4152/setup.c#L1484-L1513)); which cases do not count as "a bare repository hidden in the working tree" ([`git@03b4152:setup.c#L1530-L1554`](https://github.com/git/git/blob/03b4152/setup.c#L1530-L1554)).
- Messages on refusal: ceiling reached, mount point reached, suspicious ownership (with the command that would allow it), disallowed bare repository ([`git@03b4152:setup.c#L1968-L2002`](https://github.com/git/git/blob/03b4152/setup.c#L1968-L2002)).
- Documentation: the meaning of the two configuration items, that they take effect only in protected configuration, and how "current user" is judged when running with elevated privileges ([`git@03b4152:Documentation/config/safe.adoc#L1-L70`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L1-L70)); handling of the privilege-elevation environment variable ([`git@03b4152:git-compat-util.h#L272-L339`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L272-L339)).

## Key design decisions

### 1. Discovery is a bounded upward search

**Approach**: When no repository is given explicitly, Git starts from the current directory and moves up level by level; at each level it tries in a fixed order: whether `.git` is a file pointing elsewhere, whether it is a repository directory, and whether the current directory itself is a bare repository. Two things stop the search and report "not in a repository": reaching the ceiling directory named by the environment variable, and the parent directory being on another filesystem when the user has not explicitly allowed crossing ([`git@03b4152:setup.c#L1569-L1724`](https://github.com/git/git/blob/03b4152/setup.c#L1569-L1724)). If the environment variable explicitly names a repository directory, no search is done at all, but the later checks still run as usual.

**Why**: The upward search lets users work directly from any subdirectory of a repository, which is a usability need. But unbounded upward walking has two problems: in performance, if the path contains a network mount or an automount point, probing each level may be slow or even trigger a mount; in security, the farther it walks, the more likely it is to enter a directory that is not yours. A filesystem boundary is a natural stopping point that needs almost no configuration: something mounted in usually has a different origin from something local. A ceiling directory lets an administrator define "no need to search above the home directory".

**Cost**: A repository that genuinely crosses a mount point (working tree on one filesystem, parent on another) needs explicit permission; the probe order is fixed, so when a directory looks both like a working tree and like a bare repository, the result depends on the order.

### 2. Found does not mean trusted: check the owner first

**Approach**: After finding a candidate repository, before reading any of its configuration, Git checks whether three things are all owned by the current user: the gitfile pointing to the repository (if any), the working tree directory, and the repository directory itself ([`git@03b4152:setup.c#L1423-L1461`](https://github.com/git/git/blob/03b4152/setup.c#L1423-L1461)). If any one does not match, discovery ends with "suspicious ownership" ([`git@03b4152:setup.c#L1569-L1724`](https://github.com/git/git/blob/03b4152/setup.c#L1569-L1724)). The documentation puts it this way: by default Git refuses to parse the configuration of a repository belonging to someone else, let alone run its hooks ([`git@03b4152:Documentation/config/safe.adoc#L28-L44`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L28-L44)).

**Why**: A repository's configuration can execute code: it can specify hook paths, external diff programs, pagers, and filesystem monitors. "Who can write this directory" is a fact the operating system already maintains, and using it as the basis for trust requires no extra metadata: if the repository was created by me, I am responsible for its contents; if not, its configuration is instructions someone else wrote. The check is placed before reading the configuration because once you start acting on the configuration it is already too late. All three things are checked because each can lead Git elsewhere: the gitfile decides where the repository is, and the working tree and the repository directory can each be controlled by different people.

**Cost**: Ownership is a coarse proxy. There are many legitimate cases of non-self ownership: different user numbers in containers, ownership mapping on network filesystems, caches restored by continuous integration, repositories shared by several people. All these users run into this check (see the discussion in [[hooks]]).

### 3. Exceptions can only be written where the discovered party cannot reach

**Approach**: When ownership does not match, Git looks up `safe.directory` in "protected configuration": only system-level, user-level, and command-line configuration count, not the repository's own configuration ([`git@03b4152:setup.c#L1423-L1461`](https://github.com/git/git/blob/03b4152/setup.c#L1423-L1461), [`git@03b4152:Documentation/config/safe.adoc#L28-L44`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L28-L44)). The matching rules are: exactly the same as the repository path (the working tree for a non-bare repository, the repository directory for a bare one); or, when the entry ends in `/*`, a prefix match; `*` means allow everything; an empty value clears the entries accumulated so far; an entry that is not an absolute path is ignored with a warning, with `.` as the only exception, meaning "allowed when the current directory is exactly the top of the repository" ([`git@03b4152:setup.c#L1363-L1421`](https://github.com/git/git/blob/03b4152/setup.c#L1363-L1421)).

**Why**: If a repository's own configuration could declare "I am safe", the check would be meaningless. So an allowance must come from a trust layer higher than the repository, which is exactly why protected configuration exists in [[config-system]]. The empty-value clearing design lets user-level configuration override overly broad allowances in system-level configuration. Relative paths are rejected because it is unclear what they are relative to, and a vague allowance is more dangerous than no rule at all. A source comment also explains why there is no warning when an entry points to a nonexistent path: home-directory configuration is often shared across machines, and it is normal for a path not to exist on this machine.

**Cost**: Users often cannot figure out why "I set it in the repository but it does not take effect"; the `*` one-time option gets used a lot, which amounts to turning the check off.

### 4. A bare repository hidden in the working tree is another path

**Approach**: The ownership check cannot stop this case: a user clones a repository (owned by the user), and its working tree contains a subdirectory with `HEAD`, `objects`, `refs`, and a configuration, structurally a bare repository. When the user enters this subdirectory and runs a command, the search recognizes it as a repository and reads its configuration, which is entirely controlled by the author of the original repository.

**Countermeasure**: There is a separate switch for this: when set to "must be named explicitly", only a bare repository explicitly given through a command-line option or environment variable is accepted, and a bare repository encountered during the search is rejected; the exception is directories that actually belong inside a non-bare repository: the `.git` at the working tree root, the administrative directory of a linked worktree, and the administrative directory of a submodule ([`git@03b4152:setup.c#L1484-L1554`](https://github.com/git/git/blob/03b4152/setup.c#L1484-L1554), [`git@03b4152:setup.c#L1569-L1724`](https://github.com/git/git/blob/03b4152/setup.c#L1569-L1724)). The documentation says this switch likewise recognizes only protected configuration, that the current default is allow all, and that a future major version will change it to require explicit naming ([`git@03b4152:Documentation/config/safe.adoc#L1-L26`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L1-L26)).

**Why**: This attack path shows the limits of the "owner" proxy: the files were cloned by me and the owner really is me, but the content came from someone else. An ordinary repository's `.git` directory is not under version control, so nobody can stuff configuration into me through a clone; a bare repository's structure is just ordinary files and directories, which can be committed and cloned. Since a bare repository is mainly used on the server side and in scripts, and few people work interactively inside one, requiring explicit naming costs most people nothing while closing off a whole class of problems. Announcing a safer value as the future default in advance is the standard way of changing defaults in [[evolution-and-deprecation]].

**Cost**: The current default is still permissive, and protection requires users to set it themselves; workflows that rely on running commands directly inside a bare repository directory must switch to explicit naming.

### 5. Under privilege elevation, "current user" means the original one

**Approach**: When Git is run as an administrator through a privilege-elevation command, the process's effective user is the administrator, and the ownership check would otherwise reject the user's own repositories. In this case Git reads the environment variable left by the elevation command and treats the original user recorded in it as another trusted owner; the documentation explains this behavior and how to clear the variable when an administrator wants to access their own repositories ([`git@03b4152:Documentation/config/safe.adoc#L58-L70`](https://github.com/git/git/blob/03b4152/Documentation/config/safe.adoc#L58-L70), [`git@03b4152:git-compat-util.h#L272-L339`](https://github.com/git/git/blob/03b4152/git-compat-util.h#L272-L339)).

**Why**: "Build, then install with elevated privileges" is an extremely common flow, and install scripts often call Git to obtain a version number. If the ownership check failed here, the user's most likely reaction would be to set the allowance rule to allow everything. Giving a precise exception for this most common legitimate case is better than forcing users to turn off the whole check.

**Cost**: An environment variable is trusted; a source comment specifically discusses the risk when the variable's value overflows, and explains why that is acceptable.

### 6. On refusal, give the reason and the way out together

**Approach**: Each reason for a failed search has a different message: on reaching the ceiling or the root directory it says "not a repository"; when stopping at a filesystem boundary it names the mount point where it stopped and the environment variable that controls it; when ownership is suspicious, it reports which path, why it does not match, and directly gives a copy-pasteable command that would allow it, with the path already quote-escaped; when a bare repository is rejected by policy, it writes the name of the configuration item and its current value ([`git@03b4152:setup.c#L1968-L2002`](https://github.com/git/git/blob/03b4152/setup.c#L1968-L2002)).

**Why**: When a security check refuses an operation the user believes is legitimate, if the message is only "refused", the user will search for an answer, and what they find is usually the crudest one (allow everything). Putting the narrowest allowance for this one directory directly into the error message guides the user to make an appropriate choice (the same as "an error message corresponds to a clear next step" in [[error-handling-conventions]]).

**Cost**: Putting the allowance command in the error message also makes thoughtless copy-paste easy; this is a trade-off between usability and security.

## Reusable conclusions

- **Project-level configuration loaded automatically by location is a trust boundary**: discovery and trust are two steps, and the trust check must come before reading any executable configuration.
- **Draw the basis for trust from a fact the discovered party cannot control** (ownership recorded by the operating system), and recognize allowance declarations only from a higher trust layer.
- **Automatic search needs boundaries**: a filesystem boundary is a good default stopping point, and a configurable ceiling should also be offered.
- **Check every indirection that can change "where is loaded"**, not just the final directory.
- **Beware of "the owner is me but the content is someone else's"**: a directory structure that comes with distributed data must not be treated automatically as a configuration source; the scope of implicit discovery must be tighten-able to "must be named explicitly".
- **Provide a precise exemption for the most common legitimate exception**, so users do not turn off the whole check for its sake.
- **Put the narrowest way to allow it in the refusal message**.

**When not to copy this**:

- For a server-side repository maintained by several users together, the ownership check is neither applicable nor sufficient; the service process should run under a dedicated account, and access control and auditing should define who can change what.
- In environments such as containers and continuous integration where "user numbers themselves are meaningless", ownership is not a good basis for trust; it is better to judge by origin (the image, whether the mount point is read-only, whether the pipeline created it itself).
- A ledger client should not automatically load from the working directory any configuration that can affect signing, connection targets, or the approval flow; such configuration should come only from user-level or administrator-distributed locations.

## Comparison with AOSA

- AOSA's Git chapter does not discuss repository discovery and local trust boundaries; the ownership check and the bare repository policy were both added after the book (an outside-the-book perspective).
- V2-006-082: AOSA regards the repository format as Git's "face". What this chapter adds is the other side of that face: a directory on disk that conforms to the format is by itself enough for Git to act on its configuration, so "is it mine" must be asked first.

## Related chapters

- [[git-inspired-architecture]]: repository discovery is the entry point of every command, and the trust boundary is established before reading the L4 configuration layer.
- [[config-system]]: what protected configuration is and which keys recognize only it.
- [[hooks]]: why configuration and hooks amount to executable code.
- [[path-and-input-security]]: the other boundary, untrusted paths coming from repository content.
- [[repository-layout]]: the on-disk shape of the repository directory, gitfile, and bare repository.
- [[worktrees-shared-repo]], [[submodules-composition]]: why the administrative directories of linked worktrees and submodules do not count as implicit bare repositories.
- [[evolution-and-deprecation]]: announcing a safer value as the future default.
- [[error-handling-conventions]]: how refusal messages are written.
