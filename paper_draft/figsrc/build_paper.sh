#!/bin/bash
# Build the paper in WSL (pdflatex + bibtex) in a scratch copy so that no build files land in the repository.
SRC=/mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft
B=/tmp/paperbuild
rm -rf $B && mkdir -p $B && cp -r $SRC/main.tex $SRC/references.bib $SRC/sections $SRC/tables $SRC/figures $B/
cd $B
pdflatex -interaction=nonstopmode -halt-on-error main.tex > b1.log 2>&1; echo "pass1 rc=$?"
bibtex main > bib.log 2>&1; grep -i -E "warning|error" bib.log | head
pdflatex -interaction=nonstopmode main.tex > b2.log 2>&1
pdflatex -interaction=nonstopmode main.tex > b3.log 2>&1
grep -n "^!" b1.log b2.log b3.log | head
grep -E "Warning.*(undefined|Citation|Reference)|Overfull" b3.log | sort | uniq -c | head -20
grep "Output written" b3.log
cp main.pdf $SRC/figsrc/_preview_main.pdf
