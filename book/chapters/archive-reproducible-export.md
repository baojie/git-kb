---
id: archive-reproducible-export
type: sync
topic: DATA
genes: [GIT-DATA-004]
label: "Export: turning one version into a reproducible artifact without history"
description: "What is released downstream is usually not the repository but a snapshot of one version. git archive writes a tree as tar or zip, and by design aims for \"the same version exports to the same bytes every time\": entry times come from the commit time rather than the current time, ownership is fixed, permission bits keep only executability and are normalized by a fixed mask, and the order is the order of the tree; export rules (which files to omit, which placeholders to expand) are declared in attributes that travel with the version, and the attributes are read from the version being exported itself; the source commit ID goes into the archive's global header so the artifact can be traced back to history; remote export by default allows only ref names, and the usable formats must be enabled separately."
---
A repository with history is for collaborators; end users, downstream packagers, auditors, and other systems usually receive **the export of one version**: a source tarball, a monthly report, a configuration snapshot, a release of a dataset. Export looks like nothing more than "packing the files", but it is a boundary between the system and the outside world, and several things deserve serious attention: whether exporting the same version twice yields byte-for-byte identical results (otherwise downstream cannot use a checksum to confirm it received the right thing); whether the export can be traced back to which version it came from; which contents belong only to development and should not appear in the export; and whether a remote export service becomes a side door that bypasses access control. Git's `archive` has a clear approach to each of these four.

## The problem it solves

- Downstream needs a snapshot without history and without depending on Git.
- The checksum of the same version exported today and exported next year should be identical; otherwise signatures, mirror comparison, and reproducible builds are impossible.
- Archive formats have fields for time, ownership, and permissions, while a Git tree holds only content, names, and a little mode information.
- Some files in a repository serve only development (test fixtures, continuous-integration configuration) and should not enter a release package.
- Exports often need version information embedded, but the source file must not hard-code it.
- Given a tarball, how do you know which commit it corresponds to?
- When the server offers export on demand, can the client specify an arbitrary object ID?

## Code map

- Time and source: when a commit (or a tag pointing to a commit) is given, the archive time is the commit time; otherwise it is the current time, and an option can override it; a remote request by default can use only ref names ([`git@03b4152:archive.c#L485-L552`](https://github.com/git/git/blob/03b4152/archive.c#L485-L552)).
- Normalization of tar headers: the time uses the value determined above, and owner and group are fixed to 0 and `root` ([`git@03b4152:archive-tar.c#L219-L238`](https://github.com/git/git/blob/03b4152/archive-tar.c#L219-L238)); permission bits: directories and executable files 777, regular files 666, then masked by `tar.umask`, whose default mask is 002 ([`git@03b4152:archive-tar.c#L26-L26`](https://github.com/git/git/blob/03b4152/archive-tar.c#L26-L26), [`git@03b4152:archive-tar.c#L267-L277`](https://github.com/git/git/blob/03b4152/archive-tar.c#L267-L277)).
- The source commit goes into the comment field of a global extended header ([`git@03b4152:archive-tar.c#L330-L358`](https://github.com/git/git/blob/03b4152/archive-tar.c#L330-L358)).
- Export attributes: entries with `export-ignore` are skipped, and files with `export-subst` get placeholder expansion ([`git@03b4152:archive.c#L131-L149`](https://github.com/git/git/blob/03b4152/archive.c#L131-L149), [`git@03b4152:archive.c#L151-L228`](https://github.com/git/git/blob/03b4152/archive.c#L151-L228)); expansion of `$Format:...$` ([`git@03b4152:archive.c#L52-L83`](https://github.com/git/git/blob/03b4152/archive.c#L52-L83)); attributes are read from the exported tree, not the working tree ([`git@03b4152:archive.c#L521-L545`](https://github.com/git/git/blob/03b4152/archive.c#L521-L545)); the documentation explains the rules and the limit on the number of expansions ([`git@03b4152:Documentation/gitattributes.adoc#L1232-L1253`](https://github.com/git/git/blob/03b4152/Documentation/gitattributes.adoc#L1232-L1253)).
- Formats: the archiver is a registry, each entry with a name, a write function, flags, and an optional external filter command ([`git@03b4152:archive.h#L40-L49`](https://github.com/git/git/blob/03b4152/archive.h#L40-L49)); configuration adds tar variants compressed by an external command and decides one by one whether each may be used remotely ([`git@03b4152:archive-tar.c#L375-L413`](https://github.com/git/git/blob/03b4152/archive-tar.c#L375-L413)); a remote request can use only formats marked "allow remote" ([`git@03b4152:archive.c#L703-L730`](https://github.com/git/git/blob/03b4152/archive.c#L703-L730)).
- Remote export server: it reads the parameters sent by the client line by line, with a limit on their number, then calls the same archive-writing function as local use and marks the result as remote ([`git@03b4152:builtin/upload-archive.c#L21-L58`](https://github.com/git/git/blob/03b4152/builtin/upload-archive.c#L21-L58)).

## Key design decisions

### 1. In an archive, every "environment-supplied" field is made a function of the version

**Approach**: Each tar entry has a modification time, an owner, a group, and permissions. When exporting a commit, the time is always that commit's commit time ([`git@03b4152:archive.c#L485-L552`](https://github.com/git/git/blob/03b4152/archive.c#L485-L552)); the owner and group numbers are fixed at 0 and the names at `root` ([`git@03b4152:archive-tar.c#L219-L238`](https://github.com/git/git/blob/03b4152/archive-tar.c#L219-L238)); permissions do not take any actual value from a filesystem but are derived from the type recorded in the tree: directories and executable files get all permissions, regular files get read and write, and everything is then masked uniformly by a mask that defaults to 002 and can be configured ([`git@03b4152:archive-tar.c#L26-L26`](https://github.com/git/git/blob/03b4152/archive-tar.c#L26-L26), [`git@03b4152:archive-tar.c#L267-L277`](https://github.com/git/git/blob/03b4152/archive-tar.c#L267-L277)). The order of entries is the order of traversal of the tree object.

**Why**: Archive formats were designed to back up filesystems and carry many fields unrelated to content. If those fields came from the machine doing the export (current time, current user, local permission mask), every export of the same version would have different bytes, and checksums would lose their meaning. Make them all a function of the version, and export becomes a pure function: the input is a commit, the output is a deterministic byte stream. This is the precondition for reproducible releases: anyone can independently re-export and compare byte for byte with the official tarball.

**Cost**: Times and ownership in the export reflect no real filesystem state; when a tree rather than a commit is given, there is no commit time available, so it falls back to the current time and the result is no longer reproducible; if compression is delegated to an external program, differences in its version still change the final bytes (see decision 5).

### 2. Write the source into the artifact

**Approach**: When exporting a commit, the tar archive begins with a global extended header whose comment field is the full ID of that commit ([`git@03b4152:archive-tar.c#L330-L358`](https://github.com/git/git/blob/03b4152/archive-tar.c#L330-L358)). Unpacking tools that do not understand this header ignore it (or unpack it as a small file named `pax_global_header`); tools that do understand it can read it out.

**Why**: Once an artifact leaves the repository, the version number in the filename is its only clue, and filenames can be changed. Embedding the content address of the source in the artifact itself establishes a verifiable link from the artifact back to history: whoever receives the tarball can read out the commit ID, find it in the repository, and re-export to compare. This field sits in an extension position reserved by the format and does not affect unpacking.

**Cost**: Only the tar format does this (zip uses the archive comment); an artifact that is repackaged loses this header.

### 3. Export rules travel with the version: what not to export, what to expand

**Approach**: Two attributes control export: files and directories with `export-ignore` do not enter the archive; files with `export-subst` have text of the form `$Format:placeholder$` expanded from the commit information before being written to the archive, for example replaced with the commit hash ([`git@03b4152:archive.c#L131-L228`](https://github.com/git/git/blob/03b4152/archive.c#L131-L228), [`git@03b4152:archive.c#L52-L83`](https://github.com/git/git/blob/03b4152/archive.c#L52-L83), [`git@03b4152:Documentation/gitattributes.adoc#L1232-L1253`](https://github.com/git/git/blob/03b4152/Documentation/gitattributes.adoc#L1232-L1253)). When reading attributes it does not, by default, look at the attribute files in the working tree but loads the tree to be exported into the index (staging area) and reads the attributes from there ([`git@03b4152:archive.c#L521-L545`](https://github.com/git/git/blob/03b4152/archive.c#L521-L545)).

**Why**: "Which files belong to a release" is project knowledge that changes with the version, so it should be versioned together with the content (see [[attributes-per-path-policy]]). Exporting an old version with that old version's own rules is the only way to guarantee that the same version exports to the same result no matter when, or from which checkout state, it is exported; if the working tree's current rules were read, version 1.0 exported today would be affected by the rules of the 3.0 era. Placeholder expansion resolves the contradiction "a release needs to know its own version, but the source file must not hard-code the version": the source file holds a placeholder, expansion happens only at export time, and the expanded result is determined entirely by the exported commit, so reproducibility is preserved.

**Cost**: Expansion happens only when a commit is given; a tree alone is not expanded. The documentation notes that, to avoid being used to consume resources, only one expensive placeholder (the kind that generates a description from the nearest tag) is expanded per archive. A wrong rule quietly leaves files out of the release package.

### 4. Remote export is an entry point that needs tightening

**Approach**: The server's archive service reads the parameters sent by the client (with a limit on their number), then calls the same archive function as local use, but with a "remote" flag ([`git@03b4152:builtin/upload-archive.c#L21-L58`](https://github.com/git/git/blob/03b4152/builtin/upload-archive.c#L21-L58)). In remote mode: the version to export must start with an existing ref name and cannot be an arbitrary object ID unless the server explicitly allows it ([`git@03b4152:archive.c#L485-L552`](https://github.com/git/git/blob/03b4152/archive.c#L485-L552)); only archive formats marked as allowed for remote use can be used ([`git@03b4152:archive.c#L703-L730`](https://github.com/git/git/blob/03b4152/archive.c#L703-L730)); and no extra files can be attached.

**Why**: Export on demand amounts to letting the client read the contents of the object database. If an arbitrary object ID were allowed, the client could obtain any object whose ID it happened to know, including content already removed from all branches but not yet collected, or content pointed to by hidden refs, bypassing the "you may ask only for what was advertised" restriction of the fetch protocol (see [[ref-namespaces-multitenancy]]). Requiring a start from a ref name limits what export can reach to history that is still publicly reachable. Formats are enabled separately because some formats need to run an external compression program on the server, and that is computation triggered by the client (see [[resource-limits-untrusted-input]]).

**Cost**: A user who legitimately wants an archive by commit ID is refused by default; starting from a ref name and descending with path syntax can still reach anything that ref can reach.

### 5. The format is a registry, and compression is delegated to a configurable external filter

**Approach**: Archivers are registered in a table, each entry including a name, a function that writes the archive, flag bits, and an optional filter command ([`git@03b4152:archive.h#L40-L49`](https://github.com/git/git/blob/03b4152/archive.h#L40-L49)). Compressed variants on top of tar are defined through configuration: give a name and an external command, the tar stream passes through that command to produce the final output; each variant can be set separately to allow or forbid remote use ([`git@03b4152:archive-tar.c#L375-L413`](https://github.com/git/git/blob/03b4152/archive-tar.c#L375-L413)).

**Why**: The "content and structure" of an archive and its "compression method" are two different things. The former requires determinism and is strictly controlled by Git itself; the latter is a generic byte-stream transformation, more flexibly delegated to a dedicated tool, and users can plug in any compression program without changing Git. Making the format a registry means adding a format is just one more registration.

**Cost**: Differences in the version, parameters, and implementation of the external compression program change the output bytes, which is the most common breaker of reproducible export: an uncompressed tar stream is deterministic, a compressed one may not be. When byte-for-byte stability is needed, compute the checksum over the uncompressed stream, or pin the version of the compression tool.

## Reusable conclusions

- **Export should be a pure function of the version**: every field in the format that comes from the environment (time, ownership, permissions, order) is made a function of the version or fixed to a constant.
- **Embed the content address of the source in the export**, in a position reserved by the format that does not affect the content.
- **Version the export rules together with the content**, and export a version using that version's own rules.
- **Use placeholders for version information that must appear in the export**, expand them only at export time, and let the version determine the expanded result.
- **Tighten the server entry point for export on demand**: start only from public names, not from arbitrary content addresses; enable usable formats separately.
- **Treat the determinism of content and the determinism of compression separately**: put the checksum at the layer whose determinism you control.

**When not to copy this**:

- When a ledger's exported report must include the "export time" and the "exporter", that information belongs in a receipt record outside the archive, not mixed into an export that should be reproducible.
- When downstream needs to verify history (not just a snapshot of one version), an export is not enough; provide a bundle or allow a clone (see [[bundles-offline-transport]]).
- When the export itself contains content that must stay confidential, "do not export certain paths" is not enough: the excluded files are still in history, and anyone with access to the repository can retrieve them.

## Comparison with AOSA

- AOSA's Git chapter does not discuss archive export (an outside-the-book perspective).
- V2-006-061: AOSA emphasizes the integrity that content addressing brings. Reproducible export extends that integrity beyond the repository: the export's checksum becomes a deterministic function of the version, and the header carries the version's content address.

## Related chapters

- [[git-inspired-architecture]]: export is an exit for consumers who do not use this system, beyond the L5 synchronization layer.
- [[attributes-per-path-policy]]: the attribute mechanism that `export-ignore` and `export-subst` rely on, and "read the rules of the version being operated on".
- [[tags-as-release-records]]: release records; release packages are usually exported from a tag.
- [[bundles-offline-transport]]: offline distribution with history, as opposed to this chapter's export without history.
- [[ident-and-time-recording]]: the commit time used as the archive time.
- [[ref-namespaces-multitenancy]]: why a peer must not be allowed to fetch content by arbitrary object ID.
- [[resource-limits-untrusted-input]]: computation and parameter counts that a peer can trigger.
- [[diagnostics-supportability]]: reusing the same archive implementation to generate a diagnostics package.
