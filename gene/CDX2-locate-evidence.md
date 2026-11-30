---
id: CDX2-locate-evidence
group: CDX
wu: 20
description: "The search routine for going from a \"design question\" to the code: first find data structures and constants (enum, struct, magic number, default value), then entry tables and function tables, then comments carrying NOTE/NEEDSWORK and Documentation/technical; for each topic, read the full evidence list before writing."
sources: [git]
applicable: true
scope: general
tags: [code-dossier, evidence, search, wiki]
born: 2026-11-29
version: 1
last_revised: 2026-11-30
keywords: [grep, struct, enum, magic, default value, function table, vtable, comments, NEEDSWORK, design document, evidence locating]
origin: Migrated into the shared gene library on 2026-11-30.
---

# CDX2: The method for locating evidence

> Applies to: when you have a design question in hand ("how does this system guarantee recovery after a crash")
> and need to find, among hundreds of thousands of lines of code, the dozen or so pieces of evidence that can support the answer.

## Search order (from hard to soft)

| Look first for | What to grep | Why it points to design |
|---|---|---|
| 1. Format constants | `SIGNATURE`, `"PACK"`, `0x4449`, `"ref:"`, `"gitdir: "` | On-disk / wire format is the most stable contract; the read and write functions are usually right next to the constants |
| 2. Types and structures | `^enum`, `^struct .* {` | Fields are design: what is there and what is not (e.g. `struct object` has only OID + type + flags → immutable) |
| 3. Default values and thresholds | `static int .* = [0-9]`, `#define .*LIMIT`, `= 6700` | A magic number is a trade-off behind it; these are the best places to write about "cost" |
| 4. Function tables / backend abstraction | `_fn \*`, `struct .*_be {`, `capabilities[]`, `commands[]` | A replaceable point = a place the designer believed would change |
| 5. Gates in control flow | `die(`, `return error(`, `if (.*hook`, `BUG(` | "At which step to refuse" determines semantics (e.g. pass pre-receive first, then migrate objects) |
| 6. Design comments | `NOTE`, `NEEDSWORK`, `Coda hack`, long block comments | The author's own "why", more reliable than any second-hand explanation |
| 7. Design documents | `Documentation/technical/`, the semantics sections of the manual | Supply the algorithm definition (such as generation number); can be cited directly |

## Rhythm

- **One page per round**: read one page's evidence → write one page → save it → then read the next page.
  Before the first page you may do one rough sweep of the whole to find the 2–3 anchor files for each page.
- **Find function boundaries with awk**: `awk 'NR>=S && /^}/ {print NR; exit}' file` (a C function ends with `}` at the start of a line);
  don't eyeball it.
- **Jot down file:line and one sentence for each piece of evidence as you go**, and use them directly when writing the page.
- **When a subsystem ships its own design document, read the document's "Motivation / Goals" section first**:
  for example (Git): `Documentation/technical/reftable.adoc` directly gives the quantitative motivation of 866,000 refs and a 62 MB packed-refs
  and six goals, which is more reliable than reverse-engineering "why" from the code; then use the code to check whether the steps the document describes still hold.

## Counterexample / Cautions

- Don't read only headers: a header tells you the interface, not at which step it refuses or what happens on failure.
- Code moves around a lot (example (Git): the gc threshold moved from `builtin/gc.c` to `odb/source-files.c`):
  if grep finds nothing, `grep -rni` the config key name across the whole tree; the config key is the most stable anchor.
- A conclusion for which no code evidence can be found (example: "why large objects come first") must not be invented; write "pending verification" (see CDX4).

## Accumulated cases

- **Recognize a classic structure before writing**: immutable segment + manifest + tombstones + compaction = LSM. Locate it with a general term first,
  then find the trade-offs specific to the project — the latter is where the page's value lies.
- **A race-condition scenario in a long comment is a gold mine**: a step-by-step comment like "A reads → B writes → B compacts → A misjudges"
  can be turned directly into a "cost" or a "test that must be written".
- **To find "where the attached data goes", grep every instance of the macro**: `grep -n 'define_commit_slab' *.c` lists
  a dozen uses at once, which shows this is a global convention better than reading the macro implementation. For any code-generating macro (`define_*`, `DECLARE_*`),
  list the instances first and read the implementation afterwards.
- **An "allocation table" or "registry table" comment at the top of a header is architecture documentation**: a flag-bit allocation table directly states the resource
  partition between modules and should be quoted in full.
- **For a command-style protocol or stream format, find the dispatch table in the main loop first**:
  the block `while (read_next_command()) { if (!strcmp(...)) ... }` is the complete catalog of the protocol,
  telling you more reliably than a document "what is supported and what happens to the unrecognized"; then look up each command's semantics in the document.
- **Find the consumers of a "generic framework"**: when the framework itself does not understand semantics, `grep -n '<framework registration/query entry point>(' *.c`
  lists all call sites; one single-line citation per call site proves the architectural claim that "semantics are defined by the consumers",
  instead of citing only the framework internals.
- **For "shared vs private", find that one table first**: in a multi-instance / multi-session design, the project usually has a centrally declared table of ownership
  (example (Git): `common_list` in `path.c`). First `grep -n 'struct .*\[\] = {'` to find it,
  quote the whole table, and then reverse-engineer the decisions about mutual exclusion, reclamation and cleanup from "who consumes this table".
- **For a page on engineering conventions, find the project's own "conventions document" and check it against the code**:
  `ls Documentation/technical/api-*.adoc` and `CodingGuidelines` often already put the conventions in writing;
  make the document the outline of the page and pair each item with one piece of implementation code as evidence. For nearby functions with similar names, read each first line;
  a first draft easily mistakes the scope of an adjacent function for the scope of the target function.
- **A design document ≠ implemented**: the large design drafts in `Documentation/technical/` describe a complete proposal.
  Citing them for "why it is designed this way" is fine, but the page must add a separate sentence saying "which parts of the implementation were verified against the code on this page",
  and mark the rest as unverified. The "Non-Goals" and "Alternatives considered" sections of a design draft
  are the direct source for the "why / cost" of a decision card; read them first.
- **Check for duplication before picking a new topic**: before writing, `grep -l '<keyword>' tmp/drafts/*.md` and look at the H3 list of existing pages.
- **Duplicate-checking must reach "decision" granularity, not just count keyword occurrences**: for pages that hit the keyword,
  first `grep -n '^### '` to see the decision headings, then read the matching section, to confirm whether what is missing is "the mechanism" or merely
  "no dedicated page". Conversely, a term with `grep -L` (zero hits across the site) is the real gap.
- **A "summary page" gathers evidence by searching the whole corpus for a class of patterns, not by reading one file**: topics like resource limits are scattered across a dozen files;
  `grep -rn 'too deep\|exceeded\|MAX_.*DEPTH\|max_.*size\|keepalive\|timeout' --include=*.c .`
  sweeps out the candidates at once, and then classifies them into cards by "which quantity is limited" (bytes, depth, layers, computation, time).
  Reading the `#if` branch where the default value lives and its comments often yields "how this number was decided".
- **Before citing a table, read the table to its last line**: a first draft wrote "the table has four commands" based on the few lines grep hit,
  but when verifying, the last line of the printed range was a fifth — grep's keyword did not cover it. For any exhaustive statement like "the table has A, B, C",
  print the whole table with `sed -n 's,e p'` and count it, taking the range up to `};`.
- **When looking for a term with zero hits, batch-check twenty or thirty candidates and sort by the number of hits**, which is more efficient than thinking up topics one by one.
- **An "encoding constant table" is the catalog of representations**: `grep -n '#define OBJ_ENCODING_' src/object.h`
  lists a dozen memory representations at once (RAW / INT / HT / LISTPACK / QUICKLIST / SKIPLIST / BTREE ...),
  which shows "separation of type and encoding" is a global design better than reading any single implementation. Example (Redis: `OBJ_ENCODING_*`);
  when you meet an enum-style constant, list the whole table first, then pick two or three implementations to read deeply.
- **New versions add enum members**: before writing an exhaustive statement like "some type has only encodings A/B",
  look at the current version's constant table and factory function — example (Redis 8.12): `OBJ_ENCODING_BTREE` is zset's new
  large-object representation, and `zsetTypeCreate` already builds a B+ tree directly by threshold. Old-version knowledge goes stale here.
