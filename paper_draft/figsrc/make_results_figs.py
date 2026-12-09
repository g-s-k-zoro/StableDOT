#!/usr/bin/env python3
"""Main-text results figures (paper Figures 3-6), regenerated from the evidence tables.

Style rules (REVISION_BLUEPRINT.md, Sec. 3.4): one colour and marker per method in every figure, method names
in monospace exactly as in the text, colour-blind-safe palette, direct labels, only the methods the text discusses.
Frozen inputs: paper_evidence/tables/*.csv and runs/llm_raw/gemini-3.5-flash-lite/llm_eval_results.json.

Usage: python3 make_results_figs.py [--out DIR] [--preview DIR]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "src"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from evidence import T2, T3, T5, T6, T7, T8, f, strat, llm  # noqa: E402
import make_figures as mf  # noqa: E402  (place_labels helper only)

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7, "pdf.fonttype": 42,
    "axes.spines.top": False, "axes.spines.right": False, "mathtext.fontset": "dejavusans",
})

# One colour and marker per method (Okabe-Ito), identical in every figure.
OI = {"black": "#000000", "orange": "#E69F00", "sky": "#56B4E9", "green": "#009E73", "blue": "#0072B2",
      "verm": "#D55E00", "purple": "#CC79A7", "grey": "#7A7A7A"}
STYLE = {
    "B0": (OI["grey"], "o", 50), "B1": (OI["black"], "v", 55), "B4": (OI["verm"], "D", 48),
    "B4_prefilt": (OI["blue"], "s", 50), "B6c_best": (OI["orange"], "P", 80), "B6c_guard": (OI["green"], "*", 140),
}
ELK = {"ELK_stateless": (OI["grey"], "o", 55), "ELK_model_order": (OI["purple"], "^", 60), "ELK_interactive": (OI["blue"], "s", 55)}
DARK = {"B0": "#555555", "B1": "#000000", "B4": "#B04400", "B4_prefilt": "#005A8C", "B6c_best": "#A86F00", "B6c_guard": "#007A5A",
        "ELK_stateless": "#555555", "ELK_model_order": "#A0517E", "ELK_interactive": "#005A8C"}


def mono(name: str) -> str:
    return r"$\mathtt{" + name.replace("_", r"\_") + "}$"


def save(fig, out: Path, stem: str, preview: Path | None):
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / f"{stem}.pdf", bbox_inches="tight", pad_inches=0.03)
    if preview:
        preview.mkdir(parents=True, exist_ok=True)
        fig.savefig(preview / f"{stem}.png", dpi=200, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def scatter_panel(ax, pts, xlabel, title, offs=None, arrow=(0.90, 0.90), join=" / "):
    labs = []
    for name, x, y in pts:
        col, mk, sz = STYLE.get(name) or ELK[name]
        hollow = name.startswith("ELK")
        ax.scatter([x], [y], s=sz, marker=mk, zorder=5 if name == 'B6c_best' else 4, facecolor="white" if hollow else col, edgecolor=col if hollow else "#222222",
                   linewidth=1.3 if hollow else 0.4)
        labs.append((name, x, y))
    ax.set_xlabel(xlabel)
    ax.set_ylabel(r"Median drift $D_{\mathrm{pos}}$")
    ax.set_title(title, loc="left", fontweight="bold")
    ax.grid(True, alpha=0.25, lw=0.5)
    ax.margins(x=0.26, y=0.18)
    # merge labels of markers that coincide
    groups = []
    xs = [p[1] for p in labs]
    xtol = 0.05 * (max(xs) - min(xs) + 1e-9)
    ys = [p[2] for p in labs]
    ytol = 0.05 * (max(ys) - min(ys) + 1e-9)
    for p in labs:
        for g in groups:
            if abs(g[0][1] - p[1]) <= xtol and abs(g[0][2] - p[2]) <= ytol:
                g.append(p)
                break
        else:
            groups.append([p])
    if offs is None:
        mf.place_labels(ax, [(" / ".join(mono(q[0]) for q in g), g[0][1], g[0][2], DARK[g[0][0]]) for g in groups], fontsize=7.0)
    else:
        for g in groups:
            dx, dy, ha = offs.get(g[0][0], (7, 0, "left"))
            ax.annotate(join.join(mono(q[0]) for q in g), xy=(g[0][1], g[0][2]), xytext=(dx, dy), textcoords="offset points",
                        fontsize=7.0, color=DARK[g[0][0]], ha=ha, va="center", zorder=6,
                        arrowprops=dict(arrowstyle="-", lw=0.4, color="#888888", shrinkA=0, shrinkB=4) if (abs(dx) > 12 or abs(dy) > 10) else None)
    if arrow:
        ax.annotate("", xy=(arrow[0] - 0.12, arrow[1] - 0.12), xytext=arrow, xycoords="axes fraction", textcoords="axes fraction",
                    arrowprops=dict(arrowstyle="->", color="#888888", lw=0.9))
        ax.text(arrow[0] + 0.01, arrow[1] + 0.02, "better", transform=ax.transAxes, fontsize=6.5, color="#666666", ha="right", va="bottom")


def hv_panel(ax, singles, archives, val, scopes, ylim):
    names = singles + archives
    x = np.arange(len(names), dtype=float)
    x[len(singles):] += 0.7
    w = 0.38
    for si, (scope, color, lbl) in enumerate(scopes):
        for j, n in enumerate(names):
            v = val(scope, n)
            arch = n in archives
            ax.bar(x[j] + (si - 0.5) * w, v, width=w, color=color if not arch else "white", edgecolor=color if arch else "none",
                   hatch=None, linewidth=1.1, label=lbl if j == 0 else None, zorder=2)
            if arch:  # archive bars: outlined with a light fill so they read as a different kind of value
                ax.bar(x[j] + (si - 0.5) * w, v, width=w, color=color, alpha=0.28, edgecolor="none", zorder=1)
            ax.text(x[j] + (si - 0.5) * w, v + ylim * 0.012, f"{v:.2f}", ha="center", va="bottom", fontsize=5.6, rotation=90)
    div = (x[len(singles) - 1] + x[len(singles)]) / 2
    ax.axvline(div, color="#555555", ls="--", lw=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels([mono(n.split("_{")[0] if n.startswith("Static3") else n) for n in names], rotation=35, ha="right", fontsize=6.6)
    ax.set_ylim(0, ylim)
    ax.set_xlim(x[0] - 0.65, x[-1] + 0.65)
    ax.text((x[0] - 0.65 + div) / 2, ylim * 0.985, "single layouts", ha="center", va="top", fontsize=6.6, color="#444444")
    ax.text((div + x[-1] + 0.65) / 2, ylim * 0.985, "archives", ha="center", va="top", fontsize=6.6, color="#444444")
    ax.set_ylabel("Mean normalized hypervolume")
    ax.legend(loc="upper left", bbox_to_anchor=(0.0, -0.30), ncol=2, frameon=False, fontsize=6.8, handlelength=1.2, columnspacing=1.0)


def fig_synthetic(out, prev):
    meths = ["B0", "B1", "B4", "B4_prefilt", "B6c_best", "B6c_guard"]
    pts = [(m, strat(T2, "E2-E4", m, "delta_cross_med"), strat(T2, "E2-E4", m, "d_pos_med")) for m in meths]
    fig, (a0, a1) = plt.subplots(1, 2, figsize=(6.5, 2.2), gridspec_kw={"width_ratios": [1.0, 1.3], "wspace": 0.3})
    scatter_panel(a0, pts, r"Median extra crossings $\Delta Q_{\mathrm{cross}}$ vs. " + mono("B0"), "Synthetic E2–E4, per method")

    def val(scope, n):
        key = [r for r in T3 if r["gv_version"] == "14.1.2" and r["scope"] == scope and r["category"] == "hv_mean"
               and (r["comparison_or_metric"] == n or (n == "Static3" and r["comparison_or_metric"].startswith("Static3")))]
        return f(key[0]["value_or_wtl"])
    hv_panel(a1, meths, ["Static3", "B6c_arch"], val,
             [("E2-E4", OI["sky"], "all E2–E4 (n = 90)"), ("HardConflicts", OI["orange"], "hard conflicts (n = 47)")], 0.85)
    a1.set_title("Hypervolume", loc="left", fontweight="bold")
    save(fig, out, "fig3_synthetic", prev)


def fig_github(out, prev):
    meths = ["B0", "B1", "B4", "B4_prefilt", "B6c_best", "B6c_guard"]
    pts = [(m, strat(T5, "E2-E4", m, "delta_cross_p90"), strat(T5, "E2-E4", m, "d_pos_med")) for m in meths]
    fig, (a0, a1) = plt.subplots(1, 2, figsize=(6.5, 2.2), gridspec_kw={"width_ratios": [1.0, 1.3], "wspace": 0.3})
    scatter_panel(a0, pts, r"90th-percentile extra crossings $\Delta Q_{\mathrm{cross}}$ vs. " + mono("B0"), "GitHub E2–E4, per method")

    def val(scope, n):
        r = [x for x in T6 if x["scope"] == scope and x["category"] == "hv_mean"
             and (x["comparison_or_metric"] == n or (n == "Static3" and x["comparison_or_metric"].startswith("Static3")))]
        return f(r[0]["value_or_wtl"])
    hv_panel(a1, meths, ["Static3", "B6c_arch"], val,
             [("E2-E4", OI["sky"], "all E2–E4 (n = 123)"), ("HardConflicts", OI["orange"], "hard conflicts (n = 46)")], 0.85)
    a1.set_title("Hypervolume", loc="left", fontweight="bold")
    save(fig, out, "fig4_github", prev)


def fig_llm(out, prev):
    recs = json.loads((ROOT / "runs/llm_raw/gemini-3.5-flash-lite/llm_eval_results.json").read_text(encoding="utf-8"))
    turns = [0, 1, 2, 3, 4, 5]
    plot = [("B0", "o", "--", 1.2, 3.6), ("B1", "v", ":", 1.2, 3.8), ("B4", "D", "-.", 1.2, 3.4),
            ("B6c_best", "P", "-", 1.9, 5.2), ("B6c_guard", "*", "-", 1.9, 7.5)]
    fig, (a0, a1) = plt.subplots(1, 2, figsize=(6.5, 2.3), gridspec_kw={"wspace": 0.55})
    check = {}
    for m, mk, ls, lw, ms in plot:
        col = STYLE[m][0]
        for ax, key, start in ((a0, "d_pos", 0.0), (a1, "r_order", 1.0)):
            meds, q25, q75 = [start], [start], [start]
            raw = "B6c" if m == "B6c_best" else m  # the raw records store B6c_best under "B6c"
            for t in range(1, 6):
                vals = [float(sc["turns"][t - 1]["methods"][raw]["cum_metrics"][key]) for sc in recs
                        if sc["turns"][t - 1]["methods"][raw]["cum_metrics"].get("ok", 0.0) > 0.5
                        and sc["turns"][t - 1]["methods"][raw]["cum_metrics"].get(key) is not None]
                meds.append(float(np.median(vals)))
                q25.append(float(np.percentile(vals, 25)))
                q75.append(float(np.percentile(vals, 75)))
            ax.plot(turns, meds, color=col, linestyle=ls, marker=mk, linewidth=lw, markersize=ms, zorder=3 if m.startswith("B6c") else 2,
                    markeredgecolor="#222222" if m.startswith("B6c") else col, markeredgewidth=0.3)
            check[(m, key)] = meds
    # direct labels at the right end
    lab_y = {}
    for m, *_ in plot:
        lab_y[m] = check[(m, "d_pos")][-1]
    # nudge labels apart (drift panel)
    order = sorted(lab_y, key=lambda k: lab_y[k])
    ypos, prev_y = {}, -1
    for k in order:
        y = max(lab_y[k], prev_y + 0.0135)
        ypos[k] = y
        prev_y = y
    for m, *_ in plot:
        a0.annotate(mono(m), xy=(5, lab_y[m]), xytext=(5.22, ypos[m]), fontsize=6.8, color=DARK[m], va="center", annotation_clip=False,
                    arrowprops=dict(arrowstyle="-", lw=0.4, color="#888888", shrinkA=0, shrinkB=1))
    for ax in (a0, a1):
        ax.axvline(3.0, color="#777777", ls=":", lw=0.9)
        ax.set_xticks(turns)
        ax.set_xlabel("Edit turn $t$ (turn 0 = first diagram)")
        ax.grid(True, alpha=0.25, lw=0.5)
    a0.set_xlim(-0.1, 5.1)
    a0.set_ylabel(r"Cumulative $D_{\mathrm{pos}}(0\to t)$, median")
    a0.set_title("Drift from the first diagram (lower is better)", loc="left", fontweight="bold", fontsize=7.6)
    a1.set_ylabel(r"Cumulative $R_{\mathrm{ord}}(0\to t)$, median")
    a1.set_title("Order kept (higher is better)", loc="left", fontweight="bold", fontsize=7.6)
    a1.set_ylim(0.5, 1.03)
    a0.text(3.07, 0.215, "turn 3 adds the first labelled\nedge, which changes Graphviz's\nlayout mode", fontsize=6.3, color="#444444", va="top")
    a0.set_ylim(-0.005, 0.22)
    fig.legend([plt.Line2D([0], [0], color=STYLE[m][0], marker=mk, ls=ls, lw=lw, ms=min(ms, 6)) for m, mk, ls, lw, ms in plot],
               [mono(m) for m, *_ in plot], loc="lower center", frameon=False, fontsize=6.8, ncol=5, handlelength=2.4,
               bbox_to_anchor=(0.5, -0.15), columnspacing=1.2)
    save(fig, out, "fig5_llm", prev)
    return check


OFFS = {
    "synthetic": {"B0": (7, 0, "left"), "B6c_best": (-3, 17, "left"), "B4": (8, -9, "left"), "ELK_stateless": (8, 0, "left"),
                  "ELK_model_order": (8, -8, "left"), "ELK_interactive": (0, 14, "center")},
    "github": {"B0": (8, 0, "left"), "B6c_best": (0, 11, "center"), "B6c_guard": (9, -3, "left"), "B4": (9, 0, "left"),
               "ELK_stateless": (8, 0, "left"), "ELK_model_order": (8, 0, "left"), "ELK_interactive": (-6, 12, "right")},
}


def fig_elk(out, prev):
    fig, axes = plt.subplots(1, 2, figsize=(6.5, 2.55), gridspec_kw={"wspace": 0.3})
    for ax, ds, ttl in ((axes[0], "synthetic", "Synthetic E2–E4 (n = 90)"), (axes[1], "github", "GitHub E2–E4 (n = 123)")):
        pts = []
        for r in T8:
            if r["dataset"] != ds or r["scope"] != "E2-E4":
                continue
            m = r["method"]
            if r["engine"] == "Graphviz_14.1.2" and m not in ("B0", "B4", "B6c_best", "B6c_guard"):
                continue
            pts.append((m, f(r["q_cross_abs_med"]), f(r["d_pos_med"])))
        scatter_panel(ax, pts, r"Median crossings $Q_{\mathrm{cross}}$ (absolute)", ttl, offs=OFFS[ds], arrow=None, join="\n")
    save(fig, out, "fig6_elk", prev)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE.parent / "figures"))
    ap.add_argument("--preview", default="")
    a = ap.parse_args()
    out, prev = Path(a.out), (Path(a.preview) if a.preview else None)
    fig_synthetic(out, prev)
    fig_github(out, prev)
    chk = fig_llm(out, prev)
    fig_elk(out, prev)
    # consistency of the LLM curves with T7 (medians at turn t)
    worst = 0.0
    for m in ("B0", "B4", "B6c_best", "B6c_guard"):
        for t in range(1, 6):
            worst = max(worst, abs(chk[(m, "d_pos")][t] - llm(f"T{t}", m, "cum_d_pos_med")))
            worst = max(worst, abs(chk[(m, "r_order")][t] - llm(f"T{t}", m, "cum_r_order_med")))
    print("max |curve median - T7| =", round(worst, 5))
    assert worst < 5e-4, worst


if __name__ == "__main__":
    main()
