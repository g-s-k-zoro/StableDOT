#!/bin/bash
# Build Figure 2 (TikZ) and a PNG preview.
FIG=/mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft
rm -rf /tmp/f2 && mkdir -p /tmp/f2 && cd /tmp/f2 && cp $FIG/figsrc/fig2_pipeline.tex .
pdflatex -interaction=nonstopmode fig2_pipeline.tex > build.log 2>&1
grep -n "^!" build.log | head
cp fig2_pipeline.pdf $FIG/figures/fig2_pipeline.pdf
python3 $FIG/figsrc/pdf2png.py $FIG/figures/fig2_pipeline.pdf $FIG/figures/fig2_pipeline.png 240
