#!/usr/bin/env python3
"""Appendix B case figures (pair_052, pair_102, pair_024, pair_072), redrawn with the paper's notation and with the
same lightened sequential colour ramp as Figure 1. Panels come from the repository's own method code on Graphviz 14.1.2
and are checked against the stored stage-0 results. Writes only to paper_draft/figures (never to paper_evidence)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "stabledot-killtest"))
sys.path.insert(0, str(ROOT / "src"))
DOT = os.environ.setdefault("STABLEDOT_DOT_BIN", "/home/avalopizzaro/.local/gv12/bin/dot")
assert "14.1.2" in (lambda p: p.stdout + p.stderr)(subprocess.run([DOT, "-V"], capture_output=True, text=True))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

import make_figures as mf  # noqa: E402  (draw_layout, _extent only)
from dot_io import parse_dot, serialize_dot  # noqa: E402
from metrics import render_dot  # noqa: E402
from methods import run_all_methods  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "mathtext.fontset": "dejavusans"})
OUTDIR = HERE.parent / "figures"
CASES = [("case052", "pair_052"), ("case102", "pair_102"), ("case024", "pair_024"), ("case072", "pair_072")]
PANELS = [("B1", "canonical"), ("B4", "pin all"), ("B4_prefilt", "pre-filter"), ("B6c_guard", "StableDOT")]
OI = {"blue": "#0072B2", "orange": "#E69F00", "green": "#009E73", "purple": "#CC79A7", "verm": "#D55E00", "sky": "#56B4E9"}


def mono(n):
    return r"$\mathtt{" + n.replace("_", r"\_") + "}$"


def ramp_fill(lt):
    order = sorted(lt.nodes.values(), key=lambda n: (round(n.x, 1), -n.y, n.name))
    cm = matplotlib.colormaps["viridis"]
    fill = {}
    for i, nd in enumerate(order):
        r, g, b, _ = cm(0.05 + 0.90 * i / max(1, len(order) - 1))
        fill[nd.name] = "#%02x%02x%02x" % tuple(int(255 * (0.62 * c + 0.38)) for c in (r, g, b))
    return fill


def metric_lines(m):
    ro = m["r_order"] if m["r_order"] is not None else 1.0
    return (r"$D_{\mathrm{pos}}$=%.3f  $R_{\mathrm{ord}}$=%.2f  $Q_{\mathrm{cross}}$=%d" % (m["d_pos"], ro, int(m["q_cross"])),
            r"$Q^{\mathrm{d}}_{\mathrm{area}}$=%.2f  $Q_{\mathrm{len}}$=%.2f" % (m["q_area_dist"], m["q_len"]))


def case(key, pid):
    man = {p["pair_id"]: p for p in json.loads((ROOT / "stabledot-killtest/benchmarks/manifest.json").read_text())["pairs"]}
    p = man[pid]
    gt_s, gt1_s = Path(p["gt_path"]).read_text(encoding="utf-8"), Path(p["gt1_path"]).read_text(encoding="utf-8")
    g_t, g_t1 = parse_dot(gt_s).canonicalize(), parse_dot(gt1_s).canonicalize()
    lt = render_dot(serialize_dot(g_t, sort_keys=True))
    out = run_all_methods(gt_s, gt1_s)
    stored = {r["pair_id"]: r for r in json.loads((ROOT / "stabledot-killtest/results/stage0_gv141.json").read_text())}[pid]["methods"]
    for mk, _ in PANELS:  # regression check: the redrawn panels are the stored results
        for k in ("d_pos", "q_cross", "q_area_dist"):
            assert abs(float(out[mk].metrics[k] or 0) - float(stored[mk]["metrics"][k] or 0)) < 1e-6, (pid, mk, k)
    fill = ramp_fill(lt)
    clusters = g_t1.node_to_cluster()
    use_cl = key == "case072" and any(clusters.values())
    names = sorted({c for c in clusters.values() if c})
    pal = [OI["blue"], OI["orange"], OI["green"], OI["purple"], OI["verm"], OI["sky"]]
    ccol = {c: pal[i % len(pal)] for i, c in enumerate(names)}
    if use_cl:
        tcl = g_t.node_to_cluster()
        fill = {n: ccol.get(clusters.get(n) or tcl.get(n), "#bbbbbb") for n in lt.nodes}
    new_nodes = set(g_t1.nodes) - set(lt.nodes)
    panels = [("(a)", r"$L_t$ (before)", lt, None, f"{p['n_nodes_t']} nodes, {p['n_edges_t']} edges")]
    for i, (mk, d) in enumerate(PANELS):
        panels.append((f"({'bcde'[i]})", f"{mono(mk)} ({d})", out[mk].layout, out[mk].metrics, None))
    cell_w = 2.05
    asp = [(mf._extent(x[2])[3] - mf._extent(x[2])[1] + 12) / (mf._extent(x[2])[2] - mf._extent(x[2])[0] + 12) for x in panels]
    band = 0.62
    rows_h = [max(1.3, min(1.9, max(asp[0:3])) * cell_w + band), max(1.3, min(1.9, max(asp[3:5])) * cell_w + band)]
    fig = plt.figure(figsize=(6.5, sum(rows_h) + 0.06))
    gs = fig.add_gridspec(2, 3, left=0.01, right=0.99, top=0.995, bottom=0.005, wspace=0.04, hspace=0.0, height_ratios=rows_h)
    for idx, (tag, ttl, lay, met, extra) in enumerate(panels):
        ax = fig.add_subplot(gs[idx // 3, idx % 3])
        mf.draw_layout(ax, lay, fill, new_nodes if idx else set(), clusters if use_cl else None, ccol if use_cl else None, None, 0.0)
        if use_cl:
            for cl, col in ccol.items():
                mem = [lay.nodes[n] for n, c in clusters.items() if c == cl and n in lay.nodes]
                if mem:
                    ax.text(min(n.x - n.w / 2 for n in mem) - 6, max(n.y + n.h / 2 for n in mem) + 9, "C" + str(names.index(cl) + 1),
                            fontsize=6.5, fontweight="bold", color=col, va="bottom", ha="left")
        ax.set_anchor("N")
        ax.annotate(f"{tag} {ttl}", xy=(0.5, 0.0), xycoords="axes fraction", xytext=(0, -3), textcoords="offset points", ha="center", va="top", fontsize=7.4, fontweight="bold")
        if met is not None:
            l1, l2 = metric_lines(met)
            ax.annotate(l1, xy=(0.5, 0.0), xycoords="axes fraction", xytext=(0, -15), textcoords="offset points", ha="center", va="top", fontsize=6.3)
            ax.annotate(l2, xy=(0.5, 0.0), xycoords="axes fraction", xytext=(0, -24), textcoords="offset points", ha="center", va="top", fontsize=6.3)
        else:
            ax.annotate(extra, xy=(0.5, 0.0), xycoords="axes fraction", xytext=(0, -15), textcoords="offset points", ha="center", va="top", fontsize=6.3)
    axl = fig.add_subplot(gs[1, 2])
    axl.axis("off")
    axl.set_xlim(0, 1)
    axl.set_ylim(0, 1)
    if use_cl:
        axl.text(0.0, 0.93, "Fill and box = cluster", fontsize=7, fontweight="bold", va="top")
        for i, (cl, col) in enumerate(ccol.items()):
            axl.add_patch(Rectangle((0.02, 0.76 - 0.14 * i), 0.10, 0.09, facecolor=col, alpha=0.9, edgecolor="#111111", lw=0.6))
            axl.text(0.17, 0.805 - 0.14 * i, f"C{i + 1}", fontsize=6.8, va="center")
        axl.text(0.0, 0.12, "In (a), C1 and C2 lie left of C3 and C4.\nWatch that order in (b)–(e).", fontsize=6.3, va="center", color="#333333")
    else:
        axl.text(0.0, 0.93, "Fill = position in $L_t$", fontsize=7, fontweight="bold", va="top")
        cmap = matplotlib.colors.ListedColormap([tuple(0.62 * c + 0.38 for c in matplotlib.colormaps["viridis"](t)[:3]) for t in np.linspace(0.05, 0.95, 128)])
        axl.imshow(np.linspace(0, 1, 128).reshape(1, -1), cmap=cmap, extent=(0.02, 0.62, 0.62, 0.74), aspect="auto")
        axl.text(0.02, 0.575, "left", fontsize=6.5, va="top")
        axl.text(0.62, 0.575, "right", fontsize=6.5, va="top", ha="right")
        axl.add_patch(FancyBboxPatch((0.02, 0.28), 0.16, 0.10, boxstyle="round,pad=0,rounding_size=0.015", facecolor="#d9d9d9", edgecolor="#111111", lw=0.9, linestyle=(0, (2.2, 1.4))))
        axl.text(0.24, 0.33, "new in $G_{t+1}$", fontsize=6.8, va="center")
    OUTDIR.mkdir(exist_ok=True)
    fig.savefig(OUTDIR / f"{key}.pdf", bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    return {mk: {k: out[mk].metrics[k] for k in ("d_pos", "r_order", "q_cross")} for mk, _ in PANELS}


if __name__ == "__main__":
    for key, pid in CASES:
        res = case(key, pid)
        print(key, pid, {m: tuple(round(v, 3) if v is not None else None for v in d.values()) for m, d in res.items()})
