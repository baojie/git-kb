---
id: CDX8-lift-to-patterns
group: CDX
wu: 40
description: "After a single-project dossier is finished, lift it into \"architecture patterns\": first draw the layering (one responsibility per layer, dependencies only downward), then extract invariants, then write a review checklist and the \"costs paid after the fact\", and finally one pattern page per layer (mechanism → code evidence → implementation recipe → required tests → applicability / prohibition boundary); the readers are programmers who will reuse it in another system and the agents reading the material on their behalf."
sources: [git]
applicable: true
scope: general
tags: [code-dossier, pattern, architecture, synthesis, wiki]
born: 2026-11-29
version: 1
last_revised: 2026-11-30
keywords: [architecture, pattern, layering, invariant, review checklist, checklist, hindsight cost, implementation recipe, tests, transfer, ledger]
origin: Migrated into the shared gene library on 2026-11-30.
---

# CDX8: Lifting from dossier to architecture patterns

> Applies to: once a project's topic dossier (one subsystem per page) is fully written.
> The dossier answers "how this project does it"; the pattern page answers "how my system should do it".
> The two have different readers: the latter is for the person about to design and the agent reading the material on their behalf.

## Steps

1. **Layering**: re-cut the dossier's subsystems into layers by "responsibility" rather than by "source directory";
   each layer has only one responsibility, and state each layer's mutability (immutable / CAS / discardable / stateless / versioned).
   Test: do dependencies between layers point only downward? Can an upper layer be rebuilt from a lower one?
   (example (Git): content → history → pointers → derived → sync → contracts.)
2. **Extract invariants**: one or two "must always be true" statements per layer, each with 1–3 verified code citations.
   An invariant must be testable (see step 5).
3. **Write the review checklist**: turn the invariants into questions ("who decides the identity of a record?"),
   with the project's choice and "the cost to think through when deviating" for each question. The checklist is for agents to execute item by item; it must be decidable.
4. **Find "costs paid after the fact"**: look for patch traces in the source — compatibility layers (double-write, reading the old format),
   abstractions added later (backend function tables), deleted implementations, NEEDSWORK in comments. Write each as
   "at first → what was added later → lesson". This is the reader's most valuable part: experience others bought with ten years.
5. **One pattern page per layer**, with a fixed structure:
   - the problem to solve (phrased independently of the project)
   - code map (table: design point → project implementation + citation)
   - key design decisions (3–5)
   - **implementation recipe**: language-agnostic pseudocode + prose explanation (**an H2 section cannot be only a code block**;
     the engine rejects it as an "empty H2")
   - **tests and checks that must be written**: turn the invariants into executable tests (determinism, concurrency, crash,
     corruption injection, fast/slow path equivalence, version matrix)
   - reusable conclusions + when not to do it this way
   - comparison with the baseline, related pages
6. **Mapping table**: the overview page gives "target system type → borrow directly / must change".
   The "must change" column keeps the reader from copying blindly (example: a ledger needs a total order; a DAG gives only a partial order).
7. **Bidirectional links**: add back-links to the overview and the corresponding pattern page in each dossier page's "related pages".

## Wording discipline

- A "recommendation" in a pattern page is an architectural judgment; it may carry no code citation, but must be written separately from "project facts";
  project facts must have a citation.
- Do not invent internal implementations for other systems ("database X does it this way");
  the mapping table writes only design-level borrowing and changes.
- Re-check whether every cross-layer assertion is actually supported by the code. Example (Git): the overview page wrote "unknown capabilities are always ignored";
  on re-check, the v2 server directly errors on an undeclared capability, so it was changed to "negotiate first, then downgrade".

## Counterexamples

- Splitting the dossier apart and re-assembling it verbatim ≠ a pattern. A pattern page should not contain a paragraph dominated by "function xx of some project does yy";
  the project is only evidence.
- A pattern page with only advantages and no "costs paid after the fact" and "don't do it this way" sends the reader into a pit.

## Accumulated cases

- **The same rule appearing in several places is evidence of a pattern**: example (Git) "the later one is at least 2 times the earlier one", a
  geometric merge appearing in three independent mechanisms. In the dossier, when you meet a "déjà vu" rule, link back to the other occurrences,
  and summarize it in a pattern page — this is more convincing than any single conclusion on an individual page.
- **"Abandoned alternatives" in a design document must go into the cost**: it is at the same time a cautionary tale for format evolution.
- **A fixed question list that keeps asking "what architecture experience is still missing"**: (1) identity and provenance; (2) mutable metadata on top of immutable data;
  (3) evolution and deprecation; (4) untrusted input; (5) observability; (6) concurrency model; (7) representation conversion (storage representation vs working representation);
  (8) coding discipline; (9) offline / batch distribution; (10) composition (how systems reference each other and pin versions).
  Write gaps into the backlog; do one item each round, tick it off, and add new gaps.
- **Every few cross-cutting pages, link them back to the overview page**, otherwise readers coming in through the overview do not see the new content.
- **When the gap list is almost exhausted, ask yourself again from a different angle**: after the structural angle, switch to "the hard runtime questions" —
  is the data still there after a crash, how do people refer to hash IDs, how is information the system does not store inferred after the fact.
  Each angle must produce at least one new gap before it counts as finished.
- **Organize the summary page by "the reader's questions", not by "the project's modules"**: first list the seven questions the reader will ask,
  then map them row by row to mechanisms and code, and finally a separate "the project does not provide this; the reader must add it" section. This section is the most valuable,
  because it tells the agent where it cannot be lazy and just copy.
- **"Infer vs store" is an independent architectural dimension**: for each kind of relation ask "is it a business fact (must be stored)
  or computable (inferable after the fact)"; what is inferable must come with "graded cost + budget + degradation notice".
- **Interrupt recovery of multi-step operations, structured extra information in records, and the identity of a change** are three horizontal dimensions that are often missed.
- **Two delivery methods for the same topic must be written in contrast**: for the same problem of "recommending default values",
  "hard-code each item" and "a feature group that varies with the version" each have their applicability; only after contrasting do readers know which to choose in production.
- **Ask a separate round from the interoperability angle**: how a system imports history from another system, how it syncs both ways.
  A ledger-type system almost inevitably has to migrate from an old system.
- **"Identity" can be split into four pages**: object identity, the name people use, change identity, provenance identity.
  Ask one by one at design time: what determines each.
- **"Does the project itself use this extension point" is a strong signal of its maturity**: when writing an extension mechanism,
  actively check "does the built-in feature also go through this extension point".
- **Three landing points for feeding back into the overview**: (1) add rows to the review checklist (question → project choice → what to think through when deviating);
  (2) add items to the costs paid after the fact (accepting only what the source or docs can directly substantiate); (3) add target system types to the mapping table.
  After feeding back, run the overview page's citations through the verification script again.
- **Past forty pages, you need a navigation page "by reader goal"**: for each type of target system give
  "reading order / must answer / most common trap", and at the end state the marking conventions and evidence boundaries.
  The navigation page itself draws no conclusions; it only sends the reader to pages with evidence.
- **After feeding back, run an in-link count**: for new pages with ≤2 in-links, add back-links in the corresponding old pages' "related pages".
- **A mechanism that several pages "mention in passing" is worth a dedicated page**: use `grep -l 'keyword' tmp/drafts/*.md | wc -l`
  to find basic mechanisms that are repeatedly referenced but have no home page. When creating one, focus on "discipline" (the whole project has only one way of doing it,
  concentrated in which module), and write "what the project deliberately does not do" as a decision.
- **A "corollary page": re-thread mechanisms scattered across pages around one user question**: when mechanisms each have a page but "can a certain kind of question
  be answered" has no page, order the protection layers from inside out, cite only the single most critical piece of code per layer, and finally a separate
  "what this set of mechanisms does not protect". When de-duplicating, distinguish "the mechanism already has a page" from "the question already has a page".
- **Every ten pages, do a "full coverage" re-check, measured by script rather than impression**: (1) the difference between the navigation page's link set and all pages;
  (2) whether the overview's "related pages" lists everything under the same grouping as the home page; (3) the minimum in-link count of each page.
- **The same subsystem can be split into two pages by "what it does" and "who triggers it"**: the criterion is whether the two pages' "reusable conclusions"
  face different design problems. The new page's introduction states its division of labor with the old page in the first sentence, and they link to each other.
- **Use group page counts to find weak areas**: a category with only a few pages suggests that this kind of experience may be under-mined;
  in the next round, prioritize finding site-wide zero-hit terms in the group with the fewest pages.
- **After completing the reader's view page by page, re-merge them into one page following the reader's process**: do not force in irrelevant pages;
  after writing, reread whether factual wording is too broad.
- **Organize the reader manual by the reader's process, and give "not provided" its own column**: for each stage, fix three columns
  "copy as-is / must change / add yourself". The third column is exactly the source system's capability boundary.
- **Arrange a group of interlinked pages into a linear order; measure first, then order**: (1) measure scale; (2) measure overlap
  (compare pairwise whether they cite the same code; if they share 3 or more places, handle the duplication);
  (3) order by principles such as "distillation pages first, evidence pages later"; the output is only a draft, without touching the pages.
- **For terminology statistics, strip the code first, then count**: first remove code snippets, citations and inter-page links, and count only the narrative text;
  handle the results in three categories: "ambiguous / synonymous mixing / mixed Chinese and English". For high-frequency words, look at their collocations
  and you can see directly whether a word is used to refer to several things.
