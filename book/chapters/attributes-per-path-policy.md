---
id: attributes-per-path-policy
type: practice
topic: CFG
genes: [GIT-CFG-002]
label: "Declaring Policy per Path: The gitattributes Rule Stack"
description: "config answers where a setting is made; gitattributes answers which paths it applies to: a set of pattern-plus-attribute lines decide whether each path counts as text, which merge driver it uses, which filter it goes through, and whether export ignores it. An attribute has four states (set, unset, value, unspecified), and several rules merge attribute by attribute with the later line overriding the earlier and the nearer file preferred; rule files are layered by directory, the closer to the path the higher the priority; macros can be defined only at the top level, and the built-in macro binary is equivalent to -diff -merge -text; attribute files inside the repository do not follow symlinks, and overlong lines and oversized files are ignored; at checkout the version in the index (staging area) is read first, and a bare repository reads only the index (staging area) or a specified tree."
---
Many systems need "a different processing policy for each category of data": which files to compare as text and which to treat as binary; which kind of record uses which merge rule, whether to redact on export, and whether to convert before storing. Writing this into global configuration is too coarse, and writing it into every record is too fine. Git's `.gitattributes` provides a middle form: **a rule table versioned together with the data, attaching attributes to data by path pattern, with each subsystem querying only the attributes it cares about**. It is orthogonal to [[config-system]]: configuration is layered by "who set it" (system, user, repository), while attributes are layered by "which paths they apply to" (the nearer the directory, the higher the priority). This chapter looks at how it defines states, merge rules, macros, and trust boundaries.

## The problem it solves

- A single repository holds text, binaries, generated files, and third-party code, which need different comparison, merge, line-ending, and filtering policies.
- The policy itself should be versioned, reviewed, and distributed together with the data, so that whoever clones gets the same policy automatically.
- The maintainer of a subdirectory needs to be able to override the policy from above, and an individual needs an override that affects only themselves.
- Policy files come from repository content and are untrusted input; they must not be able to read things outside the repository or drag the program down.
- In different situations (checkout, commit, export, running on a bare repository), which policy file is "currently in effect"?

## Code map

- Four states: set, unset (prefix `-`), value (`=`), and unspecified (`!` explicitly restores the unspecified state); when several rules match, each attribute takes "the later line overrides the earlier"; priority from highest to lowest is `$GIT_DIR/info/attributes`, `.gitattributes` in the same directory and in each parent directory (nearer is higher), and the global and system files ([`git@03b4152:Documentation/gitattributes.adoc#L30-L100`](https://github.com/git/git/blob/03b4152/Documentation/gitattributes.adoc#L30-L100)).
- Building the rule stack: the built-in frame, system, global, root `.gitattributes`, and the info frame are pushed in order ([`git@03b4152:attr.c#L910-L948`](https://github.com/git/git/blob/03b4152/attr.c#L910-L948)); when descending into a directory, that directory's `.gitattributes` is pushed at each level, read the same way without following symlinks ([`git@03b4152:attr.c#L1020-L1035`](https://github.com/git/git/blob/03b4152/attr.c#L1020-L1035)).
- Matching and merging: from the top of the stack down, and within each frame from the last line backward, an attribute stops changing once it has been assigned; when a macro is set, its members are expanded ([`git@03b4152:attr.c#L1092-L1136`](https://github.com/git/git/blob/03b4152/attr.c#L1092-L1136)).
- Parsing: lines over 2048 bytes are ignored with a warning, macro definitions are accepted only in files where they are allowed, and a macro name must be valid and must not use a reserved name ([`git@03b4152:attr.c#L321-L366`](https://github.com/git/git/blob/03b4152/attr.c#L321-L366), [`git@03b4152:attr.h#L114-L120`](https://github.com/git/git/blob/03b4152/attr.h#L114-L120)); negative patterns are rejected ([`git@03b4152:attr.c#L389-L393`](https://github.com/git/git/blob/03b4152/attr.c#L389-L393)); the built-in macro `binary` is defined as `-diff -merge -text` ([`git@03b4152:attr.c#L638-L641`](https://github.com/git/git/blob/03b4152/attr.c#L638-L641)); macros can be defined only in top-level files ([`git@03b4152:Documentation/gitattributes.adoc#L1309-L1321`](https://github.com/git/git/blob/03b4152/Documentation/gitattributes.adoc#L1309-L1321)).
- Reading: symlinks are not followed, as a flag requires, files over 100MB are ignored, and a UTF-8 BOM is stripped ([`git@03b4152:attr.c#L693-L733`](https://github.com/git/git/blob/03b4152/attr.c#L693-L733)); the source is chosen by direction: at checkout the index (staging area) is read first, at commit the working tree is read first, and a bare repository reads only the index (staging area) or a specified tree ([`git@03b4152:attr.c#L841-L872`](https://github.com/git/git/blob/03b4152/attr.c#L841-L872)).
- Each consumer declares the attributes it cares about: line endings and filters ([`git@03b4152:convert.c#L1326-L1329`](https://github.com/git/git/blob/03b4152/convert.c#L1326-L1329)), merge drivers ([`git@03b4152:merge-ll.c#L45-L45`](https://github.com/git/git/blob/03b4152/merge-ll.c#L45-L45)), diff drivers ([`git@03b4152:userdiff.c#L544-L544`](https://github.com/git/git/blob/03b4152/userdiff.c#L544-L544)), export ([`git@03b4152:archive.c#L136-L136`](https://github.com/git/git/blob/03b4152/archive.c#L136-L136)), whitespace checks ([`git@03b4152:ws.c#L88-L88`](https://github.com/git/git/blob/03b4152/ws.c#L88-L88)).

## Key design decisions

### 1. An attribute has four states, and "unspecified" differs from "unset"

**Approach**: An attribute for a given path can be set (true), unset (false), carry some string value, or be unspecified; the `!` prefix can restore an attribute set at a higher layer to unspecified ([`git@03b4152:Documentation/gitattributes.adoc#L30-L100`](https://github.com/git/git/blob/03b4152/Documentation/gitattributes.adoc#L30-L100)). In the code, true, false, and unknown are represented by three different internal sentinel values ([`git@03b4152:attr.c#L33-L35`](https://github.com/git/git/blob/03b4152/attr.c#L33-L35)).

**Why**: "Explicitly say no" and "nobody said anything" mean different things. For example, unsetting `text` means "do no line-ending conversion", while unspecified means "leave it to auto-detection or the global configuration". With only a true/false pair, "fall back to the default" could not be expressed, and a lower layer could not undo a higher layer's decision without imposing one of its own. This is the same idea as three-state configuration in [[config-system]].

**Cost**: Every subsystem that uses an attribute must handle the four states correctly, and the documentation must explain what each attribute means in all four.

### 2. Merging is per attribute: nearer wins, later line overrides earlier

**Approach**: The bottom of the rule stack is the built-in rules; above them come the system, global, root, and per-subdirectory `.gitattributes`, and at the very top is `$GIT_DIR/info/attributes` ([`git@03b4152:attr.c#L910-L948`](https://github.com/git/git/blob/03b4152/attr.c#L910-L948), [`git@03b4152:attr.c#L1020-L1035`](https://github.com/git/git/blob/03b4152/attr.c#L1020-L1035)). A lookup goes from the top of the stack downward and, within each file, from the last line backward; an attribute stops changing after its first assignment, and merging is per attribute: a line overrides only the attributes it mentions ([`git@03b4152:attr.c#L1092-L1136`](https://github.com/git/git/blob/03b4152/attr.c#L1092-L1136)).

**Why**: Searching from the highest priority downward, "first come, first served", can stop early once all queried attributes are determined, without reading the whole stack. Per-attribute merging lets one rule line express only "the one thing I care about", so a subdirectory can change just the merge driver without repeating the line-ending setting from above. The nearer a file is to the path, the higher its priority, which matches the intuition that "whoever maintains this directory knows it best"; `info/attributes` sits at the top, reserved for local personal overrides that are not distributed with the repository.

**Cost**: The final attributes of a path must be worked out from several files and several rule lines, so troubleshooting needs a tool such as `git check-attr`.

### 3. Macros: name common combinations, but define them only at the top level

**Approach**: `[attr]name attributes...` defines a macro, and setting the macro expands to its members ([`git@03b4152:attr.c#L1092-L1115`](https://github.com/git/git/blob/03b4152/attr.c#L1092-L1115)); the built-in macro `binary` is `-diff -merge -text` ([`git@03b4152:attr.c#L638-L641`](https://github.com/git/git/blob/03b4152/attr.c#L638-L641)). Macros can be defined only in top-level files (info, root, global, system), and a definition in a subdirectory is rejected ([`git@03b4152:attr.c#L348-L366`](https://github.com/git/git/blob/03b4152/attr.c#L348-L366), [`git@03b4152:Documentation/gitattributes.adoc#L1309-L1321`](https://github.com/git/git/blob/03b4152/Documentation/gitattributes.adoc#L1309-L1321)).

**Why**: A macro gives a readable name to "a group of policies that often appear together"; writing `*.png binary` expresses the intent without the user needing to know which underlying switches are involved. Allowing definitions only at the top level keeps one macro name meaning one thing across the whole repository; if a subdirectory could redefine a macro, the same name would mean different things in different directories, which is very easy to misread during review (this motive is inferred; the documentation only states the restriction).

**Cost**: A subdirectory cannot define its own combination and must list the underlying attributes directly.

### 4. Policy files are untrusted input: bounded, no symlink following, negative patterns rejected

**Approach**: Reading a `.gitattributes` inside the repository does not follow symlinks, and a file over 100MB is ignored entirely ([`git@03b4152:attr.c#L693-L733`](https://github.com/git/git/blob/03b4152/attr.c#L693-L733)); a single line over 2048 bytes is ignored with a warning ([`git@03b4152:attr.c#L321-L366`](https://github.com/git/git/blob/03b4152/attr.c#L321-L366), [`git@03b4152:attr.h#L114-L120`](https://github.com/git/git/blob/03b4152/attr.h#L114-L120)); unlike `.gitignore`, negative patterns are rejected ([`git@03b4152:attr.c#L389-L393`](https://github.com/git/git/blob/03b4152/attr.c#L389-L393)).

**Why**: Attribute files arrive with a clone and their content is decided by someone else. A symlink could point to a file outside the repository; an oversized file or an overlong line could be used to consume memory. Setting limits and warning is safer than parsing without bound (the same principle appears in [[path-and-input-security]]). Negative patterns are rejected because "unset an attribute" already has the two explicit forms `-` and `!`, and allowing "negative matching" as well would give the same thing several hard-to-reason-about expressions.

**Cost**: A file over the limit is ignored as a whole, so the policy silently stops applying (with only one warning).

### 5. Which policy is "in effect" depends on the direction of the operation

**Approach**: At checkout the `.gitattributes` in the index (staging area) is read first and the working tree only if that fails; at commit the working tree is read first and the index (staging area) only if that fails (to support sparse checkout); a bare repository has no working tree, so it reads only the index (staging area), or the version in a tree the caller specifies ([`git@03b4152:attr.c#L841-L872`](https://github.com/git/git/blob/03b4152/attr.c#L841-L872)).

**Why**: At checkout the attribute file in the working tree may still be an old version, while the files about to be written should be converted under the new version's policy, so the index (staging area) is authoritative; at commit a user's freshly modified attribute file should take effect immediately for this commit, so the working tree is authoritative. A server-side bare repository reads from a specified tree, ensuring that when the same commit is exported or compared anywhere, it uses the policy that commit itself carries.

**Cost**: The same path may see different versions of the policy in different operations, and while the attribute file is being modified the behavior is hard to predict.

### 6. Consumers query only the attributes they care about

**Approach**: Each subsystem declares the attribute names it cares about with an attribute-check object: line endings and filters ([`git@03b4152:convert.c#L1326-L1329`](https://github.com/git/git/blob/03b4152/convert.c#L1326-L1329)), merge drivers ([`git@03b4152:merge-ll.c#L45-L45`](https://github.com/git/git/blob/03b4152/merge-ll.c#L45-L45)), diff drivers ([`git@03b4152:userdiff.c#L544-L544`](https://github.com/git/git/blob/03b4152/userdiff.c#L544-L544)), export ([`git@03b4152:archive.c#L136-L136`](https://github.com/git/git/blob/03b4152/archive.c#L136-L136)), whitespace rules ([`git@03b4152:ws.c#L88-L88`](https://github.com/git/git/blob/03b4152/ws.c#L88-L88)). The attribute framework itself does not know what these attributes mean.

**Why**: The attribute system is just a general "path to key-value" lookup service; the semantics are defined entirely by the consumers. Adding a new policy means inventing a new attribute name and querying it at the point of use, with no change to the attribute framework. This is the same idea as "stable format, extensible semantics" in [[pattern-format-as-contract]].

**Cost**: A misspelled attribute name raises no error; it is treated as unspecified and silently has no effect.

## Reusable conclusions

- **Declare policy by "category of data", orthogonal to configuration layered by "who set it"**; the two tables each handle one thing.
- **Version the policy rule table together with the data**, so cloners get the same policy automatically; put local personal overrides somewhere that is not distributed, and give them the highest priority.
- **Have at least four states**: set, unset, value, unspecified, and offer a way to "restore to unspecified".
- **Merge per attribute, with nearer winning**; search from the highest priority downward, first come, first served, which allows stopping early.
- **Give macros names for common combinations, but define them in one place only**, so one name has one meaning globally.
- **Policy files that come from the data are untrusted input**: bound the size, do not follow symlinks, and keep one expression per intent.
- **The policy framework does not understand semantics**; consumers declare the keys they care about.

**When not to copy this**:

- When the policy affects security or permissions (for example "these paths are allowed to execute code"), do not let a rule table distributed with the data decide; accept it only from a high-trust layer of configuration, the way the hook switch is handled (see [[hooks]]).
- When there are few policy rules and the whole system has only one or two categories of data, a per-path rule stack is over-engineering; one global configuration item is enough.
- When "a misspelling must be an error" is needed, build a registry of attribute names and validate against it, rather than keeping "unknown means unspecified".

**For ledger systems**: "Declare a processing policy by category of data, and version the policy with the data" suits account-level rules in a ledger: how each kind of record is displayed, how it is exported, and whether it takes part in some check. When reading the rules, use the rules of the version being operated on, so that a report for an old period recomputed today still gets the result of that time (see [[archive-reproducible-export]]). Two things must be tightened: rules that affect permissions, approval, or amount calculation may not live in a rule table distributed with the data that any committer can change; and a misspelled rule name must not silently have no effect; there must be a registry and validation at admission time.

## Comparison with AOSA

- The AOSA chapter on Git does not discuss gitattributes (an outside-the-codebase view).
- V2-006-082: AOSA holds that Git's "face" is the repository format; attribute files are the part of the format where "policy travels with the data", so whoever clones gets not just the content but also the rules for processing it.

## Related chapters

- [[git-inspired-architecture]]: attributes belong to the L4 policy layer, orthogonal to the configuration layer.
- [[config-system]]: configuration layered by who set it, and three-state values.
- [[content-filters-streaming]]: the conversions driven by attributes such as `text`, `eol`, and `filter`.
- [[merge-and-conflict-resolution]]: the `merge` attribute selects the merge driver.
- [[path-and-input-security]]: the reading boundary for untrusted files.
- [[pattern-format-as-contract]]: a general lookup service with extensible semantics.
- [[archive-reproducible-export]]: the users of `export-ignore` and `export-subst`, and "read the exported version's own rules".
