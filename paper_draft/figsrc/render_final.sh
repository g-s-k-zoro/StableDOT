#!/bin/bash
# Final Figure 1: 'cache -> auth' inserted as the first edge line; before-file declaration order from shuffle seed 10.
cd /mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft/figsrc
export STABLEDOT_DOT_BIN=$HOME/.local/gv12/bin/dot
python3 fig1_render.py --kind edge --edit "cache -> auth" --seed 10 --ins start --out /mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft/figures --name fig1_illustration
diff /mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft/figures/fig1_illustration_gt.dot /mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft/figures/fig1_illustration_gt1.dot
cat /mnt/c/Users/ghana/Desktop/arXivAttempts/paper_draft/figures/fig1_illustration_gt1.dot
