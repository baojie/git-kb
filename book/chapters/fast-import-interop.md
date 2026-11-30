---
id: fast-import-interop
type: sync
topic: DATA
genes: [GIT-COMM-001, GIT-SEC-004]
label: "Moving history between systems: the fast-import / fast-export stream format"
description: "When migrating history from another version-control system (or another ledger) into Git, the hardest problems are \"how to cross-reference objects whose IDs do not exist yet\" and \"what to do when a tens-of-GB import fails midway\". fast-import's answer is a plain-text command stream: blob, commit, tag, reset and other commands arrive in order, and integer \"marks\" chosen by the frontend stand in for object IDs not yet computed; the marks table can be exported and re-imported for incremental migration; checkpoint writes the imported data and refs to disk; branches by default allow only fast-forwards; features that read or write files must be explicitly authorized; on error it writes a crash report with the most recent commands. fast-export emits the same stream in reverse, with a policy for signatures: commit signatures are stripped by default and signed tags abort by default."
---
Any long-lived system must sooner or later do two things: **migrate in from an old system** and **export its own history to others**. This is especially true of ledger systems, where a new system always has to import years of old transactions at launch. Migration has three hard parts: objects in the source system have no Git IDs, so the importer must create objects while referring to them; history may be tens of GB and the import may run for hours, so a failure midway cannot mean starting over; and the source system's semantics (branches, signatures, metadata) may not map one to one. Git uses a **text command stream independent of any source system** as the contract between the two ends: any "frontend" written in any language that can translate a source system into this stream lets `git fast-import` efficiently turn it into objects, packs, and refs; `git fast-export` writes Git history out as the same stream for other tools to consume or rewrite.

## The problem it solves

- During import, the trees and parent commits a commit refers to have not been created yet, their hash IDs do not exist yet, and the frontend cannot compute them.
- The frontend may be written in any language; the interface must be simple enough, yet express Git's full history structure.
- Very large imports need high throughput (no writing one loose file per object) and also need to save progress midway.
- Incremental migration: import part today, continue with new commits tomorrow, and the two imports must be able to recognize each other's objects.
- The import stream comes from an external program and is untrusted input; it should not be able to read or write arbitrary files by means of the import.
- On export, information such as signatures may not remain valid at the destination.

## Code map

- Command loop: `blob`, `commit`, `tag`, `reset`, `ls`, `cat-blob`, `get-mark`, `checkpoint`, `done`, `alias`, `progress`, `feature`, `option`; an unknown command aborts immediately ([`git@03b4152:builtin/fast-import.c#L4258-L4291`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L4258-L4291)); when the stream ends, a single cleanup closes the pack, updates branches and tags, and exports the marks table ([`git@03b4152:builtin/fast-import.c#L4299-L4306`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L4299-L4306)).
- Marks: the syntax is `mark :<integer>`, allocated by the frontend, with 0 reserved, and reusing the same number moves the mark ([`git@03b4152:Documentation/git-fast-import.adoc#L891-L910`](https://github.com/git/git/blob/03b4152/Documentation/git-fast-import.adoc#L891-L910)); in memory they are stored in a sparse tree with 1024-way fan-out ([`git@03b4152:builtin/fast-import.c#L83-L90`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L83-L90), [`git@03b4152:builtin/fast-import.c#L573-L595`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L573-L595)).
- Source-system IDs: `original-oid` records the object's name in the source system; fast-import itself ignores it and leaves it to stream filters ([`git@03b4152:Documentation/git-fast-import.adoc#L912-L923`](https://github.com/git/git/blob/03b4152/Documentation/git-fast-import.adoc#L912-L923)).
- Checkpoints: `checkpoint` closes the current pack, opens a new one, and writes out branches, tags, and marks; it also switches automatically when a pack reaches its limit, but an automatic switch does not update refs ([`git@03b4152:builtin/fast-import.c#L3648-L3663`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L3648-L3663), [`git@03b4152:Documentation/git-fast-import.adoc#L1087-L1110`](https://github.com/git/git/blob/03b4152/Documentation/git-fast-import.adoc#L1087-L1110)).
- Ref updates: a branch by default allows only fast-forwards; on a non-fast-forward it warns and skips, unless `--force` is given ([`git@03b4152:builtin/fast-import.c#L1659-L1722`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L1659-L1722)); tags are written at once in a single ref transaction ([`git@03b4152:builtin/fast-import.c#L1735-L1767`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L1735-L1767)).
- Security: features that read or write files, such as `import-marks`, `export-marks`, and rewriting submodules, must be accompanied on the command line by `--allow-unsafe-features` if they appear in the stream, or they are rejected ([`git@03b4152:builtin/fast-import.c#L3892-L3943`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L3892-L3943)); `--done` requires the stream to end with an explicit `done`, otherwise it is treated as a premature interruption ([`git@03b4152:builtin/fast-import.c#L4299-L4300`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L4299-L4300)).
- Crash report: the last 100 commands are kept ([`git@03b4152:builtin/fast-import.c#L252-L258`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L252-L258)); on error a report with internal state and command history is written at the top of the repository ([`git@03b4152:builtin/fast-import.c#L353-L438`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L353-L438), [`git@03b4152:Documentation/git-fast-import.adoc#L1360-L1372`](https://github.com/git/git/blob/03b4152/Documentation/git-fast-import.adoc#L1360-L1372)).
- Signature policy on export: signed tags abort by default, and commit signatures are stripped by default ([`git@03b4152:builtin/fast-export.c#L41-L42`](https://github.com/git/git/blob/03b4152/builtin/fast-export.c#L41-L42)).

## Key design decisions

### 1. A text command stream independent of the source system

**Approach**: fast-import reads one command per line from standard input: `blob` defines file content, `commit` defines a commit (author, message, parents, file changes), `tag` defines a tag, `reset` sets a branch position; there are also query commands (`ls`, `cat-blob`, `get-mark`) and control commands (`checkpoint`, `done`, `progress`, `feature`, `option`); an unknown command errors out and exits ([`git@03b4152:builtin/fast-import.c#L4258-L4291`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L4258-L4291)).

**Why**: The author of a migration tool knows the source system, not Git's internal format. A text stream separates "understanding the source system" from "efficiently writing a Git repository" completely: the former is the job of various frontends (writable in any language), the latter is implemented in one place, fast-import. The stream itself can also be read and rewritten by intermediate filter programs (rewriting authors, splitting repositories, removing sensitive files), and none of those tools needs to understand the object format. This is the same idea as "freeze the format, not the implementation" in [[pattern-format-as-contract]], except that here the format is the import interface.

**Cost**: The stream format itself becomes a contract that must stay compatible for a long time; expressiveness is limited by the command set, and information in the source system with no corresponding command can only be discarded or stuffed into the commit message.

### 2. Use frontend-chosen integer marks in place of IDs that do not exist yet

**Approach**: When creating a blob or a commit, the frontend may write `mark :<number>` and later refer to that object as `:<number>` without needing to know its hash ID. Numbers are allocated by the frontend, with 0 reserved; reusing the same number moves the mark to the new object ([`git@03b4152:Documentation/git-fast-import.adoc#L891-L910`](https://github.com/git/git/blob/03b4152/Documentation/git-fast-import.adoc#L891-L910)). fast-import keeps the "number to object" mapping in a 1024-way sparse tree in memory ([`git@03b4152:builtin/fast-import.c#L83-L90`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L83-L90), [`git@03b4152:builtin/fast-import.c#L573-L595`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L573-L595)). The marks table can be exported to a file at the end and read back on the next import ([`git@03b4152:builtin/fast-import.c#L4299-L4306`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L4299-L4306)). There is also the `original-oid` command, which records the object's name in the source system; fast-import ignores it itself and leaves it to stream filters to build mappings ([`git@03b4152:Documentation/git-fast-import.adoc#L912-L923`](https://github.com/git/git/blob/03b4152/Documentation/git-fast-import.adoc#L912-L923)).

**Why**: A content-addressed ID can be computed only after the content has been fully written, yet the frontend needs to refer to a parent commit and files while writing a commit. A temporary number is a "forward reference": give the name first, determine the identity later. Persisting the marks table lets incremental imports recognize each other: on the second import, the frontend can continue to refer to objects imported the first time. `original-oid` keeps the mapping "source-system ID to Git object" in the stream, which is exactly the information needed for post-migration checking and auditing (see [[auditability-checklist]]).

**Cost**: The uniqueness and consistency of mark numbers are entirely the frontend's responsibility; a frontend mistake (reusing a number) silently points a reference at the wrong object.

### 3. Checkpoint: stage-wise commits for a long import

**Approach**: The `checkpoint` command closes the current pack, starts a new pack, and writes out all branches, tags, and marks ([`git@03b4152:builtin/fast-import.c#L3648-L3663`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L3648-L3663)). The documentation explains: when a pack reaches its size limit fast-import switches packs automatically, but an automatic switch does not update refs; a checkpoint may take several minutes because it has to compute the checksum of the entire pack, generate the pack index, and update refs; the frontend can issue checkpoints periodically during an extremely long import, or when other Git processes need to access a branch ([`git@03b4152:Documentation/git-fast-import.adoc#L1087-L1110`](https://github.com/git/git/blob/03b4152/Documentation/git-fast-import.adoc#L1087-L1110)). A checkpoint can also be requested by signal ([`git@03b4152:builtin/fast-import.c#L468-L488`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L468-L488)).

**Why**: During the import all objects are written into one pack under construction and refs are not yet updated, so the outside world sees no result. A checkpoint turns "the part already imported" into a complete, visible, recoverable state: the pack has an index, refs point to the most recently imported commit, and the marks table is on disk. When an import fails midway, work can continue after the last checkpoint instead of starting over. An automatic pack switch does not update refs so that "refs become visible" happens only at the moment the frontend explicitly asks, guaranteeing that the outside world always sees a consistent state.

**Cost**: A checkpoint is expensive; doing it too often slows the import, so the frontend must decide the pace itself.

### 4. Import also obeys the rule "do not overwrite history"

**Approach**: When updating a branch, if the branch already exists, fast-import checks whether the new commit has the old commit as an ancestor; if it is not a fast-forward, it prints a "not updating ..." warning and skips that branch, unless `--force` is specified on the command line ([`git@03b4152:builtin/fast-import.c#L1659-L1722`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L1659-L1722)). Tags are written uniformly in a single ref transaction ([`git@03b4152:builtin/fast-import.c#L1735-L1767`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L1735-L1767)).

**Why**: The most common accident in incremental import is "the second import overwrote commits others made on the Git side after the first". Allowing only fast-forwards by default is the same principle as the compare-and-swap of ref updates in [[refs-and-index]]: existing history must not be lost without anyone knowing.

**Cost**: Situations where the source system genuinely rewrites history (for example a branch that was rewritten) require explicitly using `--force`.

### 5. The import stream is untrusted input: dangerous features need explicit authorization, and failures must leave evidence

**Approach**: The stream can use the `feature` command to enable features such as importing and exporting marks files or rewriting submodules; these features read and write local files, so when they appear in the stream they are permitted only if `--allow-unsafe-features` is on the command line, and are rejected otherwise ([`git@03b4152:builtin/fast-import.c#L3892-L3943`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L3892-L3943)). With `--done`, the stream must end with a `done` command; otherwise, even if the end of the file is reached normally, it is treated as "the stream was interrupted early" and errors out ([`git@03b4152:builtin/fast-import.c#L4299-L4300`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L4299-L4300)). fast-import remembers the last 100 commands ([`git@03b4152:builtin/fast-import.c#L252-L258`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L252-L258)); when it exits on error it writes a crash report at the top of the repository containing internal state and the recent command history (file contents and commit messages are excluded) ([`git@03b4152:builtin/fast-import.c#L353-L438`](https://github.com/git/git/blob/03b4152/builtin/fast-import.c#L353-L438), [`git@03b4152:Documentation/git-fast-import.adoc#L1360-L1372`](https://github.com/git/git/blob/03b4152/Documentation/git-fast-import.adoc#L1360-L1372)).

**Why**: An import stream is often generated by third-party tools, or even comes from the network. If the stream could freely say "export marks to some path", that would amount to letting fast-import write arbitrary files. Downgrading such capabilities from "the stream may request" to "the caller must authorize on the command line" puts the trust boundary on the caller rather than on the data (the same principle as [[path-and-input-security]]). An explicit end marker distinguishes "the stream ended normally" from "the upstream program crashed and truncated the stream"; the latter, if treated as success, would produce an incomplete repository that looks complete. The crash report lets a failed import of several hours be traced to exactly which command went wrong.

**Cost**: Scripts that use marks files for incremental import must remember to add the authorization parameter; the crash report is written into the repository directory and must be cleaned up by hand.

### 6. On export, information that cannot stay valid has an explicit default policy

**Approach**: fast-export aborts on signed tags by default and strips commit signatures by default ([`git@03b4152:builtin/fast-export.c#L41-L42`](https://github.com/git/git/blob/03b4152/builtin/fast-export.c#L41-L42)); the user can choose modes such as keep, warn, strip, or abort.

**Why**: An exported stream is often rewritten and then imported, and the rewritten object IDs change, so the original signatures are no longer valid (see [[signatures-and-trust]]). Why the two defaults differ is not explained in the source; a reasonable guess is that a signed tag usually carries the publisher's endorsement, where silent loss is a higher risk, while commit signatures are numerous and rewriting is common. Either way, the policy is explicit and the user can change it.

**Cost**: The default behavior differs by object type, so users need to understand the difference; stripping signatures means the exported history loses its proof of origin.

## Reusable conclusions

- **Make the migration interface a text command stream independent of the source system**: separate the frontend that understands the source system from the backend that writes the target system, and allow filters in between.
- **Use caller-allocated temporary numbers for forward references**, and persist the mappings "number to object" and "source-system ID to object" to support incremental migration and later checking.
- **A long import needs explicit checkpoints**: after each checkpoint, data, indexes, refs, and the mapping table are all in a consistently visible state.
- **Import must likewise not overwrite existing history**: fast-forward only by default, forced only with an explicit parameter.
- **The import stream is untrusted input**: features that touch the filesystem require caller authorization; require an explicit end marker; leave a crash report with the recent commands on failure.
- **On export, give information that "cannot stay valid" (signatures) an explicit default policy that differs by type**.

**When not to copy this**:

- When the data is small and migrated only once, a script that calls the target system's API directly is simpler, and there is no need to design an intermediate stream format.
- When the source system's semantics are far richer than the target's (for example multicurrency or approval states in a ledger), a single stream format loses a lot of information; keep a complete archive of the source data as well, and let the stream carry only what can be mapped.
- When two-way, continuous synchronization is needed rather than a one-time migration, an import stream plus a marks table handles conflicts poorly; use a dedicated bridging protocol (see [[remote-helpers]]).

## Comparison with AOSA

- V2-006-043: AOSA mentions that Git can communicate with other kinds of version-control repositories. fast-import is the most commonly used write end of such migration and bridging tools.
- V2-006-005: AOSA relates that when Git was born, Linux kernel code was split across two systems, BitKeeper and CVS. Moving an old system's history into a new one is a problem every version system faces, and fast-import's stream format is the general interface designed for it.

## Related chapters

- [[git-inspired-architecture]]: the migration interface belongs to the L5 contract layer; the corresponding pattern chapter is [[pattern-format-as-contract]].
- [[packfile-and-delta]]: fast-import writes packs directly rather than loose objects.
- [[refs-and-index]]: the fast-forward check and ref transactions.
- [[signatures-and-trust]]: why signatures stop being valid after a rewrite.
- [[path-and-input-security]]: principles for handling untrusted input.
- [[remote-helpers]]: a protocol for continuously bridging external systems.
- [[resource-limits-untrusted-input]]: the count limits needed when treating an import stream as untrusted input.
