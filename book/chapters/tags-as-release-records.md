---
id: tags-as-release-records
type: history
topic: VER
genes: [GIT-VER-008]
label: "Tags: giving a moment a name that no longer moves"
description: "A branch is a pointer that moves; a tag is a name that should not move. Git turns 'what was released' into a separate object: an annotated tag object records the tagged object, its type, the tag name, the tagger and time, a message, and an optional signature, and is itself immutable; at the ref level, tags and branches use different update rules, and an existing tag is by default not overwritten when created, fetched, or pushed; the documentation states outright that changing a published tag is a security problem, and the right move is to use a different name; fetch automatically brings back only tags that point into history I already have; describe by default accepts only annotated tags. A lightweight tag is merely a pointer, used as a private bookmark."
---
Every system with history needs a way to "pin down a moment": a software release version, a ledger's month-end closing point, a configuration rollout batch, a model's evaluation baseline. Its difference from "current state" is that **once published it should never change again**: others will write this name into documents, contracts, dependency lists, and assume it always points to the same content. In Git, branches and tags are both refs, mechanically almost identical; the difference lies entirely in the rules: branches are expected to move, tags are expected not to. This chapter looks at how Git uses a dedicated object to record "who set what as a version, and when", and what rules at the three stages of creation, fetch, and push preserve "the name no longer moves". Signature details are in [[signatures-and-trust]]; generating a readable version number from a tag is in [[human-friendly-ids]]. This chapter discusses only the design of tags themselves.

## The problem it solves

- Need a stable, human-readable name pointing to a point in history.
- "This is version 1.0" is not just a pointer; it should also record who made this determination, when, and with what explanation, and it can be signed.
- Once a name is published, it must not point to different content without others knowing.
- What if you tagged wrongly?
- When fetching history from someone else, which tags should come along, and which are that person's private markers?
- Temporary, private markers should be distinguishable from formal release records.

## Code map

- Format of a tag object: in order, the ID of the tagged object, its type, the tag name, the tagger and time, followed by the message; the tagged object can be of any type, including another tag ([`git@03b4152:tag.c#L130-L204`](https://github.com/git/git/blob/03b4152/tag.c#L130-L204)); on creation these lines are written, and the tagger is obtained in strict mode; when the tagged object is itself a tag, a hint is shown ([`git@03b4152:builtin/tag.c#L291-L322`](https://github.com/git/git/blob/03b4152/builtin/tag.c#L291-L322)).
- Dereference: walk down through tags layer by layer to the final non-tag object ([`git@03b4152:tag.c#L76-L95`](https://github.com/git/git/blob/03b4152/tag.c#L76-L95)).
- Rule at creation: if a tag of the same name already exists, refuse unless forced ([`git@03b4152:builtin/tag.c#L660-L667`](https://github.com/git/git/blob/03b4152/builtin/tag.c#L660-L667)).
- Rule at fetch: when a local tag differs from the remote, refuse without force and report "would clobber existing tag" ([`git@03b4152:builtin/fetch.c#L999-L1025`](https://github.com/git/git/blob/03b4152/builtin/fetch.c#L999-L1025)); auto-follow: pick only tags not yet present locally whose pointed-to object already exists locally or will be obtained by this fetch ([`git@03b4152:builtin/fetch.c#L344-L453`](https://github.com/git/git/blob/03b4152/builtin/fetch.c#L344-L453)).
- Rule at push: if the target is under the tag namespace and already exists, refuse as "already exists" ([`git@03b4152:remote.c#L1752-L1761`](https://github.com/git/git/blob/03b4152/remote.c#L1752-L1761), see [[push-concurrency-control]] for details).
- Documentation: why changing a published tag is a security problem and what to do instead; the rationale for auto-follow ([`git@03b4152:Documentation/git-tag.adoc#L266-L391`](https://github.com/git/git/blob/03b4152/Documentation/git-tag.adoc#L266-L391)).
- describe uses only annotated tags by default; lightweight tags are used only when explicitly requested ([`git@03b4152:builtin/describe.c#L210-L229`](https://github.com/git/git/blob/03b4152/builtin/describe.c#L210-L229)).
- Validation: fsck checks the format of tag objects line by line ([`git@03b4152:fsck.c#L1021-L1131`](https://github.com/git/git/blob/03b4152/fsck.c#L1021-L1131)).

## Key design decisions

### 1. A release record is a separate immutable object

**Approach**: An annotated tag is the fourth kind of object in the object database. Its content is, in order: the ID of the tagged object, the type of the tagged object, the tag name, the tagger's identity and time, a message, and optionally a signature at the end ([`git@03b4152:tag.c#L130-L204`](https://github.com/git/git/blob/03b4152/tag.c#L130-L204), [`git@03b4152:builtin/tag.c#L291-L322`](https://github.com/git/git/blob/03b4152/builtin/tag.c#L291-L322)). Like other objects, its ID is determined by its content, and it is immutable. The ref `refs/tags/<name>` points to this tag object, not directly to a commit.

**Why**: "Setting this commit as 1.0" is a fact independent of the commit itself: it has its own author (the release manager, not necessarily the commit's author), its own time, its own message, and it needs its own signature. If it were expressed with only a pointer, there would be nowhere to put this information; if it were stuffed into the commit, the commit author would have to foresee at write time that it would become a release. Made a separate object, the same commit can be tagged multiple times, by different people, for different purposes, each a complete, verifiable record. The tag name is written inside the object, so the signature covers the name: no one can take a signature made for "beta" and reuse it to pass as "final".

**Cost**: One more layer of indirection: places that use tags must first dereference to get the commit ([`git@03b4152:tag.c#L76-L95`](https://github.com/git/git/blob/03b4152/tag.c#L76-L95)); the tag name inside the object can differ from the ref name, and this needs validation.

### 2. Also keep the lightweight tag that is only a pointer

**Approach**: A lightweight tag creates no tag object; the ref points directly to the commit. When generating a readable version number, only annotated tags are considered by default; lightweight tags are remembered but used only when the user explicitly asks, or to give a hint in an error message ([`git@03b4152:builtin/describe.c#L210-L229`](https://github.com/git/git/blob/03b4152/builtin/describe.c#L210-L229)).

**Why**: Not every marker is a release. A developer who wants to bookmark "the commit that still ran yesterday" does not need an author, a message, and a signature. The two forms coexist and are treated differently in tool defaults: a formal version number is derived only from formal release records, so a private bookmark never appears in a version string by accident. This distinction rests on the structural fact "is that object there", not on a naming convention.

**Cost**: The two kinds of tags look the same at the ref level, so users easily confuse them; pushing a lightweight tag as a release lacks provenance information.

### 3. The name does not move by default, and all three stages refuse

**Approach**: At creation, if a tag of the same name exists, error out unless explicitly forced ([`git@03b4152:builtin/tag.c#L660-L667`](https://github.com/git/git/blob/03b4152/builtin/tag.c#L660-L667)). At fetch, if a remote tag and an existing local tag of the same name point to different objects, refuse to update by default and show "would clobber existing tag" ([`git@03b4152:builtin/fetch.c#L999-L1025`](https://github.com/git/git/blob/03b4152/builtin/fetch.c#L999-L1025)). At push, if the target is in the tag namespace and already exists, refuse as "already exists" without checking fast-forward ([`git@03b4152:remote.c#L1752-L1761`](https://github.com/git/git/blob/03b4152/remote.c#L1752-L1761)).

**Why**: Tags and branches are both refs in storage; the difference is entirely in the update rules: branches allow fast-forward, tags do not even allow fast-forward. Only by refusing consistently in all three places can "the name does not move" be a property of the system rather than a habit of one command. The rule applies by namespace (the `refs/tags/` prefix), not by object type, so lightweight tags are protected too.

**Cost**: All three places keep a force option, so the rule is a "default" rather than a "guarantee"; true immovability requires a server-side policy (see the server-side bottom line in [[push-concurrency-control]]).

### 4. Tagged wrongly: use a new name instead of silently changing it

**Approach**: The documentation devotes a section to re-tagging. If the tag has not been published, simply force-replace it. If it has been published, the documentation gives two choices and clearly recommends the first: admit the mistake and use a different name (for example, appending ".1"). The reason is that others have already seen the old name, and reusing the same name would make "the same version" in two people's hands actually different. The documentation stresses that Git will not, and should not, change a tag behind the user's back, and calls it a major security issue: people must be able to trust tag names. If one insists on reusing the old name, one must make a public announcement and tell others how to delete the old tag, fetch the new one, and verify which one they got ([`git@03b4152:Documentation/git-tag.adoc#L266-L328`](https://github.com/git/git/blob/03b4152/Documentation/git-tag.adoc#L266-L328)).

**Why**: The value of a name lies in everyone understanding it the same way. A silent correction looks convenient but actually creates the worst situation: some people hold the old content, some hold the new, all believe they are right, and no signal indicates the discrepancy. A new name makes the error visible: the old name still points to what it always pointed to, and the new name clearly says "this is the corrected one". This is the same principle as "do not alter a wrong entry in a ledger; correct it with a reversing entry" (see [[notes-and-replace]]). The documentation's line "Does this seem a bit complicated? It should be" says a lot about the attitude: correcting a published record should not be easy.

**Cost**: The version sequence is left with a "void" name; the release process needs to reserve numbering rules for this.

### 5. Fetch brings back only tags that "land on history I already have"

**Approach**: A default fetch does not retrieve all remote tags; it auto-follows: among the tags advertised by the remote, it picks those not yet local whose pointed-to object is already local or will be obtained by this fetch ([`git@03b4152:builtin/fetch.c#L344-L453`](https://github.com/git/git/blob/03b4152/builtin/fetch.c#L344-L453)). The documentation explains the reason: when continuously tracking someone's repository, you usually want their tags; but when merely merging a branch from someone once, you generally do not want their tags, which may just be their private anchors ([`git@03b4152:Documentation/git-tag.adoc#L329-L391`](https://github.com/git/git/blob/03b4152/Documentation/git-tag.adoc#L329-L391)).

**Why**: The tag namespace is globally shared, unlike remote-tracking branches, which are stored separately by source. If every fetch pulled over all of the other side's tags, same-named tags from different sources would conflict, and private markers would spread everywhere. "Points into history I already have" is a relevance test that needs no configuration: release records related to the history I obtained come along, unrelated ones do not. The documentation also notes that this does not mean tags can only flow top-down; it is just that usage determines who cares about whose tags.

**Cost**: The tag namespace is not isolated by source, so of two same-named tags from two sources only one can be kept; the auto-follow rule is unintuitive, and users sometimes wonder why a certain tag did not appear.

### 6. The tagged object can be anything, but warn about nesting

**Approach**: A tag object records the type of the tagged object, which can be a commit, a tree, file content, or another tag ([`git@03b4152:tag.c#L130-L204`](https://github.com/git/git/blob/03b4152/tag.c#L130-L204)). Dereferencing walks along the tag chain to a non-tag object ([`git@03b4152:tag.c#L76-L95`](https://github.com/git/git/blob/03b4152/tag.c#L76-L95)). When creating a tag, if the tagged object is itself a tag, Git prints a hint saying this is a nested tag and gives the syntax for tagging the final object ([`git@03b4152:builtin/tag.c#L291-L322`](https://github.com/git/git/blob/03b4152/builtin/tag.c#L291-L322)).

**Why**: Allowing any object to be tagged makes a tag a general "named, signed statement": one can tag a public-key file or a particular directory tree. Tagging another tag also has legitimate uses, such as endorsing someone else's signed tag. But most of the time nesting is just a slip, so Git does not forbid it, only warns, and directly gives "the syntax you probably want" (same as the hint mechanism in [[error-handling-conventions]]).

**Cost**: Code that consumes tags must handle any type and any depth of nesting (for the idea of a depth limit, see [[resource-limits-untrusted-input]]).

## Reusable conclusions

- **"Setting a version" is an independent record**: it has its own responsible person, time, message, and signature, and does not depend on the content being versioned; the name is written inside the record, so the signature covers the name.
- **Movable pointers and names that should not move use different update rules**, distinguished by namespace and applied consistently at every stage of creation, fetch, and push.
- **Do not correct a published name; void it**: correct with a new name so the difference is visible; if the old name must be reused, announce publicly and provide a way to verify.
- **Distinguish formal records from private bookmarks structurally**, and have tool defaults accept only formal records.
- **Propagate names in a shared namespace by relevance**, not unconditional full synchronization.
- **Allow named statements about any object; for usages that may be slips, warn rather than forbid.**

**When not to copy this**:

- A ledger's closing point must not keep a force-overwrite option; the server should enforce "once created, neither updatable nor deletable" and log the creation action itself in the audit trail.
- Scenarios that need isolation by source (multiple upstreams each with its own version numbering) will conflict in a shared tag namespace; prefix tags with their source, or store them separately by source like remote-tracking branches.
- When a "floating alias" is needed (for example "latest stable"), that is a branch, not a tag; making it a movable tag would break everyone's expectations of tags.

## Comparison with AOSA

- V2-006-056: AOSA mentions that a tag is one of Git's object types, can point to any object, and can carry a signature. This chapter explains the rules of this object for the "release record" use: why the name does not move, and what to do if it did.
- V2-006-061: AOSA treats the integrity brought by content addressing as foundational. Tags extend this integrity to names: a signed tag object binds "name, content, responsible person" together.

## Related chapters

- [[git-inspired-architecture]]: tag objects belong to the L0 content layer; tag refs belong to the "does not move" class in the L2 pointer layer.
- [[object-model]]: the tag object among the four object types.
- [[signatures-and-trust]]: tag signatures and verification.
- [[human-friendly-ids]]: generating a readable version name from the nearest tag.
- [[push-concurrency-control]]: the different rules for tags and branches on push.
- [[ident-and-time-recording]]: how the tagger's identity and time are recorded.
- [[notes-and-replace]]: a correction method that does not rewrite the original record.
- [[pattern-immutable-core-mutable-pointers]]: the distinction between "mutable" and "should not change" in the pointer layer.
- [[archive-reproducible-export]]: exporting a reproducible release package from a release record.
