#!/bin/bash
# Final pipeline: regenerate tables/figures, check numbers, build the paper, flatten into arxiv_submission/, test-compile the package.
set -e
cd /mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft/figsrc
python3 make_tables.py && python3 make_appendix_tables.py && python3 make_appendix_D.py && python3 check_numbers.py
bash build_paper.sh
python3 make_arxiv.py /tmp/paperbuild
rm -rf /tmp/arxivtest && mkdir /tmp/arxivtest && cp -r /mnt/c/Users/ghana/Desktop/arXivAttempts/arxiv_submission/* /tmp/arxivtest/ && cd /tmp/arxivtest
for i in 1 2 3; do pdflatex -interaction=nonstopmode main.tex > t$i.log 2>&1 || true; done
grep -E "Output written" t3.log
echo "undefined refs/citations in package build:"; grep -c -E "Citation .* undefined|Reference .* undefined|undefined references" t3.log || true
echo "LaTeX errors:"; grep -c "^!" t3.log || true
ls -la /tmp/arxivtest/figures | awk '{print $5, $9}' | tail -n +4
cp /tmp/arxivtest/main.pdf /mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft/figsrc/_arxiv_test.pdf
