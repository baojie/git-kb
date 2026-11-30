#!/usr/bin/env python3
"""CDX3 companion: expand `repo@SHORT:path#La-Lb` citations into links and verify them.

Usage:
    python3 -I gene/tools/verify_code_refs.py SRC_ROOT FULLHASH in.md out.md \\
        [--repo-url https://github.com/<owner>/<repo>]

Behavior:
    - missing file / short-hash mismatch / out-of-range line numbers -> count as bad, exit 1
    - prints the first and last line of every range so a human can check that the
      start is meaningful and the end is a proper closing
    - a single-line citation is written `#L12-L12` (the regex only accepts ranges)
    - citations already wrapped in a markdown link (`[`repo@...`](url)`) are skipped,
      so running the script on an expanded draft does not double-expand it
    - with --repo-url, citations are replaced by markdown links in the output file;
      without it the output file keeps the bare citations (verification only)
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

CITATION = re.compile(r"(?<!\[)`([A-Za-z0-9_.-]+)@([0-9a-f]{7}):([^#`\s]+)#L(\d+)-L(\d+)`")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src_root", help="root of the checked-out source tree")
    ap.add_argument("full_hash", help="full commit hash the citations are pinned to")
    ap.add_argument("src", help="input markdown draft")
    ap.add_argument("dst", help="output markdown file")
    ap.add_argument("--repo-url", help="repository URL, e.g. https://github.com/git/git")
    args = ap.parse_args()

    root = pathlib.Path(args.src_root)
    full = args.full_hash.strip()
    short = full[:7]
    text = pathlib.Path(args.src).read_text(encoding="utf-8")

    bad = 0
    total = 0

    def replace(m: re.Match[str]) -> str:
        nonlocal bad, total
        token, s, path, a, b = m.group(1), m.group(2), m.group(3), int(m.group(4)), int(m.group(5))
        total += 1
        f = pathlib.Path(root, path)
        if s != short:
            print(f"BAD hash {s} != {short}: {m.group(0)}")
            bad += 1
            return m.group(0)
        if not f.is_file():
            print(f"BAD file: {m.group(0)}")
            bad += 1
            return m.group(0)
        lines = f.read_text(encoding="utf-8", errors="replace").split("\n")
        if not (1 <= a <= b <= len(lines)):
            print(f"RANGE {m.group(0)} (file has {len(lines)} lines)")
            bad += 1
            return m.group(0)
        print(f"{path}#L{a}-L{b}: {lines[a - 1].strip()[:70]}  ...  {lines[b - 1].strip()[:50]}")
        if not args.repo_url:
            return m.group(0)
        url = f"{args.repo_url.rstrip('/')}/blob/{s}/{path}#L{a}-L{b}"
        return f"[`{token}@{s}:{path}#L{a}-L{b}`]({url})"

    out = CITATION.sub(replace, text)
    pathlib.Path(args.dst).write_text(out, encoding="utf-8")
    print(f"refs={total} bad={bad}")
    if not args.repo_url:
        print("note: --repo-url not given; citations were verified but not expanded", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
