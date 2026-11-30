#!/usr/bin/env python3
"""GLD skills: mapping and lint.

The single source of truth for "which design question maps to which chapters"
is the review checklist table in the hub page (git-inspired-architecture).
Row N of that table corresponds to skill GLD<N>.

Usage (from the repo root):
    python3 gene/tools/gld_map.py map      # print chapter -> skill codes (JSON)
    python3 gene/tools/gld_map.py lint     # check the GLD gene files
    python3 gene/tools/gld_map.py todo     # list checklist rows without a gene file

Lint checks, for every gene/GLD*.md:
  - frontmatter parses; id == file name; group == GLD; required fields present
  - the number in the id matches a checklist row
  - every chapter slug listed under `chapters:` exists and equals the chapters
    linked from that checklist row
  - the body contains the required section headings
  - the body is English (no CJK characters outside code spans)
"""
import glob
import json
import os
import re
import sys

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PAGES = os.path.join(ROOT, "docs", "wiki", "pages")
GENE = os.path.join(ROOT, "gene")
HUB = "git-inspired-architecture"
GUIDES = ["git-inspired-architecture", "design-question-index",
          "ledger-design-playbook", "auditability-checklist"]
REQUIRED_FIELDS = ["id", "group", "description", "wu", "scope", "applicable",
                   "sources", "tags", "version", "born", "keywords", "question", "chapters"]
REQUIRED_SECTIONS = ["## When to use", "## Questions to settle first", "## What Git does",
                     "## Recommended approach", "## Pitfalls", "## When not to copy this",
                     "## For ledger systems", "## Acceptance checks", "## Evidence"]


def page_path(slug):
    hits = glob.glob(os.path.join(PAGES, "*", slug + ".md"))
    return hits[0] if hits else None


def all_slugs():
    return {os.path.basename(f)[:-3] for f in glob.glob(os.path.join(PAGES, "*", "*.md"))}


def checklist_rows():
    """Return {n: {"question": str, "chapters": [slug, ...]}} parsed from the hub page."""
    text = open(page_path(HUB), encoding="utf-8").read()
    rows = {}
    for m in re.finditer(r"^\| (\d+) \| (.*?) \| (.*?) \| (.*?) \|$", text, re.M):
        n = int(m.group(1))
        chapters = []
        for slug in re.findall(r"\[\[([^\]|#]+)", m.group(3) + m.group(4)):
            if slug not in chapters:
                chapters.append(slug)
        rows[n] = {"question": m.group(2).strip(), "chapters": chapters}
    return rows


def chapter_map():
    """Return {chapter slug: [skill numbers]}."""
    rows = checklist_rows()
    out = {s: [] for s in all_slugs()}
    for n, row in sorted(rows.items()):
        for slug in row["chapters"]:
            out.setdefault(slug, []).append(n)
    return out


def gene_files():
    return sorted(glob.glob(os.path.join(GENE, "GLD[0-9]*.md")),
                  key=lambda f: int(re.match(r"GLD(\d+)", os.path.basename(f)).group(1)))


def lint():
    rows = checklist_rows()
    slugs = all_slugs()
    problems = []
    seen = set()
    for f in gene_files():
        name = os.path.basename(f)[:-3]
        text = open(f, encoding="utf-8").read()
        try:
            _, fm, body = text.split("---", 2)
            meta = yaml.safe_load(fm)
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{name}: frontmatter does not parse ({exc})")
            continue
        n = int(re.match(r"GLD(\d+)", name).group(1))
        seen.add(n)
        for field in REQUIRED_FIELDS:
            if field not in meta:
                problems.append(f"{name}: missing field '{field}'")
        if meta.get("id") != name:
            problems.append(f"{name}: id '{meta.get('id')}' != file name")
        if meta.get("group") != "GLD":
            problems.append(f"{name}: group must be GLD")
        if n not in rows:
            problems.append(f"{name}: no checklist row {n} in the hub page")
            continue
        want = rows[n]["chapters"]
        got = meta.get("chapters") or []
        for slug in got:
            if slug not in slugs:
                problems.append(f"{name}: chapter '{slug}' does not exist")
        if sorted(got) != sorted(want):
            problems.append(f"{name}: chapters {got} != checklist row {n} chapters {want}")
        for sec in REQUIRED_SECTIONS:
            if sec not in body:
                problems.append(f"{name}: missing section '{sec}'")
        prose = re.sub(r"`[^`]*`", "", body)
        cjk = re.findall(r"[\u4e00-\u9fff]", prose)
        if cjk:
            problems.append(f"{name}: {len(cjk)} CJK characters in the body (skills are written in English)")
    for p in problems:
        print("✗", p)
    print(f"{len(gene_files())} GLD genes checked, {len(problems)} problems; "
          f"{len(rows) - len(seen)} checklist rows still without a gene")
    return 1 if problems else 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "map"
    if cmd == "map":
        json.dump({k: v for k, v in sorted(chapter_map().items())}, sys.stdout, indent=1)
        print()
    elif cmd == "lint":
        sys.exit(lint())
    elif cmd == "todo":
        rows = checklist_rows()
        have = {int(re.match(r"GLD(\d+)", os.path.basename(f)).group(1)) for f in gene_files()}
        for n, row in sorted(rows.items()):
            if n not in have:
                print(f"GLD{n}\t{row['question']}\t{','.join(row['chapters'])}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
