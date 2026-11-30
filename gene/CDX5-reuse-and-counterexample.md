---
id: CDX5-reuse-and-counterexample
group: CDX
wu: 10
description: "A page's \"reusable conclusions\" must still hold after the project name is removed (transferable to another system), and must include at least one \"when not to do it this way\"; counterexamples are derived backwards from a decision card's \"cost\", not started from scratch."
sources: [git]
applicable: true
scope: general
tags: [code-dossier, writing, pattern, wiki]
born: 2026-11-29
version: 1
last_revised: 2026-11-30
keywords: [reuse, pattern, counterexample, when not to use, transfer, applicability boundary, anti-pattern]
origin: Migrated into the shared gene library on 2026-11-30.
---

# CDX5: Reusable conclusions and counterexamples

> Applies to: after the mechanism part of a page is written. It decides whether the page is "an introduction to some project" or "knowledge others can use".

## How to write

1. **Abstract one level before writing**: replace "Git's refs" with "a pointer from a name to an immutable ID",
   replace "pack" with "chained encoding". Test: does the sentence still hold after removing the project name?
2. **Each conclusion names a transferable scenario** (build cache, config center, incremental backup …),
   so a programmer who finishes reading knows where it can be used.
3. **Derive counterexamples from "cost"**: for each decision card's cost, ask "in what scenario is this cost fatal?"
   — that is "when not to do it this way".
   - cost "a global bit flag is not re-entrant" → counterexample "don't use it in a long-running service / multithreaded library".
   - cost "a two-week grace period" → counterexample "a compliance scenario that needs immediate and complete deletion".
4. Each page has at least 1 counterexample (a hard acceptance threshold); usually about 3.

## Counterexamples

- "It depends" or "a trade-off is needed" is not a counterexample: you must state the concrete scenario and an alternative.
- Do not write a counterexample as a criticism of the project; it is an applicability boundary, not a list of flaws.
- Writing only "can be borrowed" without "where copying it would break" is sending the reader into a pit.

## Accumulated cases

- **"Tests and checks" are themselves reusable knowledge**: the test system of the studied project (pinned environment, switch matrix,
  test lint) is often more directly transferable than some algorithm. After writing a batch of mechanism pages, write a dedicated page "how it tests itself",
  and make each pattern page's "tests that must be written" section link back to it.
- **A deep-dive topic page avoids repeating the overview page**: state in the first sentence of the introduction "the previous page covered X, this page covers Y",
  and write only mechanisms the previous page lacks.
- **Cross-cutting concerns (observability, security, configuration) get their own page, and check whether it is consistent with the existing trust boundary**:
  when the same principle appears in several places, point out this consistency in the page, so the reader treats it as a principle rather than an exception.
- **The implementation details of "deny by default" are worth pointing out**: the concrete form of allowlist-style collection in the code is
  what the reader is most likely to miss when copying.
- **Comments in platform branches are a gold mine of counterexamples**: `grep -n -A15 '#ifndef WIN32\|#ifdef WIN32'` often finds
  a measured explanation that "a mechanism is unreliable on some platform", turning speculation into a cost with a source.
- **Write "what it does not provide" first in the introduction**: when a mechanism only "records the declaration truthfully" without validating it,
  the reader most easily assumes it provides a stronger property. Put the boundary in the introduction and link to the page that actually provides that property.
- **A "reproducibility"-type conclusion must name the most common breaker**: when explaining determinism, the reader most easily copies "field normalization"
  and ignores where determinism terminates. Follow the data flow to the step "handed to an external program" and write it into the cost.
- **Measure the second full read by "whether the target reader's keywords appear"**: passing every structural check does not mean the page meets the bar.
  Measure whether the target reader's question words appear in the whole text; if not, add a paragraph "when used in a scenario": first say which practice can be copied verbatim,
  then the two or three points that must change. Do not force it into an internal-implementation page that is genuinely irrelevant to the target reader.
- **When citing a document that carries examples, do not bring the real people's information in the examples into the page**: describe only the format;
  do not copy names, email addresses, etc. from the examples.
