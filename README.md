# Git: Knowledge Distilled from the Code

A study of the design decisions inside Git, distilled from the code and pinned to **Git v2.56.1 (commit `03b4152`)**. It is not a Git tutorial and not a source-code walkthrough. Each chapter takes one design decision apart: the problem it solves, the code that implements it, why it was made that way, what it cost, and when you should *not* copy it.

The dossier is written for people who need to design a ledger, a versioned store, an auditable event log, or a configuration system — and who want to borrow Git's structural choices rather than its command-line surface.

## What is in this repository

```
.
├── book/
│   ├── chapters/            # 86 chapters in English Markdown
│   ├── INDEX.md             # chapters grouped by knowledge-entry topic code
│   ├── build_book.py        # assembles chapters into book.html (then PDF)
│   ├── GLOSSARY.md          # terminology used throughout the book
│   ├── git-design-dossier.en.pdf   # English edition
│   ├── git-design-dossier.zh.pdf   # Chinese edition (the only non-English file)
│   └── git-design-dossier.en.html
├── gene/
│   ├── README.md            # what a gene is and how the IDs are numbered
│   ├── GIT-<TOPIC>-<NNN>-<slug>.md   # 60 design genes, one per checklist row
│   └── tools/gene_map.py    # chapter to gene map, and a self-check
├── LICENSE                  # CC BY 4.0 for the text and the book
└── LICENSE-MIT              # MIT for the scripts
```

## How to read the book

The book has a fixed shape: a prologue and reading guide, six cross-cutting patterns, eight parts of mechanism chapters, and an epilogue that turns the whole book into an actionable ledger design playbook plus an audit checklist.

1. Start with **Chapter 1, "An Architect's Guide"**, and **Chapter 2, "Design Question Navigator"**. They give the six-layer structure, six invariants, and a review checklist, then map a target system to the chapters that matter for it.
2. Read **Part I** (the six patterns). It is the conceptual frame for everything else; each pattern is short.
3. Read **Parts II–IX** as needed. Each chapter stands alone and follows the same sections: the problem, code map, key design decisions, reusable conclusions, when not to copy this, for ledger systems, comparison with AOSA, and related chapters.
4. Finish with the **Ledger Design Playbook** (the epilogue) and the **Auditability Checklist** (the appendix).

Every code reference has the form `git@03b4152:path#Lx-Ly` and links to the exact lines in the pinned Git tree. The pin matters: line numbers are valid only for that commit.

## Gene IDs

Every design question in the review checklist has one agent-readable *gene*, with an ID of the form `GIT-<topic>-<sequence>`. The prefix is the software segment (`GIT`); the topic code comes from a shared topic-code scheme; the sequence is zero-padded and counted within the topic. For example, `GIT-DATA-001` is the first data-model gene and `GIT-SEC-008` the eighth security gene.

Chapters do not own these IDs. Each chapter frontmatter has a `genes:` list naming the genes that draw on it, plus the navigation `topic` code inherited from the earlier edition. `book/INDEX.md` groups all 60 genes by topic and links each gene to its chapters.

## What is `gene/`

`gene` holds Git's own design knowledge in the form an agent can reuse: 60 files, one per row of the review checklist. Each gene states the design question, Git's answer, the exact code evidence, the price Git paid, when not to copy it, and the related genes. They are also the map between the book's chapters and the reusable decisions.

The IDs use a shared topic-code scheme maintained outside this repository. `gene/tools/gene_map.py` maps chapters to genes and lints the set (ID and file name agree, topic codes are legal, every checklist row is covered, chapters exist, the body is English, citations are well-formed).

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
- **Chinese** — the same 72 mechanism chapters plus a Chinese overview of the Evolution chapter (73 chapters), `book/git-design-dossier.zh.pdf`. The Chinese PDF is the only non-English artifact in this repository; everything else — file names, README, `gene/`, chapter Markdown, scripts, commit messages — is in English.

The two editions share the same pinned Git version, chapter order, code references, and conclusions; the Chinese edition summarizes the fourteen English Evolution pages in one overview chapter. The English edition is the reference for terminology; `book/GLOSSARY.md` records the choices.

## Evidence boundary

The book only states conclusions that can be supported by the Git source or by documentation inside the source tree. Git does not provide some things a general ledger may need — trusted time, a total order, compliant deletion — and the book names those boundaries instead of inventing designs for them.

## Licensing

- The text, the book, and the `gene/` write-ups are licensed under **Creative Commons Attribution 4.0 International (CC BY 4.0)**. See `LICENSE`.
- The scripts in `gene/tools/` and `book/build_book.py` are licensed under the **MIT License**. See `LICENSE-MIT`.
- Excerpts from the Git source are quoted for commentary and criticism. Git itself is licensed under the **GNU General Public License, version 2 (GPLv2)**. The Git source is not redistributed here; every excerpt links back to the upstream repository at the pinned commit.

Author: Bao Jie.
