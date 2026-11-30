---
id: CDX3-verify-refs
group: CDX
wu: 5
description: "Always write code references as repo@short:path#Lx-Ly; before saving, use the verification script in tools/ to expand them into links and verify each one; the criterion is not just \"not out of range\" but also that the start line is meaningful (not a blank line or half a statement) and the end line is a proper closing."
sources: [git]
applicable: true
scope: general
tags: [code-dossier, citation, verification, wiki]
born: 2026-11-29
version: 1
last_revised: 2026-11-30
keywords: [references, line numbers, verification, verify, citation, links, short hash, out of range, start line, end line]
script: [tools/verify_code_refs.py]
origin: Migrated into the shared gene library on 2026-11-30.
---

# CDX3: Verifying code references

> Applies to: when a dossier draft is about to be saved. The script checks only "out of range"; a human must look at the first and last lines.

## Workflow

1. The draft contains only bare references: `` `<repo>@<short>:path#L12-L40` `` (for a single line write `#L12-L12`).
2. Run the verification script:

   ```bash
   python3 -I tools/verify_code_refs.py \
       source/<repo> <fullhash> draft.md draft.out.md \
       --repo-url https://github.com/<owner>/<repo>
   ```

   - missing file, short-hash mismatch, line out of range → exit code 1;
   - it prints the content of the start line and the end line of every ref.
   - without `--repo-url` it only verifies and does not replace links, which is good for a first look at the problems.
3. **Scan the printed output by eye**; all of the following must be fixed:
   - the start line is blank, `}`, or the leftover tail of the previous function;
   - the end line stops in the middle of a function (use `awk` to find the real `}`);
   - the range covers two unrelated pieces of code.
4. Build the page from `draft.out.md`; when editing a page, use `edit_page.py --allow-citation-edit`.

## Why

The out-of-range check can only catch "completely wrong line numbers"; the most common error is "off by one or two lines",
where the link still lands nearby but the reader starts reading at the wrong line.
Printing the first and last lines makes such errors obvious at a glance.

## Counterexample / Cautions

- Don't expand the links first and then change line numbers: in an expanded markdown link the line number appears twice, so it is easy to change only half of it.
  Always edit the draft and regenerate.
- The same applies to citing documents (`.adoc`, `.md`, `.rst`), but a document paragraph's "start line" should be the heading or the first line of the paragraph,
  not the underline `-----`.
- The verification script is not a semantic check: it does not know whether you are citing the function you meant to cite.

## Accumulated cases

- **Assertions about paths and file names must be checked against source strings too**: a file name written from impression in a first draft may differ from the format string in the source
  (example (Git): `graphs/graph-<hash>.graph` is actually `info/commit-graphs/graph-%s.graph`).
  For any file name, config key or environment variable name that appears in the prose, copy it directly from the literal in `xstrfmt` /
  `repo_config_get_*` / `getenv`.
- **When a range's start falls in the middle of a function, walk back to the function signature**: use
  `awk 'NR<S && /^static .*name/'` to find the signature line; more reliable than eyeballing upward.
- **Recompute ranges in batch with "function signature line + awk for `^}`"**: reading sed snippets and computing line numbers mentally is often off by 1–3 lines.
  For a group of functions, use `grep -n` to find the start and `awk` to find the end, computing all starts and ends at once.
- **The verification script only checks "out of range"; it cannot catch "pointing at the wrong function"**: a line number may fall within the file but point at another function;
  four-digit numbers in particular are easy to misread. The step of manually reviewing the first and last lines cannot be skipped.
- **Distinguish "a range used for narration" from "the whole function range"**: when citing a function, first find its overall end;
  when you only want to point at a few lines inside the function, open a separate narrow citation instead of using a truncated function range for both.
- **Functions produced by a macro have no function header to grep**: when `#define` maps to another name, searching by the function signature fails,
  and the end the script computes becomes an unrelated line number. When grep comes up empty, first `grep -n 'name'` to see whether it is a macro or a function,
  then fix the range with `#ifndef … #endif` or the real function name. After a batch replacement of line numbers, you must rerun verification.
- **Factual assertions in "related pages" must be checked too**: such sentences often carry no line numbers,
  but "A enables / uses / depends on B" must likewise be grepped once; the verification script does not cover unreferenced offhand remarks.
- **"Pending verification" comes in three kinds, handled differently**: (1) purely logical and decidable (default values, bit operations, assignment order) —
  write the derivation out step by step, with one citation per step, and change it to "checked line by line against this version of the code, not compiled or run";
  (2) when the reason is not in the code comments — first look for a design document or a design interview;
  (3) when it needs empirical measurement or lies outside the source tree — keep the mark and state which kind of evidence is missing.
- **The criterion for finishing a sweep is "the mark became an informative mark", not "the mark disappeared"**:
  what was not verified must not pretend to be verified; change it to "inferred, not measured; to confirm it would require …" or "cannot be verified from this site".
- **The draft may contain only bare references, not already-expanded markdown links**: example (Redis): a 12-page draft mistakenly wrote
  "backtick reference + external link" into the draft, and the script expanded the inner backtick text again, producing double links;
  lint only reported "unbalanced wikilink brackets", not bad references. The script has added a negative assertion to skip a reference immediately after `[`,
  but the discipline remains: the draft uniformly writes the bare `` `repo@short:path#Lx-Ly` ``, and after saving, check that the source no longer contains
  two consecutive left square brackets immediately followed by a backtick.
- **When the source is in a subdirectory, the citation path must carry the prefix**: example (Redis): the source is in `src/`, so the citation must be written
  `redis@<short>:src/ae.h#Lx-Ly`; following the root-directory style makes them all BAD. After pinning the version, confirm the source root first,
  then fix the citation template.
