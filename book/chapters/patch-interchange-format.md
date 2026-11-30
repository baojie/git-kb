---
id: patch-interchange-format
type: sync
topic: DATA
genes: [GIT-DATA-005]
label: "Patches as an interchange format: making a change human-readable, mailable, and machine-replayable"
description: "Git's earliest way of collaborating was not push and pull but turning commits into individual emails. format-patch writes a commit as a block of text with author, date, message, and diff, its first line carrying a fixed magic timestamp that marks it as generated; it can note at the end which commit it is based on and which not-yet-merged patches it depends on. On the receiving side, mailinfo separates metadata, message, and diff from the mail and tolerates discussion text wrapped around them; am applies patches one by one, writes progress to disk so it can resume after interruption, and when a patch does not apply, reconstructs a \"fake ancestor\" from the content IDs recorded in the patch, degrading an exact application into a three-way merge; on abort it checks the current state before rolling back."
---
[[transport-protocol]] describes two repositories synchronizing objects directly. Git also has an older path, still used today by projects such as the Linux kernel: **write a change as text that a human can read, send it through any channel that can carry text (email, a web page, a ticket attachment), and have the other side replay it into commits**. The value of this path is not nostalgia: it separates "proposing a change" from "accepting a change" completely, with human review in between, and the transport medium does not need to understand the repository. Any system that needs "a change first submitted for review in readable form and booked only after approval" must answer the same set of questions: what information the textual form of a change must carry so that it can be replayed exactly on the other side; what to do if the text was altered in transit; and what to do when the other side's base is not exactly the same as mine.

## The problem it solves

- The proposer and the receiver share no repository access, only a channel that can carry text.
- A change must first be read and discussed by people; the textual form itself is the object of review.
- Besides the diff, the text must carry the author, the date, and the message; the replayed commit should keep the original author.
- An email may contain discussion, quotes, and a signature block besides the patch.
- The receiver's code is not exactly the same as when the proposer generated the patch, so the patch may not apply.
- A series has dozens of patches; when one fails midway, the rest must be handled and then work continues.
- Mail clients may change whitespace or wrap lines and damage the patch.

## Code map

- Generation: each patch's first line is "From commit-id fixed timestamp" ([`git@03b4152:log-tree.c#L508-L508`](https://github.com/git/git/blob/03b4152/log-tree.c#L508-L508)); after the trailing signature separator line, Git's version number appears by default ([`git@03b4152:builtin/log.c#L1227-L1227`](https://github.com/git/git/blob/03b4152/builtin/log.c#L1227-L1227)); the base information block: `base-commit:` and zero or more `prerequisite-patch-id:` lines ([`git@03b4152:builtin/log.c#L1894-L1913`](https://github.com/git/git/blob/03b4152/builtin/log.c#L1894-L1913)).
- Documentation: the format description, the purpose of the magic timestamp, the scissors line, and how to check whether a mail client damaged whitespace ([`git@03b4152:Documentation/git-format-patch.adoc#L472-L572`](https://github.com/git/git/blob/03b4152/Documentation/git-format-patch.adoc#L472-L572)); the meaning of the base information block ([`git@03b4152:Documentation/git-format-patch.adoc#L705-L745`](https://github.com/git/git/blob/03b4152/Documentation/git-format-patch.adoc#L705-L745)); which part of the mail supplies author, date, and title ([`git@03b4152:Documentation/git-am.adoc#L240-L268`](https://github.com/git/git/blob/03b4152/Documentation/git-am.adoc#L240-L268)).
- Parsing: header lines at the start of the mail body can override the mail headers ([`git@03b4152:mailinfo.c#L628-L638`](https://github.com/git/git/blob/03b4152/mailinfo.c#L628-L638)); recognition of the scissors line ([`git@03b4152:mailinfo.c#L695-L745`](https://github.com/git/git/blob/03b4152/mailinfo.c#L695-L745)).
- Application: split a mailbox into individual patches ([`git@03b4152:builtin/am.c#L965-L988`](https://github.com/git/git/blob/03b4152/builtin/am.c#L965-L988)); parse a single mail to obtain author, message, and diff ([`git@03b4152:builtin/am.c#L1207-L1326`](https://github.com/git/git/blob/03b4152/builtin/am.c#L1207-L1326)); apply the diff ([`git@03b4152:builtin/am.c#L1491-L1557`](https://github.com/git/git/blob/03b4152/builtin/am.c#L1491-L1557)); three-way fallback: reconstruct a fake ancestor, apply the patch, merge ([`git@03b4152:builtin/am.c#L1562-L1659`](https://github.com/git/git/blob/03b4152/builtin/am.c#L1562-L1659)).
- State and abort: the fields of the session state ([`git@03b4152:builtin/am.c#L110-L150`](https://github.com/git/git/blob/03b4152/builtin/am.c#L110-L150)); at the start it records the then-current HEAD as the safety credential for abort and writes it to `ORIG_HEAD` ([`git@03b4152:builtin/am.c#L1083-L1096`](https://github.com/git/git/blob/03b4152/builtin/am.c#L1083-L1096)); before aborting it checks whether HEAD is still where it was at the last failure ([`git@03b4152:builtin/am.c#L2155-L2180`](https://github.com/git/git/blob/03b4152/builtin/am.c#L2155-L2180)).

## Key design decisions

### 1. The textual form of a change is both the review draft for humans and the input for machines

**Approach**: A patch is an email in mailbox format: the sender is the author, the date is the author date, the subject is the commit title, the body is the commit message, and statistics and the diff follow. The receiver reconstructs from this: author and date come from the mail headers, the title comes from the subject with prefixes such as "[PATCH ...]" removed, and the message comes from the body up to where the diff begins ([`git@03b4152:Documentation/git-am.adoc#L240-L268`](https://github.com/git/git/blob/03b4152/Documentation/git-am.adoc#L240-L268), [`git@03b4152:builtin/am.c#L1207-L1326`](https://github.com/git/git/blob/03b4152/builtin/am.c#L1207-L1326)).

**Why**: What the reviewer reads and what is finally applied are the same text, with no rendering or conversion in between; the reviewer approves exactly what will enter the repository. By borrowing a container format that already exists and is supported everywhere (email), a patch can travel through any mail system and be read and archived by any mail client, and Git does not need to provide any infrastructure for it. Author information travels with the text, so the original author survives replay and the applier becomes only the committer (see [[ident-and-time-recording]]).

**Cost**: The text form suits only textual content; binary files need special encoding to fit into a patch. The replayed commit has the same content as the original but a different ID (committer and time changed), so the two sides cannot match by commit ID and must rely on a content fingerprint (see [[patch-id-change-identity]]).

### 2. Use a marker that cannot plausibly exist to declare "I am generated"

**Approach**: The first line of each patch looks like the "From " line that separates mails in a mailbox file, but its timestamp is a fixed value unrelated to real time ([`git@03b4152:log-tree.c#L508-L508`](https://github.com/git/git/blob/03b4152/log-tree.c#L508-L508)). The documentation explains that this fixed "magic" timestamp marks the file as output of format-patch rather than a real mailbox ([`git@03b4152:Documentation/git-format-patch.adoc#L472-L528`](https://github.com/git/git/blob/03b4152/Documentation/git-format-patch.adoc#L472-L528)). The same line also carries the original commit ID.

**Why**: A patch file is indistinguishable in format from a real mailbox, yet the tools that process them need to know their origin: is this file generated by a tool and safe to parse by convention, or was it saved by the user from a mail client and possibly full of impurities? A fixed value that cannot occur in reality is the cheapest type marker: no new file format, no break in compatibility with mailbox tools, and identifiable at a glance. The accompanying commit ID lets replay within the same repository (such as rebase) find the original commit directly.

**Cost**: This is a convention rather than a check; anyone can forge that line. It serves only to distinguish processing paths, and cannot be treated as proof of a trusted origin.

### 3. Write "what I am based on" into the patch

**Approach**: When generating a patch, a base information block can be attached: `base-commit:` followed by the full ID of a well-known commit; zero or more `prerequisite-patch-id:` lines, which are the content fingerprints, listed in application order, of patches that have not yet entered that base commit but must be applied first ([`git@03b4152:builtin/log.c#L1894-L1913`](https://github.com/git/git/blob/03b4152/builtin/log.c#L1894-L1913), [`git@03b4152:Documentation/git-format-patch.adoc#L705-L745`](https://github.com/git/git/blob/03b4152/Documentation/git-format-patch.adoc#L705-L745)). The documentation says it is for maintainers and third-party testers, so they know exactly what state this series applies on top of.

**Why**: A diff is relative: the same diff applied on a different base may fail to apply, and worse, may apply and produce a different result. Without stating the base, the receiver can only guess, and automated tests cannot reproduce the state the proposer saw. The base is expressed by a commit ID (the same in everyone's repository), and prerequisites are expressed by content fingerprints (those patches have no stable commit ID yet and differ for everyone): each identifier is used where it is stable.

**Cost**: This information block is optional and is not generated by default; prerequisites give only fingerprints, so the receiver still has to find them.

### 4. Be lenient when parsing: allow people to write around the patch

**Approach**: The receiver does not require the mail body to contain only the patch. If lines such as "From:", "Date:", or "Subject:" appear at the start of the body, they override the corresponding values in the mail headers ([`git@03b4152:mailinfo.c#L628-L638`](https://github.com/git/git/blob/03b4152/mailinfo.c#L628-L638), [`git@03b4152:Documentation/git-am.adoc#L240-L268`](https://github.com/git/git/blob/03b4152/Documentation/git-am.adoc#L240-L268)). When the corresponding option is enabled, everything in the body before a line made of a scissors symbol and dashes is discarded, and only the part after it is taken as the commit message; the recognition rule constrains the number and width of scissors and dashes to avoid false positives ([`git@03b4152:mailinfo.c#L695-L745`](https://github.com/git/git/blob/03b4152/mailinfo.c#L695-L745), [`git@03b4152:Documentation/git-format-patch.adoc#L472-L528`](https://github.com/git/git/blob/03b4152/Documentation/git-format-patch.adoc#L472-L528)). Text between the three dashes after the message and before the diff does not enter the commit message; it is reserved for "things said only to the reviewer, which should not enter history".

**Why**: Patches arise in conversation: a patch is attached in reply to a discussion mail, or someone else's patch is forwarded (in which case the mail's sender is not the author). If the format demanded that the patch be the entire content of the mail, all these natural uses would be impossible. Header lines in the body solve "the sender is not the author"; the scissors line solves "discussion comes first"; the area after the three dashes solves "there are things I want to say only to the reviewer". Each corresponds to a real communication need, and each is expressed with a marker visible in plain text, so humans and machines read the same structure.

**Cost**: If the commit message happens to contain a line resembling a separator marker, it will be mistaken for a boundary, a caveat the documentation specifically mentions; lenient parsing rules are numerous, and so are the edge cases.

### 5. Degrade when the patch does not apply: rebuild the base from the content IDs the patch carries, then do a three-way merge

**Approach**: The header of each file in a diff records the content IDs before and after the change. When a patch cannot be applied directly, and three-way fallback is allowed, `am` does three things: it uses those content IDs to find the original files the patch targets in the local object database and assembles a "fake ancestor" tree; it applies the patch on that tree to get "the other side's result"; then, with the fake ancestor as the base, it performs a three-way merge of the current state and the other side's result ([`git@03b4152:builtin/am.c#L1562-L1659`](https://github.com/git/git/blob/03b4152/builtin/am.c#L1562-L1659)). If the local repository lacks a required object, it reports that fallback is impossible; if the patch does not match the original file it itself records, it asks the user whether the patch was edited by hand. During the process it lists the files that took the fallback path, warning the user to pay extra attention.

**Why**: After a patch is generated, the receiver's code has often moved on. Exact application requires the context to match line by line and fails on the slightest difference; a three-way merge can distinguish "I changed something elsewhere" from "a real conflict", with a much higher success rate. A three-way merge needs a common base, and the patch itself does not carry the full base files, but it records the content IDs of the base files; content addressing makes "find exactly the same content locally by ID" possible (see [[pattern-content-addressed-store]]), as long as the receiver's object database has it. A source comment also explains why it does not matter if the fake ancestor differs greatly from the current state: the parts the patch does not touch are identical in the fake ancestor and in the other side's result, so they cancel out in the merge.

**Cost**: Fallback depends on the local repository happening to have the content the patch is based on; if the other side is based on a version you do not have, fallback is impossible. A three-way merge can "succeed" yet merge wrongly, which is why the affected files are listed for human review.

### 6. A series is one interruptible, abortable session

**Approach**: When application starts, `am` splits the mailbox into individual patch files and writes them, together with the current progress (which patch, of how many), the current patch's author information and message, and the various options, into a state directory ([`git@03b4152:builtin/am.c#L965-L988`](https://github.com/git/git/blob/03b4152/builtin/am.c#L965-L988), [`git@03b4152:builtin/am.c#L110-L150`](https://github.com/git/git/blob/03b4152/builtin/am.c#L110-L150)). When a patch fails it stops, and after the user resolves the problem it can continue, skip, or abort. At the start it records the then-current HEAD: one copy goes into `ORIG_HEAD`, one is stored in the state directory as the "abort safety credential" ([`git@03b4152:builtin/am.c#L1083-L1096`](https://github.com/git/git/blob/03b4152/builtin/am.c#L1083-L1096)). On abort it first compares the current HEAD with the credential: if they are the same, it rolls back to the position before the start; if they differ, the user has done something else since the failure, so it warns and does not roll back ([`git@03b4152:builtin/am.c#L2155-L2180`](https://github.com/git/git/blob/03b4152/builtin/am.c#L2155-L2180)).

**Why**: This is the same approach as [[resumable-operations-sequencer]], applied to patch application: the plan and progress go to disk, and after the process exits work can resume from the breakpoint. Checking the state before aborting matters especially: the user may have committed other work in the interval while dealing with the failure, and rolling back to "before the start" in the literal sense would wipe that work out too. Better to not roll back and explain why than to do something that may lose data.

**Cost**: No other application can start while the state directory exists; a state directory left behind by an abnormal interruption has to be handled explicitly by the user.

### 7. The transport channel is untrusted: provide a self-check rather than pretend it is reliable

**Approach**: The documentation has a section specifically about patches damaged by mail clients: many clients, when misconfigured, damage whitespace, the two common cases being turning an empty context line that should contain a single space into a completely empty line, and adding an extra space in front of a non-empty context line. The check it recommends is to mail the patch to yourself unchanged, save it, and try to apply it on a clean branch; it also lists, one by one, how common mail clients should be configured ([`git@03b4152:Documentation/git-format-patch.adoc#L529-L572`](https://github.com/git/git/blob/03b4152/Documentation/git-format-patch.adoc#L529-L572)).

**Why**: The first character of each line in a diff format (space, plus, minus) is part of the syntax, while mail systems are designed for human-written text and will wrap lines, strip trailing whitespace, and convert encodings on their own. Git cannot control the transport channel; what it can do is make damage surface early (fail to apply rather than fuzzy-match) and teach users how to self-check. Writing the known damage patterns into the documentation is an honest response to the reality that "the format must pass through an uncontrolled medium".

**Cost**: Correct use requires users to configure their tools properly; this is one of the main reasons this way of working has a high barrier to entry.

## Reusable conclusions

- **The artifact exchanged between proposal and acceptance should be the very text read during review**: what a human approves and what a machine applies are the same thing.
- **Borrow an existing container format that is supported everywhere** to carry changes, and declare "this is generated" with a marker that cannot plausibly occur.
- **The change text must carry the state it is based on**: use a globally consistent ID for the stable part and a content fingerprint for dependencies that are not yet stable.
- **Parsing must tolerate people writing around the machine content**, and leave a place for "words meant only for the reviewer" that does not enter history; boundaries use markers visible in the text.
- **When exact replay fails, degrade to a three-way merge**: record the IDs of the base content in the change, and let the receiver rebuild the base locally by ID; the degraded path must be clearly announced and submitted for human review.
- **Applying a batch of changes is an interruptible session**; check the state before aborting, and do not roll back automatically when the state has changed.
- **When a format must pass through an uncontrolled medium, make damage fail early and provide a self-check**.

**When not to copy this**:

- When both sides can synchronize directly and a platform carries the review, the friction of a textual patch round trip (configuring a mail client, applying by hand) is not worth it; a pull-request-style flow is easier.
- When the content is not text (binary files, structured database records), a line-based diff is neither readable nor reliable.
- It does not suit scenarios that require the replayed record to have the same identity as the original: patch replay always produces a new commit ID.

**For ledger systems**: "Submit a change first as readable text, then let the system replay it into the books after human approval" is the shape of many ledger processes (voucher approval, configuration change requests). Three things can be borrowed: the text the approver sees and the content finally booked must be the same one, and nothing may be generated after approval; the change request must state the state version it is based on, and booking must verify it, sending it back for re-approval rather than merging automatically if the state has changed; the booking progress of a batch of changes must go to disk, so a failure midway can be resumed or the whole batch abandoned. What cannot be borrowed is three-way fallback: a ledger change should be re-approved after the base changes, and nobody has approved the result of an automatic merge (see [[ledger-design-playbook]]).

## Comparison with AOSA

- V2-006-006: AOSA records that Git's earliest script existed so that a maintainer could stop midway through a series of patches, merge by hand, and then continue applying the rest. The "patch stream" is exactly this chapter's subject: in what format this series of patches travels, and how it is parsed and replayed.
- V2-006-080: AOSA mentions Git's toolbox-style design. The patch workflow is carried out by several small tools in relay: generating, splitting a mailbox, parsing a mail, applying a diff, each of which can be used on its own.

## Related chapters

- [[git-inspired-architecture]]: patch interchange is a path in the L5 synchronization layer that does not depend on the online protocol.
- [[transport-protocol]], [[bundles-offline-transport]]: online synchronization and offline distribution with history, as opposed to this chapter's "transmit only the text of the change".
- [[patch-id-change-identity]]: the commit ID changes after replay, and a content fingerprint identifies the same change; prerequisites are also expressed with it.
- [[resumable-operations-sequencer]]: multi-step operations that can be interrupted and resumed.
- [[merge-and-conflict-resolution]], [[dag-and-merge]]: the merge machinery used by three-way fallback.
- [[ident-and-time-recording]]: why author and committer are two people.
- [[trailers-structured-metadata]]: the sign-off lines and review markers at the end of a patch message.
- [[undo-safety-net]]: `ORIG_HEAD` and the state check before aborting.
