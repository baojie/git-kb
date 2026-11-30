---
id: ident-and-time-recording
type: history
topic: VER
genes: [GIT-VER-007]
label: "Recording \"who, when\": two identities, time plus zone, and refusing to guess"
description: "Every commit records two people and two moments: author (who wrote the content, and when) and committer (who wrote this record, and when); when history is rewritten the former is kept and the latter updated; time is stored as epoch seconds plus the time-zone offset at that moment, which both sorts and restores local time; when writing a record, identity goes through strict mode, taking values level by level from environment variables, configuration and finally the system account, refusing and telling the user to configure when the auto-detected value is untrustworthy, and guessing can be forbidden outright; characters that would break the line format are stripped before writing; a timestamp is taken only once per process; and fsck checks the ident line character by character, including zero padding and overflowing times."
---
Every record in a ledger must answer "who, and when". It looks simple, but there are three places where it is easy to go wrong: collapsing "when the thing happened" and "when the record was written" into one field; storing time as local time without a time zone, or storing only UTC and losing "what time of day it was for the party involved"; and quietly filling in a missing identity with a guessed value. Git's commit object has clear practices on all three, and this chapter takes them apart. It must first be said what it **does not** provide: these identities and times are declared by the writer, with no verification; a trusted identity needs [[signatures-and-trust]], and a trusted time needs a mechanism outside the system (see the gap list in [[auditability-checklist]]). This chapter is about how to do "faithfully record the declaration" correctly.

## The problem it solves

- A change is written by A and applied to history by B; or years later it is rebased and cherry-picked elsewhere. "Who wrote it, and when" and "who put it into this history, and when" are two different things.
- Time must both compare across time zones and display "what time it was locally for the party involved".
- A freshly installed machine has no name and email configured; the system can assemble one from the login name and hostname, but it is often a meaningless value like `root@localhost`.
- The name and email come from user input and may contain characters that break the record format.
- When one operation produces several records, their times should be consistent.
- Other implementations and import tools may write malformed ident lines.

## Code map

- The commit object writes an `author` line and a `committer` line in that order, both obtained in strict mode by default ([`git@03b4152:commit.c#L1700-L1706`](https://github.com/git/git/blob/03b4152/commit.c#L1700-L1706)).
- Sources of the two identities: read the `GIT_AUTHOR_*` and `GIT_COMMITTER_*` environment variables separately, and record whether they were given explicitly ([`git@03b4152:ident.c#L565-L589`](https://github.com/git/git/blob/03b4152/ident.c#L565-L589)); the `user.name`, `author.name`, `committer.name` and other configuration items ([`git@03b4152:ident.c#L610-L675`](https://github.com/git/git/blob/03b4152/ident.c#L610-L675)).
- Formatting the ident line: take values level by level; in strict mode, error directly when automatic detection is forbidden, error when the detected result is untrustworthy, and error when the name is empty or consists only of invalid characters; before writing, strip leading and trailing invalid characters and remove newlines and angle brackets; the date is normalized after parsing ([`git@03b4152:ident.c#L456-L542`](https://github.com/git/git/blob/03b4152/ident.c#L456-L542)); the definition and cleanup of invalid characters ([`git@03b4152:ident.c#L203-L266`](https://github.com/git/git/blob/03b4152/ident.c#L203-L266)); the hint when identity is missing ([`git@03b4152:ident.c#L430-L454`](https://github.com/git/git/blob/03b4152/ident.c#L430-L454)).
- Time: the default timestamp is generated only once per process ([`git@03b4152:ident.c#L191-L201`](https://github.com/git/git/blob/03b4152/ident.c#L191-L201)); get the current time and compute the offset of local time from UTC ([`git@03b4152:date.c#L1057-L1069`](https://github.com/git/git/blob/03b4152/date.c#L1057-L1069)); write it as "epoch seconds, a space, a sign, and four digits of hours and minutes" ([`git@03b4152:date.c#L835-L844`](https://github.com/git/git/blob/03b4152/date.c#L835-L844)); a user-given date is parsed and rewritten in the same format ([`git@03b4152:date.c#L979-L987`](https://github.com/git/git/blob/03b4152/date.c#L979-L987)); the description of the internal format and the `@` prefix ([`git@03b4152:Documentation/date-formats.adoc#L1-L17`](https://github.com/git/git/blob/03b4152/Documentation/date-formats.adoc#L1-L17)).
- On rebase, optionally make the committer time equal the author time ([`git@03b4152:sequencer.c#L1145-L1151`](https://github.com/git/git/blob/03b4152/sequencer.c#L1145-L1151)).
- Validation: fsck checks the ident line character by character: name, email, space, date is digits with no leading zeros, no overflow, timezone is a sign plus four digits ([`git@03b4152:fsck.c#L877-L948`](https://github.com/git/git/blob/03b4152/fsck.c#L877-L948)).

## Key design decisions

### 1. Two people, two moments: where the content came from is separated from the writing of the record

**Approach**: Each commit has an `author` line and a `committer` line, each with a name, email, time and time zone ([`git@03b4152:commit.c#L1700-L1706`](https://github.com/git/git/blob/03b4152/commit.c#L1700-L1706)). The two have their own independent environment variables and configuration items ([`git@03b4152:ident.c#L565-L589`](https://github.com/git/git/blob/03b4152/ident.c#L565-L589), [`git@03b4152:ident.c#L610-L675`](https://github.com/git/git/blob/03b4152/ident.c#L610-L675)). Operations that rewrite history (rebase, cherry-pick, amend) keep the original author information, while the committer is the person and moment performing this operation; rebase has a separate option to make the committer time equal the author time ([`git@03b4152:sequencer.c#L1145-L1151`](https://github.com/git/git/blob/03b4152/sequencer.c#L1145-L1151)).

**Why**: In the workflow where patches travel by mail, the person who writes the patch and the person who puts it into the repository are already different; even for the same person, after a rebase "when this change was first written" and "when this commit object was generated" differ. Combining them into one field forces a choice that loses information: either rewriting history loses the original attribution, or it becomes impossible to know when and by whom the record was actually written. Once separated, attribution follows the content and responsibility follows the operation.

**Cost**: Two times coexisting brings ambiguity: "sort by time" by which one? Different commands default to different choices, so users must be explicit. Both times are only declared values and can be set arbitrarily.

### 2. Time is stored as "epoch seconds + the time-zone offset at that moment"

**Approach**: The timestamp is the number of seconds since the epoch, followed by the writer's time-zone offset at that moment, formatted as a sign plus four digits ([`git@03b4152:date.c#L835-L844`](https://github.com/git/git/blob/03b4152/date.c#L835-L844), [`git@03b4152:Documentation/date-formats.adoc#L1-L17`](https://github.com/git/git/blob/03b4152/Documentation/date-formats.adoc#L1-L17)). The offset is computed at write time from the difference between local time and UTC ([`git@03b4152:date.c#L1057-L1069`](https://github.com/git/git/blob/03b4152/date.c#L1057-L1069)). A date the user gives in another format is parsed first and then rewritten into this format for storage ([`git@03b4152:date.c#L979-L987`](https://github.com/git/git/blob/03b4152/date.c#L979-L987), [`git@03b4152:ident.c#L456-L542`](https://github.com/git/git/blob/03b4152/ident.c#L456-L542)).

**Why**: Epoch seconds are an absolute moment independent of time zone, so comparing order needs only comparing integers; the offset preserves the fact of "what time it was locally for the party involved", so display can choose the recorder's zone, the reader's zone, or UTC. Storing only local time cannot compare across time zones; storing only UTC loses information meaningful for auditing, such as "this was committed at three in the morning local time". The offset is stored rather than the zone name because time-zone rules get revised, whereas the offset at a particular moment is a fact that will not change. There is only one storage format, and every human-readable form is normalized at the entry point.

**Cost**: An offset is not a time zone, so `+0800` cannot be turned back into a specific region; precision is only to the second, so several commits within the same second cannot be ordered by time (order is given by parent pointers, see [[pattern-causal-history-dag]]).

### 3. Identity goes through strict mode when writing a record: fail rather than guess wrong

**Approach**: When formatting the ident line, values are taken in order: the value given by the caller, the corresponding environment variable, the configuration, and only last the automatic detection from the system account and hostname. The commit object uses strict mode: if `user.useConfigOnly` is set and the configuration does not provide a value, it errors directly without detection; if the detected result is judged untrustworthy, it errors and shows the detected value; if the name is empty or consists only of invalid characters, it errors ([`git@03b4152:ident.c#L456-L542`](https://github.com/git/git/blob/03b4152/ident.c#L456-L542)). On error it attaches an explanation telling the user which two commands to use to set the identity ([`git@03b4152:ident.c#L430-L454`](https://github.com/git/git/blob/03b4152/ident.c#L430-L454)). The code also records separately whether the author's and committer's identities were "given explicitly" ([`git@03b4152:ident.c#L565-L589`](https://github.com/git/git/blob/03b4152/ident.c#L565-L589)).

**Why**: Once an identity is written into an immutable record it cannot be changed (afterwards one can only patch things up at the display layer via [[mailmap-identity-normalization]]). A guessed `user@hostname.(none)` written into hundreds of commits costs far more than one clear error. So the path that "writes a permanent record" uses strict mode, while places that only display or write logs can be lenient. `useConfigOnly` is insurance for users with several identities: until one is explicitly configured for a repository, refuse to commit with any default value. Distinguishing "given explicitly" from "detected" lets upper layers warn the user when a detected value is used.

**Cost**: First use requires configuration before committing; automated environments (build machines, containers) often fail because of this and must set environment variables explicitly.

### 4. Clean characters that would break the format before writing

**Approach**: The format of the ident line is "name, space, email in angle brackets, space, time". When writing, leading and trailing whitespace, commas, semicolons, quotes, angle brackets and similar characters are removed from the name and email, and newlines and angle brackets appearing in the middle are removed ([`git@03b4152:ident.c#L203-L266`](https://github.com/git/git/blob/03b4152/ident.c#L203-L266), [`git@03b4152:ident.c#L456-L542`](https://github.com/git/git/blob/03b4152/ident.c#L456-L542)).

**Why**: Angle brackets and newlines are the delimiters of this line. If a newline were allowed in the name, extra header lines could be forged inside the commit object (for example another `committer` line); if angle brackets were allowed, a parser could not tell where the email begins. Cleaning uniformly in the single formatting function guarantees that a name from any source cannot break the structure of the record; this is the metadata counterpart of "validate on the mandatory path" in [[path-and-input-security]].

**Cost**: The cleaning is silent, so the final name the user sees may not be exactly what was typed; the cleaning targets only the delimiters of this line format, not general content validation.

### 5. "Now" is taken only once within a process

**Approach**: The default timestamp is generated the first time it is needed and then cached, and every later request in the same process returns the same value; when a refresh is needed, a reset function is called explicitly ([`git@03b4152:ident.c#L191-L201`](https://github.com/git/git/blob/03b4152/ident.c#L191-L201)).

**Why**: If the author time, committer time and reflog time within one operation each called the system clock, they could differ by milliseconds or even cross a second boundary, producing oddities like "the author time is later than the committer time" and making the result unreproducible. Fixing "the moment of this operation" to one value makes all records produced by the same operation self-consistent in time. Long-running operations that create several commits reset explicitly at each step to signal "this is a new step": rebase and the command that applies patches one by one both do this ([`git@03b4152:sequencer.c#L1668-L1668`](https://github.com/git/git/blob/03b4152/sequencer.c#L1668-L1668), [`git@03b4152:builtin/am.c#L1835-L1835`](https://github.com/git/git/blob/03b4152/builtin/am.c#L1835-L1835)).

**Cost**: If a reset is forgotten, a long-running process writes the same stale time into every record.

### 6. Be tolerant when reading, strict when validating

**Approach**: fsck checks the ident line character by character: the name must not be immediately preceded by an angle bracket, the email must be preceded by a space and must not contain angle brackets or newlines, the date must be preceded by a space, must start with a digit, must not be zero-padded, and must not overflow, and the time zone must be a sign plus four digits immediately followed by a newline; each kind of problem has its own message ID ([`git@03b4152:fsck.c#L877-L948`](https://github.com/git/git/blob/03b4152/fsck.c#L877-L948)). A source comment notes that standard-library number-parsing functions swallow whitespace and even newlines, so this code scans by hand to avoid crossing the end of the line.

**Why**: Various tools throughout history have written malformed ident lines, so the read path must tolerate them as much as possible, or old repositories cannot be opened; but new data entering the repository can be held back by validation (see the receiving-side object checks in [[path-and-input-security]]). Giving each kind of malformed input its own ID lets a host decide which to reject and which only to warn about, tightening gradually. Zero padding is listed separately because it would give the same moment several spellings, and the same content would then yield different object IDs.

**Cost**: Validation is not enabled on all paths by default; tolerant reading means malformed data may persist in history for a long time.

## Reusable conclusions

- **Split "where the thing came from" and "the writing of the record" into two sets of fields**: each with its own party and time; on rewrite, migration or replay the former is kept and the latter updated.
- **Store time as an absolute moment plus the offset at that moment**: the absolute moment for comparison, the offset to restore local time; there is only one storage format, and other spellings are normalized at the entry point.
- **On the path that writes a permanent record, fail when identity is missing or suspicious**, and tell the user how to configure it; provide a switch to "forbid guessing".
- **Clean delimiters before writing metadata**, to prevent forged fields.
- **Take "now" only once per operation**, and refresh explicitly for multi-step operations.
- **Be tolerant when reading, strict on admission**, with each kind of malformed input having its own ID so it can be tightened gradually; the canonical representation must be unique.

**When not to copy this**:

- When a ledger needs a trusted time, it cannot use the time declared by the writer; the receiving side or a trusted timestamp service should record it separately, alongside the declared time (see [[auditability-checklist]]).
- Systems with unified identity authentication (enterprise single sign-on, service accounts) should record the authenticated subject identifier directly, and not let clients freely fill in name and email.
- Scenarios needing sub-second ordering or high-frequency events are not served by a second-granularity timestamp; use a higher-precision time plus a logical sequence number.
- When business calculations need specific time-zone rules (for example settling by business day), an offset is not enough, and the time-zone identifier must be stored separately.

## Comparison with AOSA

- V2-006-057: AOSA says the commit object contains metadata such as author, committer and time. This chapter explains why there are two sets, and the rules that time and identity follow when written.
- V2-006-034: AOSA describes the distinction between local commits and sharing. Committer information records exactly "who wrote this record locally"; it does not represent the pusher, who is identified by push certificates (see [[signatures-and-trust]]).

## Related chapters

- [[git-inspired-architecture]]: identity and time are the fixed metadata of every record in the L1 history layer.
- [[object-model]]: the overall format of the commit object.
- [[mailmap-identity-normalization]]: how to merge identities at the display layer after they are written wrong.
- [[signatures-and-trust]]: how a declared identity gains verifiability.
- [[auditability-checklist]]: the trusted time and provenance that Git does not provide.
- [[resumable-operations-sequencer]]: how author information is preserved during rebase and cherry-pick.
- [[path-and-input-security]]: input cleaning on the mandatory path and receiving-side validation.
- [[trailers-structured-metadata]]: where more roles beyond the two identities (reviewers, co-authors) are stored.
