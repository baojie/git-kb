---
id: mailmap-identity-normalization
type: history
topic: VER
genes: [GIT-VER-006]
label: "mailmap: normalizing identities without changing history"
description: "The same person may have used several names and email addresses over years of history, and the author fields in commits are written into immutable objects. Git does not rewrite history; instead it maintains an 'identity appearing in commits -> canonical identity' mapping table, .mailmap: it is versioned with the repository (a bare repository reads the copy in HEAD), and another copy can be layered locally; matching is by email primarily, optionally with a name, case-insensitively; the mapping is applied only at display time, log enables it by default, %aN and %an give the canonical and original values respectively, and neither objects nor signatures are affected; the in-repository mapping file is opened without following symbolic links."
---
Ledger and audit systems have a recurring problem: the same entity appears under different identifiers at different times. An employee changes their name or email, a machine account is renamed, two account sets must be reconciled after a merger. The records themselves are immutable (see [[object-model]]), and rewriting them would change IDs and break signatures (see [[signatures-and-trust]]). Git's mailmap gives a clean approach: **keep the facts as they are, build a separate versioned mapping table, and merge multiple raw identities into one canonical identity only at the "display and statistics" layer**. This is the same kind of idea as "margin notes and read-layer replacement" in [[notes-and-replace]], but it targets only the identity field, and the matching rules are finer than generic replacement.

## The problem it solves

- The same author appears in history as several name-and-email combinations, and per-author statistics (`shortlog`, contributor lists) split them into several people.
- History cannot be rewritten: the author field participates in the commit hash, so rewriting means all descendant IDs change and signatures fail.
- The mapping itself changes, and also needs review and traceability: who determined that two identities are the same person, and when.
- Sometimes only the email needs correcting, sometimes only the name, sometimes only when both name and email match.
- Different viewers of history: some need the canonical identity, others (auditors) need the original record.

## Code map

- Order of mapping sources: the working tree's `.mailmap` (a bare repository reads the `HEAD:.mailmap` blob by default), the blob named by `mailmap.blob`, and the local file named by `mailmap.file` ([`git@03b4152:mailmap.c#L209-L235`](https://github.com/git/git/blob/03b4152/mailmap.c#L209-L235)); when reading the working tree's `.mailmap` inside a repository, symbolic links are not followed ([`git@03b4152:mailmap.c#L141-L167`](https://github.com/git/git/blob/03b4152/mailmap.c#L141-L167)).
- Syntax and parsing: each line is "canonical name <canonical email> original name <original email>", with the last two optional; `#` starts a comment ([`git@03b4152:mailmap.c#L98-L139`](https://github.com/git/git/blob/03b4152/mailmap.c#L98-L139), [`git@03b4152:Documentation/gitmailmap.adoc#L24-L56`](https://github.com/git/git/blob/03b4152/Documentation/gitmailmap.adoc#L24-L56)).
- Mapping table structure: keyed primarily by original email; entries with an original name go into a secondary table under that email ([`git@03b4152:mailmap.c#L58-L96`](https://github.com/git/git/blob/03b4152/mailmap.c#L58-L96)); comparison is case-insensitive ([`git@03b4152:mailmap.c#L53-L56`](https://github.com/git/git/blob/03b4152/mailmap.c#L53-L56)).
- Lookup: first by email; if the email has entries distinguished by name, then by name, and if no name match, fall back to the entry keyed only by email ([`git@03b4152:mailmap.c#L294-L331`](https://github.com/git/git/blob/03b4152/mailmap.c#L294-L331)).
- Application points: `log` enables mailmap by default and can be turned off with `log.mailmap` ([`git@03b4152:builtin/log.c#L137-L137`](https://github.com/git/git/blob/03b4152/builtin/log.c#L137-L137), [`git@03b4152:builtin/log.c#L513-L515`](https://github.com/git/git/blob/03b4152/builtin/log.c#L513-L515)); among format placeholders, uppercase `%aN`, `%aE`, `%aL` use the mapping, while lowercase `%an` and so on stay as they are ([`git@03b4152:pretty.c#L777-L812`](https://github.com/git/git/blob/03b4152/pretty.c#L777-L812)); `cat-file --use-mailmap` rewrites the author, committer, and tagger headers on output ([`git@03b4152:builtin/cat-file.c#L90-L99`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L90-L99)).

## Key design decisions

### 1. Facts untouched, mapping applied only at the display layer

**Approach**: mailmap never modifies objects. When authors need to be displayed or counted, the code calls `map_user` to replace the raw name and email with canonical values ([`git@03b4152:mailmap.c#L294-L331`](https://github.com/git/git/blob/03b4152/mailmap.c#L294-L331)). Even `cat-file --use-mailmap` only rewrites the header text on output; the content in the object database and the object ID are unchanged ([`git@03b4152:builtin/cat-file.c#L90-L99`](https://github.com/git/git/blob/03b4152/builtin/cat-file.c#L90-L99)).

**Why**: The commit's author field participates in the hash and is covered by the signature. Rewriting it is extremely costly and would destroy the "fact at the time" that the signature attests. Putting normalization on the read path keeps the raw record as evidence forever, and the canonical view can be recomputed at any time. This matches the principle of [[pattern-derived-indexes]]: what can be computed from the facts is not written back to the fact layer.

**Cost**: Every place that displays an identity must remember to apply the mapping, or it shows the raw value; if different tools use different mapping tables, they see different "canonical identities".

### 2. The mapping table is itself versioned with the repository

**Approach**: The main source of the mapping is the `.mailmap` file in the repository, committed, reviewed, and merged like an ordinary file; for a bare repository without a working tree, the `.mailmap` blob in the `HEAD` commit is read by default; in addition, `mailmap.blob` can name any blob, and `mailmap.file` can layer on a local file ([`git@03b4152:mailmap.c#L209-L235`](https://github.com/git/git/blob/03b4152/mailmap.c#L209-L235)).

**Why**: "These two identities are the same person" is a judgment that needs to be traceable. Putting the mapping table in the repository gives every modification a commit record: who added it, when, and why. A bare repository on the server reads the version in `HEAD`, so the contributor statistics shown by the hosting platform agree with the mapping the project itself reviewed. The local file lets an individual or organization add mappings they do not want to make public.

**Cost**: The mapping table is public repository content, and linking an old email to a new identity can itself leak personal information; when a private mapping is needed, only the local file can be used.

### 3. Email is the primary key; the name is an optional secondary condition

**Approach**: Each line can take four forms: only the canonical name and the original email (change the name by email); the canonical email and the original email (change only the email); the canonical name, canonical email, and original email; and all four (replace only when both name and email match) ([`git@03b4152:Documentation/gitmailmap.adoc#L24-L56`](https://github.com/git/git/blob/03b4152/Documentation/gitmailmap.adoc#L24-L56)). In the implementation, the original email is the primary key, and entries with an original name are stored in a secondary table under that email ([`git@03b4152:mailmap.c#L58-L96`](https://github.com/git/git/blob/03b4152/mailmap.c#L58-L96)). Lookup first goes by email, then subdivides by name when a secondary table exists, and falls back to the email-level entry when no name matches ([`git@03b4152:mailmap.c#L294-L331`](https://github.com/git/git/blob/03b4152/mailmap.c#L294-L331)). Comparison is case-insensitive ([`git@03b4152:mailmap.c#L53-L56`](https://github.com/git/git/blob/03b4152/mailmap.c#L53-L56)).

**Why**: Email is a more stable and more unique identifier than a name, so it is the most reliable primary key; but a shared email (for example a team-wide address, or machine defaults like `root@localhost`) may have several people, and then a name is needed as a secondary condition. The fallback mechanism ensures the secondary condition only subdivides and never deprives a record that could otherwise match of its mapping. Comparison is case-insensitive because inconsistent casing of emails and names in history is very common.

**Cost**: Case-insensitive matching may merge two genuinely different people (names that differ only in case); the four forms of the rule require the reader to understand them.

### 4. Canonical and raw views are both available

**Approach**: `log` enables mailmap by default, and it can be turned off with the config `log.mailmap=false` ([`git@03b4152:builtin/log.c#L137-L137`](https://github.com/git/git/blob/03b4152/builtin/log.c#L137-L137), [`git@03b4152:builtin/log.c#L513-L515`](https://github.com/git/git/blob/03b4152/builtin/log.c#L513-L515)). The format placeholders provide two sets: uppercase `%aN`, `%aE`, `%aL` go through the mapping, while lowercase `%an`, `%ae` stay as they are ([`git@03b4152:pretty.c#L777-L812`](https://github.com/git/git/blob/03b4152/pretty.c#L777-L812)).

**Why**: People who view history day to day want the canonical identity, while auditors need the raw record; both cannot be reduced to one. The default shows the canonical value because most readers' purpose is "who did this"; the way to get the raw value is always kept because the raw value is the signed fact.

**Cost**: The same command outputs different authors under different configurations; scripts that depend on the author field should explicitly use lowercase placeholders or disable the mapping.

### 5. When reading the in-repository mapping file, do not follow symbolic links

**Approach**: When reading the working tree's `.mailmap` in a repository, it is opened without following symbolic links ([`git@03b4152:mailmap.c#L141-L167`](https://github.com/git/git/blob/03b4152/mailmap.c#L141-L167), [`git@03b4152:mailmap.c#L222-L225`](https://github.com/git/git/blob/03b4152/mailmap.c#L222-L225)).

**Why**: `.mailmap` comes from repository content and is untrusted input. If it were a symbolic link to any file outside the repository, Git would read that file; and the mapping content appears in output, which amounts to leaking the content of an external file. Not following symbolic links confines the read to the repository's own files (the same principle is in [[path-and-input-security]]).

**Cost**: Users who genuinely want to manage the mapping table with a symbolic link need to switch to the `mailmap.file` config.

## Reusable conclusions

- **Do not rewrite records for identity changes; merge them at the display layer with a mapping table**, keeping the raw record as evidence.
- **Version and review the mapping table itself**, so every judgment of "these are the same entity" has a record; keep private mappings locally.
- **Use the most stable identifier as the primary key, an optional secondary identifier for subdivision, and fall back to the primary-key match when subdivision fails**.
- **Provide both the canonical view and the raw view**; give the canonical view to everyday readers by default, and use the raw view for auditing and scripts.
- **When a mapping file comes from untrusted content, read it without following symbolic links**.

**When not to copy this**:

- When identity merging in a ledger affects permissions or funds (for example, treating two accounts as the same entity), a display-layer mapping is not enough: it does not change any permission decision, and a formal entity relationship with approval should be established in the business layer.
- When the mapping relationship itself is private information (a person's old name or old email), do not put it in a public repository's mapping table.
- Case-insensitive matching will cause wrong merges in case-sensitive identifier systems (the usernames of some systems); use exact matching instead.

## Comparison with AOSA

- V2-006-057: AOSA explains that the commit object contains metadata such as the author. mailmap is precisely about how to correct afterwards these identity fields hard-coded into immutable objects.
- V2-006-084: AOSA stresses that design decisions are trade-offs. mailmap chooses "correct at display time" over "rewrite history"; the cost of the trade-off is that every display point must remember to apply the mapping.

## Related chapters

- [[git-inspired-architecture]]: identity normalization belongs to "derived views", corresponding to the pattern chapter [[pattern-derived-indexes]].
- [[notes-and-replace]]: two other ways to correct without rewriting history.
- [[signatures-and-trust]]: signatures cover the original author field.
- [[human-friendly-ids]]: the human-friendly name of an object ID, corresponding to the "person's identity" on this chapter.
- [[path-and-input-security]]: the principle for reading untrusted files.
- [[auditability-checklist]]: why auditing needs the original identity.
- [[ident-and-time-recording]]: how identity was originally written into the record.
