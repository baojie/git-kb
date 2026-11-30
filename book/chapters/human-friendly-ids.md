---
id: human-friendly-ids
type: storage
topic: DATA
genes: [GIT-DATA-003]
label: "Making hash IDs usable by people: adaptive abbreviation, ambiguity hints, and readable names"
description: "A 40- or 64-character hex ID is perfect for machines and unfriendly to people. Git's approach: the abbreviation length grows by default with the repository's object count (estimating collisions by the birthday bound, minimum 7 characters) and is guaranteed unique at that moment; when an input short ID is ambiguous, filter by the type the caller expects, and if it is still ambiguous, error out and list the candidates (type, date, title); name resolution checks refs in a fixed priority, and warns when a 40-character hex ID collides with a ref name; describe builds a name that is both readable and reversible from 'nearest tag - distance - abbreviated hash'."
---
[[pattern-content-addressed-store]] makes a record's identity equal to its content hash, which is perfect for machines: globally unique, verifiable, generated offline. But people have to type these IDs in a terminal, paste them into tickets, and read them aloud in conversation. Any system that adopts hash IDs (ledger entry numbers, artifact digests, transaction hashes) runs into the same set of problems: how short is safe? What if abbreviations collide? When human-given names and hashes are mixed, which wins? Git has answers to all of these that have been tested by long use, and the core of those answers is one principle: **an abbreviation is only a convenience of the moment; it must be checked for uniqueness at that moment, and when it is not unique it must supply enough information for a person to decide**.

## The problem it solves

- A full hex ID is too long; people neither remember it nor want to type it.
- A fixed abbreviation length (for example always 7 characters) is wasted in small repositories and collides in large ones.
- An abbreviation that is unique today may stop being unique tomorrow as new objects are added; an abbreviation written into documentation or a commit message will "expire".
- A short string a user types may match several objects at once, and may also look like both an object ID and a branch name.
- People would rather say "the 12th commit after v2.56.1" than a string of hex.

## Code map

- Adaptive abbreviation length: `core.abbrev` defaults to `auto` (`-1`), with a minimum of 4 characters ([`git@03b4152:environment.c#L44-L44`](https://github.com/git/git/blob/03b4152/environment.c#L44-L44), [`git@03b4152:environment.c#L378-L392`](https://github.com/git/git/blob/03b4152/environment.c#L378-L392)); the length is estimated from the object count with a lower bound of 7 characters, then uniqueness is checked against each object source in turn ([`git@03b4152:odb.c#L905-L969`](https://github.com/git/git/blob/03b4152/odb.c#L905-L969), [`git@03b4152:object-name.h#L136-L140`](https://github.com/git/git/blob/03b4152/object-name.h#L136-L140)); the entry point is `repo_find_unique_abbrev_r` ([`git@03b4152:object-name.c#L585-L611`](https://github.com/git/git/blob/03b4152/object-name.c#L585-L611)).
- Short ID parsing and ambiguity handling: choose the filter function by the type the caller needs (commit, commit-ish, tree, tree-ish, blob); when nothing is found, rescan the object database once; if it is still ambiguous, error out and list the candidates ([`git@03b4152:object-name.c#L455-L545`](https://github.com/git/git/blob/03b4152/object-name.c#L455-L545)); how a candidate is displayed: abbreviation, type, and for a commit also the date and title ([`git@03b4152:object-name.c#L292-L345`](https://github.com/git/git/blob/03b4152/object-name.c#L292-L345)); the configurable default preference `core.disambiguate` ([`git@03b4152:object-name.c#L204-L216`](https://github.com/git/git/blob/03b4152/object-name.c#L204-L216)).
- Name resolution priority: as is, `refs/`, `refs/tags/`, `refs/heads/`, `refs/remotes/`, `refs/remotes/<name>/HEAD` ([`git@03b4152:refs.c#L620-L630`](https://github.com/git/git/blob/03b4152/refs.c#L620-L630)); when a 40-character hex ID is also a ref name, warn and explain how it came about ([`git@03b4152:object-name.c#L667-L700`](https://github.com/git/git/blob/03b4152/object-name.c#L667-L700)).
- Readable names: `describe` produces "tag - distance - g abbreviation" ([`git@03b4152:builtin/describe.c#L322-L326`](https://github.com/git/git/blob/03b4152/builtin/describe.c#L322-L326)).

## Key design decisions

### 1. Abbreviation length grows with scale, based on the birthday bound

**Approach**: `core.abbrev` defaults to `auto` ([`git@03b4152:environment.c#L378-L392`](https://github.com/git/git/blob/03b4152/environment.c#L378-L392)). In that case `odb_find_abbrev_len` first makes a rough estimate of the total object count (reusing the estimate from [[packfile-and-delta]] that counts a single bucket), takes its highest bit to get "roughly 2 to the n objects", and the comment states: a set of size n is expected to see a collision at n/2 bits, and each hex character is 4 bits, so the length is n divided by 2, rounded up; small repositories use at least 7 characters ([`git@03b4152:odb.c#L905-L969`](https://github.com/git/git/blob/03b4152/odb.c#L905-L969), [`git@03b4152:object-name.h#L136-L140`](https://github.com/git/git/blob/03b4152/object-name.h#L136-L140)). After computing the starting length, it checks uniqueness at that length against each object source in turn, and lengthens it when not unique (same function).

**Why**: A fixed length is either excessive in small repositories or unsafe in large ones. Estimating by the birthday bound lets the abbreviation length grow slowly with repository scale while holding the probability of "random collisions" at a stable level; doing an exact uniqueness check after the estimate guarantees that the abbreviation output this time is unambiguous right now.

**Cost**: The abbreviation length changes over time: the same commit shows 10 characters today and 11 a year later. An abbreviation is only guaranteed unique "at the moment it is output", and one written into documentation may become ambiguous later, so long-term references should use the full ID, or, like this dossier's code references, pair a short ID with a fixed list that records the full IDs (this dossier's SOURCE description).

### 2. On ambiguity, filter by the expected type; if still ambiguous, list enough information for a person to decide

**Approach**: When parsing a short ID, the caller states what it expects: commit, commit-ish (an object that can be peeled to a commit), tree, tree-ish, blob; different expectations correspond to different filter functions ([`git@03b4152:object-name.c#L455-L486`](https://github.com/git/git/blob/03b4152/object-name.c#L455-L486)). The user can also set a default preference through `core.disambiguate` ([`git@03b4152:object-name.c#L204-L216`](https://github.com/git/git/blob/03b4152/object-name.c#L204-L216)). After walking the objects that match the prefix, if nothing is found, it reloads the object database and tries once more, because the object may have just been written or just packed from a loose state ([`git@03b4152:object-name.c#L488-L505`](https://github.com/git/git/blob/03b4152/object-name.c#L488-L505)). If it is still ambiguous, it reports "short object ID ... is ambiguous" and collects all candidates, sorts them, and lists them: each candidate gets a longer unique abbreviation, its type, and for a commit also the date and title ([`git@03b4152:object-name.c#L507-L543`](https://github.com/git/git/blob/03b4152/object-name.c#L507-L543), [`git@03b4152:object-name.c#L292-L345`](https://github.com/git/git/blob/03b4152/object-name.c#L292-L345)).

**Why**: The same prefix may correspond to both a commit and a blob, while `git log abc123` can only want a commit. Using context to remove most ambiguity means users rarely have to type a longer ID. When the remaining ambiguity cannot be resolved automatically, the most useful thing is not to just say "ambiguous" but to list for each candidate "what it is, when, and about what", so a person can recognize the one they want at a glance.

**Cost**: Listing candidates requires reading the content of each candidate object, so when there are many ambiguities the error itself is slow; filtering depends on the caller correctly declaring its expected type.

### 3. Name resolution has a fixed priority, and conflicts produce a warning

**Approach**: A name is tried in a fixed order: as is, the `refs/` prefix, `refs/tags/`, `refs/heads/`, `refs/remotes/`, `refs/remotes/<name>/HEAD` ([`git@03b4152:refs.c#L620-L630`](https://github.com/git/git/blob/03b4152/refs.c#L620-L630)). If what the user gives happens to be a full hex ID, Git treats it as an object ID; if a ref with the same name also exists, it warns "refname is ambiguous" and explains that such a ref is usually created by mistake (for example, an empty variable that led `git switch -c "" <hash>` to create a branch named after the hash) ([`git@03b4152:object-name.c#L667-L700`](https://github.com/git/git/blob/03b4152/object-name.c#L667-L700)).

**Why**: Human-readable names (branches, tags) and machine IDs share the same input box, so there must be a definite priority, or the same command would mean different things in different repositories. A full ID takes precedence over a ref name because a full ID is exact, while a ref named after a hash is almost always an error; the warning also includes "how this usually happens and how to turn the hint off", helping users locate the root cause instead of just the symptom.

**Cost**: The priority is an implicit rule that must be remembered, and when a tag and a branch share a name, the user may not get the one they wanted.

### 4. Human-facing names: anchor to a human-named point, then add distance and abbreviation

**Approach**: `git describe` finds the nearest tag and outputs "tag name - distance - g abbreviation", for example `v2.56.1-12-g1234567` ([`git@03b4152:builtin/describe.c#L322-L326`](https://github.com/git/git/blob/03b4152/builtin/describe.c#L322-L326)). The abbreviation in it likewise goes through uniqueness computation.

**Why**: People remember version numbers, not hashes. "12 commits after v2.56.1" immediately conveys the approximate position; the abbreviation at the end guarantees the name can be turned back into an exact commit, and the `g` prefix shows that what follows is a Git object ID. This is a combined naming scheme of "human anchor + machine checksum".

**Cost**: The distance depends on the shape of history, so the same commit gets different names under different tag sets; the name is suitable only for display, not as a long-term unique key.

## Reusable conclusions

- **Make the abbreviation length of hash IDs adaptive to scale**: estimate by the birthday bound (the bit count of the object count divided by 2, then converted to characters), set a lower bound, and do an exact uniqueness check.
- **An abbreviation is a convenience of the display layer, not an identifier**: long-term storage and cross-system references always use the full ID.
- **Use the context's type expectation to disambiguate when parsing a short ID**; when it cannot be disambiguated, list each candidate's type, time, and summary and let a person decide.
- **When human names and machine IDs share an input, define a fixed priority**, and warn with an explanation about dangerous conflicts (a name that looks like an ID).
- **Use "human anchor + distance + checksum abbreviation" for human-facing names**, so they are both readable and reversible.

**When not to copy this**:

- For IDs that people must copy by hand or read aloud (support ticket numbers, payment reference numbers), hex abbreviations are still error-prone; use an encoding with a check digit and without easily confused characters, or set up a separate human-friendly serial number mapped to the hash.
- When an ID must appear in legal or financial documents for a long time, do not use any abbreviation; an abbreviation's uniqueness does not hold over time.
- Small, fixed sets (a few hundred records) do not need adaptive length; a fixed short length is easier to remember.

## Comparison with AOSA

- V2-006-059, V2-006-060: AOSA introduces that objects are identified by a 40-character SHA and explains its identity nature. This chapter is about how those 40 characters are handled at the human-computer interaction level, which AOSA does not cover.
- AOSA does not discuss abbreviation length and ambiguity handling; when `core.abbrev=auto` was introduced cannot be found in this dossier's shallow clone, so no judgment is made.

## Related chapters

- [[git-inspired-architecture]]: the usability extension of review-checklist items 1 and 2 (who decides identity, whether the hash algorithm can be replaced); the corresponding pattern chapter is [[pattern-content-addressed-store]].
- [[object-model]]: the definition of an object ID.
- [[packfile-and-delta]]: sampling estimation of the object count.
- [[refs-and-index]]: ref names and HEAD.
- [[evolution-and-deprecation]]: the advice hint system.
- [[tags-as-release-records]]: the annotated tags that `describe` relies on.
