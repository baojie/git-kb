#!/usr/bin/env python3
"""Git design genes: mapping and lint (self-contained copy for this repository).

A gene is one design question from the review checklist in
book/chapters/git-inspired-architecture.md. Its ID is a three-level number,
`GIT-<topic>-<NNN>`; the topic codes come from a shared topic-code scheme
(the topic-code specification is maintained outside this repository).

File name: gene/GIT-<TOPIC>-<NNN>-<slug>.md

Usage (from the repository root):
    python3 gene/tools/gene_map.py map    # chapter -> gene IDs (JSON)
    python3 gene/tools/gene_map.py lint   # check every gene and the coverage
    python3 gene/tools/gene_map.py todo   # checklist rows without a gene

Lint checks: file name vs id, known topic code, checklist_row unique and
1..59, chapters exist in book/chapters, six required sections, English body,
and citation shape. With --src-root PATH (a Git checkout at 03b4152) it also
verifies every cited file and line range.
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CHAPTERS = os.path.join(ROOT, "book", "chapters")
GENE = os.path.join(ROOT, "gene")
HUB = "git-inspired-architecture"
TOTAL_ROWS = 59
SHORT_HASH = "03b4152"
TOPICS = {
    "GUID", "ARCH", "DATA", "STOR", "TXN", "VER", "QRY", "EXEC", "CONC", "MEM",
    "COMM", "DIST", "PERF", "RELY", "SEC", "API", "EXT", "CFG", "OBS", "TEST",
    "EVOL", "PRAC",
}
REQUIRED_SECTIONS = ["## The design question", "## Git's answer", "## Evidence",
                     "## Cost", "## When not to", "## Related genes"]
GENE_ID = re.compile(r"^GIT-([A-Z]+)-(\d{3})-([a-z0-9-]+)$")
CITATION = re.compile(r"`([A-Za-z0-9_.-]+)@([0-9a-f]{7}):([^#`\s]+)#L(\d+)-L(\d+)`")


def parse_frontmatter(text):
    parts = text.split("---", 2)
    if len(parts) != 3:
        raise ValueError("frontmatter delimiters not found")
    meta = {}
    for line in parts[1].split("\n"):
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        meta[key.strip()] = val.strip()
    try:
        meta["checklist_row"] = int(meta.get("checklist_row", ""))
    except ValueError:
        pass
    raw = meta.get("chapters", "[]").strip()
    meta["chapters"] = [s.strip() for s in raw.strip("[]").split(",") if s.strip()]
    return meta, parts[2]


def all_slugs():
    return {os.path.basename(f)[:-3] for f in glob.glob(os.path.join(CHAPTERS, "*.md"))}


def checklist_rows():
    text = open(os.path.join(CHAPTERS, HUB + ".md"), encoding="utf-8").read()
    rows = {}
    for m in re.finditer(r"^\| (\d+) \| (.*?) \| (.*?) \| (.*?) \|$", text, re.M):
        n = int(m.group(1))
        chapters = []
        for slug in re.findall(r"\[\[([^\]|#]+)", m.group(3) + m.group(4)):
            if slug not in chapters:
                chapters.append(slug)
        rows[n] = {"question": m.group(2).strip(), "chapters": chapters}
    return rows


def gene_files():
    files = []
    for f in glob.glob(os.path.join(GENE, "GIT-*.md")):
        m = GENE_ID.match(os.path.basename(f)[:-3])
        if m:
            files.append((f"GIT-{m.group(1)}-{m.group(2)}", f))
    return sorted(files)


def chapter_map():
    out = {s: [] for s in all_slugs()}
    for gid, f in gene_files():
        try:
            meta, _ = parse_frontmatter(open(f, encoding="utf-8").read())
        except Exception:  # noqa: BLE001
            continue
        for slug in meta.get("chapters") or []:
            out.setdefault(slug, []).append(gid)
    for v in out.values():
        v.sort()
    return out


def verify_refs(f, src_root):
    text = open(f, encoding="utf-8").read()
    cites = list(CITATION.finditer(text))
    bad = 0
    for m in cites:
        _, short, path, a, b = (m.group(1), m.group(2), m.group(3),
                                int(m.group(4)), int(m.group(5)))
        if short != SHORT_HASH:
            bad += 1
            continue
        if src_root:
            target = os.path.join(src_root, path)
            if not os.path.isfile(target):
                bad += 1
                continue
            n = len(open(target, encoding="utf-8", errors="replace").read().split("\n"))
            if not (1 <= a <= b <= n):
                bad += 1
    return len(cites), bad


def lint(src_root=None):
    rows = checklist_rows()
    slugs = all_slugs()
    problems = []
    seen_rows = {}
    files = gene_files()
    for gid, f in files:
        name = os.path.basename(f)[:-3]
        m = GENE_ID.match(name)
        if not m:
            problems.append(f"{name}: file name is not GIT-<TOPIC>-<NNN>-<slug>")
            continue
        try:
            meta, body = parse_frontmatter(open(f, encoding="utf-8").read())
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{name}: frontmatter does not parse ({exc})")
            continue
        if meta.get("id") != gid:
            problems.append(f"{name}: id '{meta.get('id')}' != '{gid}'")
        topic = meta.get("topic")
        if topic not in TOPICS:
            problems.append(f"{name}: topic '{topic}' is not a known code")
        elif topic != m.group(1):
            problems.append(f"{name}: topic '{topic}' != file segment '{m.group(1)}'")
        row = meta.get("checklist_row")
        if not isinstance(row, int) or not (1 <= row <= TOTAL_ROWS):
            problems.append(f"{name}: checklist_row {row!r} is not 1..{TOTAL_ROWS}")
        elif row in seen_rows:
            problems.append(f"{name}: checklist_row {row} already used by {seen_rows[row]}")
        else:
            seen_rows[row] = gid
            want = rows.get(row, {}).get("chapters", [])
            got = meta.get("chapters") or []
            for slug in got:
                if slug not in slugs:
                    problems.append(f"{name}: chapter '{slug}' does not exist")
            if sorted(got) != sorted(want):
                problems.append(
                    f"{name}: chapters {got} != checklist row {row} chapters {want}")
        for sec in REQUIRED_SECTIONS:
            if sec not in body:
                problems.append(f"{name}: missing section '{sec}'")
        cjk = re.findall(r"[\u4e00-\u9fff]", re.sub(r"`[^`]*`", "", body))
        if cjk:
            problems.append(f"{name}: {len(cjk)} CJK characters in the body")
        total, bad = verify_refs(f, src_root)
        if total == 0:
            problems.append(f"{name}: no code citations")
        if bad:
            problems.append(f"{name}: {bad}/{total} code citations do not verify")
    for n in range(1, TOTAL_ROWS + 1):
        if n not in seen_rows:
            problems.append(f"checklist row {n} has no gene")
    for p in problems:
        print("✗", p)
    print(f"{len(files)} genes checked, {len(problems)} problems, "
          f"{len(seen_rows)}/{TOTAL_ROWS} checklist rows covered")
    return 1 if problems else 0


def main():
    args = [a for a in sys.argv[1:]]
    src_root = None
    if "--src-root" in args:
        i = args.index("--src-root")
        src_root = args[i + 1]
        del args[i:i + 2]
    cmd = args[0] if args else "map"
    if cmd == "map":
        json.dump({k: v for k, v in sorted(chapter_map().items())}, sys.stdout, indent=1)
        print()
    elif cmd == "lint":
        sys.exit(lint(src_root))
    elif cmd == "todo":
        rows = checklist_rows()
        have = set()
        for _, f in gene_files():
            try:
                meta, _ = parse_frontmatter(open(f, encoding="utf-8").read())
            except Exception:  # noqa: BLE001
                continue
            if isinstance(meta.get("checklist_row"), int):
                have.add(meta["checklist_row"])
        for n, row in sorted(rows.items()):
            if n not in have:
                print(f"{n}\t{row['question']}\t{','.join(row['chapters'])}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
