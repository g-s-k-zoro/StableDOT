#!/usr/bin/env python3
"""Compare B2 ordering idioms (minlen=0 vs local rank=same) on multi-rank graphs."""
from metrics import render_dot, compute_pair_metrics

gt = """digraph G {
  a0 -> b0; a0 -> b1; a0 -> b2;
  b0 -> c0; b1 -> c1; b2 -> c2;
  c0 -> d0; c1 -> d0; c2 -> d0;
}"""

# G_{t+1} adds shortcut b2 -> c0 and reorders declarations so b2 flips left
gt1 = """digraph G {
  a0 -> b2; a0 -> b1; a0 -> b0;
  b2 -> c0;
  b2 -> c2; b1 -> c1; b0 -> c0;
  c2 -> d0; c1 -> d0; c0 -> d0;
}"""

lt = render_dot(gt)
l_b0 = render_dot(gt1)

# Extract adjacent pairs on each rank
invis_minlen0 = []
invis_ranksame = []
for rg in lt.rank_groups:
    for i in range(len(rg) - 1):
        u, v = rg[i], rg[i + 1]
        invis_minlen0.append(f'  {u} -> {v} [style=invis, minlen=0, stabledot_invis="true"];')
        invis_ranksame.append(f'  {{rank=same; {u}; {v};}}')
        invis_ranksame.append(f'  {u} -> {v} [style=invis, stabledot_invis="true"];')

s_minlen0 = gt1.replace("}", "\n" + "\n".join(invis_minlen0) + "\n}")
s_ranksame = gt1.replace("}", "\n" + "\n".join(invis_ranksame) + "\n}")

l_m0 = render_dot(s_minlen0)
l_rs = render_dot(s_ranksame)

print("Lt rank_groups:", lt.rank_groups)
print("B0:", compute_pair_metrics(lt, l_b0, l_b0))
print("B2 (minlen=0 only):", compute_pair_metrics(lt, l_m0, l_b0))
print("B2 (rank=same + invis):", compute_pair_metrics(lt, l_rs, l_b0))
