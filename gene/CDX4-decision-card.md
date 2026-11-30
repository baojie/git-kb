---
id: CDX4-decision-card
group: CDX
wu: 15
description: "The basic unit for turning a piece of code into reusable design knowledge is the \"decision card\": practice → code evidence → why → cost; 3–5 per page; the cost is mandatory; speculation is kept apart from fact; where no evidence can be found, write \"pending verification\"."
sources: [git]
applicable: true
scope: general
tags: [code-dossier, writing, design-knowledge, wiki]
born: 2026-11-29
version: 1
last_revised: 2026-11-30
keywords: [design decision, practice, evidence, cost, trade-off, pending verification, speculation, dossier, decision]
origin: Migrated into the shared gene library on 2026-11-30.
---

# CDX4: The design decision card

> Applies to: rewriting code facts into knowledge a reader can take away to design their own system. One card per trade-off.

## Card structure

```
### N. <state the decision itself in one sentence, not the module name>
**Practice**: what the code actually does (with 2–4 citations)
**Why**: which item of "the problem to solve" it addresses
**Cost**: what it makes harder / when it goes wrong (mandatory)
```

## How to "see" a decision in code

- **Default values and thresholds**: every magic number is a trade-off (window 10, depth 50, 6700 loose objects) →
  write it straight into "cost".
- **Fallback paths**: `if (!found) ... fallback`, temporary hacks, the `GENERATION_NUMBER_INFINITY`
  branch — a fallback means the main path relies on a precondition that does not always hold.
- **Order**: within one function, "A first, then B" is often the semantics itself (isolate first, then hook, then migrate, then update refs).
- **Things that were deleted**: an old implementation removed, an old name mapped to a new implementation — hard evidence of "evolution".
- **"NOTE!" in a comment**: where the author thinks the reader will misunderstand is usually a decision point.

## Wording discipline

- Attach a citation to every factual sentence; mark inferential sentences as inferences ("this means", "from this we infer"); never disguise them as code facts.
- For a motive for which no code evidence can be found, write "(…, pending verification)"; do not fill it in with common sense.
- One decision per card; "code map" holds structure, "decision card" holds trade-offs; do not mix them.
- When drawing an analogy to another system, write only what you are sure of, mark it clearly as "outside this book", and do not invent an implementation for that system.

## Counterexamples

- Translating a function line by line ≠ design knowledge. The reader wants "why it is like this, and whether another project should be like this too".
- A card that lists only advantages is a piece of propaganda; a card without "cost" fails.
- "It depends" or "a trade-off is needed" is not a conclusion: write out the concrete conditions and cost.

## Accumulated cases

- **Assertions of the "on/off by default" kind must read the initial value and the predicate function**: a first draft said "a feature is off by default",
  but reading the initial value and the predicate function may reveal the real semantics is "when unconfigured, look at whether some directory/state exists".
  Tri-state configuration (-1 / 0 / 1) is very common; do not read it as a boolean.
- **A shortcut to turn "pending verification" into "verified"**: first grep the related config variable in the same file; the comment often directly answers
  questions like "whether it is automatic".
- **"Must be allowed to be usable" and "allowed by default, can be turned off" are two different things**: whenever writing "admission / allowlist",
  find the initial value of the fallback variable and write "what the default is" into the page — that in itself is a
  security-related design decision.
- **Line numbers after `grep -v '^$'` cannot be used**: the line numbers seen after filtering blank lines to save space do not match the source.
  You may filter when reading code, but when recording line numbers you must use the raw output of `grep -n` or `sed -n`.
- **"Add a capability to X" often has two mechanisms coexisting; write them as a pair**: the two mechanisms may address two sides of the same problem
  (example (Git): notes annotations vs replace corrections); writing out "what each is suited for" side by side is more useful than splitting them across two pages.
- **When "the document says X" and "the code does Y" disagree, write the difference itself into the page**: write it as "observation from reading the code + pending verification +
  general lesson", and do not rashly conclude "this is a bug".
- **Each round, rescan the old pages' "pending verification" as well**: the files you newly read often answer exactly the old questions; changing "pending verification" to "verified"
  is itself valuable output.
- **For security assertions, find the "mandatory path" first and then write**: when path validation is scattered in many places, first grep all call sites of the validation function,
  find the one mandatory gate, and only then can the page write "why this is sufficient" instead of listing the checks.
- **Concurrent code needs three things: the isolation unit, the load-balancing method, and the list of "what cannot run in parallel"**.
  The comment on the eligibility rule is more worth writing into the page than the implementation itself.
- **Follow a security argument in a comment to the end**: a seemingly dangerous practice often has a comment right next to it giving the argument for why it is safe;
  write that argument into the page so the reader knows what must be copied along with it.
- **"Pending verification" must distinguish two kinds: checkable but not checked, and not findable within this evidence scope**:
  the latter (a shallow clone has no history, a benchmark is needed, it belongs to an external project) should be rewritten as an explicit statement of the evidence boundary,
  rather than hanging as "pending verification" for a long time.
- **"Invisible guarantees" (persistence, secure defaults, resource limits) always follow the code, and actively compare against the documentation**:
  this is where documentation and macro definitions most easily disagree (default values, aggregation levels). When there is a discrepancy, add a separate section
  "differences between documentation and code", state each side's original wording and citation, mark pending verification, and do not draw the conclusion for the reader.
- **A derivation in a code comment must be retold as the derivation chain, not only the conclusion**:
  this way the reader can substitute their own parameters and recompute in their own system.
- **Do not fill in "what the book said at the time" for the baseline**: when a shallow clone cannot access history, write only "the baseline did not discuss this";
  do not guess the old version's behavior.
- **For a heuristic rule, write out the reason "the costs of the two mistakes are asymmetric"**: whenever the code has a heuristic of "threshold + exception",
  ask: what are the costs of the two kinds of error respectively.
- **Find the document paragraph where "the project explicitly admits it cannot"**: `grep -rn -i 'security\|not designed to\|not effective'`
  can find "by-design non-guarantee" statements. Such paragraphs are the most valuable source of counterexamples and should be quoted verbatim.
- **Find the migration switch of "conservative by default, enabled one by one"**: count the adapted callers and where the default value lives,
  and you can write "how the new internal representation lands gradually" as an evidence-backed decision card.
- **Governance documents are also architecture evidence**: documents such as platform support policy and deprecation process answer
  "what keeps this design alive in the long run" and can be made into cards alongside code-level decisions. Omit personal names and email addresses when citing.
- **A decision card for a tool-kind feature is organized around "how it prevents giving a wrong answer"**: the
  architectural value of a query / diagnostic tool is not in the algorithm itself but in precondition checks, the third kind of answer (skip), and checking the checker.
  When reading the code, specifically look for branches that "refuse to continue" or "explain the real situation".
- **The DISCUSSION / NOTES / SECURITY / BUGS sections of the manual are the original text of the design rationale**:
  `grep -n '^DISCUSSION\|^NOTES\|^SECURITY\|^BUGS' Documentation/*.adoc`
  often finds the paragraph where the author directly explains "why not do it this way", which can be quoted whole as the basis for "why".
- **For an algorithm-type page, first state "the direction" in one sentence and then split into cards**: first find the main loop and the core function of each step,
  use their comments to determine the algorithm's direction, and write it as the first card; the rest of the cards are all "shortcuts" or "extensions" on this trunk,
  do not explain them one by one in function order.
