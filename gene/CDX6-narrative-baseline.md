---
id: CDX6-narrative-baseline
group: CDX
wu: 5
description: "When there is a narrative baseline (e.g. an AOSA chapter), write \"comparison with the baseline\" at the end of each page: cite only a paragraph number plus one sentence of comparison, and focus on the evolution after the baseline and on what the code adds to or corrects in the baseline; do not copy long passages of the original."
sources: [git]
applicable: true
scope: general
tags: [code-dossier, citation, narrative, wiki]
born: 2026-11-29
version: 1
last_revised: 2026-11-30
keywords: [AOSA, baseline, PN, paragraph number, comparison, evolution, after the book, drift, narrative]
origin: Migrated into the shared gene library on 2026-11-30.
---

# CDX6: Comparison with the narrative baseline

> Applies to: the target project already has a narrative baseline aimed at people (a chapter of an architecture book, a paper, an official design history).
> The baseline gives the reader a familiar entry point; the code gives the evidence; the difference between the two is itself knowledge.

## Practice

1. Before writing, extract the baseline chapter by paragraph number (`grep -n '^\[V2-006-'` plus the PN in the list items),
   and build a quick-reference table "PN → one sentence".
2. Each page picks 3–5 groups of related PNs, one sentence per group: **what the baseline says → what it corresponds to in the code / how it differs**.
3. Add a separate "evolution after the book" item: mechanisms that appeared after the baseline was written, or have since been deleted
   (example (Git): the SHA-256 abstraction, ort replacing recursive, protocol v2, bitmap / commit-graph,
   config-based hooks, `safe.directory`).
4. For a topic the baseline does not cover (example (Git): hooks), say truthfully "the baseline does not discuss it specifically",
   borrow the most relevant paragraph as background, and do not force a fit.

## Why

The baseline gives the reader a familiar narrative entry point; the code gives the evidence; the difference between them (drift) is itself valuable knowledge:
it shows which designs were validated by time and which were overturned.

## Counterexample / Cautions

- Do not copy long passages of the baseline; write only the PN and one sentence.
- Count PNs by distinct paragraph numbers; when reporting, do not count the same PN twice.
- A site without a PN system must build equivalent citations using the baseline's own locating method (chapter number, page number, anchor);
  do not summarize from impression just because "there is no PN".
- When the baseline and this project's version differ, record which version the baseline discusses first, then discuss the differences.
