#!/usr/bin/env python3
"""Build arxiv_submission/: a single-file main.tex (all \\input files inlined), main.bbl from the last build, and the vector PDF
figures that main.tex actually uses. Usage: python3 make_arxiv.py <dir with main.bbl>"""
import re
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
DST = SRC.parent / "arxiv_submission"
bbl = Path(sys.argv[1]) / "main.bbl"
assert bbl.exists(), bbl


def inline(text):
    def rep(m):
        path = SRC / (m.group(1) + ("" if m.group(1).endswith(".tex") else ".tex"))
        return "\n" + inline(path.read_text(encoding="utf-8").rstrip("\n")) + "\n"
    return re.sub(r"\\input\{([^}]+)\}", rep, text)


flat = inline((SRC / "main.tex").read_text(encoding="utf-8"))
figs = sorted(set(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", flat)))
assert all(f.endswith(".pdf") for f in figs), figs
for f in figs:
    assert (SRC / f).exists(), f
DST.mkdir(exist_ok=True)
(DST / "figures").mkdir(exist_ok=True)
for old in (DST / "figures").glob("*"):
    if f"figures/{old.name}" not in figs:
        old.unlink()
for f in figs:
    shutil.copy2(SRC / f, DST / f)
(DST / "main.tex").write_text(flat, encoding="utf-8")
shutil.copy2(bbl, DST / "main.bbl")
print("main.tex", len(flat), "chars; figures:", [Path(f).name for f in figs])
