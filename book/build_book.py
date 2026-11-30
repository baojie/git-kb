#!/usr/bin/env python3
"""Thin shell: build this site's book with memex's shared builder.

All layout and text repairs live in
`$MEMEX_ROOT/wiki/scripts/build_software_book.py`; this site only owns
`local/book/book_config.py` and the preface. Set MEMEX_SCRIPTS or MEMEX_ROOT
if memex is not at ~/work/knowledge/memex.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "book/book_config.py")


def find_builder():
    candidates = []
    if os.environ.get("MEMEX_SCRIPTS"):
        candidates.append(os.environ["MEMEX_SCRIPTS"])
    if os.environ.get("MEMEX_ROOT"):
        candidates.append(os.path.join(os.environ["MEMEX_ROOT"], "wiki", "scripts"))
    candidates.append(os.path.expanduser("~/work/knowledge/memex/wiki/scripts"))
    candidates.append(os.path.join(os.path.dirname(os.path.dirname(ROOT)), "memex", "wiki", "scripts"))
    for d in candidates:
        path = os.path.join(d, "build_software_book.py")
        if os.path.isfile(path):
            return path
    sys.exit("build_software_book.py not found; set MEMEX_SCRIPTS to memex/wiki/scripts")


args = sys.argv[1:]
if not any(a == "--config" or a.startswith("--config=") for a in args):
    args = ["--config", os.environ.get("BOOK_CONFIG", CONFIG), "--root", ROOT] + args
os.execv(sys.executable, [sys.executable, find_builder()] + args)
