# Git: A Code-Level Design Dossier

A code-level study of the design decisions inside Git, pinned to **Git v2.56.1 (commit `03b4152`)**. It is not a Git tutorial and not a source-code walkthrough. Each chapter takes one design decision apart: the problem it solves, the code that implements it, why it was made that way, what it cost, and when you should *not* copy it.

The dossier is written for people who need to design a ledger, a versioned store, an auditable event log, or a configuration system — and who want to borrow Git's structural choices rather than its command-line surface.

## What is in this repository

```
.
├── book/
│   ├── chapters/            # 72 chapters in English Markdown
│   ├── INDEX.md             # chapters grouped by knowledge-entry topic code
│   ├── build_book.py        # assembles chapters into book.html (then PDF)
│   ├── GLOSSARY.md          # terminology used throughout the book
│   ├── git-design-dossier.en.pdf   # English edition
│   ├── git-design-dossier.zh.pdf   # Chinese edition (the only non-English file)
│   └── git-design-dossier.en.html
├── gene/
│   ├── README.md            # index of the CDX methods
│   ├── CDX1..CDX8*.md       # methods for distilling design knowledge from source code
│   ├── TOPIC-CODES.md       # shared topic codes for per-project knowledge entries
│   └── tools/               # helper scripts (code-reference checker)
├── LICENSE                  # CC BY 4.0 for the text and the book
└── LICENSE-MIT              # MIT for the scripts
```

## How to read the book

The book has a fixed shape: a prologue and reading guide, six cross-cutting patterns, seven parts of mechanism chapters, and an epilogue that turns the whole book into an actionable ledger design playbook plus an audit checklist.

1. Start with **Chapter 1, "An Architect's Guide"**, and **Chapter 2, "Design Question Navigator"**. They give the six-layer structure, six invariants, and a review checklist, then map a target system to the chapters that matter for it.
2. Read **Part I** (the six patterns). It is the conceptual frame for everything else; each pattern is short.
3. Read **Parts II–VIII** as needed. Each chapter stands alone and follows the same sections: the problem, code map, key design decisions, reusable conclusions, when not to copy this, for ledger systems, comparison with AOSA, and related chapters.
4. Finish with the **Ledger Design Playbook** (the epilogue) and the **Auditability Checklist** (the appendix).

Every code reference has the form `git@03b4152:path#Lx-Ly` and links to the exact lines in the pinned Git tree. The pin matters: line numbers are valid only for that commit.

## Knowledge entry IDs

Every chapter carries a knowledge-entry ID of the form `GIT-<topic>-<sequence>` and a `topic` code. The prefix is the software segment (`GIT`); the topic code comes from the 22-code table in `gene/TOPIC-CODES.md`; the sequence is zero-padded and counted within the topic. For example, `GIT-ARCH-001` is the first architecture entry and `GIT-DATA-004` is the fourth data-model entry.

In the chapter frontmatter the fields are `kb_id` and `topic`. The `id` field remains the chapter slug because the wiki tooling that maintains the source pages requires `id` to match the file name. `book/INDEX.md` lists all 72 entries grouped by topic code.

## What is `gene/`

`gene` is the method layer. Building the book meant repeatedly asking *how* to turn source code into design knowledge, and recording the reusable answers. The `CDX` files are those methods, from pinning a source version and locating evidence, through verifying references and writing decision cards, to lifting a dossier into architecture patterns.

They are written for both people and agents: an agent that has to produce the same kind of dossier on another codebase can follow them as a procedure.

Per-project knowledge entries use a separate scheme, `<software>-<topic>-<sequence>` (for example `GIT-ARCH-001`). `gene/TOPIC-CODES.md` reproduces the shared topic-code table and the boundary rules; the CDX methods keep their own `CDX<N>` numbering.

## Building the book yourself

```bash
cd book
python3 build_book.py                 # writes git-design-dossier.en.html
weasyprint git-design-dossier.en.html git-design-dossier.en.pdf
```

The script needs `markdown` and `PyYAML`; WeasyPrint produces the PDF.

## Language editions

The book is published in two editions:

- **English** — the primary edition, `book/git-design-dossier.en.pdf` and `book/git-design-dossier.en.html`. The chapter sources in `book/chapters/` are English.
- **Chinese** — a translation of the same 72 chapters, `book/git-design-dossier.zh.pdf`. The Chinese PDF is the only non-English artifact in this repository; everything else — file names, README, `gene/`, chapter Markdown, scripts, commit messages — is in English.

The two editions share the same pinned Git version, chapter order, code references, and conclusions. The English edition is the reference for terminology; `book/GLOSSARY.md` records the choices.

## Evidence boundary

The book only states conclusions that can be supported by the Git source or by documentation inside the source tree. Git does not provide some things a general ledger may need — trusted time, a total order, compliant deletion — and the book names those boundaries instead of inventing designs for them.

## Licensing

- The text, the book, and the `gene/` write-ups are licensed under **Creative Commons Attribution 4.0 International (CC BY 4.0)**. See `LICENSE`.
- The scripts in `gene/tools/` and `book/build_book.py` are licensed under the **MIT License**. See `LICENSE-MIT`.
- Excerpts from the Git source are quoted for commentary and criticism. Git itself is licensed under the **GNU General Public License, version 2 (GPLv2)**. The Git source is not redistributed here; every excerpt links back to the upstream repository at the pinned commit.

Author: Bao Jie.
