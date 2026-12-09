#!/usr/bin/env python3
"""Search for a small (<= 8 node) illustrative DOT edit for paper Figure 1.

For each candidate one-line edit of a small service graph we run the repository's own methods
(B0, B1, B4, B6c_guard) with real Graphviz and keep the edits whose behaviour matches the story:

  * B0 (default `dot`)  : left-to-right order of sibling nodes flips, and nodes shift;
  * B4 (pin everything) : at least one extra crossing, or visible distortion;
  * B6c_guard           : keeps the order (R_ord = 1) with no extra crossings and a real intermediate layout.

Thresholds are the constants in SELECT below, so the choice is reproducible.
Usage (WSL):  STABLEDOT_DOT_BIN=~/.local/gv12/bin/dot python3 fig1_search.py
"""
from __future__ import annotations

import itertools
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "stabledot-killtest"))
os.environ.setdefault("STABLEDOT_DOT_BIN", "/home/avalopizzaro/.local/gv12/bin/dot")

from methods import run_all_methods  # noqa: E402

BASE7 = [("web", "api"), ("api", "auth"), ("api", "orders"), ("api", "search"),
         ("orders", "db"), ("search", "cache"), ("auth", "db")]
NODES8 = ["web", "api", "auth", "orders", "search", "db", "cache", "queue"]
BASE8 = BASE7 + [("orders", "queue")]

SELECT = dict(b0_rord_max=0.60, b0_dpos_min=0.10, b4_dcross_min=1, guard_rord_min=0.99, guard_dcross_max=0)


def ordered_pair(base, new_edge, order_seed=None, ins="end"):
    """Declaration order of the 'before' file (shuffled by seed) and the 'after' file = before + ONE inserted line
    (at the end, the start, or the middle of the edge list). The edit is therefore a true one-line diff."""
    es = list(base)
    if order_seed is not None:
        random.Random(order_seed).shuffle(es)
    k = {"end": len(es), "start": 0, "mid": len(es) // 2}[ins]
    return es, es[:k] + [new_edge] + es[k:]


def dot_text(edges, order_seed=None):
    es = list(edges)  # already in final declaration order (see ordered_pair); order_seed kept for compatibility
    body = "\n".join(f"  {u} -> {v};" for u, v in es)
    return (f'digraph G {{\n  nodesep=0.22; ranksep=0.38;\n'
            f'  node [shape=box, fontsize=10, width=0.4, height=0.27, margin="0.06,0.03"];\n{body}\n}}\n')


def candidates():
    # (a) one added edge among the 8 nodes of BASE8
    for u, v in itertools.permutations(NODES8, 2):
        if (u, v) in BASE8 or (v, u) in BASE8:
            continue
        yield ("edge", f"{u} -> {v}", BASE8, BASE8 + [(u, v)])
    # (b) one new node `billing` attached with one edge to a BASE7 node
    for x in ["api", "auth", "orders", "search", "db", "cache"]:
        yield ("node-child", f"{x} -> billing", BASE7, BASE7 + [(x, "billing")])
    for x in ["auth", "orders", "search", "db", "cache"]:
        yield ("node-parent", f"billing -> {x}", BASE7, BASE7 + [("billing", x)])


def summarize(out):
    def g(m, k):
        v = out[m].metrics.get(k)
        return None if v is None else round(float(v), 4)
    row = {}
    for m in ("B0", "B1", "B4", "B6c_guard"):
        row[m] = {k: g(m, k) for k in ("d_pos", "r_order", "q_cross", "delta_cross", "q_area_dist")}
        row[m]["calls"] = out[m].dot_calls
    return row


def ok(row):
    b0, b4, gd = row["B0"], row["B4"], row["B6c_guard"]
    if None in (b0["r_order"], b4["delta_cross"], gd["r_order"], gd["delta_cross"], b0["d_pos"]):
        return False
    return (b0["r_order"] <= SELECT["b0_rord_max"] and b0["d_pos"] >= SELECT["b0_dpos_min"]
            and b4["delta_cross"] >= SELECT["b4_dcross_min"]
            and gd["r_order"] >= SELECT["guard_rord_min"] and gd["delta_cross"] <= SELECT["guard_dcross_max"]
            and gd["d_pos"] < b0["d_pos"] * 0.6)


def work(task):
    kind, label, base, new, sd, ins = task
    b_ord, n_ord = ordered_pair(base, new[-1], sd, ins)
    try:
        out = run_all_methods(dot_text(b_ord), dot_text(n_ord), run_b6b=False, preserve_raw_order=True)
    except Exception:  # noqa: BLE001
        return None
    row = summarize(out)
    return dict(kind=kind, edit=label, order_seed=sd, ins=ins, ok=ok(row), **row)


def main():
    from multiprocessing import Pool
    seeds = [None] + list(range(1, 13))
    tasks = [(k, l, b, n, sd, ins) for (k, l, b, n) in candidates() for sd in seeds for ins in ("end", "start", "mid")]
    results = []
    with Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
        for rec in pool.imap_unordered(work, tasks, chunksize=8):
            if rec is None:
                continue
            results.append(rec)
            if rec["ok"]:
                print("HIT", rec["kind"], rec["edit"], "seed", rec["order_seed"], rec["ins"], flush=True)
    (Path(__file__).parent / "fig1_search_results.json").write_text(json.dumps(results, indent=1))
    print("runs", len(results), "hits", sum(r["ok"] for r in results))


if __name__ == "__main__":
    main()
