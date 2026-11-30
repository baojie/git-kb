---
id: trailers-structured-metadata
type: history
topic: VER
genes: [GIT-VER-004]
label: "trailer: structured metadata inside an immutable record"
description: "Git adds no structured fields to the commit; instead it agrees by convention that if the last paragraph of the commit message consists of 'key: value' lines, they are trailers. Recognition is heuristic: the title paragraph is never a trailer; scanning back from the end, the paragraph after the last blank line is a trailer block if all its lines are trailer-shaped, or if it contains a Git-generated trailer and trailers make up at least a quarter; when adding, the position and the 'when already present'/'when missing' policies are configurable, and values can be computed by external commands; a sign-off line is appended only when not already present, cherry-pick records its source as a trailer; log formats can extract trailers."
---
The header fields of a commit object in [[object-model]] are fixed: tree, parent, author, committer, and an optional signature. Many teams need more structured information: "who signed off on this change", "the associated ticket number", "who reviewed it", "where this commit was picked from". Adding a new header field amounts to changing the object format (see [[pattern-format-as-contract]]), which is extremely costly. Git's choice is to **agree on a structure inside free text**: if the last paragraph of the commit message consists of "key: value" lines, it is a trailer. This is a classic way to "stuff parseable metadata into an immutable record without changing the format", and it is instructive for any system where "the record body is free text but structured tags must ride along" (ledger remarks, approval records, log lines).

## The problem it solves

- Need to carry programmatically parseable metadata in every immutable record, without changing the record format.
- Metadata must coexist with the body; users writing a message neither will nor should be aware of the format's existence.
- Automation tools (sign-off, cherry-pick source recording) must be able to append metadata reliably, without duplication and without breaking the user's layout.
- The body may already contain lines of the form "something: something", and they must not be mistaken for metadata.

## Code map

- Recognition rule: `find_trailer_block_start` first skips the first paragraph (the title); then scans back from the end to find the paragraph after the last blank line and decides whether it is a trailer block: either all non-continuation lines are trailers, or it contains a Git-generated prefix and the number of trailer lines is at least one third of the number of non-trailer lines; an indented line is treated as a continuation of the previous trailer ([`git@03b4152:trailer.c#L890-L983`](https://github.com/git/git/blob/03b4152/trailer.c#L890-L983)).
- Git-generated prefixes: `Signed-off-by: ` and `(cherry picked from commit ` ([`git@03b4152:trailer.c#L72-L82`](https://github.com/git/git/blob/03b4152/trailer.c#L72-L82)); the separator defaults to a colon and is configurable (same code).
- Add strategy: the position can be the beginning, the end, before or after a trailer of the same name; when a trailer of the same name already exists, it can append, replace, do nothing, append only if different from its neighbor, or append only if different from all existing values; when missing, it can add or do nothing ([`git@03b4152:trailer.h#L10-L29`](https://github.com/git/git/blob/03b4152/trailer.h#L10-L29), [`git@03b4152:trailer.c#L276-L313`](https://github.com/git/git/blob/03b4152/trailer.c#L276-L313)); the default is to add at the end and append only if different from the neighbor ([`git@03b4152:trailer.c#L597-L600`](https://github.com/git/git/blob/03b4152/trailer.c#L597-L600)).
- Computed values: `trailer.<name>.command`/`cmd` runs a command to get the value, with `$ARG` standing for the user-supplied argument; the command runs under a cleaned repository environment ([`git@03b4152:trailer.c#L218-L251`](https://github.com/git/git/blob/03b4152/trailer.c#L218-L251)).
- Automatic append: the sign-off line first checks whether there is already a "well-formed trailer block" and whether it already contains the same sign-off, adding a blank line if needed before appending ([`git@03b4152:sequencer.c#L360-L395`](https://github.com/git/git/blob/03b4152/sequencer.c#L360-L395), [`git@03b4152:sequencer.c#L5807-L5865`](https://github.com/git/git/blob/03b4152/sequencer.c#L5807-L5865)); cherry-pick's `-x` records the source with `(cherry picked from commit <ID>)` ([`git@03b4152:sequencer.c#L2414-L2421`](https://github.com/git/git/blob/03b4152/sequencer.c#L2414-L2421)).
- Extraction: the log format `%(trailers)` and its options (output only trailers, filter by key, strip newlines from values, etc.) ([`git@03b4152:pretty.c#L1288-L1330`](https://github.com/git/git/blob/03b4152/pretty.c#L1288-L1330), [`git@03b4152:pretty.c#L1774-L1774`](https://github.com/git/git/blob/03b4152/pretty.c#L1774-L1774)).

## Key design decisions

### 1. Structure in convention, not in the format

**Approach**: The commit object format is unchanged; a trailer is just a piece of text at the end of the commit message, of the form `Signed-off-by: someone <email>`, `Reviewed-by: ...`, `Fixes: ...`. The parser finds this paragraph in the message and splits it into "key, separator, value" ([`git@03b4152:trailer.c#L890-L983`](https://github.com/git/git/blob/03b4152/trailer.c#L890-L983)).

**Why**: Changing the object format requires a long process of repository format extensions and all implementations catching up (see [[evolution-and-deprecation]]), whereas agreeing on a structure in text lets older Git versions still store, transfer, and display it, just without parsing it. Trailers are signed and hashed along with the commit (see [[signatures-and-trust]]), so they are as tamper-evident as the commit content. Key names are completely open, and teams can define any metadata.

**Cost**: Metadata and body share the same field, so parsing is necessarily heuristic (see decision 2); key names have no central registry, and different teams may give the same key different meanings.

### 2. Recognition is a conservative heuristic that favors what Git itself writes

**Approach**: The first paragraph is always the title and can never be a trailer. Scan from the last line upward until a blank line is met: if all non-continuation lines in this paragraph are of the form "key: value", it is a trailer block; otherwise, as long as it contains a Git-generated trailer (`Signed-off-by: `, `(cherry picked from commit `) or a key declared in the configuration, and the number of trailer lines is not less than one third of the number of non-trailer lines, it is also accepted as a trailer block; in all other cases it is not. A line starting with whitespace is treated as a continuation of the previous trailer ([`git@03b4152:trailer.c#L890-L983`](https://github.com/git/git/blob/03b4152/trailer.c#L890-L983), [`git@03b4152:trailer.c#L72-L82`](https://github.com/git/git/blob/03b4152/trailer.c#L72-L82)).

**Why**: The cost of a false positive is asymmetric: treating the body as a trailer would make tools insert a sign-off in the middle of the body or extract metadata incorrectly; failing to recognize a trailer at worst adds an extra blank line. So the default requires "the whole paragraph looks like trailers". But in real commit messages, a trailer paragraph often contains explanatory lines (for example `[note: resolved the conflict]`), and a fully strict rule would miss them frequently; with the strong signal "a line Git itself wrote", the rule relaxes to one quarter. This is "use one high-confidence marker to lower the requirements on the rest".

**Cost**: The rule is complex and unintuitive, and users find it hard to predict whether a piece of text will be treated as a trailer; if different tools implement different heuristics, they will give different parse results for the same commit.

### 3. When appending metadata, the policy is explicitly configurable

**Approach**: When adding a trailer, one can specify the position (beginning, end, before or after a trailer of the same name); when a trailer of the same name already exists, one can choose to always append, replace, do nothing, append only if different from the adjacent same-name trailer, or append only if different from all same-name trailers; when no same-name trailer exists, one can add or not ([`git@03b4152:trailer.h#L10-L29`](https://github.com/git/git/blob/03b4152/trailer.h#L10-L29), [`git@03b4152:trailer.c#L276-L313`](https://github.com/git/git/blob/03b4152/trailer.c#L276-L313)). The default is "add at the end, append only if different from the neighbor" ([`git@03b4152:trailer.c#L597-L600`](https://github.com/git/git/blob/03b4152/trailer.c#L597-L600)).

**Why**: The semantics of "the same key appears a second time" vary by key: `Signed-off-by` allows multiple different people to sign, but the same person signing twice in a row is meaningless; `Change-Id` can have only one, so it should be replaced or skipped. Making these semantics selectable strategies lets the same mechanism serve all keys. The default "add only if different from the neighbor" is the right answer for the most common case (a chain of sign-offs). This is the same class of problem as the notes combination function in [[notes-and-replace]] and the semantics of multi-valued keys in [[config-system]].

**Cost**: The policy is configured per key, scattered across repositories or user configs, so the same key may behave differently in different environments.

### 4. Values can be computed by an external command

**Approach**: `trailer.<name>.cmd` (or the older `command`) names a command that is run when adding this trailer, with its output used as the value; `$ARG` is replaced by the user-supplied argument (old form), while the new form passes the argument as a separate command-line argument. The command runs under a cleaned repository environment, receives no standard input, and on failure reports an error and uses an empty value ([`git@03b4152:trailer.c#L218-L251`](https://github.com/git/git/blob/03b4152/trailer.c#L218-L251)).

**Why**: Much metadata is not handwritten by the user but looked up elsewhere: the full identity of the currently logged-in user, the ticket number associated with the current branch, a randomly generated change ID. Having the value computed by a command lets the trailer mechanism connect to any external system without Git needing to know those systems exist (the same "external process extension" as [[credential-helpers]] and [[hooks]]). The new form no longer substitutes the argument into the command string but passes it as a separate argument (inferred: one purpose is to avoid the injection risk of splicing user arguments into a shell command).

**Cost**: Every trailer with a command starts a process; on command failure it silently uses an empty value, which may produce incomplete metadata.

### 5. Automation appends only when missing and preserves layout

**Approach**: `append_signoff` first checks whether the message already has a "well-formed trailer block" and whether the block already contains the same sign-off; it appends only when missing, and adds exactly enough newlines according to the trailing blank lines of the message to guarantee one blank line between the sign-off and the body ([`git@03b4152:sequencer.c#L360-L395`](https://github.com/git/git/blob/03b4152/sequencer.c#L360-L395), [`git@03b4152:sequencer.c#L5807-L5865`](https://github.com/git/git/blob/03b4152/sequencer.c#L5807-L5865)). When cherry-pick is given `-x`, it records the source commit with the line `(cherry picked from commit <ID>)`, likewise first checking whether a trailer block already exists to decide whether to add a blank line ([`git@03b4152:sequencer.c#L2414-L2421`](https://github.com/git/git/blob/03b4152/sequencer.c#L2414-L2421)). The log format `%(trailers)` can output only trailers, filter by key, and expand continuation lines, so downstream tools need not parse them themselves ([`git@03b4152:pretty.c#L1288-L1330`](https://github.com/git/git/blob/03b4152/pretty.c#L1288-L1330)).

**Why**: If automatically appended metadata is duplicated or messes up the user's layout, users will turn the feature off. Idempotence (don't add if present) and layout protection (exactly one blank line) let automation run safely every time. Providing a standard extraction format means downstream consumers (auditing, release-note generation) need not each reimplement the heuristic, so parse results stay consistent.

**Cost**: The source line recorded by cherry-pick points to an ID that no longer exists once the picked commit is later rewritten; it is only text, not a verifiable reference.

## Reusable conclusions

- **When you cannot change the record format, agree on a parseable paragraph in the free text** (the trailing "key: value" block), and old readers can still store and display it.
- **Keep the recognition rule conservative, and use strong signals the system itself writes** to lower the requirements on the rest; a false positive on the body costs far more than a miss.
- **Make the semantics of a key appearing multiple times configurable**: append, replace, skip, append only if different.
- **Metadata values can be computed by an external command**, with arguments passed as separate arguments rather than spliced into the shell.
- **Keep automatic metadata appends idempotent and layout-preserving**; provide a standard extraction interface so downstream consumers do not each parse on their own.

**When not to copy this**:

- When the metadata is a business-critical field (amount, account, approval conclusion), do not put it in heuristically parsed text; it should be a formal structured field of the record, or go in a separate, schema-bearing note (for example, notes in [[notes-and-replace]]).
- Metadata that needs to be modified afterwards is not suitable for the body of an immutable record: trailers are hashed along with the commit, and changing them rewrites history.
- When multiple tools write to the same field, if they cannot be guaranteed to use the same parsing rules, a structured-text convention will produce inconsistency; then a formal format and validation should be introduced.

## Comparison with AOSA

- V2-006-057: AOSA introduces the fixed structure of the commit object. Trailers are a way to extend metadata outside this fixed structure by convention.
- V2-006-006: AOSA describes Git's origin in managing email patch streams. Trailers such as `Signed-off-by` are exactly how email-patch collaboration recorded "who handled this patch" (this historical origin is a common account, and this dossier's source cannot prove it directly).

## Related chapters

- [[git-inspired-architecture]]: trailer is a way for the L5 contract layer to "extend without changing the format"; the corresponding pattern chapter is [[pattern-format-as-contract]].
- [[object-model]]: the fixed header of the commit object.
- [[signatures-and-trust]]: trailers are signed along with the commit.
- [[notes-and-replace]]: modifiable metadata should go in notes, not trailers.
- [[resumable-operations-sequencer]]: how cherry-pick and rebase append trailers.
- [[auditability-checklist]]: different ways of carrying audit information such as "who handled it".
- [[patch-interchange-format]]: the patch email format where sign-off lines live.
