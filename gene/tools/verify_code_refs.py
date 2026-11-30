"""CDX3 companion: expand `git@SHORT:path#La-Lb` in a draft into GitHub links (short hash) and verify each one.

Usage: python3 -I gene/tools/verify_code_refs.py SRC_ROOT FULLHASH in.md out.md
- missing file / short-hash mismatch / line out of range -> counts as bad, exit code 1
- each ref prints the content of its start and end lines, so a human can confirm "the start line is meaningful and the end line is a proper close"
- a single-line ref is written #L12-L12 (the regex accepts only the range form)
- the link template is hard-coded to github.com/git/git for now; change the URL in rep() when using another repo
"""
import re, sys, pathlib
root, full, src, dst = sys.argv[1:5]
short = full[:7]
pat = re.compile(r'`git@([0-9a-f]{7}):([^#`\s]+)#L(\d+)-L(\d+)`')
text = pathlib.Path(src).read_text(encoding='utf-8')
bad = 0; n = 0
def rep(m):
    global bad, n
    s, path, a, b = m.group(1), m.group(2), int(m.group(3)), int(m.group(4))
    n += 1
    f = pathlib.Path(root, path)
    if s != short or not f.is_file():
        print('BAD', m.group(0)); bad += 1; return m.group(0)
    lines = f.read_text(encoding='utf-8', errors='replace').split('\n')
    if not (1 <= a <= b <= len(lines)):
        print('RANGE', m.group(0), len(lines)); bad += 1
    else:
        print(f'{path}#L{a}-L{b}: {lines[a-1].strip()[:70]}  ...  {lines[b-1].strip()[:50]}')
    return f'[`git@{s}:{path}#L{a}-L{b}`](https://github.com/git/git/blob/{s}/{path}#L{a}-L{b})'
out = pat.sub(rep, text)
pathlib.Path(dst).write_text(out, encoding='utf-8')
print(f'refs={n} bad={bad}')
sys.exit(1 if bad else 0)
