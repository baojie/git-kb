#!/usr/bin/env python3
"""Assemble the English chapters into one book (HTML, then PDF via WeasyPrint).

Usage (from the repository root, or from this directory):
    python3 book/build_book.py            # writes book/git-design-dossier.en.html
    weasyprint book/git-design-dossier.en.html book/git-design-dossier.en.pdf

The script only reads chapters; it never edits them. Chapter order is fixed by
PARTS below, and the script fails if the chapter set does not match exactly.
"""
import datetime
import glob
import html
import os
import re
import sys

import markdown
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
CHAPTERS = os.path.join(HERE, "chapters")
OUT = os.path.join(HERE, "git-design-dossier.en.html")
PIN = "03b4152"

PARTS = [
    ("Prologue and Reading Guide",
     "The skeleton and the reading path: six layers, six invariants, and which chapters to read first for the system you are designing.",
     ["git-inspired-architecture", "design-question-index"]),
    ("Part I. Six Patterns",
     "The conceptual frame for the whole book. Carry these six patterns into the mechanism chapters that follow; each chapter is short, and the evidence lives later.",
     ["pattern-content-addressed-store", "pattern-causal-history-dag",
      "pattern-immutable-core-mutable-pointers", "pattern-derived-indexes",
      "pattern-set-reconciliation-sync", "pattern-format-as-contract"]),
    ("Part II. Storage and Data Model",
     "Bottom-up: the records themselves, their pointers, their organization on disk, the discipline of durable and concurrent updates, and the indexes that keep them usable.",
     ["object-model", "hash-function-transition", "human-friendly-ids", "repository-layout",
      "refs-and-index", "refs-reftable-transactions", "index-and-worktree", "lockfile-discipline",
      "durability-fsync", "packfile-and-delta", "multi-pack-index", "commit-graph-reachability",
      "gc-and-repack", "side-tables-commit-slab"]),
    ("Part III. History and Change Semantics",
     "How history is recorded: the graph and merges, who and when for each record, release snapshots, side annotations, metadata, identity normalization, and composition of repositories.",
     ["dag-and-merge", "merge-and-conflict-resolution", "ident-and-time-recording",
      "tags-as-release-records", "notes-and-replace", "trailers-structured-metadata",
      "mailmap-identity-normalization", "resumable-operations-sequencer", "submodules-composition"]),
    ("Part IV. Querying History and Tools",
     "What can be asked once history exists: general traversal first, tools built on it next, and finally whether mistakes can be undone.",
     ["revision-walk-and-pathspec", "rename-detection", "patch-id-change-identity",
      "blame-line-attribution", "bisect-debugging-as-query", "undo-safety-net"]),
    ("Part V. Synchronization and Interoperability",
     "How data moves between copies and systems: the online protocol, concurrency control for writes, not fetching everything, offline distribution, export, import, and bridging.",
     ["transport-protocol", "push-concurrency-control", "partial-clone-promisor",
      "bundles-offline-transport", "patch-interchange-format",
      "archive-reproducible-export", "content-filters-streaming",
      "fast-import-interop", "remote-helpers"]),
    ("Part VI. Security and Trust",
     "Three dimensions in turn: is the source trustworthy, is the content dangerous, is the volume bounded; then signatures, credentials, and multitenancy boundaries.",
     ["repository-discovery-trust", "path-and-input-security", "resource-limits-untrusted-input",
      "signatures-and-trust", "credential-helpers", "ref-namespaces-multitenancy"]),
    ("Part VII. Scale and Performance",
     "After repositories and teams grow: materialize only part, ask only for changes, support several working sessions, parallelize, maintain in the background, and package recommended defaults.",
     ["sparse-checkout-and-cone", "fsmonitor-and-untracked-cache", "worktrees-shared-repo",
      "parallelism-model", "background-maintenance-scheduling", "scalar-opinionated-defaults"]),
    ("Part VIII. Engineering Practice and Conventions",
     "The discipline that keeps a codebase alive for twenty years: interface layers, configuration and policy, extension points, error handling, portability, testing, observability, and evolution.",
     ["plumbing-porcelain", "batch-interfaces-for-machines", "config-system",
      "attributes-per-path-policy", "hooks", "error-handling-conventions", "c-api-hygiene",
      "portability-compat-layer", "test-harness", "observability-trace2",
      "diagnostics-supportability", "evolution-and-deprecation"]),
    ("Epilogue and Appendix",
     "Bring the book back to the reader's actions: the ledger design playbook as the epilogue and the audit checklist as the appendix.",
     ["ledger-design-playbook", "auditability-checklist"]),
]

PREFACE = """
<p>This book answers one question: <strong>if you are designing a system that needs a ledger or
version control, what can you learn from Git's design?</strong> It is neither a Git tutorial nor a
source-code walkthrough. It takes Git's design decisions apart one by one and explains the problem
each one solves, why it was made that way, what it cost, and when you should not copy it.</p>

<p><strong>Evidence boundary.</strong> Every conclusion in the book is supported by the Git source or
by documentation inside the source tree. All code references point to the same version: Git v2.56.1
(commit 03b4152). A marker of the form <code>path#L10-L20</code> in the text is a clickable link to
the corresponding lines of that version. The source is a shallow clone, so historical questions such
as "when was a mechanism introduced" are outside this book's scope. Where Git does not provide
something a ledger may need — trusted time, a total order, compliant deletion — the book names the
boundary instead of inventing a design.</p>

<p><strong>Every chapter has the same structure:</strong> an introduction; the problem it solves; a
code map; key design decisions (each split into approach, why, and cost); reusable conclusions and
"when not to copy this"; in most chapters, a section on using the idea in a ledger; a comparison with
AOSA (the Git chapter of <em>Architecture of Open Source Applications</em>); and related chapters.
Readers in a hurry can read only "Reusable conclusions", "When not to copy this", and "For ledger
systems" in each chapter.</p>

<p><strong>What the markers mean.</strong> "verified against this source, not run" means the
conclusion was derived step by step from the source, with a reference at every step, but was not
confirmed by compiling and running it. "inferred, not measured" means it follows from an algorithm or
definition and would need a benchmark to confirm. "inferred from the code" means a motive read out of
the code, not a motive stated in the source. "outside this codebase" marks an analogy or common
knowledge from beyond this source tree.</p>

<p><strong>How to read it.</strong> The prologue gives the six-layer structure and a review checklist.
The six patterns in Part I are the skeleton of the whole book. Parts II through VIII supply evidence
and detail and can be read on demand. The epilogue, "Ledger Design Playbook", walks through one
record from creation to archive and sorts the conclusions into three columns: copy as is, change, and
add yourself. Ledger designers can read the prologue and the epilogue first, then follow the
epilogue's pointers back into the relevant chapters.</p>

<p><strong>About this edition.</strong> This is an English translation of a preview assembled directly
from the chapter sources in book order, before a full editorial pass. The chapters were originally
written to be read independently, so adjacent chapters occasionally repeat a point. Terminology has
been unified against <code>GLOSSARY.md</code>.</p>
"""

CSS = """
@page { size: A4; margin: 22mm 20mm 22mm 20mm;
  @bottom-center { content: counter(page); font-family: "DejaVu Sans", sans-serif; font-size: 9pt; color: #666; }
  @top-right { content: string(chapter); font-family: "DejaVu Sans", sans-serif; font-size: 8.5pt; color: #888; } }
@page :first { @bottom-center { content: none } @top-right { content: none } }
@page front { @top-right { content: none } }
html { font-family: "DejaVu Serif", "Liberation Serif", "Noto Serif", serif; font-size: 10.5pt; line-height: 1.65; color: #1a1a1a; }
body { margin: 0; }
h1,h2,h3,h4,.part-title,.toc-part,.cover h1 { font-family: "DejaVu Sans", "Liberation Sans", "Noto Sans", sans-serif; }
code, pre { font-family: "DejaVu Sans Mono", "Liberation Mono", monospace; font-size: 0.84em; }
code { background: #f3f1ee; padding: 0 .2em; border-radius: 2px; overflow-wrap: anywhere; }
pre { background: #f6f4f1; padding: .7em .9em; border-radius: 3px; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.45; }
pre code { background: none; padding: 0; }
a { color: inherit; text-decoration: none; }
a.ref code { color: #9a3412; background: none; padding: 0; font-size: 0.8em; }
a.xref { color: #1d4ed8; }
a.xref::after { content: " (p. " target-counter(attr(href), page) ")"; color: #777; font-size: 0.85em; }
p { margin: .55em 0; text-align: justify; hyphens: auto; }
ul,ol { margin: .5em 0; padding-left: 1.5em; }
li { margin: .25em 0; }
table { border-collapse: collapse; width: 100%; margin: .9em 0; font-size: 0.88em; line-height: 1.5; }
th,td { border: 0.5pt solid #bbb; padding: .35em .5em; vertical-align: top; text-align: left; overflow-wrap: anywhere; }
th { background: #f0ede8; font-weight: 600; }
blockquote { margin: .8em 0; padding: .1em 1em; border-left: 3px solid #c2410c; color: #444; }

.cover { page: front; height: 240mm; display: flex; flex-direction: column; justify-content: center; }
.cover h1 { font-size: 34pt; line-height: 1.2; margin: 0 0 .4em; color: #111; }
.cover .sub { font-size: 14pt; color: #444; margin-bottom: 3em; }
.cover .meta { font-size: 10.5pt; color: #666; line-height: 1.9; }
.cover .rule { width: 60mm; height: 3px; background: #c2410c; margin: 1.2em 0 1.6em; }

.front { page: front; break-before: page; }
.front h1 { font-size: 20pt; margin: 0 0 1em; string-set: chapter ""; }
.toc-part { font-size: 11.5pt; font-weight: 700; margin: 1.1em 0 .3em; color: #9a3412; }
.toc ol { list-style: none; padding: 0; margin: 0; }
.toc li { margin: .12em 0; font-size: 10pt; display: flex; }
.toc li a { flex: 1; }
.toc li a::after { content: leader(dotted) target-counter(attr(href), page); color: #555; }
.toc .num { width: 2.8em; color: #777; flex: none; }

.part { break-before: page; page: front; height: 230mm; display: flex; flex-direction: column; justify-content: center; }
.part-title { font-size: 26pt; color: #111; margin: 0 0 .6em; string-set: chapter ""; }
.part-why { font-size: 12pt; color: #444; max-width: 130mm; line-height: 1.75; }
.part ol { margin-top: 2em; color: #555; font-size: 10.5pt; list-style: none; padding: 0; }

.chapter { break-before: page; }
.chapter > h1 { font-size: 19pt; line-height: 1.3; margin: 0 0 .5em; string-set: chapter attr(data-run); }
.chapter > h1 .cn { display: block; font-size: 10.5pt; color: #9a3412; font-weight: 600; margin-bottom: .5em; letter-spacing: .05em; }
.abstract { font-size: 9.6pt; color: #444; background: #f7f5f2; border-left: 3px solid #c2410c; padding: .7em 1em; margin: .8em 0 1.4em; line-height: 1.6; }
h2 { font-size: 13.5pt; margin: 1.6em 0 .5em; padding-bottom: .15em; border-bottom: 0.5pt solid #ccc; break-after: avoid; }
h3 { font-size: 11.5pt; margin: 1.3em 0 .35em; break-after: avoid; }
h4 { font-size: 10.5pt; margin: 1em 0 .3em; break-after: avoid; }
"""


def load_pages():
    pages = {}
    for f in glob.glob(os.path.join(CHAPTERS, "*.md")):
        slug = os.path.basename(f)[:-3]
        text = open(f, encoding="utf-8").read()
        _, fm, body = text.split("---", 2)
        meta = yaml.safe_load(fm)
        pages[slug] = (meta, body.strip())
    return pages


def convert(body, labels):
    # Turn chapter cross-references into in-book links.
    def xref(m):
        slug = m.group(1).split("|")[0].strip()
        if slug not in labels:
            return slug
        return f'<a class="xref" href="#ch-{slug}">{html.escape(short(labels[slug]))}</a>'

    body = re.sub(r"\[\[([^\]]+)\]\]", xref, body)
    # Code references: drop the repeated version prefix, keep a clickable link.
    body = re.sub(
        r"\[`git@%s:([^`]+)`\]\((https://github\.com/[^)]+)\)" % PIN,
        lambda m: f'<a class="ref" href="{m.group(2)}"><code>{html.escape(m.group(1))}</code></a>',
        body,
    )
    return markdown.markdown(body, extensions=["tables", "fenced_code", "sane_lists"])


def short(label):
    """Chapter name for a cross-reference: keep it short but not meaninglessly short."""
    head = re.split(r"[:;]", label, maxsplit=1)[0]
    return head if len(label) > 40 and len(head) >= 8 else label


def main():
    pages = load_pages()
    order = [s for _, _, ss in PARTS for s in ss]
    missing = sorted(set(pages) - set(order))
    extra = sorted(set(order) - set(pages))
    dup = sorted({s for s in order if order.count(s) > 1})
    if missing or extra or dup:
        sys.exit(f"Chapter order does not match the chapter set: unplaced {missing}; "
                 f"missing {extra}; duplicated {dup}")
    labels = {s: pages[s][0]["label"] for s in pages}
    today = datetime.date.today().isoformat()

    parts_html, toc_html, n = [], [], 0
    for title, why, slugs in PARTS:
        toc_html.append(f'<div class="toc-part">{html.escape(title)}</div><ol>')
        items = []
        chapters = []
        for s in slugs:
            n += 1
            meta, body = pages[s]
            label = meta["label"]
            run = f'Chapter {n}'
            toc_html.append(
                f'<li><span class="num">{n}</span><a href="#ch-{s}">{html.escape(label)}</a></li>')
            items.append(f"<li>Chapter {n}. {html.escape(label)}</li>")
            desc = html.escape(str(meta.get("description", "")))
            chapters.append(
                f'<section class="chapter" id="ch-{s}"><h1 data-run="{html.escape(run)}. {html.escape(label)}">'
                f'<span class="cn">{html.escape(run)}</span>{html.escape(label)}</h1>'
                + (f'<div class="abstract">{desc}</div>' if desc else "")
                + convert(body, labels) + "</section>")
        toc_html.append("</ol>")
        parts_html.append(
            f'<section class="part"><div class="part-title">{html.escape(title)}</div>'
            f'<div class="part-why">{html.escape(why)}</div><ol>{"".join(items)}</ol></section>'
            + "".join(chapters))

    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Git: The Design of a Chained Ledger</title><style>{CSS}</style></head><body>
<section class="cover"><h1>Git: The Design of a Chained Ledger</h1><div class="rule"></div>
<div class="sub">Architectural lessons distilled from the Git source,<br>for people designing ledgers and versioned systems</div>
<div class="meta">Evidence version: Git v2.56.1 (03b4152)<br>{n} chapters &middot; English edition &middot; {today}</div></section>
<section class="front"><h1>Preface</h1>{PREFACE}</section>
<section class="front toc"><h1>Contents</h1>{"".join(toc_html)}</section>
{"".join(parts_html)}
</body></html>"""
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write(doc)
    print(f"{n} chapters -> {os.path.relpath(OUT, HERE)} ({len(doc)//1024} KB)")


if __name__ == "__main__":
    main()
