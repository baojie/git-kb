# Glossary and Translation Terms

This glossary fixes the English wording used across the 86 chapters so that the same Git concept always reads the same way. Command names and configuration keys stay in their original form and in `code` font.

## Core Git terms

| English | Notes |
|---|---|
| object | A blob, tree, commit, or tag stored in the object database. |
| object database (ODB) | The store of immutable objects; spelled out at first use, then "object database" or "ODB". |
| object ID (OID) | The hash that names an object. Use "object ID" in prose, `OID` in code discussion. |
| blob, tree, commit, tag | Keep the Git object-type names lowercase in prose when referring to the type; capitalize only at the start of a sentence. |
| content-addressed | Hyphenated adjective. |
| loose object | An object stored as one compressed file, before packing. |
| pack, packfile | "pack" as a noun for the file; "packfile" when the chapter itself uses that term. "pack" as a verb. |
| delta | A binary difference inside a pack; "delta chain" for a chain of them. |
| ref (reference) | Git's movable name for an object. Use "ref" in technical prose, "reference" when the sentence needs the full word. |
| symbolic ref | A ref whose content is another ref name, such as `HEAD`. |
| reftable | The ref storage backend; keep as one word. |
| index | Git's staging area. At first use in a chapter: "the index (staging area)". Never use "index" for a lookup structure without a qualifier. |
| staging area | The human-facing name for the index. |
| worktree, working tree | "worktree" for a checkout; "working tree" when contrasting files with the index. |
| linked worktree | A worktree created by `git worktree`, sharing one repository. |
| HEAD | Uppercase, in `code`. |
| commit graph | The DAG of commits. Also the file format `commit-graph` when referring to the file. |
| DAG | Directed acyclic graph; spell out at first use. |
| merge base | The best common ancestor used as the base of a three-way merge. |
| three-way merge | Hyphenated. |
| conflict | A merge conflict; "conflict markers" for the in-file markers. |
| rebase | Lowercase verb and noun; the command is `rebase`. |
| cherry-pick | Hyphenated; the command is `cherry-pick`. |
| fetch | Verb and noun; the command is `fetch`. |
| push | Verb and noun; the command is `push`. |
| remote | A named remote repository. "remote-tracking branch" keeps the hyphen. |
| clone | Verb and noun. |
| shallow clone | A clone with truncated history. |
| partial clone | A clone that omits some objects on demand. |
| promisor remote | The remote that supplies missing objects in a partial clone. |
| bundle | A single-file transfer of Git objects and refs. |
| hook | A script Git runs at a defined point. |
| notes | Git's attached-annotation mechanism; lowercase in prose. |
| replace | Git's object-replacement mechanism; `git replace` for the command. |
| reflog | One word, lowercase; "the reflog" in prose. |
| garbage collection (gc) | Spell out at first use; `gc` for the command. |
| reachability | The property of being reachable from a ref. |
| bitmap | One word. |
| Bloom filter | Two words, capitalized. |
| fsck | Lowercase, in `code`. |
| promisor | See "promisor remote". |
| capability | A protocol feature advertised in the pkt-line handshake. |
| pkt-line | Hyphenated; the protocol framing format. |
| protocol v2 | Lowercase "v2" after "protocol". |

## Book-structure terms

These are the fixed English section headings and the recurring book-level vocabulary.

| Term | Meaning |
|---|---|
| The problem it solves | The opening section that states the design problem. |
| Code map | The section that points at files, functions, and structures, with code references. |
| Key design decisions | The section that takes each design decision apart. |
| Approach | What the code does, mechanically. |
| Why | The motive behind the approach. |
| Cost | What the approach gives up or makes harder. |
| Reusable conclusions | What another system can borrow. |
| When not to copy this | The counterexample section: conditions under which the approach fails. |
| For ledger systems | How the idea maps to an auditable ledger. |
| Comparison with AOSA | The link to the Git chapter of *Architecture of Open Source Applications*. |
| Related chapters | Cross-references to other chapters. |
| Evidence boundary | The statement of what the source can and cannot prove. |
| verified against this source, not run | Derived from the source with references, but not confirmed by running it. |
| inferred, not measured | Follows from an algorithm or definition; would need a benchmark to confirm. |
| inferred from the code | A motive read out of the code, not stated by the source. |
| outside this codebase | An analogy or common knowledge from beyond the source tree. |
| decision card | The approach / evidence / why / cost unit used in the design-decision sections. |
| invariant | A statement that must always hold across a layer. |
| pattern | A design structure reusable outside Git. |
| ledger | An append-only, auditable record of events or transactions. |
| chain ledger | A ledger in which each record names its predecessor by hash. |
| audit trail | The evidence needed to reconstruct who did what and when. |
| tamper evidence | A property that makes undetected modification impossible or detectable. |
| append-only | Hyphenated adjective: new records are added, old ones are not edited. |
| total order | A single global order over all records. |
| trusted time | A timestamp whose accuracy and origin can be relied upon. |
| compliant deletion | Deletion that satisfies legal or regulatory requirements. |

## Style rules

- Keep code spans, code blocks, tables, and blockquotes in their original structure.
- Keep every code reference exactly as written: `git@03b4152:path#Lx-Ly` with its GitHub link.
- Keep chapter cross-references as `[[slug]]`; the build script turns them into links and prints the target chapter's title.
- Do not translate identifiers, paths, command names, or configuration keys.
- Prefer active voice and short sentences, matching the source's direct register.
- Use "Git" capitalized; "git" only for the command.
