#!/bin/bash
cd /mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft/figsrc
export STABLEDOT_DOT_BIN=$HOME/.local/gv12/bin/dot
$STABLEDOT_DOT_BIN -V 2>&1 | grep -q "14.1.2" || { echo "wrong Graphviz"; exit 1; }
python3 fig1_search.py
