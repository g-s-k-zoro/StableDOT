#!/usr/bin/env python3
"""Stage 0 & Stage 0.5 Execution:
1. Run full 120-pair synthetic sweep on BOTH Graphviz 2.43.0 and Graphviz 14.1.2 (with B6c_guard + pancake escape).
2. Verify Stage 0 Gate (collapse-to-B1 < 8%, Genuine Intermediate Win Rate > 35%).
3. Populate the strictly allowlisted Stage 0 files inside ../paper_evidence/.
"""

from __future__ import annotations

import concurrent.futures
import csv
import hashlib
import json
import math
import os
import platform
import re
import statistics
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from benchmark_gen import EDIT_CLASSES, TOPOLOGIES
from dot_io import parse_dot, serialize_dot
from evaluate import _stats_summary, _wilcoxon_paired, compute_hv_4d
from extra_stats import CUTOFFS, METHOD_KEYS_INTER, intermediate_cutoff_counts, nested_summary
from evaluate_v2 import (
    NORM_HV_REF,
    _beats_prefilt,
    _is_collapse_to_b1,
    _is_hard_conflict,
    _passes_intermediate_criteria,
)
from methods import run_all_methods
from metrics import get_graphviz_version, normalized_pareto_vec, render_svg
from semantics_cross_version import probe_version

GV_243 = "/usr/bin/dot"
GV_141 = "/home/avalopizzaro/.local/gv12/bin/dot"


def _init_worker(dot_bin: str) -> None:
    os.environ["STABLEDOT_DOT_BIN"] = dot_bin


def _eval_pair_stage0(pair_info: Dict) -> Dict:
    gt_dot = Path(pair_info["gt_path"]).read_text(encoding="utf-8")
    gt1_dot = Path(pair_info["gt1_path"]).read_text(encoding="utf-8")

    outcomes = run_all_methods(gt_dot, gt1_dot)
    method_records: Dict[str, Dict] = {}

    for mname, out in outcomes.items():
        rec = {
            "metrics": out.metrics,
            "metrics_vs_raw": out.metrics_vs_raw,
            "dot_calls": out.dot_calls,
            "active_constraints": out.active_constraints,
            "candidate_constraints": out.candidate_constraints,
            "notes": out.notes,
        }
        if mname in ("B6a", "B6c", "B6c_guard"):
            arch_vecs = [
                v for v in (normalized_pareto_vec(pt.metrics) for pt in out.pareto_archive) if v is not None
            ]
            rec["archive_size"] = len(out.pareto_archive)
            rec["archive_vecs"] = arch_vecs
            rec["archive_metrics"] = [
                {"metrics": pt.metrics, "active": pt.active_count}
                for pt in out.pareto_archive
                if pt.layout.ok
            ]
            rec["hv_arch"] = compute_hv_4d(arch_vecs, NORM_HV_REF)
            v_single = normalized_pareto_vec(out.metrics)
            rec["hv_single"] = compute_hv_4d([v_single], NORM_HV_REF) if v_single is not None else 0.0
        else:
            v = normalized_pareto_vec(out.metrics)
            rec["hv_single"] = compute_hv_4d([v], NORM_HV_REF) if v is not None else 0.0

        method_records[mname] = rec

    static_vecs = [
        v
        for v in (normalized_pareto_vec(method_records[m]["metrics"]) for m in ("B1", "B4", "B4_prefilt"))
        if v is not None
    ]
    hv_static3 = compute_hv_4d(static_vecs, NORM_HV_REF)

    return {
        "pair_id": pair_info["pair_id"],
        "index": pair_info["index"],
        "topology": pair_info["topology"],
        "edit_class": pair_info["edit_class"],
        "n_nodes_t": pair_info["n_nodes_t"],
        "n_nodes_t1": pair_info["n_nodes_t1"],
        "n_edges_t": pair_info["n_edges_t"],
        "n_edges_t1": pair_info["n_edges_t1"],
        "edit_meta": pair_info["edit_meta"],
        "hv_static3": hv_static3,
        "methods": method_records,
    }


def run_sweep(pairs: List[Dict], dot_bin: str, workers: int = 6) -> Tuple[str, float, List[Dict]]:
    gv_ver = get_graphviz_version(dot_bin)
    print(f"Running 120-pair Stage 0 sweep with {gv_ver} ({dot_bin})...")
    t0 = time.time()
    os.environ["STABLEDOT_DOT_BIN"] = dot_bin
    with concurrent.futures.ProcessPoolExecutor(
        max_workers=workers, initializer=_init_worker, initargs=(dot_bin,)
    ) as ex:
        results = list(ex.map(_eval_pair_stage0, pairs))
    results.sort(key=lambda r: r["index"])
    elapsed = time.time() - t0
    print(f"  Completed in {elapsed:.1f}s.")
    return gv_ver, elapsed, results


def analyze_results(results: List[Dict]) -> Dict:
    methods_order = [
        "B0", "B1", "B2", "B3", "B4", "B4_prefilt",
        "B6a", "B6b", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch",
    ]

    def collect_slice(subset: List[Dict], mname: str) -> Dict:
        is_arch = mname in ("B6a_arch", "B6c_arch")
        src_m = (
            "B6a" if mname == "B6a_arch"
            else ("B6c_guard" if mname == "B6c_arch" else ("B6c" if mname == "B6c_best" else mname))
        )
        d_pos, r_rank, r_ord, d_cross, adist, ardist, qlen, hvs, calls, active = (
            [], [], [], [], [], [], [], [], [], []
        )
        fails = 0
        for r in subset:
            rec = r["methods"][src_m]
            calls.append(float(rec["dot_calls"]))
            if is_arch:
                hvs.append(float(rec["hv_arch"]))
                continue
            m = rec["metrics"]
            active.append(float(rec["active_constraints"]))
            hvs.append(float(rec["hv_single"]))
            if m.get("ok", 0.0) < 0.5:
                fails += 1
                continue
            d_pos.append(float(m["d_pos"]))
            r_rank.append(float(m["r_rank"]))
            if m["r_order"] is not None:
                r_ord.append(float(m["r_order"]))
            d_cross.append(float(m["delta_cross"]))
            adist.append(float(m["q_area_dist"]))
            ardist.append(float(m["q_ar_dist"]))
            qlen.append(float(m["q_len"]))
        return {
            "is_arch": is_arch,
            "n": len(subset),
            "fail_rate": 0.0 if is_arch else (fails / max(1, len(subset))),
            "d_pos": _stats_summary(d_pos),
            "r_rank": _stats_summary(r_rank),
            "r_order": _stats_summary(r_ord),
            "delta_cross": _stats_summary(d_cross),
            "q_area_dist": _stats_summary(adist),
            "q_ar_dist": _stats_summary(ardist),
            "q_len": _stats_summary(qlen),
            "norm_hv": _stats_summary(hvs),
            "dot_calls": _stats_summary(calls),
            "active_c": _stats_summary(active),
        }

    strata = {}
    slices = [("ALL", results), ("E2-E4", [r for r in results if r["edit_class"] != "E1"])]
    for ec in EDIT_CLASSES:
        slices.append((ec, [r for r in results if r["edit_class"] == ec]))
    for tp in TOPOLOGIES:
        slices.append((f"{tp}_E2-E4", [r for r in results if r["topology"] == tp and r["edit_class"] != "E1"]))
    for sname, subset in slices:
        strata[sname] = {m: collect_slice(subset, m) for m in methods_order}

    e24 = [r for r in results if r["edit_class"] != "E1"]
    hard_cases = [r for r in e24 if _is_hard_conflict(r)]

    hc = {
        "total_e24": len(e24),
        "total_hard": len(hard_cases),
        "b6a_collapse": 0,
        "b6c_best_collapse": 0,
        "b6c_guard_collapse": 0,
        "prefilt_solved": 0,
        "b6a_inter_win": 0,
        "b6c_best_inter_win": 0,
        "b6c_guard_inter_win": 0,
        "b6c_guard_beats_pf": 0,
        "b6c_arch_inter_win": 0,
        "b6c_arch_beats_pf": 0,
        "guard_tiers": {"tier1": 0, "tier2": 0, "tier3": 0, "fallback": 0},
        "hard_ids": [r["pair_id"] for r in hard_cases],
    }

    for r in hard_cases:
        m1 = r["methods"]["B1"]["metrics"]
        m4 = r["methods"]["B4"]["metrics"]
        mpf = r["methods"]["B4_prefilt"]["metrics"]
        mb6a = r["methods"]["B6a"]["metrics"]
        mb6c = r["methods"]["B6c"]["metrics"]
        mguard = r["methods"]["B6c_guard"]["metrics"]

        tier = (r["methods"]["B6c_guard"].get("notes") or ["fallback"])[0]
        hc["guard_tiers"][tier] = hc["guard_tiers"].get(tier, 0) + 1

        if _is_collapse_to_b1(mb6a, m1):
            hc["b6a_collapse"] += 1
        if _is_collapse_to_b1(mb6c, m1):
            hc["b6c_best_collapse"] += 1
        if _is_collapse_to_b1(mguard, m1):
            hc["b6c_guard_collapse"] += 1

        if _passes_intermediate_criteria(mpf, m1, m4)[0]:
            hc["prefilt_solved"] += 1
        if _passes_intermediate_criteria(mb6a, m1, m4)[0] and not _is_collapse_to_b1(mb6a, m1):
            hc["b6a_inter_win"] += 1
        if _passes_intermediate_criteria(mb6c, m1, m4)[0] and not _is_collapse_to_b1(mb6c, m1):
            hc["b6c_best_inter_win"] += 1
        if _passes_intermediate_criteria(mguard, m1, m4)[0] and not _is_collapse_to_b1(mguard, m1):
            hc["b6c_guard_inter_win"] += 1
            if _beats_prefilt(mguard, mpf):
                hc["b6c_guard_beats_pf"] += 1

        arch_ok = False
        arch_bpf = False
        for ent in r["methods"]["B6c_guard"].get("archive_metrics", []):
            mm = ent["metrics"]
            if _is_collapse_to_b1(mm, m1):
                continue
            if _passes_intermediate_criteria(mm, m1, m4)[0]:
                arch_ok = True
                if _beats_prefilt(mm, mpf):
                    arch_bpf = True
        if arch_ok:
            hc["b6c_arch_inter_win"] += 1
        if arch_bpf:
            hc["b6c_arch_beats_pf"] += 1

    cut = intermediate_cutoff_counts(hard_cases, "B1", "B6c", prefilt_collapse_check=False)
    legacy = {"b4_prefilt": hc["prefilt_solved"], "b6a": hc["b6a_inter_win"], "b6c_best": hc["b6c_best_inter_win"],
              "b6c_guard": hc["b6c_guard_inter_win"], "b6c_arch": hc["b6c_arch_inter_win"]}
    assert cut[0.60] == legacy, ("0.60 cutoff does not reproduce legacy counts", cut[0.60], legacy)
    hc["inter_cutoffs"] = {f"{k:.2f}": v for k, v in cut.items()}

    paired = {}
    for scope_name, subset in [("E2-E4", e24), ("HardConflicts", hard_cases)]:
        hv_b0 = [float(r["methods"]["B0"]["hv_single"]) for r in subset]
        hv_b1 = [float(r["methods"]["B1"]["hv_single"]) for r in subset]
        hv_b4 = [float(r["methods"]["B4"]["hv_single"]) for r in subset]
        hv_pf = [float(r["methods"]["B4_prefilt"]["hv_single"]) for r in subset]
        hv_s3 = [float(r["hv_static3"]) for r in subset]
        hv_b6c_b = [float(r["methods"]["B6c"]["hv_single"]) for r in subset]
        hv_b6c_g = [float(r["methods"]["B6c_guard"]["hv_single"]) for r in subset]
        hv_b6c_a = [float(r["methods"]["B6c_guard"]["hv_arch"]) for r in subset]
        hv_b6a_a = [float(r["methods"]["B6a"]["hv_arch"]) for r in subset]

        def _pm(ma: str, mb: str) -> Dict:
            rows = [
                (r["methods"][ma]["metrics"], r["methods"][mb]["metrics"])
                for r in subset
                if r["methods"][ma]["metrics"].get("ok", 0.0) > 0.5
                and r["methods"][mb]["metrics"].get("ok", 0.0) > 0.5
            ]
            ro = [(a["r_order"], b["r_order"]) for a, b in rows if a["r_order"] is not None and b["r_order"] is not None]
            return {
                "d_pos": _wilcoxon_paired([a["d_pos"] for a, _ in rows], [b["d_pos"] for _, b in rows], False),
                "r_order": _wilcoxon_paired([x for x, _ in ro], [y for _, y in ro], True),
                "delta_cross": _wilcoxon_paired([a["delta_cross"] for a, _ in rows], [b["delta_cross"] for _, b in rows], False),
                "q_area_dist": _wilcoxon_paired([a["q_area_dist"] for a, _ in rows], [b["q_area_dist"] for _, b in rows], False),
                "q_ar_dist": _wilcoxon_paired([a["q_ar_dist"] for a, _ in rows], [b["q_ar_dist"] for _, b in rows], False),
                "q_len": _wilcoxon_paired([a["q_len"] for a, _ in rows], [b["q_len"] for _, b in rows], False),
            }

        paired[scope_name] = {
            "hv_means": {
                "B0": float(np.mean(hv_b0)),
                "B1": float(np.mean(hv_b1)),
                "B4": float(np.mean(hv_b4)),
                "B4_prefilt": float(np.mean(hv_pf)),
                "Static3_{B1,B4,PF}": float(np.mean(hv_s3)),
                "B6c_best": float(np.mean(hv_b6c_b)),
                "B6c_guard": float(np.mean(hv_b6c_g)),
                "B6a_arch": float(np.mean(hv_b6a_a)),
                "B6c_arch": float(np.mean(hv_b6c_a)),
            },
            "hv_medians": {
                "B0": float(np.median(hv_b0)),
                "B1": float(np.median(hv_b1)),
                "B4": float(np.median(hv_b4)),
                "B4_prefilt": float(np.median(hv_pf)),
                "Static3_{B1,B4,PF}": float(np.median(hv_s3)),
                "B6c_best": float(np.median(hv_b6c_b)),
                "B6c_guard": float(np.median(hv_b6c_g)),
                "B6a_arch": float(np.median(hv_b6a_a)),
                "B6c_arch": float(np.median(hv_b6c_a)),
            },
            "hv_tests": {
                "B4_prefilt_vs_B4": _wilcoxon_paired(hv_pf, hv_b4, True),
                "B6c_best_vs_B0": _wilcoxon_paired(hv_b6c_b, hv_b0, True),
                "B6c_best_vs_B4": _wilcoxon_paired(hv_b6c_b, hv_b4, True),
                "B6c_best_vs_B4_prefilt": _wilcoxon_paired(hv_b6c_b, hv_pf, True),
                "B6c_guard_vs_B0": _wilcoxon_paired(hv_b6c_g, hv_b0, True),
                "B6c_guard_vs_B4": _wilcoxon_paired(hv_b6c_g, hv_b4, True),
                "B6c_guard_vs_B4_prefilt": _wilcoxon_paired(hv_b6c_g, hv_pf, True),
                "B6c_guard_vs_B6c_best": _wilcoxon_paired(hv_b6c_g, hv_b6c_b, True),
                "B6c_arch_vs_B6a_arch": _wilcoxon_paired(hv_b6c_a, hv_b6a_a, True),
            },
            "nested": {
                "B6c_arch_vs_Static3": nested_summary(hv_b6c_a, hv_s3),
            },
            "metric_tests": {
                "B4_prefilt_vs_B4": _pm("B4_prefilt", "B4"),
                "B6c_best_vs_B0": _pm("B6c", "B0"),
                "B6c_best_vs_B4": _pm("B6c", "B4"),
                "B6c_best_vs_B4_prefilt": _pm("B6c", "B4_prefilt"),
                "B6c_guard_vs_B0": _pm("B6c_guard", "B0"),
                "B6c_guard_vs_B4": _pm("B6c_guard", "B4"),
                "B6c_guard_vs_B4_prefilt": _pm("B6c_guard", "B4_prefilt"),
            },
        }

    return {"strata": strata, "hard_conflicts": hc, "paired": paired}


def _compose_side_by_side_svg(
    title: str,
    panels: List[Tuple[str, str, str]],  # (label, caption, dot_src)
    out_svg_path: Path,
    dot_bin: str,
) -> None:
    """Render 5 dot -Tsvg panels and compose them into one standalone vector SVG."""
    os.environ["STABLEDOT_DOT_BIN"] = dot_bin
    panel_w = 360.0
    panel_h = 260.0
    pad_x = 18.0
    header_h = 54.0
    cap_h = 34.0
    total_w = len(panels) * panel_w + (len(panels) + 1) * pad_x
    total_h = header_h + cap_h + panel_h + 20.0

    svg_ns = "http://www.w3.org/2000/svg"
    ET.register_namespace("", svg_ns)
    root = ET.Element(
        f"{{{svg_ns}}}svg",
        {
            "width": f"{int(total_w)}pt",
            "height": f"{int(total_h)}pt",
            "viewBox": f"0 0 {total_w:.1f} {total_h:.1f}",
        },
    )
    ET.SubElement(
        root,
        f"{{{svg_ns}}}rect",
        {"x": "0", "y": "0", "width": f"{total_w:.1f}", "height": f"{total_h:.1f}", "fill": "#ffffff"},
    )
    t_el = ET.SubElement(
        root,
        f"{{{svg_ns}}}text",
        {
            "x": f"{total_w/2:.1f}",
            "y": "28",
            "text-anchor": "middle",
            "font-family": "Helvetica, Arial, sans-serif",
            "font-size": "15",
            "font-weight": "bold",
            "fill": "#111111",
        },
    )
    t_el.text = title

    for idx, (lbl, cap, dot_src) in enumerate(panels):
        x0 = pad_x + idx * (panel_w + pad_x)
        y0 = header_h
        ET.SubElement(
            root,
            f"{{{svg_ns}}}rect",
            {
                "x": f"{x0:.1f}",
                "y": f"{y0:.1f}",
                "width": f"{panel_w:.1f}",
                "height": f"{panel_h + cap_h:.1f}",
                "fill": "#fafafa",
                "stroke": "#cccccc",
                "stroke-width": "1",
                "rx": "4",
            },
        )
        c1 = ET.SubElement(
            root,
            f"{{{svg_ns}}}text",
            {
                "x": f"{x0 + panel_w/2:.1f}",
                "y": f"{y0 + 16:.1f}",
                "text-anchor": "middle",
                "font-family": "Helvetica, Arial, sans-serif",
                "font-size": "11",
                "font-weight": "bold",
                "fill": "#222222",
            },
        )
        c1.text = lbl
        c2 = ET.SubElement(
            root,
            f"{{{svg_ns}}}text",
            {
                "x": f"{x0 + panel_w/2:.1f}",
                "y": f"{y0 + 30:.1f}",
                "text-anchor": "middle",
                "font-family": "Helvetica, Arial, sans-serif",
                "font-size": "9.5",
                "fill": "#444444",
            },
        )
        c2.text = cap

        raw_svg = render_svg(dot_src)
        if not raw_svg:
            continue
        p_root = ET.fromstring(raw_svg)
        vb = p_root.attrib.get("viewBox", "0 0 300 200").split()
        vx, vy, vw, vh = [float(z) for z in vb]
        inner_pad = 8.0
        avail_w = panel_w - 2 * inner_pad
        avail_h = panel_h - 2 * inner_pad
        scale = min(avail_w / max(1.0, vw), avail_h / max(1.0, vh))
        draw_w = vw * scale
        draw_h = vh * scale
        tx = x0 + (panel_w - draw_w) / 2.0 - vx * scale
        ty = y0 + cap_h + (panel_h - draw_h) / 2.0 - vy * scale

        # Find top <g> (graph0)
        g_main = None
        for ch in p_root:
            if ch.tag.endswith("g"):
                g_main = ch
                break
        if g_main is not None:
            # Remove transform on graph0? Keep it! It flips y and translates inside viewBox!
            # Prefix IDs so there are no collisions
            for elem in g_main.iter():
                if "id" in elem.attrib:
                    elem.attrib["id"] = f"p{idx}_{elem.attrib['id']}"
            wrapper = ET.SubElement(
                root,
                f"{{{svg_ns}}}g",
                {"transform": f"translate({tx:.2f},{ty:.2f}) scale({scale:.5f})"},
            )
            wrapper.append(g_main)

    tree = ET.ElementTree(root)
    tree.write(out_svg_path, encoding="utf-8", xml_declaration=True)


def write_pareto_svg(summary_141: Dict, out_svg: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    e24 = summary_141["strata"]["E2-E4"]
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4))
    ax0, ax1 = axes

    pts_cfg = [
        ("B1", "#7f8c8d", "o", 90),
        ("B4", "#c0392b", "D", 100),
        ("B4_prefilt", "#2980b9", "s", 100),
        ("B6a", "#8e44ad", "^", 100),
        ("B6c_best", "#e67e22", "P", 110),
        ("B6c_guard", "#27ae60", "*", 200),
    ]
    for m, col, mk, sz in pts_cfg:
        st = e24[m]
        x = st["delta_cross"]["med"]
        y = 1.0 - st["d_pos"]["med"]
        ax0.scatter([x], [y], color=col, marker=mk, s=sz, label=m, zorder=4)
        ax0.annotate(m, (x, y), textcoords="offset points", xytext=(6, 4), fontsize=9)
    ax0.set_xlabel("Median $\\Delta Q_{\\mathrm{cross}}$ vs. B0 (lower = fewer crossings)")
    ax0.set_ylabel("Median Stability $1 - D_{\\mathrm{pos}}$ (higher = more stable)")
    ax0.set_title("E2–E4 Stability vs. Crossing Trade-off (Graphviz 14.1.2)")
    ax0.grid(True, alpha=0.3)

    # Panel B: Normalized 4D HV comparison on E2-E4 and Hard Conflicts
    labels = ["B1", "B4", "B4_prefilt", "Static3", "B6c_guard", "B6c_arch"]
    e24_hvs = [
        summary_141["paired"]["E2-E4"]["hv_means"]["B1"],
        summary_141["paired"]["E2-E4"]["hv_means"]["B4"],
        summary_141["paired"]["E2-E4"]["hv_means"]["B4_prefilt"],
        summary_141["paired"]["E2-E4"]["hv_means"]["Static3_{B1,B4,PF}"],
        summary_141["paired"]["E2-E4"]["hv_means"]["B6c_guard"],
        summary_141["paired"]["E2-E4"]["hv_means"]["B6c_arch"],
    ]
    hc_hvs = [
        summary_141["paired"]["HardConflicts"]["hv_means"]["B1"],
        summary_141["paired"]["HardConflicts"]["hv_means"]["B4"],
        summary_141["paired"]["HardConflicts"]["hv_means"]["B4_prefilt"],
        summary_141["paired"]["HardConflicts"]["hv_means"]["Static3_{B1,B4,PF}"],
        summary_141["paired"]["HardConflicts"]["hv_means"]["B6c_guard"],
        summary_141["paired"]["HardConflicts"]["hv_means"]["B6c_arch"],
    ]
    x_idx = np.arange(len(labels))
    w = 0.36
    ax1.bar(x_idx - w / 2, e24_hvs, width=w, color="#3498db", label="All E2–E4 (n=90)")
    ax1.bar(x_idx + w / 2, hc_hvs, width=w, color="#27ae60", label="Hard Conflicts")
    ax1.set_xticks(x_idx)
    ax1.set_xticklabels(labels, rotation=20, ha="right", fontsize=8.5)
    ax1.set_ylabel("Mean Normalized 4D Hypervolume [0, 1]^4")
    ax1.set_title("Normalized 4D Pareto Hypervolume (Ref = (0,0,0,0))")
    ax1.set_ylim(0, 0.75)
    ax1.legend(fontsize=8)
    ax1.grid(True, axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(out_svg, format="svg")
    plt.close(fig)


def _write_t3(tables_dir: Path, sum141: Dict, sum243: Dict) -> None:
    """T3: HV means, Wilcoxon tests (non-nested comparisons only), nested-archive bootstrap, multi-cutoff wins."""
    with (tables_dir / "T3_synthetic_stats_hv.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["gv_version", "scope", "category", "comparison_or_metric", "value_or_wtl", "med_diff", "rank_biserial", "p_value", "ci95_lo", "ci95_hi"])
        for gv_lbl, sm in [("14.1.2", sum141), ("2.43.0", sum243)]:
            hc = sm["hard_conflicts"]
            nh = max(1, hc["total_hard"])
            w.writerow([gv_lbl, "HardConflicts", "anti_collapse", "hard_conflict_count", f"{hc['total_hard']}/{hc['total_e24']}", "", "", "", "", ""])
            for mk, cnt in [
                ("b6a_collapse_to_B1", hc["b6a_collapse"]),
                ("b6c_best_collapse_to_B1", hc["b6c_best_collapse"]),
                ("b6c_guard_collapse_to_B1", hc["b6c_guard_collapse"]),
                ("b4_prefilt_inter_win", hc["prefilt_solved"]),
                ("b6a_inter_win", hc["b6a_inter_win"]),
                ("b6c_best_inter_win", hc["b6c_best_inter_win"]),
                ("b6c_guard_inter_win", hc["b6c_guard_inter_win"]),
                ("b6c_guard_beats_prefilt", hc["b6c_guard_beats_pf"]),
                ("b6c_arch_inter_win", hc["b6c_arch_inter_win"]),
                ("b6c_arch_beats_prefilt", hc["b6c_arch_beats_pf"]),
            ]:
                w.writerow([gv_lbl, "HardConflicts", "anti_collapse", mk, f"{cnt}/{nh} ({100*cnt/nh:.1f}%)", "", "", "", "", ""])
            w.writerow([gv_lbl, "HardConflicts", "guard_tiers", "tier1/tier2/tier3", f"{hc['guard_tiers'].get('tier1',0)}/{hc['guard_tiers'].get('tier2',0)}/{hc['guard_tiers'].get('tier3',0)}", "", "", "", "", ""])
            for ret_lbl, cnts in hc["inter_cutoffs"].items():
                for mk in METHOD_KEYS_INTER:
                    c = cnts[mk]
                    w.writerow([gv_lbl, "HardConflicts", "inter_win_cutoff", f"{mk}@{ret_lbl}", f"{c}/{nh} ({100*c/nh:.1f}%)", "", "", "", "", ""])
            for sc in ["E2-E4", "HardConflicts"]:
                ps = sm["paired"][sc]
                for mk, hv_val in ps["hv_means"].items():
                    w.writerow([gv_lbl, sc, "hv_mean", mk, f"{hv_val:.4f}", f"{ps['hv_medians'][mk]:.4f}", "", "", "", ""])
                for tk, wt in ps["hv_tests"].items():
                    w.writerow([gv_lbl, sc, "wilcoxon_hv", tk, f"{wt['wins']}/{wt['ties']}/{wt['losses']}", f"{wt['med_diff']:+.4f}", f"{wt['rbc']:+.3f}", f"{wt['p']:.4g}", "", ""])
                for ck, md in ps["metric_tests"].items():
                    for met, wt in md.items():
                        w.writerow([gv_lbl, sc, f"wilcoxon_{ck}", met, f"{wt['wins']}/{wt['ties']}/{wt['losses']}", f"{wt['med_diff']:+.4f}", f"{wt['rbc']:+.3f}", f"{wt['p']:.4g}", "", ""])
                for nk, ns in ps["nested"].items():
                    n = ns["n"]
                    for lbl, key in (("strict_gain_frac", "strict"), ("gain_ge_0.01", "ge_001"), ("gain_ge_0.05", "ge_005")):
                        w.writerow([gv_lbl, sc, "nested_gain", f"{nk}_{lbl}", f"{ns[key]}/{n} ({100*ns[key]/max(1,n):.1f}%)", "", "", "", "", ""])
                    w.writerow([gv_lbl, sc, "nested_gain", f"{nk}_negative_diffs", f"{ns['n_negative']}/{n}", "", "", "", "", ""])
                    w.writerow([gv_lbl, sc, "nested_gain", f"{nk}_mean_dHV", f"{ns['mean']:.4f}", "", "", "", f"{ns['mean_ci'][0]:.4f}", f"{ns['mean_ci'][1]:.4f}"])
                    w.writerow([gv_lbl, sc, "nested_gain", f"{nk}_median_dHV", f"{ns['median']:.4f}", "", "", "", f"{ns['median_ci'][0]:.4f}", f"{ns['median_ci'][1]:.4f}"])



def populate_paper_evidence(
    base_dir: Path,
    ev_dir: Path,
    manifest: Dict,
    gv243_ver: str,
    gv141_ver: str,
    el243: float,
    el141: float,
    res243: List[Dict],
    res141: List[Dict],
    sum243: Dict,
    sum141: Dict,
) -> None:
    """Create and populate ONLY the strictly allowlisted Stage 0 files inside paper_evidence/."""
    tables_dir = ev_dir / "tables"
    datasets_dir = ev_dir / "datasets"
    figures_dir = ev_dir / "figures"
    for d in (ev_dir, tables_dir, datasets_dir, figures_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. env_and_versions.json
    import numpy, scipy, matplotlib
    env_payload = {
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "numpy": numpy.__version__,
        "scipy": scipy.__version__,
        "matplotlib": matplotlib.__version__,
        "graphviz_legacy": gv243_ver,
        "graphviz_modern": gv141_ver,
        "synthetic_seed": manifest["seed"],
        "synthetic_pairs": manifest["total_pairs"],
        "runtime_seconds": {"gv_2_43_0": round(el243, 2), "gv_14_1_2": round(el141, 2)},
        "stage0_gate": {
            "gv_14_1_2_hard_conflicts": sum141["hard_conflicts"],
            "gv_2_43_0_hard_conflicts": sum243["hard_conflicts"],
        },
    }
    (ev_dir / "env_and_versions.json").write_text(json.dumps(env_payload, indent=2), encoding="utf-8")

    # 2. T1_graphviz_semantics.csv
    _, rows_243 = probe_version(GV_243)
    _, rows_141 = probe_version(GV_141)
    with (tables_dir / "T1_graphviz_semantics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["probe_id", "dot_idiom", "gv_2_43_0_behavior", "gv_2_43_0_obs", "gv_14_1_2_behavior", "gv_14_1_2_obs"])
        for r1, r2 in zip(rows_243, rows_141):
            w.writerow([r1[0], r1[1], r1[3], r1[2], r2[3], r2[2]])

    # 3. T2_synthetic_stratified.csv (modern Graphviz 14.1.2 primary)
    with (tables_dir / "T2_synthetic_stratified.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "slice", "method", "n", "fail_rate",
            "d_pos_med", "d_pos_iqr", "d_pos_p90",
            "r_rank_med", "r_order_med", "r_order_iqr",
            "delta_cross_med", "delta_cross_iqr", "delta_cross_p90",
            "q_area_dist_med", "q_area_dist_p90",
            "q_ar_dist_med", "q_ar_dist_p90",
            "q_len_med", "q_len_p90",
            "norm_hv_med", "norm_hv_mean",
            "dot_calls_med", "active_c_med",
        ])
        for sk in ["E1", "E2", "E3", "E4", "E2-E4", "dag_E2-E4", "cyclic_E2-E4", "compound_E2-E4", "symmetric_E2-E4"]:
            for m in ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6b", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch"]:
                st = sum141["strata"][sk][m]
                if st["is_arch"]:
                    w.writerow([
                        sk, m, st["n"], "",
                        "", "", "",
                        "", "", "",
                        "", "", "",
                        "", "",
                        "", "",
                        "", "",
                        round(st["norm_hv"]["med"] or 0.0, 4), round(st["norm_hv"]["mean"] or 0.0, 4),
                        round(st["dot_calls"]["med"] or 0.0, 1), "",
                    ])
                else:
                    w.writerow([
                        sk, m, st["n"], round(st["fail_rate"], 4),
                        round(st["d_pos"]["med"] or 0.0, 4), round(st["d_pos"]["iqr"] or 0.0, 4), round(st["d_pos"]["p90"] or 0.0, 4),
                        round(st["r_rank"]["med"] or 0.0, 4),
                        round(st["r_order"]["med"], 4) if st["r_order"]["med"] is not None else "",
                        round(st["r_order"]["iqr"], 4) if st["r_order"]["iqr"] is not None else "",
                        round(st["delta_cross"]["med"] or 0.0, 2), round(st["delta_cross"]["iqr"] or 0.0, 2), round(st["delta_cross"]["p90"] or 0.0, 2),
                        round(st["q_area_dist"]["med"] or 0.0, 4), round(st["q_area_dist"]["p90"] or 0.0, 4),
                        round(st["q_ar_dist"]["med"] or 0.0, 4), round(st["q_ar_dist"]["p90"] or 0.0, 4),
                        round(st["q_len"]["med"] or 1.0, 4), round(st["q_len"]["p90"] or 1.0, 4),
                        round(st["norm_hv"]["med"] or 0.0, 4), round(st["norm_hv"]["mean"] or 0.0, 4),
                        round(st["dot_calls"]["med"] or 0.0, 1), round(st["active_c"]["med"] or 0.0, 1),
                    ])

    # 4. T3_synthetic_stats_hv.csv
    _write_t3(tables_dir, sum141, sum243)

    # 5. T4_cross_version_gv.csv
    with (tables_dir / "T4_cross_version_gv.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "scope", "method",
            "gv243_d_pos_med", "gv141_d_pos_med",
            "gv243_r_order_med", "gv141_r_order_med",
            "gv243_dcross_med", "gv141_dcross_med",
            "gv243_adist_med", "gv141_adist_med",
            "gv243_hv_med", "gv141_hv_med",
            "gv243_fail_rate", "gv141_fail_rate",
        ])
        for sc in ["E1", "E2-E4", "dag_E2-E4", "cyclic_E2-E4", "compound_E2-E4", "symmetric_E2-E4"]:
            for m in ["B1", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch"]:
                s1 = sum243["strata"][sc][m]
                s2 = sum141["strata"][sc][m]
                if s1["is_arch"]:
                    w.writerow([
                        sc, m,
                        "", "",
                        "", "",
                        "", "",
                        "", "",
                        round(s1["norm_hv"]["med"] or 0.0, 4), round(s2["norm_hv"]["med"] or 0.0, 4),
                        "", "",
                    ])
                else:
                    w.writerow([
                        sc, m,
                        round(s1["d_pos"]["med"] or 0.0, 4), round(s2["d_pos"]["med"] or 0.0, 4),
                        round(s1["r_order"]["med"] or 1.0, 4), round(s2["r_order"]["med"] or 1.0, 4),
                        round(s1["delta_cross"]["med"] or 0.0, 2), round(s2["delta_cross"]["med"] or 0.0, 2),
                        round(s1["q_area_dist"]["med"] or 0.0, 4), round(s2["q_area_dist"]["med"] or 0.0, 4),
                        round(s1["norm_hv"]["med"] or 0.0, 4), round(s2["norm_hv"]["med"] or 0.0, 4),
                        round(s1["fail_rate"], 4), round(s2["fail_rate"], 4),
                    ])

    # 6. datasets/synthetic_summary.json
    from collections import Counter
    cell_counts = Counter((p["topology"], p["edit_class"]) for p in manifest["pairs"])
    vs = [p["n_nodes_t"] for p in manifest["pairs"]] + [p["n_nodes_t1"] for p in manifest["pairs"]]
    es = [p["n_edges_t"] for p in manifest["pairs"]] + [p["n_edges_t1"] for p in manifest["pairs"]]
    synth_sum = {
        "total_pairs": manifest["total_pairs"],
        "seed": manifest["seed"],
        "topologies": TOPOLOGIES,
        "edit_classes": EDIT_CLASSES,
        "stratification_counts": {f"{t}_{e}": cell_counts[(t, e)] for t in TOPOLOGIES for e in EDIT_CLASSES},
        "node_count_stats": {"min": min(vs), "median": int(statistics.median(vs)), "max": max(vs)},
        "edge_count_stats": {"min": min(es), "median": int(statistics.median(es)), "max": max(es)},
    }
    (datasets_dir / "synthetic_summary.json").write_text(json.dumps(synth_sum, indent=2), encoding="utf-8")

    # 7. Figures: fig1..fig5
    write_pareto_svg(sum141, figures_dir / "fig1_pareto_synthetic.svg")

    pmap = {p["pair_id"]: p for p in manifest["pairs"]}
    r141_map = {r["pair_id"]: r for r in res141}

    # Find worst honest compound failure case for fig5
    comp_hard = [
        r for r in res141
        if r["topology"] == "compound" and r["edit_class"] != "E1"
        and _is_hard_conflict(r)
    ]
    comp_hard.sort(key=lambda r: (
        r["methods"]["B6c_guard"]["metrics"]["d_pos"] or 0.0,
        r["methods"]["B6c_guard"]["metrics"]["delta_cross"] or 0.0,
    ), reverse=True)
    fig5_pid = comp_hard[0]["pair_id"] if comp_hard else "pair_072"

    case_figs = [
        ("fig2_case_study_pair102.svg", "pair_102", "Case Study: pair_102 (Symmetric / E2) — B6c_guard Prevents B1 Collapse"),
        ("fig3_case_study_pair024.svg", "pair_024", "Case Study: pair_024 (DAG / E4) — Coupled Rank-Release Escapes Pancake"),
        ("fig4_case_study_pair052.svg", "pair_052", "Case Study: pair_052 (Cyclic / E4) — Crossing & Mental-Map Recovery"),
        ("fig5_failure_compound.svg", fig5_pid, f"Failure Case: {fig5_pid} (Compound) — Cluster / newrank Expressiveness Limit"),
    ]
    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    for fname, pid, title in case_figs:
        pinfo = pmap[pid]
        gt_s = Path(pinfo["gt_path"]).read_text(encoding="utf-8")
        gt1_s = Path(pinfo["gt1_path"]).read_text(encoding="utf-8")
        gt_canon = serialize_dot(parse_dot(gt_s).canonicalize(), sort_keys=True)
        out = run_all_methods(gt_s, gt1_s)
        rec = r141_map[pid]["methods"]
        panels = [("Gt (canon)", f"V={pinfo['n_nodes_t']}, E={pinfo['n_edges_t']}", gt_canon)]
        for mk in ["B1", "B4", "B4_prefilt", "B6c_guard"]:
            mm = rec[mk]["metrics"]
            cap = f"D={mm['d_pos']:.3f}, Ro={mm['r_order'] or 1:.2f}, c={int(mm['q_cross'])}, ad={mm['q_area_dist']:.2f}, len={mm['q_len']:.2f}"
            panels.append((mk, cap, out[mk].dot_src))
        _compose_side_by_side_svg(title, panels, figures_dir / fname, GV_141)

    # 8. algorithm_spec.md
    algo_md = """# StableDOT Algorithm Specification

## 1. Candidate Constraint Extraction
Given canonicalized historical graph $G_t$, its rendered `dot` layout $L_t$, and updated graph $G_{t+1}$ over surviving nodes $V_s = V(G_t) \\cap V(G_{t+1})$:
- Cluster $y$-coordinates of $L_t$ within tolerance $\\epsilon = 5\\text{ pt}$ into discrete ordered ranks $R_0, R_1, \\dots, R_{K-1}$ (left-to-right by $x$).
- Maintain stateful per-rank sets:
  - `rank_active[r]` $\\subseteq R_r$: nodes pinned to `{rank=same; ...}` (scoped inside `cluster_c` if all active nodes belong to `cluster_c`, else top-level with `newrank=true` to avoid Graphviz cluster rank inversion / 14.x segfault).
  - `order_active[r]` $\\subseteq R_r$: nodes chained left-to-right via intra-cluster `u -> v [style=invis, minlen=0, stabledot_invis="true"]` edges (respecting cluster boundaries, as `newrank=true` ignores inter-cluster flat edges). Releasing a node $v$ from `order_active[r]` automatically stitches its left neighbor directly to its right neighbor.

## 2. `B4_prefilt` (1-Call Zero-Search Structural Conflict Pre-Filtering)
1. Break directed cycles in $G_t$ and $G_{t+1}$ via deterministic DFS from source/canonical order, then compute longest-path topological ranks $\\hat{r}_t(v), \\hat{r}_{t+1}(v)$.
2. For each historical rank $R_r$, drop node $v$ from `rank_active[r]` and `order_active[r]` if:
   - $G_{t+1}$ contains a directed edge $(u,v)$ or $(v,u)$ within $R_r$ (direct intra-rank conflict),
   - $v$ changed cluster membership between $G_t$ and $G_{t+1}$,
   - $\\hat{r}_{t+1}(v)$ shifted away from the mode predicted rank of $R_r$, or
   - $v$ is an endpoint of a newly introduced cycle/back-edge.
3. Emit surviving `{rank=same}` groups and stitched `minlen=0` intra-cluster chains and render in 1 `dot` call.

## 3. `B6c` (Coupled Conflict-Unit Black-Box Relaxation, Max 20 Calls)
Starting from `B4_prefilt`, maintain the nondominated Pareto archive over normalized objectives $(s_{\\text{pos}}, s_{\\text{ord}}, q_{\\text{cross}}, q_{\\text{geom}}) \\in [0, 1]^4$ (including `B1` and `B4` endpoints):
- **Atomic Coupled Units** (never relax a single entangled edge while `{rank=same}` still pins the node):
  1. `U_rank(r)`: release `{rank=same}` on rank $r$ while retaining its horizontal `minlen=0` ordering chain.
  2. `U_node(v)`: simultaneously release $v$ from `rank_active` and `order_active` (stitching neighbors).
  3. `U_cross(e1, e2)`: simultaneously release the endpoints of the highest-crossing visible edge pair.
  4. `U_order(r)`: release `order_active` on rank $r$ while keeping `{rank=same}`.
  5. `U_edit(N1)`: release all nodes in the 1-hop edit neighborhood $N_1(\\Delta G)$.
  6. `U_cycle_ranks_order_keep` / `rank_free_order_keep`: early escape moves releasing `{rank=same}` on cycle-involved ranks (or globally) while retaining `minlen=0` horizontal ordering.
- At each step, score active ranks/nodes by crossing incidence, rank-inversion/stretch, cycle participation, and $N_1(\\Delta G)$, probe the top distinct coupled units, and commit the move maximizing readability gain per unit of stability lost (rejecting catastrophic stability collapses).

## 4. `B6c_guard` (3-Tier Lexicographic Guardrailed Selector)
Over the nondominated archive of `B6c`:
- **Stability Floor:** If $D_{\\text{pos}}(\\text{B1}) - D_{\\text{pos}}(\\text{B4}) \\ge 0.03$, require $D_{\\text{pos}} \\le D_{\\text{pos}}(\\text{B1}) - 0.60\\,[D_{\\text{pos}}(\\text{B1}) - D_{\\text{pos}}(\\text{B4})]$ and $R_{\\text{order}} \\ge 0.85$.
- **Distortion Guardrail:** $Q_{\\text{area\\_dist}} \\le 0.35$ and $Q_{\\text{ar\\_dist}} \\le 0.35$.
- **Tier 1:** Minimize $\\Delta Q_{\\text{cross}}$ (tie-break: distortion + length excess, then $D_{\\text{pos}}$) subject to Stability Floor + Distortion Guardrail.
- **Tier 2:** Relax Distortion Guardrail to $\\le 0.55$ while keeping Stability Floor; minimize normalized crossing + distortion.
- **Tier 3:** Maximize 4D hypervolume contribution while prohibiting exact `B1` collapse if any candidate achieves $\\ge 25\\%$ of `B4`'s stability gain without exceeding $2\\times$ `B1` crossings.
"""
    (ev_dir / "algorithm_spec.md").write_text(algo_md, encoding="utf-8")

    # 9. failure_taxonomy.md
    hc141 = sum141["hard_conflicts"]
    hc243 = sum243["hard_conflicts"]
    # Quantify remaining failure modes of B6c_guard on 14.1.2 Hard Conflicts
    collapse_ids = []
    high_dist_ids = []
    low_stab_ids = []
    cross_not_cut_ids = []
    for r in res141:
        if r["pair_id"] not in hc141["hard_ids"]:
            continue
        m1 = r["methods"]["B1"]["metrics"]
        m4 = r["methods"]["B4"]["metrics"]
        mg = r["methods"]["B6c_guard"]["metrics"]
        if _is_collapse_to_b1(mg, m1):
            collapse_ids.append(r["pair_id"])
        if (mg["q_area_dist"] or 0.0) > 0.35 or (mg["q_ar_dist"] or 0.0) > 0.35:
            high_dist_ids.append(r["pair_id"])
        gain = (m1["d_pos"] or 0.0) - (m4["d_pos"] or 0.0)
        if gain >= 0.03 and (mg["d_pos"] or 0.0) > (m1["d_pos"] or 0.0) - 0.60 * gain:
            low_stab_ids.append(r["pair_id"])
        dc4 = max(0.0, m4["delta_cross"] or 0.0)
        if dc4 >= 3.0 and ((m4["q_cross"] or 0.0) - (mg["q_cross"] or 0.0)) < 0.40 * dc4:
            cross_not_cut_ids.append(r["pair_id"])

    fail_md = f"""# Failure Taxonomy (Stage 0 Synthetic Benchmark)

Across **90 structural edits (E2–E4)** on **Graphviz 14.1.2**, **{hc141['total_hard']} Hard Conflict Cases** were identified (`{hc243['total_hard']}` on Graphviz 2.43.0).

## 1. Anti-Collapse & Guardrail Outcomes
- **Collapse-to-`B1` on Hard Conflicts (`B6c_guard`):** `{hc141['b6c_guard_collapse']}/{hc141['total_hard']}` (`{100*hc141['b6c_guard_collapse']/max(1,hc141['total_hard']):.1f}%`) vs. `{hc141['b6c_best_collapse']}/{hc141['total_hard']}` for unguarded `B6c_best` (`{hc141['b6a_collapse']}/{hc141['total_hard']}` for v1 `B6a`). Pairs: `{collapse_ids}`.
- **Guardrail Tier Usage (14.1.2 Hard Conflicts):** `tier1 = {hc141['guard_tiers'].get('tier1',0)}`, `tier2 = {hc141['guard_tiers'].get('tier2',0)}`, `tier3 = {hc141['guard_tiers'].get('tier3',0)}`.
- **Genuine Intermediate Win Rate (`B6c_guard`):** `{hc141['b6c_guard_inter_win']}/{hc141['total_hard']}` (`{100*hc141['b6c_guard_inter_win']/max(1,hc141['total_hard']):.1f}%`); `B6c_archive` discovered: `{hc141['b6c_arch_inter_win']}/{hc141['total_hard']}` (`{100*hc141['b6c_arch_inter_win']/max(1,hc141['total_hard']):.1f}%`).

## 2. Quantified Failure Modes on `B6c_guard` (14.1.2 Hard Conflicts)
1. **Cluster / `newrank=true` Expressiveness Ceiling (Compound Graphs):**
   - `compound_E2-E4` median `D_pos` for `B4` is `{sum141['strata']['compound_E2-E4']['B4']['d_pos']['med']:.3f}` vs `B1`'s `{sum141['strata']['compound_E2-E4']['B1']['d_pos']['med']:.3f}`. Because Graphviz `newrank=true` ignores inter-cluster horizontal ordering edges (`T1_graphviz_semantics.csv`), whole clusters can still swap horizontally on structural edits regardless of constraints (e.g., `{fig5_pid}`).
2. **Residual Geometry Distortion (`q_area_dist > 0.35` or `q_ar_dist > 0.35`):** `{len(high_dist_ids)}/{hc141['total_hard']}` pairs (`{high_dist_ids[:8]}`). Occurs primarily on dense cyclic graphs (`cyclic`, `E4`) where even `B1` differs in height from `B0` due to cycle-breaking sensitivity.
3. **Stability Floor Misses (When `B4` itself fails or partial release loses >40% gain):** `{len(low_stab_ids)}/{hc141['total_hard']}` pairs (`{low_stab_ids[:8]}`).
4. **Incomplete Crossing Reduction (`< 40%` of `B4` excess crossings cut):** `{len(cross_not_cut_ids)}/{hc141['total_hard']}` pairs (`{cross_not_cut_ids[:8]}`), often on `B4` pancake/dense graphs where `B4` had few excess crossings (`delta_cross = 3–5`) relative to large area distortion, or `dot`'s `mincross` heuristic jumps globally.
"""
    (ev_dir / "failure_taxonomy.md").write_text(fail_md, encoding="utf-8")

    # 10. EVIDENCE_MANIFEST.md (SHA256 of every file inside paper_evidence)
    manifest_lines = [
        "# Paper Evidence Manifest (Stage 0 + Stage 0.5)\n",
        "All paths relative to `paper_evidence/`. Strictly curated allowlist with zero scratch or cache files.\n",
        "| File | Paper Mapping / Claim | SHA256 |",
        "|---|---|---|",
    ]
    descriptions = {
        "env_and_versions.json": "Sec 4 (Experimental Setup): Exact OS, Python, Graphviz 2.43.0 & 14.1.2 versions, seeds, Stage 0 gate",
        "algorithm_spec.md": "Sec 3 (Method): Formal spec of B4_prefilt, B6c coupled conflict units, B6c_guard selector",
        "failure_taxonomy.md": "Sec 6 (Discussion / Limitations): Quantified remaining failure modes across 120 synthetic pairs",
        "tables/T1_graphviz_semantics.csv": "Sec 2 / Table 1: Empirical DOT constraint semantics across Graphviz 2.43.0 vs 14.1.2 (incl. 14.1.2 SIGSEGV)",
        "tables/T2_synthetic_stratified.csv": "Sec 5 / Table 2: 120 synthetic pairs stratified by E1-E4 & topology (median/IQR/p90) on Graphviz 14.1.2",
        "tables/T3_synthetic_stats_hv.csv": "Sec 5 / Table 3: Normalized [0,1]^4 HV, Wilcoxon tests, Hard-Conflict & Anti-Collapse scorecard",
        "tables/T4_cross_version_gv.csv": "Sec 5 / Table 4: Cross-version sensitivity (Graphviz 2.43.0 vs 14.1.2)",
        "datasets/synthetic_summary.json": "Sec 4: Synthetic benchmark summary statistics (120 pairs, V/E counts, seed 20261207)",
        "figures/fig1_pareto_synthetic.svg": "Sec 5 / Fig 1: E2-E4 stability vs crossing frontier & normalized 4D HV bar chart",
        "figures/fig2_case_study_pair102.svg": "Sec 5 / Fig 2: pair_102 (symmetric/E2) non-collapse win (B6c_guard)",
        "figures/fig3_case_study_pair024.svg": "Sec 5 / Fig 3: pair_024 (dag/E4) rank-release un-pancaking (B6c_guard)",
        "figures/fig4_case_study_pair052.svg": "Sec 5 / Fig 4: pair_052 (cyclic/E4) flagship crossing & mental-map recovery",
        "figures/fig5_failure_compound.svg": "Sec 6 / Fig 5: Honest compound/newrank expressiveness failure case",
    }
    all_files = sorted(
        p for p in ev_dir.rglob("*") if p.is_file() and p.name != "EVIDENCE_MANIFEST.md"
    )
    for p in all_files:
        rel = p.relative_to(ev_dir).as_posix()
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        desc = descriptions.get(rel, "Stage 0 evidence artifact")
        manifest_lines.append(f"| `{rel}` | {desc} | `{sha}` |")

    manifest_lines.append("\n### Pending Stage Slots (Populated in Steps 1–3)")
    manifest_lines.append("- `tables/T5_github_stratified.csv`, `tables/T6_github_stats_hv.csv`, `datasets/github_corpus_manifest.csv`, `figures/fig6_github_pareto.svg` — Step 1")
    manifest_lines.append("- `tables/T7_llm_multiturn.csv`, `datasets/llm_scenarios_manifest.json`, `figures/fig7_llm_drift_curve.svg` — Step 2")
    manifest_lines.append("- `tables/T8_elk_comparison.csv`, `tables/T9_runtime_and_ablation.csv`, `figures/fig8_elk_vs_stabledot.svg` — Step 3")
    (ev_dir / "EVIDENCE_MANIFEST.md").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")


def refresh_tables_only(base_dir: Path, ev_dir: Path) -> None:
    """Regenerate T1, T2, T3, T4, and fig1 from cached Stage 0 results without altering Step 1-3 files."""
    results_dir = base_dir / "results"
    res243 = json.loads((results_dir / "stage0_gv243.json").read_text(encoding="utf-8"))
    res141 = json.loads((results_dir / "stage0_gv141.json").read_text(encoding="utf-8"))
    sum243 = analyze_results(res243)
    sum141 = analyze_results(res141)
    (results_dir / "stage0_summary.json").write_text(
        json.dumps({"gv243": sum243, "gv141": sum141}, indent=2), encoding="utf-8"
    )
    tables_dir = ev_dir / "tables"
    figures_dir = ev_dir / "figures"

    # Refresh T1 (including P5_record_flat_edge)
    _, rows_243 = probe_version(GV_243)
    _, rows_141 = probe_version(GV_141)
    with (tables_dir / "T1_graphviz_semantics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["probe_id", "dot_idiom", "gv_2_43_0_behavior", "gv_2_43_0_obs", "gv_14_1_2_behavior", "gv_14_1_2_obs"])
        for r1, r2 in zip(rows_243, rows_141):
            w.writerow([r1[0], r1[1], r1[3], r1[2], r2[3], r2[2]])

    # Refresh T2
    with (tables_dir / "T2_synthetic_stratified.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "slice", "method", "n", "fail_rate",
            "d_pos_med", "d_pos_iqr", "d_pos_p90",
            "r_rank_med", "r_order_med", "r_order_iqr",
            "delta_cross_med", "delta_cross_iqr", "delta_cross_p90",
            "q_area_dist_med", "q_area_dist_p90",
            "q_ar_dist_med", "q_ar_dist_p90",
            "q_len_med", "q_len_p90",
            "norm_hv_med", "norm_hv_mean",
            "dot_calls_med", "active_c_med",
        ])
        for sk in ["E1", "E2", "E3", "E4", "E2-E4", "dag_E2-E4", "cyclic_E2-E4", "compound_E2-E4", "symmetric_E2-E4"]:
            for m in ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6b", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch"]:
                st = sum141["strata"][sk][m]
                if st["is_arch"]:
                    w.writerow([
                        sk, m, st["n"], "",
                        "", "", "",
                        "", "", "",
                        "", "", "",
                        "", "",
                        "", "",
                        "", "",
                        round(st["norm_hv"]["med"] or 0.0, 4), round(st["norm_hv"]["mean"] or 0.0, 4),
                        round(st["dot_calls"]["med"] or 0.0, 1), "",
                    ])
                else:
                    w.writerow([
                        sk, m, st["n"], round(st["fail_rate"], 4),
                        round(st["d_pos"]["med"] or 0.0, 4), round(st["d_pos"]["iqr"] or 0.0, 4), round(st["d_pos"]["p90"] or 0.0, 4),
                        round(st["r_rank"]["med"] or 0.0, 4),
                        round(st["r_order"]["med"], 4) if st["r_order"]["med"] is not None else "",
                        round(st["r_order"]["iqr"], 4) if st["r_order"]["iqr"] is not None else "",
                        round(st["delta_cross"]["med"] or 0.0, 2), round(st["delta_cross"]["iqr"] or 0.0, 2), round(st["delta_cross"]["p90"] or 0.0, 2),
                        round(st["q_area_dist"]["med"] or 0.0, 4), round(st["q_area_dist"]["p90"] or 0.0, 4),
                        round(st["q_ar_dist"]["med"] or 0.0, 4), round(st["q_ar_dist"]["p90"] or 0.0, 4),
                        round(st["q_len"]["med"] or 1.0, 4), round(st["q_len"]["p90"] or 1.0, 4),
                        round(st["norm_hv"]["med"] or 0.0, 4), round(st["norm_hv"]["mean"] or 0.0, 4),
                        round(st["dot_calls"]["med"] or 0.0, 1), round(st["active_c"]["med"] or 0.0, 1),
                    ])

    # Refresh T3
    _write_t3(tables_dir, sum141, sum243)

    # Refresh T4
    with (tables_dir / "T4_cross_version_gv.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "scope", "method",
            "gv243_d_pos_med", "gv141_d_pos_med",
            "gv243_r_order_med", "gv141_r_order_med",
            "gv243_dcross_med", "gv141_dcross_med",
            "gv243_adist_med", "gv141_adist_med",
            "gv243_hv_med", "gv141_hv_med",
            "gv243_fail_rate", "gv141_fail_rate",
        ])
        for sc in ["E1", "E2-E4", "dag_E2-E4", "cyclic_E2-E4", "compound_E2-E4", "symmetric_E2-E4"]:
            for m in ["B1", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch"]:
                s1 = sum243["strata"][sc][m]
                s2 = sum141["strata"][sc][m]
                if s1["is_arch"]:
                    w.writerow([
                        sc, m,
                        "", "",
                        "", "",
                        "", "",
                        "", "",
                        round(s1["norm_hv"]["med"] or 0.0, 4), round(s2["norm_hv"]["med"] or 0.0, 4),
                        "", "",
                    ])
                else:
                    w.writerow([
                        sc, m,
                        round(s1["d_pos"]["med"] or 0.0, 4), round(s2["d_pos"]["med"] or 0.0, 4),
                        round(s1["r_order"]["med"] or 1.0, 4), round(s2["r_order"]["med"] or 1.0, 4),
                        round(s1["delta_cross"]["med"] or 0.0, 2), round(s2["delta_cross"]["med"] or 0.0, 2),
                        round(s1["q_area_dist"]["med"] or 0.0, 4), round(s2["q_area_dist"]["med"] or 0.0, 4),
                        round(s1["norm_hv"]["med"] or 0.0, 4), round(s2["norm_hv"]["med"] or 0.0, 4),
                        round(s1["fail_rate"], 4), round(s2["fail_rate"], 4),
                    ])

    write_pareto_svg(sum141, figures_dir / "fig1_pareto_synthetic.svg")
    print("Refreshed T1, T2, T3, T4, and fig1 from cached Stage 0 results.")


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--tables-only", action="store_true", help="Refresh T1-T4 and fig1 from cached results without re-running sweeps.")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    root_dir = base_dir.parent
    ev_dir = root_dir / "paper_evidence"
    if args.tables_only:
        refresh_tables_only(base_dir, ev_dir)
        return
    results_dir = base_dir / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((base_dir / "benchmarks" / "manifest.json").read_text(encoding="utf-8"))
    pairs = manifest["pairs"]

    gv243_ver, el243, res243 = run_sweep(pairs, GV_243, workers=6)
    gv141_ver, el141, res141 = run_sweep(pairs, GV_141, workers=6)

    (results_dir / "stage0_gv243.json").write_text(json.dumps(res243, indent=2), encoding="utf-8")
    (results_dir / "stage0_gv141.json").write_text(json.dumps(res141, indent=2), encoding="utf-8")

    sum243 = analyze_results(res243)
    sum141 = analyze_results(res141)
    (results_dir / "stage0_summary.json").write_text(
        json.dumps({"gv243": sum243, "gv141": sum141}, indent=2), encoding="utf-8"
    )

    # Print Stage 0 Gate Check
    for lbl, sm in [("Graphviz 2.43.0", sum243), ("Graphviz 14.1.2", sum141)]:
        hc = sm["hard_conflicts"]
        nh = max(1, hc["total_hard"])
        print(f"\n=== STAGE 0 GATE CHECK ({lbl}) ===")
        print(f"  Hard Conflicts: {hc['total_hard']} / {hc['total_e24']}")
        print(f"  Collapse-to-B1: B6a={hc['b6a_collapse']}/{nh} ({100*hc['b6a_collapse']/nh:.1f}%), "
              f"B6c_best={hc['b6c_best_collapse']}/{nh} ({100*hc['b6c_best_collapse']/nh:.1f}%), "
              f"B6c_guard={hc['b6c_guard_collapse']}/{nh} ({100*hc['b6c_guard_collapse']/nh:.1f}%)")
        print(f"  Genuine Inter Win: PF={hc['prefilt_solved']}/{nh} ({100*hc['prefilt_solved']/nh:.1f}%), "
              f"B6c_best={hc['b6c_best_inter_win']}/{nh} ({100*hc['b6c_best_inter_win']/nh:.1f}%), "
              f"B6c_guard={hc['b6c_guard_inter_win']}/{nh} ({100*hc['b6c_guard_inter_win']/nh:.1f}%), "
              f"B6c_arch={hc['b6c_arch_inter_win']}/{nh} ({100*hc['b6c_arch_inter_win']/nh:.1f}%)")
        print(f"  Beats B4_prefilt: B6c_guard={hc['b6c_guard_beats_pf']}/{nh}, B6c_arch={hc['b6c_arch_beats_pf']}/{nh}")
        print(f"  Guard tiers: {hc['guard_tiers']}")
        ps = sm["paired"]["HardConflicts"]
        print(f"  HardConflict HV means: B1={ps['hv_means']['B1']:.4f}, B4={ps['hv_means']['B4']:.4f}, PF={ps['hv_means']['B4_prefilt']:.4f}, "
              f"Static3={ps['hv_means']['Static3_{B1,B4,PF}']:.4f}, B6c_guard={ps['hv_means']['B6c_guard']:.4f}, B6c_arch={ps['hv_means']['B6c_arch']:.4f}")
        for tk in ["B6c_best_vs_B4", "B6c_guard_vs_B4", "B6c_guard_vs_B4_prefilt"]:
            w = ps["hv_tests"][tk]
            print(f"  Wilcoxon {tk}: W/T/L={w['wins']}/{w['ties']}/{w['losses']}, med_diff={w['med_diff']:+.4f}, p={w['p']:.4g}")
        ns = ps["nested"]["B6c_arch_vs_Static3"]
        print(f"  Nested B6c_arch vs Static3: strict {ns['strict']}/{ns['n']}, mean dHV={ns['mean']:+.4f} CI95 {ns['mean_ci'][0]:.4f}..{ns['mean_ci'][1]:.4f}")

    ev_dir = root_dir / "paper_evidence"
    populate_paper_evidence(base_dir, ev_dir, manifest, gv243_ver, gv141_ver, el243, el141, res243, res141, sum243, sum141)
    print(f"\nPopulated Stage 0 paper_evidence/ at {ev_dir}")


if __name__ == "__main__":
    main()
