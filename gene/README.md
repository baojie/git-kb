# Genes

A *gene* is one reusable design decision from Git, written for an agent that has to design a ledger, a versioned store, an auditable event log, or a configuration system. There are 59 genes, one per row of the review checklist in [`book/chapters/git-inspired-architecture.md`](../book/chapters/git-inspired-architecture.md).

Each gene answers six questions:

- **The design question** — what decision is being made, and what tension forces it.
- **Git's answer** — the mechanism Git uses, named at the level of functions and files.
- **Evidence** — exact citations of the form `git@03b4152:path#Lx-Ly`, valid only at commit `03b4152` (Git v2.56.1).
- **Cost** — what Git pays for this choice.
- **When not to** — where the advice does not apply.
- **Related genes** — the neighbours worth reading next.

## Numbering

A gene ID has the form `GIT-<topic>-<sequence>`: the software segment `GIT`, one topic code from a shared topic-code scheme (22 codes such as `ARCH`, `DATA`, `SEC`, `EVOL`), and a zero-padded sequence counted within that topic and never reused. The file name is `GIT-<topic>-<sequence>-<slug>.md` and repeat the ID's prefix.

The topic codes and their boundary rules are defined by that shared topic-code scheme, not by this repository; `README` and `book/INDEX.md` only use the codes.

## Chapters and genes

Chapters do not own IDs. Each chapter in `book/chapters/` lists the genes that draw on it in its frontmatter:

```yaml
topic: DATA
genes: [GIT-DATA-001, GIT-DATA-002]
```

[`book/INDEX.md`](../book/INDEX.md) is the reverse index: genes grouped by topic, each linked to its chapters.

## Checking the set

```bash
python3 gene/tools/gene_map.py map     # chapter -> gene IDs
python3 gene/tools/gene_map.py lint    # IDs, topics, coverage, chapters, English, citations
python3 gene/tools/gene_map.py todo    # checklist rows still without a gene
```

`lint --src-root /path/to/git-at-03b4152` also checks every cited file and line range against a checkout of the pinned tree.
