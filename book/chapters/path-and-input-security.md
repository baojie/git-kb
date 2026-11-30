---
id: path-and-input-security
type: security
topic: SEC
genes: [GIT-DATA-002, GIT-SEC-001, GIT-SEC-004]
label: "Untrusted input: pathnames, protocols, and strings that \"look like options\""
description: "Cloning a repository means writing a tree someone else wrote onto your own disk; Git validates every path on the one road every entry takes into the index (staging area), rejecting `.` and `..`, `.git` in any case, and the `.git` aliases produced by NTFS short names, trailing spaces and dots, alternate data streams, and characters HFS ignores; checkout does not follow symbolic links in the path; transport protocols are allowed in three tiers (always, only when invoked directly by the user, never); and URLs or paths that come from data and start with `-` are rejected as option injection."
---

Distributed version control has an easily overlooked security fact: **`git clone` amounts to writing a directory tree that a stranger constructed onto your disk**, and `git submodule update` amounts to connecting to URLs and executing commands according to configuration written by a stranger. Repository content is untrusted input, yet much of Git's behavior is driven precisely by repository content: paths decide where files are written, and `.gitmodules` decides where submodules are fetched from. Git places its defenses in three places: **the one road every path must take to enter the index (staging area)**, which checks that no path escapes the working area or writes into the `.git` directory (including the various filesystem aliases); **when writing files**, it does not follow symbolic links in the path; and **when initiating network or subprocess calls**, it allows protocols by tier and rejects data that "looks like a command-line option."

## The problem it solves

- A malicious tree contains `.git/hooks/post-checkout`; after checkout it becomes a hook of your local repository, and the next operation executes it (for the hook trust boundary see [[hooks]]).
- Filesystems have their own "alias" rules: on Windows, `.git.`, `.git `, `git~1`, and `.git::$INDEX_ALLOCATION` may all point to `.git`; macOS's HFS+ ignores certain zero-width Unicode characters, so `.g‌it` is effectively `.git`. Comparing `.git` byte by byte is not enough.
- A tree contains a symbolic link `a` that points to `/etc`, plus a file `a/passwd`: if writing `a/passwd` follows the symbolic link, it writes outside the working area.
- A URL in `.gitmodules` is written as `--upload-pack=malicious command`; passed unchanged to `git clone`, it is parsed as an option.
- Some transport protocols can themselves execute arbitrary commands (for example `ext::`); a submodule URL should not be able to trigger them.

## Code map

- Path validation: `verify_path_internal` rejects DOS drive letters and overlong paths, checks each component for `.`, `..`, and `.git` in any case, checks the `.git` aliases under HFS and NTFS when the protections are enabled, and forbids double slashes ([`git@03b4152:read-cache.c#L1011-L1076`](https://github.com/git/git/blob/03b4152/read-cache.c#L1011-L1076)); the rules for dot-leading components live in `verify_dotfile`, whose comment states that ".GIT is forbidden regardless of whether case is ignored" ([`git@03b4152:read-cache.c#L959-L1009`](https://github.com/git/git/blob/03b4152/read-cache.c#L959-L1009)).
- The one road: every entry passes path validation when it is added to the index ([`git@03b4152:read-cache.c#L1312-L1315`](https://github.com/git/git/blob/03b4152/read-cache.c#L1312-L1315)); building a cache entry from a path also validates ([`git@03b4152:read-cache.c#L877-L880`](https://github.com/git/git/blob/03b4152/read-cache.c#L877-L880), [`git@03b4152:read-cache.c#L906-L909`](https://github.com/git/git/blob/03b4152/read-cache.c#L906-L909)).
- NTFS aliases: trailing spaces and dots, the 8.3 short name `git~1`, alternate data streams ([`git@03b4152:path.c#L1378-L1449`](https://github.com/git/git/blob/03b4152/path.c#L1378-L1449)).
- HFS aliases: a set of zero-width and direction-control characters that HFS+ ignores ([`git@03b4152:utf8.c#L698-L739`](https://github.com/git/git/blob/03b4152/utf8.c#L698-L739)).
- Defaults for the protection switches: NTFS protection is on by default on all platforms, and HFS protection is on by default in macOS builds ([`git@03b4152:environment.c#L62-L68`](https://github.com/git/git/blob/03b4152/environment.c#L62-L68), [`git@03b4152:environment.c#L120-L132`](https://github.com/git/git/blob/03b4152/environment.c#L120-L132), [`git@03b4152:config.mak.uname#L157-L157`](https://github.com/git/git/blob/03b4152/config.mak.uname#L157-L157)).
- Not following symbolic links: checkout checks that every level of the path is a real directory ([`git@03b4152:entry.c#L425-L440`](https://github.com/git/git/blob/03b4152/entry.c#L425-L440)), and checks the same before creating a directory ([`git@03b4152:entry.c#L19-L50`](https://github.com/git/git/blob/03b4152/entry.c#L19-L50)).
- Protocol tiers: the `GIT_ALLOW_PROTOCOL` allowlist takes precedence; otherwise `protocol.<name>.allow` is consulted, then `protocol.allow`; when neither is configured, http, https, git, and ssh are always allowed, `ext` is never allowed, and other protocols are allowed only when the user invokes them directly ([`git@03b4152:transport.c#L1092-L1184`](https://github.com/git/git/blob/03b4152/transport.c#L1092-L1184)).
- Option injection: `looks_like_command_line_option` is simply "starts with -" ([`git@03b4152:path.c#L1540-L1543`](https://github.com/git/git/blob/03b4152/path.c#L1540-L1543)); fsck checks submodule names, URLs, paths, and update settings in `.gitmodules` ([`git@03b4152:fsck.c#L1152-L1182`](https://github.com/git/git/blob/03b4152/fsck.c#L1152-L1182)); submodule names are forbidden `..` components ([`git@03b4152:submodule-config.c#L215-L238`](https://github.com/git/git/blob/03b4152/submodule-config.c#L215-L238)).

## Key design decisions

### 1. Validation sits on the single road "into the index"

**Approach**: `add_index_entry_with_check` calls `verify_path_internal` before adding any entry to the index, and rejects an invalid one with `invalid path` ([`git@03b4152:read-cache.c#L1312-L1315`](https://github.com/git/git/blob/03b4152/read-cache.c#L1312-L1315)); the functions that build a cache entry from a path carry the same check ([`git@03b4152:read-cache.c#L877-L880`](https://github.com/git/git/blob/03b4152/read-cache.c#L877-L880), [`git@03b4152:read-cache.c#L906-L909`](https://github.com/git/git/blob/03b4152/read-cache.c#L906-L909)). The paths of checkout, merge, `read-tree`, and `update-index` all pass through the index in the end.

**Why**: paths come from many sources (tree objects, patches, the command line, merge results), and validating separately at each source is easy to get wrong. The index is the single list of "what will be written to the working area next" (see [[index-and-worktree]]); putting a gate here covers every path that will land on disk. This is the same idea as hanging hooks on the ref transaction layer in [[hooks]]: put the check at the layer every write path must cross.

**Cost**: a tree object can still contain illegal paths; they simply cannot be written into the index. So fsck is also needed to check tree contents when receiving data (see decision 5 and the `receive.fsckObjects` mentioned for invariant 5 in [[git-inspired-architecture]]); otherwise a bad tree sits quietly in the object database and propagates elsewhere.

### 2. The ".git" test must cover every filesystem alias

**Approach**: for dot-leading components, `verify_dotfile` rejects `.`, `..`, and `.git` in any case combination; the comment states that `.GIT` is forbidden even without case folding, "because there really is no reason to allow it." For symbolic links it also forbids `.gitmodules` ([`git@03b4152:read-cache.c#L959-L1009`](https://github.com/git/git/blob/03b4152/read-cache.c#L959-L1009)). With NTFS protection on, `is_ntfs_dotgit` treats all three Windows legacy aliases as `.git`: trailing spaces and dots are stripped automatically; the 8.3 short name `git~1` points to `.git`; and alternate-data-stream syntax such as `.git::$INDEX_ALLOCATION` also points to `.git` ([`git@03b4152:path.c#L1378-L1449`](https://github.com/git/git/blob/03b4152/path.c#L1378-L1449)). With HFS protection on, a set of zero-width joiners, direction-control characters, and BOMs that HFS+ ignores is skipped before comparison ([`git@03b4152:utf8.c#L698-L739`](https://github.com/git/git/blob/03b4152/utf8.c#L698-L739)).

**Why**: the meaning of a path is decided by the filesystem that finally writes it, not by its bytes. A repository may be created on Linux and checked out on Windows or macOS, so validation must be done for "the strictest filesystem." NTFS protection is on by default on all platforms ([`git@03b4152:environment.c#L62-L68`](https://github.com/git/git/blob/03b4152/environment.c#L62-L68)), so even a server running on Linux can reject, at fsck time, a tree that would harm Windows clients. HFS protection is on by default only in macOS builds ([`git@03b4152:config.mak.uname#L157-L157`](https://github.com/git/git/blob/03b4152/config.mak.uname#L157-L157)).

**Cost**: this is a blacklist that must be extended continuously; every newly discovered filesystem alias needs another rule. Blacklist defenses are inherently at risk of missing something; the comment on `next_hfs_char` says outright that it is "far from complete, only enough to make is_hfs_dotgit work."

### 3. Writing files does not follow symbolic links in the path

**Approach**: during checkout, `check_path` works like `lstat` but first uses `has_dirs_only_path` to confirm that every level of the path prefix is a real directory and not a symbolic link ([`git@03b4152:entry.c#L425-L440`](https://github.com/git/git/blob/03b4152/entry.c#L425-L440)); creating leading directories does the same check, deleting an existing non-directory (possibly a symbolic link) before creating the directory ([`git@03b4152:entry.c#L19-L50`](https://github.com/git/git/blob/03b4152/entry.c#L19-L50)).

**Why**: a symbolic link is the most direct way to "point outside the working area." As long as writing a file never crosses a symbolic link, the combination `a -> /etc` plus `a/passwd` can only take effect inside the working area. The check uses a cache (the lstat cache in `symlinks.c`) to avoid repeating `lstat` on every directory level for every file.

**Cost**: the cache must be invalidated at the start of every checkout (`check_updates` calls `invalidate_lstat_cache` at the beginning, see [[index-and-worktree]]), or it will make wrong decisions based on stale information.

### 4. Transport protocols are allowed in three tiers, and dangerous protocols are off by default

**Approach**: `is_transport_allowed` first looks at the `GIT_ALLOW_PROTOCOL` environment variable; if it is set, only the protocols it lists are allowed. Otherwise it consults `protocol.<name>.allow`, then `protocol.allow`. When neither is configured, the built-in defaults apply: http, https, git, and ssh are "always allowed," `ext` is "never allowed," and other unknown protocols are "allowed only when the user invokes them directly," where "invoked directly by the user" is expressed by the `GIT_PROTOCOL_FROM_USER` environment variable, defaulting to yes ([`git@03b4152:transport.c#L1092-L1184`](https://github.com/git/git/blob/03b4152/transport.c#L1092-L1184)).

**Why**: the same URL has a completely different level of trust when the user types it on the command line and when `.gitmodules` in the repository specifies it. The three-tier policy combines two dimensions, "whether the protocol itself is safe" and "who is making the request": `ext::` can execute arbitrary commands, so by default nobody can use it; unknown protocols may be used by the user directly but must not be triggered indirectly by repository content. The `git submodule` script entry point sets `GIT_PROTOCOL_FROM_USER` to 0 and exports it right at the start, so all the clones and fetches it initiates are treated as "not invoked directly by the user" ([`git@03b4152:git-submodule.sh#L29-L30`](https://github.com/git/git/blob/03b4152/git-submodule.sh#L29-L30)).

**Cost**: "comes from the user" is passed between processes through an environment variable (see cross-process passing in [[config-system]]); any internal invocation that forgets to set it treats an indirect request as a user request.

### 5. A string from data that starts with "-" is treated as option injection

**Approach**: the test in `looks_like_command_line_option` is a single line: the string starts with `-` ([`git@03b4152:path.c#L1540-L1543`](https://github.com/git/git/blob/03b4152/path.c#L1540-L1543)). When fsck checks `.gitmodules`, a submodule name may not contain `..` components, the URL must pass the check, the path may not look like an option, and `update` may not be of the "execute arbitrary commands" kind ([`git@03b4152:fsck.c#L1152-L1182`](https://github.com/git/git/blob/03b4152/fsck.c#L1152-L1182), [`git@03b4152:submodule-config.c#L215-L238`](https://github.com/git/git/blob/03b4152/submodule-config.c#L215-L238)).

**Why**: Git invokes other programs through subprocesses in many places; if a string from repository data gets mixed into the arguments, a value starting with `-` is parsed as an option. The most reliable defense is to reject such values when the data enters the system, rather than hoping every call site uses a `--` separator correctly. Putting these checks into fsck means that once the server turns on object checking at receive time, a malicious `.gitmodules` cannot enter the repository at all.

**Cost**: the rule is crude (a legitimate name that really starts with `-` is also rejected), and it covers only the fields known to be passed to subprocesses.

## Reusable conclusions

- **Put validation at the layer every write path must cross** (for Git, "into the index"), instead of scattering it across input sources.
- **Validate paths for "the strictest target filesystem"**: case, trailing spaces and dots, short names, data streams, ignorable Unicode characters; cross-platform data should be validated on the server for the most fragile client platform too.
- **Do not cross symbolic links when writing files**, and cache that check, invalidating it per batch.
- **Allow external calls by "the risk of the protocol itself" × "who is making the request"**, with dangerous capabilities off by default.
- **Reject a string from data that is destined for a subprocess if it starts with "-"**; validate when the data enters the system, without relying on the care of each call site.

**When not to copy this**:

- Do not use a blacklist when an allowlist is possible: if a system can restrict legal paths to a small character set (for example only `[A-Za-z0-9._/-]`), that is far more reliable than enumerating dangerous aliases one by one; Git cannot do this because it must support arbitrary filenames.
- Do not treat "reject anything starting with -" as the only line of defense; when invoking a subprocess, still use an argument array rather than a shell string, and put `--` before the arguments.
- An internal system whose data is produced entirely by trusted parties and never crosses a trust boundary does not need to bear this complex path-alias checking.

**For ledger systems**: "put validation on the single road every entry must take" is a principle that can be copied directly: all entry paths (UI, API, bulk import, migration tools) should ultimately pass through the same validation point, or sooner or later one path will bypass the rules (see [[fast-import-interop]]). Strings from record content must not go directly into command lines, query statements, or file paths. Besides content, also check the two dimensions of source and volume (see [[repository-discovery-trust]], [[resource-limits-untrusted-input]]).

## Comparison with AOSA

- V2-006-061: AOSA treats the corruption resistance that SHA provides as one of Git's design goals. This chapter discusses a different class of risk: even content that is intact and from a trusted source is not enough, because the content itself may be malicious, so input validation is still needed.
- When AOSA was written, most of these protections against `.git` aliases, symbolic links, and submodule URLs did not yet exist; they accumulated gradually over more than a decade of security fixes (the introduction time of each would require Git's commit history; this dossier's source is a shallow clone with a single commit, so the history cannot be consulted, and no specific years are given here).

## Related chapters

- [[git-inspired-architecture]]: input validation belongs to the trust boundary of the L5 contract layer; the corresponding pattern chapter is [[pattern-format-as-contract]].
- [[hooks]]: why `.git/hooks` must not be writable by repository content.
- [[index-and-worktree]]: the index as the single list for writing the working area, and invalidation of the lstat cache before checkout.
- [[config-system]]: protected configuration and cross-process environment variables.
- [[signatures-and-trust]]: signatures address origin; this chapter addresses malice in the content itself.
- [[repository-discovery-trust]]: another boundary: repository configuration loaded automatically by the containing directory.
- [[resource-limits-untrusted-input]]: the third dimension of input: volume and resource ceilings.
