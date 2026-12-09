#!/usr/bin/env python3
"""Render paper Figure 1 (small illustrative example) from real Graphviz 14.1.2 layouts.

Every panel is computed, not drawn by hand: (a) L_t, (b) B0 default re-render, (c) B4 pin everything,
(d) B6c_guard (StableDOT), all from the repository's own method code and `dot -Tjson`.

Usage (WSL): python3 fig1_render.py --kind edge --edit "auth -> search" --seed 4 [--out DIR]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "stabledot-killtest"))
sys.path.insert(0, str(HERE))
DOT_BIN = os.environ.setdefault("STABLEDOT_DOT_BIN", "/home/avalopizzaro/.local/gv12/bin/dot")
ver = subprocess.run([DOT_BIN, "-V"], capture_output=True, text=True)
VERSION = (ver.stdout + ver.stderr).strip()
assert "14.1.2" in VERSION, VERSION

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402
import numpy as np  # noqa: E402

import fig1_search as fs  # noqa: E402
from metrics import render_dot  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
RED = "#D55E00"


def position_fill(lt):
    order = sorted(lt.nodes.values(), key=lambda n: (round(n.x, 1), -n.y, n.name))
    cmap = matplotlib.colormaps["viridis"]
    fill = {}
    for i, nd in enumerate(order):
        t = 0.05 + 0.90 * i / max(1, len(order) - 1)
        r, g, b, _ = cmap(t)
        r, g, b = (0.62 * c + 0.38 for c in (r, g, b))  # lighten so labels stay readable
        fill[nd.name] = (r, g, b)
    return fill


def lum(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def extent(lay):
    xs0 = [n.x - n.w / 2 for n in lay.nodes.values()]
    xs1 = [n.x + n.w / 2 for n in lay.nodes.values()]
    ys0 = [n.y - n.h / 2 for n in lay.nodes.values()]
    ys1 = [n.y + n.h / 2 for n in lay.nodes.values()]
    for e in lay.visible_edges:
        for poly in e.polylines:
            for x, y in poly:
                xs0.append(x); xs1.append(x); ys0.append(y); ys1.append(y)
    return min(xs0), min(ys0), max(xs1), max(ys1)


def crossing_points(lay):
    """Intersection points of visible edges that share no endpoint (same rule as the crossing metric)."""
    segs = []
    for e in lay.visible_edges:
        for poly in e.polylines:
            for p, q in zip(poly[:-1], poly[1:]):
                segs.append((e.src_name, e.dst_name, p, q))
    pts = []
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            a, b = segs[i], segs[j]
            if {a[0], a[1]} & {b[0], b[1]}:
                continue
            (x1, y1), (x2, y2), (x3, y3), (x4, y4) = a[2], a[3], b[2], b[3]
            d = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
            if abs(d) < 1e-9:
                continue
            t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / d
            s = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / d
            if 0 <= t <= 1 and 0 <= s <= 1:
                pts.append((x1 + t * (x2 - x1), y1 + t * (y2 - y1)))
    return pts


def draw(ax, lay, fill, new_nodes, edit, dims, fs_pt):
    x0, y0, x1, y1 = extent(lay)
    W, H = dims
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ax.set_xlim(cx - W / 2, cx + W / 2)
    ax.set_ylim(cy - H / 2, cy + H / 2)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")
    for e in lay.visible_edges:
        is_edit = (e.src_name, e.dst_name) == edit
        col = RED if is_edit else "#555555"
        lw = 1.5 if is_edit else 0.7
        for poly in e.polylines:
            if len(poly) < 2:
                continue
            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            ax.plot(xs[:-1], ys[:-1], color=col, lw=lw, solid_capstyle="round", zorder=3 if is_edit else 1)
            ax.annotate("", xy=poly[-1], xytext=poly[-2],
                        arrowprops=dict(arrowstyle="-|>", color=col, lw=0, mutation_scale=7 if is_edit else 5,
                                        shrinkA=0, shrinkB=0), zorder=3 if is_edit else 1)
    for (px, py) in crossing_points(lay):
        ax.add_patch(matplotlib.patches.Circle((px, py), 5.0, facecolor="none", edgecolor="#000000", lw=1.0, zorder=5))
    for name, n in lay.nodes.items():
        new = name in new_nodes
        fc = (1, 1, 1) if new else fill[name]
        ax.add_patch(FancyBboxPatch((n.x - n.w / 2, n.y - n.h / 2), n.w, n.h,
                                    boxstyle="round,pad=0,rounding_size=%.1f" % (min(n.w, n.h) * 0.2),
                                    facecolor=fc, edgecolor="#111111", lw=0.9 if new else 0.6,
                                    linestyle=(0, (2.4, 1.5)) if new else "solid", zorder=2))
        ax.text(n.x, n.y, name, fontsize=fs_pt, ha="center", va="center",
                color="white" if (not new and lum(fc) < 0.42) else "black", zorder=4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="edge")
    ap.add_argument("--edit", default="auth -> search")
    ap.add_argument("--seed", default="4")
    ap.add_argument("--ins", default="end")
    ap.add_argument("--out", default=str(HERE.parent / "figures"))
    ap.add_argument("--name", default="fig1_illustration")
    a = ap.parse_args()
    seed = None if a.seed in ("None", "none") else int(a.seed)
    u, v = [t.strip() for t in a.edit.split("->")]
    base = fs.BASE8 if a.kind == "edge" else fs.BASE7
    new = base + [(u, v)]
    b_ord, n_ord = fs.ordered_pair(base, new[-1], seed, a.ins)
    gt, gt1 = fs.dot_text(b_ord), fs.dot_text(n_ord)
    out = fs.run_all_methods(gt, gt1, run_b6b=False, preserve_raw_order=True)
    lt = render_dot(gt)
    panels = [("(a)", "Before the edit", lt, None),
              ("(b)", "Default re-render", out["B0"].layout, out["B0"].metrics),
              ("(c)", "Pin every position", out["B4"].layout, out["B4"].metrics),
              ("(d)", "StableDOT", out["B6c_guard"].layout, out["B6c_guard"].metrics)]
    fill = position_fill(lt)
    new_nodes = {n for n in out["B0"].layout.nodes if n not in lt.nodes}
    exts = [extent(p[2]) for p in panels]
    W = max(e[2] - e[0] for e in exts) + 14
    H = max(e[3] - e[1] for e in exts) + 14
    panel_in = 6.5 / 4.0 - 0.06
    scale = panel_in * 72 / W
    fs_pt = max(5.0, min(8.0, 10 * scale))
    fig_h = panel_in * H / W + 0.78
    fig = plt.figure(figsize=(6.5, fig_h))
    for i, (tag, title, lay, met) in enumerate(panels):
        ax = fig.add_axes([i / 4.0 + 0.01, 0.78 / fig_h, 0.25 - 0.02, (fig_h - 0.78) / fig_h])
        draw(ax, lay, fill, new_nodes if i else set(), (u, v), (W, H), fs_pt)
        fig.text(i / 4.0 + 0.125, 0.70 / fig_h, f"{tag} {title}", ha="center", va="top", fontsize=7.8, fontweight="bold")
        if met is None:
            l1, l2 = "", ""
        else:
            tot = int(met["order_pairs"] or 0)
            kept = int(round((met["r_order"] if met["r_order"] is not None else 1.0) * tot))
            l1 = f"left-right order kept: {kept} of {tot} pairs"
            xs = int(met["q_cross"]); dx = int(met["delta_cross"] or 0)
            l2 = f"crossings: {xs}" + (f" (+{dx})" if dx > 0 else "")
        fig.text(i / 4.0 + 0.125, 0.52 / fig_h, l1, ha="center", va="top", fontsize=6.6)
        fig.text(i / 4.0 + 0.125, 0.36 / fig_h, l2, ha="center", va="top", fontsize=6.6)
    # legend strip
    lax = fig.add_axes([0.0, 0.0, 1.0, 0.22 / fig_h]); lax.axis("off"); lax.set_xlim(0, 1); lax.set_ylim(0, 1)
    lax.imshow(np.linspace(0.05, 0.95, 128).reshape(1, -1), cmap=matplotlib.colors.ListedColormap(
        [tuple(0.62 * c + 0.38 for c in matplotlib.colormaps["viridis"](t)[:3]) for t in np.linspace(0.05, 0.95, 128)]),
        extent=(0.03, 0.18, 0.15, 0.85), aspect="auto")
    lax.text(0.19, 0.5, "fill = left-to-right position in (a)", fontsize=6.8, va="center")
    lax.plot([0.47, 0.51], [0.5, 0.5], color=RED, lw=1.6)
    lax.text(0.52, 0.5, f"the added line, {u} -> {v};", fontsize=6.8, va="center")
    lax.add_patch(matplotlib.patches.Ellipse((0.80, 0.5), 0.012, 0.5, facecolor="none", edgecolor="#000000", lw=1.0))
    lax.text(0.815, 0.5, "edge crossing", fontsize=6.8, va="center")
    outdir = Path(a.out); outdir.mkdir(parents=True, exist_ok=True)
    fig.savefig(outdir / f"{a.name}.pdf")
    fig.savefig(outdir / f"{a.name}.png", dpi=170)
    (outdir / f"{a.name}_gt.dot").write_text(gt); (outdir / f"{a.name}_gt1.dot").write_text(gt1)
    print("saved", outdir / f"{a.name}.pdf", "| graphviz:", VERSION)
    for k in ("B0", "B4", "B6c_guard"):
        m = out[k].metrics
        print(k, {x: (round(m[x], 3) if m[x] is not None else None) for x in ("d_pos", "r_order", "q_cross", "delta_cross", "q_area_dist")}, "calls", out[k].dot_calls)


if __name__ == "__main__":
    main()
