#!/usr/bin/env python3
"""Vector figures for the paper, drawn with matplotlib.

Case-study panels are drawn from `dot -Tjson` geometry (node boxes and spline polylines), so a node keeps one
fill colour in every panel. Summary figures read the verified CSV tables in paper_evidence/tables.

Outputs: SVG into paper_evidence/figures (evidence bundle) and PDF into the directories given by --pdf-dir
(paper_draft/figures and arxiv_submission/figures).

Usage: python3 src/make_figures.py [cases|pareto|github|elk|llm|all] --pdf-dir DIR [--pdf-dir DIR2]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "stabledot-killtest"))
sys.path.insert(0, str(ROOT / "src"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import cm  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8,
    "axes.titlesize": 8.5,
    "axes.labelsize": 8,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "legend.fontsize": 7.5,
    "pdf.fonttype": 42,
    "svg.fonttype": "path",
    "axes.spines.top": False,
    "axes.spines.right": False,
})

GV_141 = "/home/avalopizzaro/.local/gv12/bin/dot"
EV = ROOT / "paper_evidence"

# Okabe-Ito colour-blind-safe palette
C = {"black": "#000000", "orange": "#E69F00", "sky": "#56B4E9", "green": "#009E73", "yellow": "#F0E442",
     "blue": "#0072B2", "verm": "#D55E00", "purple": "#CC79A7", "grey": "#7a7a7a"}
METHOD_STYLE = {
    "B0": (C["grey"], "o", 55), "B1": (C["black"], "v", 60), "B2": ("#999999", "<", 50), "B3": ("#999999", ">", 50),
    "B4": (C["verm"], "D", 55), "B4_prefilt": (C["blue"], "s", 55), "B6a": (C["purple"], "^", 60),
    "B6c_best": (C["orange"], "P", 80), "B6c_guard": (C["green"], "*", 150),
}
ELK_STYLE = {
    "ELK_stateless": (C["sky"], "s", 60), "ELK_model_order": (C["purple"], "^", 65), "ELK_interactive": (C["blue"], "P", 80),
}


# ------------------------------------------------------------------------------------------------
# saving
# ------------------------------------------------------------------------------------------------

def save_fig(fig, stem: str, evidence_name: Optional[str], pdf_dirs: Sequence[Path]) -> None:
    if evidence_name:
        fig.savefig(EV / "figures" / evidence_name, format="svg", bbox_inches="tight", pad_inches=0.03)
    for d in pdf_dirs:
        d.mkdir(parents=True, exist_ok=True)
        fig.savefig(d / f"{stem}.pdf", format="pdf", bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def read_csv(rel: str) -> List[Dict[str, str]]:
    with (EV / rel).open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------------------------------------
# label placement with leader lines (no overlaps)
# ------------------------------------------------------------------------------------------------

def place_labels(ax, pts: List[Tuple[str, float, float, str]], fontsize: float = 7.5, pad: float = 4.0) -> None:
    """Greedy label placement. pts = (label, x, y, colour). Tries rings of offsets, avoids other labels and markers,
    and draws a thin leader line when a label sits away from its marker."""
    fig = ax.figure
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    ax_bb = ax.get_window_extent(rend)
    marker_boxes = []
    for _, x, y, _ in pts:
        px, py = ax.transData.transform((x, y))
        marker_boxes.append((px - 7, py - 7, px + 7, py + 7))
    placed: List[Tuple[float, float, float, float]] = []

    def overlap(a, b) -> bool:
        return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])

    order = sorted(range(len(pts)), key=lambda i: -sum(
        1 for j in range(len(pts)) if j != i and abs(pts[i][1] - pts[j][1]) + abs(pts[i][2] - pts[j][2]) < 1e9))
    for i in range(len(pts)):
        label, x, y, col = pts[i]
        px, py = ax.transData.transform((x, y))
        t = ax.text(0, 0, label, fontsize=fontsize, color=col, transform=None)
        bb0 = t.get_window_extent(rend)
        w, h = bb0.width, bb0.height
        best = None
        cands = []
        for ring, r in enumerate((11, 20, 32, 46, 62)):
            for k in range(16):
                ang = 2 * np.pi * (k / 16.0) + (0.0 if ring % 2 == 0 else np.pi / 16)
                dx, dy = r * np.cos(ang), r * np.sin(ang)
                # anchor the text box so that it grows away from the marker
                x0 = px + dx - (w if dx < -2 else (0 if dx > 2 else w / 2))
                y0 = py + dy - (h if dy < -2 else (0 if dy > 2 else h / 2))
                box = (x0, y0, x0 + w, y0 + h)
                cands.append((ring, box, (dx, dy)))
        for ring, box, d in cands:
            if box[0] < ax_bb.x0 + 2 or box[2] > ax_bb.x1 - 2 or box[1] < ax_bb.y0 + 2 or box[3] > ax_bb.y1 - 2:
                continue
            if any(overlap(box, b) for b in placed):
                continue
            if any(overlap(box, mb) for mb in marker_boxes):
                continue
            best = (box, d, ring)
            break
        if best is None:
            best = (cands[0][1], cands[0][2], 0)
        box, d, ring = best
        placed.append((box[0] - pad / 2, box[1] - pad / 2, box[2] + pad / 2, box[3] + pad / 2))
        t.remove()
        inv = ax.transData.inverted()
        cx, cy = inv.transform((box[0], box[1]))
        ex, ey = inv.transform((box[2], box[3]))
        ax.text(cx, cy, label, fontsize=fontsize, color=col, va="bottom", ha="left", zorder=6)
        if ring >= 1:
            # leader from marker edge to the nearest point of the label box
            qx = min(max(px, box[0]), box[2])
            qy = min(max(py, box[1]), box[3])
            lx, ly = inv.transform((qx, qy))
            ax.annotate("", xy=(lx, ly), xytext=(x, y), textcoords="data",
                        arrowprops=dict(arrowstyle="-", lw=0.5, color="#555555", shrinkA=5, shrinkB=0), zorder=3)


# ------------------------------------------------------------------------------------------------
# case studies
# ------------------------------------------------------------------------------------------------

def _extent(lay) -> Tuple[float, float, float, float]:
    xs0, ys0, xs1, ys1 = [], [], [], []
    for n in lay.nodes.values():
        xs0.append(n.x - n.w / 2)
        xs1.append(n.x + n.w / 2)
        ys0.append(n.y - n.h / 2)
        ys1.append(n.y + n.h / 2)
    for e in lay.visible_edges:
        for poly in e.polylines:
            for (x, y) in poly:
                xs0.append(x)
                xs1.append(x)
                ys0.append(y)
                ys1.append(y)
    return min(xs0), min(ys0), max(xs1), max(ys1)


def draw_layout(ax, lay, fill: Dict[str, str], new_nodes: set, clusters: Optional[Dict[str, str]] = None,
                cluster_colors: Optional[Dict[str, str]] = None, ids: Optional[Dict[str, int]] = None,
                id_fs: float = 0.0, extent=None) -> None:
    x0, y0, x1, y1 = extent or _extent(lay)
    pad = 6
    ax.set_xlim(x0 - pad, x1 + pad)
    ax.set_ylim(y0 - pad, y1 + pad)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")
    # clusters: bounding rectangle of the members' boxes (Graphviz draws the same rectangle plus an 8 pt margin)
    if clusters and cluster_colors:
        by_c: Dict[str, List] = {}
        for n, cl in clusters.items():
            if cl in cluster_colors and n in lay.nodes:
                by_c.setdefault(cl, []).append(lay.nodes[n])
        for cl, nds in by_c.items():
            bx0 = min(n.x - n.w / 2 for n in nds) - 8
            bx1 = max(n.x + n.w / 2 for n in nds) + 8
            by0 = min(n.y - n.h / 2 for n in nds) - 8
            by1 = max(n.y + n.h / 2 for n in nds) + 8
            ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, facecolor=cluster_colors[cl], alpha=0.16,
                                   edgecolor=cluster_colors[cl], lw=0.9, zorder=0))
    for e in lay.visible_edges:
        for poly in e.polylines:
            if len(poly) < 2:
                continue
            xs = [p[0] for p in poly]
            ys = [p[1] for p in poly]
            ax.plot(xs[:-1], ys[:-1], color="#4a4a4a", lw=0.55, solid_capstyle="round", zorder=1)
            ax.annotate("", xy=poly[-1], xytext=poly[-2],
                        arrowprops=dict(arrowstyle="-|>", color="#4a4a4a", lw=0.0, mutation_scale=4.5,
                                        shrinkA=0, shrinkB=0), zorder=1)
    for name, n in lay.nodes.items():
        is_new = name in new_nodes
        fc = "#d9d9d9" if is_new else fill.get(name, "#ffffff")
        ax.add_patch(FancyBboxPatch((n.x - n.w / 2, n.y - n.h / 2), n.w, n.h,
                                    boxstyle="round,pad=0,rounding_size=%.1f" % (min(n.w, n.h) * 0.22),
                                    facecolor=fc, edgecolor="#111111", lw=0.9 if is_new else 0.6,
                                    linestyle=(0, (2.2, 1.4)) if is_new else "solid", zorder=2))
        if ids and id_fs > 0 and name in ids and not is_new:
            lum = _luminance(fc)
            ax.text(n.x, n.y, str(ids[name]), fontsize=id_fs, ha="center", va="center",
                    color="white" if lum < 0.45 else "black", zorder=3)


def _luminance(hexcol: str) -> float:
    h = hexcol.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def position_colors(lt) -> Tuple[Dict[str, str], Dict[str, int]]:
    """Colour-blind-safe (viridis) fill by left-to-right position in L_t; ids follow the same order."""
    order = sorted(lt.nodes.values(), key=lambda n: (round(n.x, 1), -n.y, n.name))
    n = len(order)
    fill, ids = {}, {}
    cmap = matplotlib.colormaps["viridis"]
    for i, nd in enumerate(order):
        t = 0.04 + 0.92 * (i / max(1, n - 1))
        r, g, b, _ = cmap(t)
        fill[nd.name] = "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))
        ids[nd.name] = i + 1
    return fill, ids


CASES = [
    # key, pair id, evidence file, paper stem
    ("case052", "pair_052", "fig4_case_study_pair052.svg"),
    ("case102", "pair_102", "fig2_case_study_pair102.svg"),
    ("case024", "pair_024", "fig3_case_study_pair024.svg"),
    ("case072", "pair_072", "fig5_failure_compound.svg"),
]
PANEL_METHODS = [("B1", r"$\mathtt{B1}$ (canonical)"), ("B4", r"$\mathtt{B4}$ (static)"),
                 ("B4_prefilt", r"$\mathtt{B4\_prefilt}$"), ("B6c_guard", r"$\mathtt{B6c\_guard}$")]


def _metric_lines(m: Dict) -> Tuple[str, str]:
    ro = m["r_order"] if m["r_order"] is not None else 1.0
    l1 = (r"$D_{\mathrm{pos}}$=%.3f  $R_{\mathrm{ord}}$=%.2f  $Q_{\mathrm{cross}}$=%d" % (m["d_pos"], ro, int(m["q_cross"])))
    l2 = (r"$Q_{\mathrm{area\_dist}}$=%.2f  $Q_{\mathrm{len}}$=%.2f" % (m["q_area_dist"], m["q_len"]))
    return l1, l2


def case_figure(key: str, pid: str, ev_name: str, pdf_dirs: Sequence[Path]) -> Dict:
    from dot_io import parse_dot, serialize_dot
    from metrics import render_dot
    from methods import run_all_methods

    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    man = {p["pair_id"]: p for p in json.loads((ROOT / "stabledot-killtest/benchmarks/manifest.json").read_text())["pairs"]}
    p = man[pid]
    gt_s = Path(p["gt_path"]).read_text(encoding="utf-8")
    gt1_s = Path(p["gt1_path"]).read_text(encoding="utf-8")
    g_t = parse_dot(gt_s).canonicalize()
    g_t1 = parse_dot(gt1_s).canonicalize()
    lt = render_dot(serialize_dot(g_t, sort_keys=True))
    out = run_all_methods(gt_s, gt1_s)
    stored = {r["pair_id"]: r for r in json.loads((ROOT / "stabledot-killtest/results/stage0_gv141.json").read_text())}[pid]["methods"]

    # regression check: re-run metrics must match stored ones
    for mk, _ in PANEL_METHODS:
        for k in ("d_pos", "q_cross", "q_area_dist"):
            a, b = float(out[mk].metrics[k] or 0.0), float(stored[mk]["metrics"][k] or 0.0)
            assert abs(a - b) < 1e-6, (pid, mk, k, a, b)

    fill, ids = position_colors(lt)
    clusters = g_t1.node_to_cluster()
    use_clusters = key == "case072" and any(clusters.values())
    cl_names = sorted({c for c in clusters.values() if c})
    pal = [C["blue"], C["orange"], C["green"], C["purple"], C["verm"], C["sky"]]
    cl_colors = {c: pal[i % len(pal)] for i, c in enumerate(cl_names)}
    if use_clusters:
        t_clusters = g_t.node_to_cluster()
        fill = {n: cl_colors.get(clusters.get(n) or t_clusters.get(n), "#bbbbbb") for n in lt.nodes}
        # lighten the fill a bit so that the node outline stays visible
    new_nodes = set(g_t1.nodes.keys()) - set(lt.nodes.keys())

    panels = [("(a)", r"$L_t$ (canonical)", lt, None, f"|V|={p['n_nodes_t']}, |E|={p['n_edges_t']}")]
    for i, (mk, ttl) in enumerate(PANEL_METHODS):
        panels.append((f"({'bcde'[i]})", ttl, out[mk].layout, out[mk].metrics, None))
    # row heights follow the drawings, plus a fixed band (in inches) for the caption and metric lines
    cell_w = 2.30
    asp = []
    for (_, _, lay, _, _) in panels:
        x0, y0, x1, y1 = _extent(lay)
        asp.append((y1 - y0 + 12) / (x1 - x0 + 12))
    text_band = 0.62
    row_h = [min(1.9, max(asp[0:3])) * cell_w + text_band, min(1.9, max(asp[3:5])) * cell_w + text_band]
    row_h = [max(h, 1.35) for h in row_h]
    fig = plt.figure(figsize=(7.16, sum(row_h) + 0.06))
    gs = fig.add_gridspec(2, 3, left=0.01, right=0.99, top=0.995, bottom=0.005, wspace=0.04, hspace=0.0,
                          height_ratios=row_h)
    for idx, (tag, ttl, lay, met, extra) in enumerate(panels):
        ax = fig.add_subplot(gs[idx // 3, idx % 3])
        nn = len(lay.nodes)
        ext = _extent(lay)
        draw_layout(ax, lay, fill, new_nodes if idx > 0 else set(), clusters if use_clusters else None,
                    cl_colors if use_clusters else None, ids if (nn <= 34 and not use_clusters) else None,
                    id_fs=0.0)
        if use_clusters:
            for cl, col in cl_colors.items():
                mem = [lay.nodes[n] for n, c in clusters.items() if c == cl and n in lay.nodes]
                if mem:
                    ax.text(min(n.x - n.w / 2 for n in mem) - 6, max(n.y + n.h / 2 for n in mem) + 9,
                            "C" + str(cl_names.index(cl) + 1), fontsize=7, fontweight="bold", color=col, va="bottom", ha="left")
        ax.set_anchor("N")

        def under(txt, dy, **kw):
            ax.annotate(txt, xy=(0.5, 0.0), xycoords="axes fraction", xytext=(0, dy), textcoords="offset points",
                        ha="center", va="top", **kw)
        under(f"{tag} {ttl}", -3, fontsize=8.2, fontweight="bold")
        if met is not None:
            l1, l2 = _metric_lines(met)
            under(l1, -16, fontsize=6.9)
            under(l2, -26, fontsize=6.9)
        else:
            under(extra, -16, fontsize=6.9)
    # legend cell
    axl = fig.add_subplot(gs[1, 2])
    axl.axis("off")
    axl.set_xlim(0, 1)
    axl.set_ylim(0, 1)
    if use_clusters:
        axl.text(0.0, 0.93, "Fill and box = cluster", fontsize=7.6, fontweight="bold", va="top")
        for i, (cl, col) in enumerate(cl_colors.items()):
            axl.add_patch(Rectangle((0.02, 0.76 - 0.14 * i), 0.10, 0.09, facecolor=col, alpha=0.9, edgecolor="#111111", lw=0.6))
            axl.text(0.17, 0.805 - 0.14 * i, f"C{i + 1}", fontsize=7.4, va="center")
        axl.text(0.0, 0.12, "In (a) clusters {C1, C2} lie left of\n{C3, C4}. Watch that order in (b)–(e).", fontsize=6.9, va="center", color="#333333")
    else:
        axl.text(0.0, 0.93, "Fill = position in $L_t$", fontsize=7.6, fontweight="bold", va="top")
        grad = np.linspace(0.04, 0.96, 256).reshape(1, -1)
        axl.imshow(grad, cmap="viridis", extent=(0.02, 0.62, 0.62, 0.74), aspect="auto")
        axl.text(0.02, 0.575, "left", fontsize=7, va="top")
        axl.text(0.62, 0.575, "right", fontsize=7, va="top", ha="right")
        axl.add_patch(FancyBboxPatch((0.02, 0.28), 0.16, 0.10, boxstyle="round,pad=0,rounding_size=0.015",
                                     facecolor="#d9d9d9", edgecolor="#111111", lw=0.9, linestyle=(0, (2.2, 1.4))))
        axl.text(0.24, 0.33, "new in $G_{t+1}$", fontsize=7.2, va="center")
        axl.text(0.0, 0.10, "A node keeps its fill in every panel.", fontsize=6.9, va="center", color="#333333")
    save_fig(fig, key, ev_name, pdf_dirs)
    return {"pair": pid, "metrics": {mk: out[mk].metrics for mk, _ in PANEL_METHODS}}


# ------------------------------------------------------------------------------------------------
# synthetic Pareto / HV figure (paper Fig. 2)
# ------------------------------------------------------------------------------------------------

def _hv_bars(ax, rows: Dict[str, Dict[str, float]], singles: List[str], archives: List[str], labels: Dict[str, str],
             scopes: List[Tuple[str, str, str]], ylim: float) -> None:
    """Grouped bars; singles on the left, a dashed divider, hatched archive bars on the right."""
    names = singles + archives
    x = np.arange(len(names), dtype=float)
    x[len(singles):] += 0.6  # gap for the divider
    w = 0.38
    for si, (scope, color, lbl) in enumerate(scopes):
        for j, n in enumerate(names):
            v = rows[scope][n]
            is_arch = n in archives
            ax.bar(x[j] + (si - 0.5) * w, v, width=w, color=color, edgecolor="#222222" if is_arch else color, lw=0.6,
                   hatch="//" if is_arch else None, alpha=1.0, label=lbl if j == 0 else None)
            ax.text(x[j] + (si - 0.5) * w, v + ylim * 0.012, f"{v:.2f}", ha="center", va="bottom", fontsize=5.8, rotation=90)
    div = (x[len(singles) - 1] + x[len(singles)]) / 2
    ax.axvline(div, color="#555555", ls="--", lw=0.9)
    ax.set_xticks(x)
    ax.set_xticklabels([labels.get(n, n) for n in names], rotation=28, ha="right", fontsize=7)
    ax.set_ylim(0, ylim)
    ax.set_xlim(x[0] - 0.7, x[-1] + 0.7)
    ax.text((x[0] - 0.7 + div) / 2, ylim * 0.985, "Single\noperating points", ha="center", va="top", fontsize=6.8, fontweight="bold", linespacing=1.05)
    ax.text((div + x[-1] + 0.7) / 2, ylim * 0.985, "Nondominated\narchives", ha="center", va="top", fontsize=6.8, fontweight="bold", linespacing=1.05)
    ax.set_ylabel("Mean normalized 4D hypervolume")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.25), ncol=2, frameon=False, fontsize=7, handlelength=1.4, columnspacing=1.2)


def fig_pareto(pdf_dirs: Sequence[Path]) -> None:
    t2 = {(r["slice"], r["method"]): r for r in read_csv("tables/T2_synthetic_stratified.csv")}
    t3 = {(r["gv_version"], r["scope"], r["category"], r["comparison_or_metric"]): r for r in read_csv("tables/T3_synthetic_stats_hv.csv")}
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(7.16, 3.05), gridspec_kw={"width_ratios": [1.0, 1.25], "wspace": 0.28})
    pts = []
    for m in ["B1", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard"]:
        r = t2[("E2-E4", m)]
        x, y = float(r["delta_cross_med"]), 1.0 - float(r["d_pos_med"])
        col, mk, sz = METHOD_STYLE[m]
        ax0.scatter([x], [y], color=col, marker=mk, s=sz, zorder=4, edgecolor="#222222", linewidth=0.4)
        pts.append((m.replace("_", r"\_") if False else m, x, y, col))
    ax0.set_xlabel(r"Median $\Delta Q_{\mathrm{cross}}$ vs. $\mathtt{B0}$ (lower = fewer crossings)")
    ax0.set_ylabel(r"Median stability $1-D_{\mathrm{pos}}$")
    ax0.set_title("Single operating points, E2–E4", fontsize=8.2)
    ax0.grid(True, alpha=0.25, lw=0.5)
    ax0.margins(x=0.22, y=0.12)
    place_labels(ax0, [(m.replace("_", "\\_") if False else m, x, y, c) for (m, x, y, c) in pts], fontsize=7.2)

    singles = ["B1", "B4", "B4_prefilt", "B6c_best", "B6c_guard"]
    archives = ["Static3_{B1,B4,PF}", "B6a_arch", "B6c_arch"]
    lab = {"Static3_{B1,B4,PF}": "Static3", "B6a_arch": "B6a_arch", "B6c_arch": "B6c_arch"}
    rows = {sc: {n: float(t3[("14.1.2", sc, "hv_mean", n)]["value_or_wtl"]) for n in singles + archives} for sc in ("E2-E4", "HardConflicts")}
    _hv_bars(ax1, rows, singles, archives, lab,
             [("E2-E4", C["sky"], "All E2–E4 (n=90)"), ("HardConflicts", C["orange"], "Hard conflicts (n=47)")], 0.92)
    ax1.set_title("Normalized 4D hypervolume", fontsize=8.2)
    save_fig(fig, "fig1_pareto_synthetic", "fig1_pareto_synthetic.svg", pdf_dirs)


# ------------------------------------------------------------------------------------------------
# GitHub figure (paper Fig. 5): median stability vs p90 crossing change, and HV bars
# ------------------------------------------------------------------------------------------------

def fig_github(pdf_dirs: Sequence[Path]) -> None:
    t5 = {(r["slice"], r["method"]): r for r in read_csv("tables/T5_github_stratified.csv")}
    t6 = {(r["scope"], r["category"], r["comparison_or_metric"]): r for r in read_csv("tables/T6_github_stats_hv.csv")}
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(7.16, 3.05), gridspec_kw={"width_ratios": [1.0, 1.25], "wspace": 0.28})
    pts = []
    for m in ["B0", "B1", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard"]:
        r = t5[("E2-E4", m)]
        x, y = float(r["delta_cross_p90"]), 1.0 - float(r["d_pos_med"])
        col, mk, sz = METHOD_STYLE[m]
        ax0.scatter([x], [y], color=col, marker=mk, s=sz, zorder=4, edgecolor="#222222", linewidth=0.4)
        pts.append((m, x, y, col))
    ax0.set_xlabel(r"p90 $\Delta Q_{\mathrm{cross}}$ vs. $\mathtt{B0}$ (lower = fewer added crossings)")
    ax0.set_ylabel(r"Median stability $1-D_{\mathrm{pos}}$")
    ax0.set_title("Single operating points, GitHub E2–E4", fontsize=8.2)
    ax0.grid(True, alpha=0.25, lw=0.5)
    ax0.margins(x=0.25, y=0.15)
    place_labels(ax0, pts, fontsize=7.2)

    singles = ["B0", "B4", "B4_prefilt", "B6c_best", "B6c_guard"]
    archives = ["Static3_{B0,B4,PF}", "B6a_arch", "B6c_arch"]
    lab = {"Static3_{B0,B4,PF}": "Static3", "B6a_arch": "B6a_arch", "B6c_arch": "B6c_arch"}
    rows = {sc: {n: float(t6[(sc, "hv_mean", n)]["value_or_wtl"]) for n in singles + archives} for sc in ("E2-E4", "HardConflicts")}
    _hv_bars(ax1, rows, singles, archives, lab,
             [("E2-E4", C["sky"], "All E2–E4 (n=123)"), ("HardConflicts", C["orange"], "Hard conflicts (n=46)")], 0.92)
    ax1.set_title("Normalized 4D hypervolume", fontsize=8.2)
    save_fig(fig, "fig6_github_pareto", "fig6_github_pareto.svg", pdf_dirs)


# ------------------------------------------------------------------------------------------------
# ELK figure (paper Fig. 7)
# ------------------------------------------------------------------------------------------------

def fig_elk(pdf_dirs: Sequence[Path]) -> None:
    t8 = read_csv("tables/T8_elk_comparison.csv")
    fig, axes = plt.subplots(1, 2, figsize=(7.16, 3.1), gridspec_kw={"wspace": 0.30})
    for ax, ds, ttl in ((axes[0], "synthetic", "Synthetic E2–E4 (n=90)"), (axes[1], "github", "GitHub E2–E4 (n=123)")):
        pts = []
        for r in t8:
            if r["dataset"] != ds or r["scope"] != "E2-E4":
                continue
            m = r["method"]
            if r["engine"] == "Graphviz_14.1.2":
                if m not in ("B0", "B1", "B4", "B6c_best", "B6c_guard"):
                    continue
                col, mk, sz = METHOD_STYLE[m]
                name = m
            else:
                col, mk, sz = ELK_STYLE[m]
                name = m
            x, y = float(r["q_cross_abs_med"]), 1.0 - float(r["d_pos_med"])
            ax.scatter([x], [y], color=col, marker=mk, s=sz, zorder=4, edgecolor="#222222", linewidth=0.4)
            pts.append((name, x, y, col))
        # B0/B1 can coincide on GitHub: merge labels
        xs = [p[1] for p in pts]
        xtol = 0.03 * (max(xs) - min(xs) + 1e-9)
        groups: List[List[Tuple[str, float, float, str]]] = []
        for pt in pts:
            for g in groups:
                if abs(g[0][1] - pt[1]) <= xtol and abs(g[0][2] - pt[2]) <= 0.006:
                    g.append(pt)
                    break
            else:
                groups.append([pt])
        lab_pts = [(" / ".join(q[0] for q in g), g[0][1], g[0][2], g[0][3]) for g in groups]
        ax.set_xlabel(r"Median crossings $Q_{\mathrm{cross}}$ (lower = cleaner)")
        ax.set_ylabel(r"Median stability $1-D_{\mathrm{pos}}$ (vs. own $L_t$)")
        ax.set_title(ttl, fontsize=8.2)
        ax.grid(True, alpha=0.25, lw=0.5)
        ax.margins(x=0.30, y=0.16)
        place_labels(ax, lab_pts, fontsize=7.0)
    save_fig(fig, "fig8_elk_vs_stabledot", "fig8_elk_vs_stabledot.svg", pdf_dirs)


# ------------------------------------------------------------------------------------------------
# LLM multi-turn curves (paper Fig. 6), drawn from the frozen raw evaluation records (no API calls)
# ------------------------------------------------------------------------------------------------

def fig_llm(pdf_dirs: Sequence[Path]) -> None:
    recs = json.loads((ROOT / "runs/llm_raw/gemini-3.5-flash-lite/llm_eval_results.json").read_text(encoding="utf-8"))
    turns = [0, 1, 2, 3, 4, 5]
    plot = [("B0", "B0 raw LLM", C["grey"], "--", "o", 1.3, 3.8), ("B1", "B1", C["sky"], ":", "v", 1.3, 3.8),
            ("B4", "B4", C["verm"], "-.", "D", 1.3, 3.4), ("B4_prefilt", "B4_prefilt", C["blue"], "-", "s", 1.3, 3.6),
            ("B6a", "B6a", C["purple"], "--", "^", 1.3, 4.0), ("B6c_best", "B6c_best", C["orange"], "-", "P", 2.0, 5.0),
            ("B6c_guard", "B6c_guard", C["green"], "-", "*", 2.0, 7.0)]
    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(7.16, 2.95), gridspec_kw={"wspace": 0.28})
    for m, lbl, col, ls, mk, lw, ms in plot:
        for ax, key, start in ((ax0, "d_pos", 0.0), (ax1, "r_order", 1.0)):
            meds, q25, q75 = [start], [start], [start]
            raw = "B6c" if m == "B6c_best" else m  # the raw LLM records store B6c_best under "B6c" (T7 relabels it)
            for t in range(1, 6):
                vals = [float(sc["turns"][t - 1]["methods"][raw]["cum_metrics"][key]) for sc in recs
                        if sc["turns"][t - 1]["methods"][raw]["cum_metrics"].get("ok", 0.0) > 0.5
                        and sc["turns"][t - 1]["methods"][raw]["cum_metrics"].get(key) is not None]
                meds.append(float(np.median(vals)))
                q25.append(float(np.percentile(vals, 25)))
                q75.append(float(np.percentile(vals, 75)))
            ax.plot(turns, meds, label=lbl, color=col, linestyle=ls, marker=mk, linewidth=lw, markersize=ms, zorder=3 if m.startswith("B6c") else 2)
            if key == "d_pos" and m in ("B0", "B6c_best", "B6c_guard"):
                ax.fill_between(turns, q25, q75, color=col, alpha=0.10, lw=0)
    for ax in (ax0, ax1):
        ax.axvline(3.0, color="#777777", ls=":", lw=0.9)
        ax.set_xticks(turns)
        ax.set_xlabel("LLM edit turn $t$")
        ax.grid(True, alpha=0.25, lw=0.5)
    ax0.text(3.08, 0.008, "T3 adds the first\nlabelled edge", fontsize=6.2, color="#444444", va="bottom")
    ax0.set_ylabel(r"Cumulative drift $D_{\mathrm{pos}}(0\to t)$, median")
    ax0.set_title("Cumulative drift (lower = better)", fontsize=8.2)
    ax1.set_ylabel(r"Cumulative $R_{\mathrm{ord}}(0\to t)$, median")
    ax1.set_title("Cumulative order retention (higher = better)", fontsize=8.2)
    ax1.set_ylim(0.5, 1.03)
    h, l = ax0.get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=7, frameon=False, fontsize=7, handlelength=1.6, columnspacing=0.8,
               bbox_to_anchor=(0.5, -0.13))
    save_fig(fig, "fig7_llm_drift_curve", "fig7_llm_drift_curve.svg", pdf_dirs)


# ------------------------------------------------------------------------------------------------
# main
# ------------------------------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", nargs="?", default="all", choices=["cases", "pareto", "github", "elk", "llm", "all"])
    ap.add_argument("--pdf-dir", action="append", default=[], help="directory that receives the PDFs (repeatable)")
    ap.add_argument("--only", default="", help="for `cases`: a single case key such as case072")
    a = ap.parse_args()
    pdf_dirs = [Path(d) for d in a.pdf_dir]
    if a.what in ("cases", "all"):
        for key, pid, ev in CASES:
            if a.only and key != a.only:
                continue
            case_figure(key, pid, ev, pdf_dirs)
            print("case", key, "done")
    if a.what in ("pareto", "all"):
        fig_pareto(pdf_dirs)
        print("pareto done")
    if a.what in ("github", "all"):
        fig_github(pdf_dirs)
        print("github done")
    if a.what in ("elk", "all"):
        fig_elk(pdf_dirs)
        print("elk done")
    if a.what in ("llm", "all"):
        fig_llm(pdf_dirs)
        print("llm done")


if __name__ == "__main__":
    main()
