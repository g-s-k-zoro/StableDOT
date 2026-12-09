#!/usr/bin/env python3
"""Step 1b: Evaluate B0..B6c_guard on the mined GitHub multi-commit .dot corpus (Graphviz 14.1.2)
and export T5_github_stratified.csv, T6_github_stats_hv.csv, github_corpus_manifest.csv, fig6_github_pareto.svg."""

from __future__ import annotations

import concurrent.futures
import csv
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stabledot-killtest"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evaluate import _stats_summary, _wilcoxon_paired, compute_hv_4d
from extra_stats import METHOD_KEYS_INTER, intermediate_cutoff_counts, nested_summary
from evaluate_v2 import (
    NORM_HV_REF,
    _beats_prefilt,
    _is_collapse_to_b1,
    _is_hard_conflict,
    _passes_intermediate_criteria,
)
from methods import run_all_methods
from metrics import get_graphviz_version, normalized_pareto_vec, render_svg
from real_dot_parser import parse_real_dot

GV_141 = "/home/avalopizzaro/.local/gv12/bin/dot"


def _init_worker(dot_bin: str) -> None:
    os.environ["STABLEDOT_DOT_BIN"] = dot_bin


def _eval_github_pair(pair_info: Dict) -> Dict:
    gt_dot = Path(pair_info["gt_path"]).read_text(encoding="utf-8")
    gt1_dot = Path(pair_info["gt1_path"]).read_text(encoding="utf-8")
    gt_g = parse_real_dot(gt_dot)
    gt1_g = parse_real_dot(gt1_dot)
    if gt_g is None or gt1_g is None:
        return {"pair_id": pair_info["pair_id"], "valid": False}

    t0 = time.time()
    outcomes = run_all_methods(
        gt_dot,
        gt1_dot,
        gt_graph=gt_g,
        gt1_graph=gt1_g,
        run_b6b=False,
        preserve_raw_order=True,
    )
    total_ms = (time.time() - t0) * 1000.0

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

    # Alias B6c -> B6c_best cleanly for unambiguous single-point reporting
    if "B6c" in method_records:
        method_records["B6c_best"] = method_records["B6c"]

    # GitHub Static3 baseline = {B0, B4, B4_prefilt}
    static_vecs = [
        v
        for v in (normalized_pareto_vec(method_records[m]["metrics"]) for m in ("B0", "B4", "B4_prefilt"))
        if v is not None
    ]
    hv_static3 = compute_hv_4d(static_vecs, NORM_HV_REF)

    return {
        "valid": True,
        "pair_id": pair_info["pair_id"],
        "repo": pair_info["repo"],
        "edit_class": pair_info["edit_class"],
        "size_bucket": pair_info["size_bucket"],
        "n_nodes_t": pair_info["n_nodes_t"],
        "n_nodes_t1": pair_info["n_nodes_t1"],
        "n_edges_t": pair_info["n_edges_t"],
        "n_edges_t1": pair_info["n_edges_t1"],
        "has_clusters": pair_info["has_clusters"],
        "has_cycles": pair_info["has_cycles"],
        "wall_ms": total_ms,
        "hv_static3": hv_static3,
        "methods": method_records,
    }


def _collect_slice(subset: List[Dict], mname: str) -> Dict:
    is_arch = mname in ("B6a_arch", "B6c_arch")
    src_m = "B6a" if mname == "B6a_arch" else ("B6c_guard" if mname == "B6c_arch" else mname)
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


def _is_github_hard_conflict(r: Dict) -> bool:
    if r["edit_class"] == "E1":
        return False
    m_b0 = r["methods"]["B0"]["metrics"]
    m_b4 = r["methods"]["B4"]["metrics"]
    if m_b0.get("ok", 0.0) < 0.5:
        return False
    b0_unstable = float(m_b0["d_pos"] or 0.0) >= 0.10 or (
        m_b0["r_order"] is not None and float(m_b0["r_order"]) <= 0.85
    )
    if not b0_unstable:
        return False
    if m_b4.get("ok", 0.0) < 0.5:
        return True
    return (
        float(m_b4["delta_cross"] or 0.0) >= 3.0
        or float(m_b4["q_area_dist"] or 0.0) >= 0.25
        or float(m_b4["q_len"] or 1.0) >= 1.15
    )


def _compose_github_fig6(
    summary_strata: Dict,
    paired: Dict,
    flagship_pair: Dict,
    flagship_rec: Dict,
    out_svg: Path,
) -> None:
    """Create fig6_github_pareto.svg: top plots (Pareto + HV) + bottom real-world GitHub visual diff."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # Render top chart to temporary SVG string
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.0))
    ax0, ax1 = axes
    e24 = summary_strata["E2-E4"]
    pts_cfg = [
        ("B0", "#34495e", "o", 90),
        ("B1", "#7f8c8d", "v", 85),
        ("B4", "#c0392b", "D", 100),
        ("B4_prefilt", "#2980b9", "s", 100),
        ("B6a", "#8e44ad", "^", 100),
        ("B6c_best", "#e67e22", "P", 110),
        ("B6c_guard", "#27ae60", "*", 200),
    ]
    for m, col, mk, sz in pts_cfg:
        st = e24[m]
        x = st["delta_cross"]["med"] or 0.0
        y = 1.0 - (st["d_pos"]["med"] or 0.0)
        ax0.scatter([x], [y], color=col, marker=mk, s=sz, zorder=4)
        ax0.annotate(m, (x, y), textcoords="offset points", xytext=(6, 4), fontsize=9)
    ax0.set_xlabel("Median $\\Delta Q_{\\mathrm{cross}}$ vs. B0")
    ax0.set_ylabel("Median Stability $1 - D_{\\mathrm{pos}}$ (vs. B0 base)")
    ax0.set_title("GitHub Corpus (E2–E4): Stability vs. Crossings")
    ax0.grid(True, alpha=0.3)

    labels = ["B0", "B1", "B4", "B4_prefilt", "Static3", "B6c_guard", "B6c_arch"]
    keys = ["B0", "B1", "B4", "B4_prefilt", "Static3_{B0,B4,PF}", "B6c_guard", "B6c_arch"]
    e24_hvs = [paired["E2-E4"]["hv_means"][k] for k in keys]
    hc_hvs = [paired["HardConflicts"]["hv_means"][k] for k in keys]
    xi = np.arange(len(labels))
    w = 0.36
    ax1.bar(xi - w / 2, e24_hvs, width=w, color="#3498db", label="E2–E4")
    ax1.bar(xi + w / 2, hc_hvs, width=w, color="#27ae60", label="Hard Conflicts")
    ax1.set_xticks(xi)
    ax1.set_xticklabels(labels, rotation=20, ha="right", fontsize=8.5)
    ax1.set_ylabel("Mean Normalized 4D HV [0,1]^4")
    ax1.set_title("GitHub Corpus Normalized 4D HV (B0-Base)")
    ax1.set_ylim(0, 0.85)
    ax1.legend(fontsize=8)
    ax1.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()

    from io import StringIO
    buf = StringIO()
    fig.savefig(buf, format="svg")
    plt.close(fig)
    chart_svg = buf.getvalue()

    # Render flagship real-world commit pair side-by-side (B0 raw developer order base)
    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    gt_s = Path(flagship_pair["gt_path"]).read_text(encoding="utf-8")
    gt1_s = Path(flagship_pair["gt1_path"]).read_text(encoding="utf-8")
    gt_g = parse_real_dot(gt_s)
    gt1_g = parse_real_dot(gt1_s)
    out = run_all_methods(gt_s, gt1_s, gt_graph=gt_g, gt1_graph=gt1_g, run_b6b=False, preserve_raw_order=True)

    panels = [("Gt (raw)", f"V={flagship_pair['n_nodes_t']}, E={flagship_pair['n_edges_t']}", gt_s)]
    for mk in ["B0", "B4", "B4_prefilt", "B6c_guard"]:
        mm = flagship_rec["methods"][mk]["metrics"]
        cap = f"D={mm['d_pos']:.3f}, Ro={mm['r_order'] or 1:.2f}, c={int(mm['q_cross'])}, ad={mm['q_area_dist']:.2f}"
        panels.append((mk, cap, out[mk].dot_src))

    # Compose combined standalone SVG (top chart + bottom 5 panels)
    svg_ns = "http://www.w3.org/2000/svg"
    ET.register_namespace("", svg_ns)
    total_w = 1908.0
    chart_h = 440.0
    total_h = 820.0
    root = ET.Element(
        f"{{{svg_ns}}}svg",
        {"width": f"{int(total_w)}pt", "height": f"{int(total_h)}pt", "viewBox": f"0 0 {total_w:.1f} {total_h:.1f}"},
    )
    ET.SubElement(root, f"{{{svg_ns}}}rect", {"x": "0", "y": "0", "width": f"{total_w:.1f}", "height": f"{total_h:.1f}", "fill": "#ffffff"})

    # Embed matplotlib SVG centered at top
    c_root = ET.fromstring(chart_svg)
    c_vb = [float(z) for z in c_root.attrib.get("viewBox", "0 0 828 288").split()]
    c_scale = min((total_w - 80.0) / max(1.0, c_vb[2]), (chart_h - 30.0) / max(1.0, c_vb[3]))
    c_tx = (total_w - c_vb[2] * c_scale) / 2.0
    c_wrap = ET.SubElement(root, f"{{{svg_ns}}}g", {"transform": f"translate({c_tx:.2f},12.0) scale({c_scale:.5f})"})
    for ch in list(c_root):
        if ch.tag.endswith("g"):
            for elem in ch.iter():
                if "id" in elem.attrib:
                    elem.attrib["id"] = f"chart_{elem.attrib['id']}"
            c_wrap.append(ch)

    # Bottom title & 5 panels
    t_el = ET.SubElement(
        root,
        f"{{{svg_ns}}}text",
        {"x": f"{total_w/2:.1f}", "y": f"{chart_h + 18:.1f}", "text-anchor": "middle", "font-family": "Helvetica, Arial, sans-serif", "font-size": "14", "font-weight": "bold", "fill": "#111111"},
    )
    t_el.text = f"Real GitHub Case Study: {flagship_pair['repo']} ({flagship_pair['file_path']}, {flagship_pair['edit_class']})"

    panel_w, panel_h, pad_x, cap_h = 360.0, 270.0, 18.0, 34.0
    y0 = chart_h + 34.0
    for idx, (lbl, cap, dot_src) in enumerate(panels):
        x0 = pad_x + idx * (panel_w + pad_x)
        ET.SubElement(root, f"{{{svg_ns}}}rect", {"x": f"{x0:.1f}", "y": f"{y0:.1f}", "width": f"{panel_w:.1f}", "height": f"{panel_h + cap_h:.1f}", "fill": "#fafafa", "stroke": "#cccccc", "rx": "4"})
        t1 = ET.SubElement(root, f"{{{svg_ns}}}text", {"x": f"{x0+panel_w/2:.1f}", "y": f"{y0+16:.1f}", "text-anchor": "middle", "font-family": "Helvetica, Arial, sans-serif", "font-size": "11", "font-weight": "bold", "fill": "#222222"})
        t1.text = lbl
        t2 = ET.SubElement(root, f"{{{svg_ns}}}text", {"x": f"{x0+panel_w/2:.1f}", "y": f"{y0+30:.1f}", "text-anchor": "middle", "font-family": "Helvetica, Arial, sans-serif", "font-size": "9.5", "fill": "#444444"})
        t2.text = cap
        raw_svg = render_svg(dot_src)
        if not raw_svg:
            continue
        p_root = ET.fromstring(raw_svg)
        vx, vy, vw, vh = [float(z) for z in p_root.attrib.get("viewBox", "0 0 300 200").split()]
        sc = min((panel_w - 16.0) / max(1.0, vw), (panel_h - 16.0) / max(1.0, vh))
        tx = x0 + (panel_w - vw * sc) / 2.0 - vx * sc
        ty = y0 + cap_h + (panel_h - vh * sc) / 2.0 - vy * sc
        for ch in p_root:
            if ch.tag.endswith("g"):
                for elem in ch.iter():
                    if "id" in elem.attrib:
                        elem.attrib["id"] = f"p{idx}_{elem.attrib['id']}"
                wrap = ET.SubElement(root, f"{{{svg_ns}}}g", {"transform": f"translate({tx:.2f},{ty:.2f}) scale({sc:.5f})"})
                wrap.append(ch)
                break

    ET.ElementTree(root).write(out_svg, encoding="utf-8", xml_declaration=True)


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables-only", action="store_true", help="Rebuild T5/T6/fig6 from runs/github/github_eval_results.json without re-evaluating.")
    tables_only = ap.parse_args().tables_only
    root = Path(__file__).resolve().parent.parent
    pairs_dir = root / "data_raw" / "github_pairs"
    runs_dir = root / "runs" / "github"
    ev_dir = root / "paper_evidence"
    runs_dir.mkdir(parents=True, exist_ok=True)

    manifest = json.loads((pairs_dir / "github_manifest.json").read_text(encoding="utf-8"))
    pairs = manifest["pairs"]
    pmap = {p["pair_id"]: p for p in pairs}

    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    if tables_only:
        results = json.loads((runs_dir / "github_eval_results.json").read_text(encoding="utf-8"))
        print(f"Loaded {len(results)} cached GitHub results.")
    else:
        gv_ver = get_graphviz_version(GV_141)
        print(f"Evaluating {len(pairs)} GitHub commit pairs on {gv_ver}...")
        t0 = time.time()
        with concurrent.futures.ProcessPoolExecutor(
            max_workers=6, initializer=_init_worker, initargs=(GV_141,)
        ) as ex:
            raw_res = list(ex.map(_eval_github_pair, pairs))
        elapsed = time.time() - t0
        results = [r for r in raw_res if r.get("valid")]
        print(f"Completed {len(results)} valid GitHub pairs in {elapsed:.1f}s.")
        (runs_dir / "github_eval_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    # Export paper_evidence/datasets/github_corpus_manifest.csv (for valid evaluated pairs)
    valid_ids = {r["pair_id"] for r in results}
    with (ev_dir / "datasets" / "github_corpus_manifest.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "pair_id", "repo", "repo_url", "license", "file_path", "sha_prev", "sha_curr",
            "n_nodes_t", "n_nodes_t1", "n_edges_t", "n_edges_t1", "n_surviving",
            "has_clusters", "has_cycles", "edit_class", "size_bucket", "rankdir",
        ])
        for p in pairs:
            if p["pair_id"] not in valid_ids:
                continue
            w.writerow([
                p["pair_id"], p["repo"], p["repo_url"], p["license"], p["file_path"],
                p["sha_prev"], p["sha_curr"], p["n_nodes_t"], p["n_nodes_t1"],
                p["n_edges_t"], p["n_edges_t1"], p["n_surviving"], p["has_clusters"],
                p["has_cycles"], p["edit_class"], p["size_bucket"], p["rankdir"],
            ])

    # Build T5_github_stratified.csv (explicit single-point vs dedicated archive rows)
    methods_order = ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch"]
    slices = [
        ("ALL", results),
        ("E2-E4", [r for r in results if r["edit_class"] != "E1"]),
        ("E1", [r for r in results if r["edit_class"] == "E1"]),
        ("E2", [r for r in results if r["edit_class"] == "E2"]),
        ("E3", [r for r in results if r["edit_class"] == "E3"]),
        ("E4", [r for r in results if r["edit_class"] == "E4"]),
        ("small_E2-E4", [r for r in results if r["edit_class"] != "E1" and r["size_bucket"] == "small"]),
        ("medium_E2-E4", [r for r in results if r["edit_class"] != "E1" and r["size_bucket"] == "medium"]),
        ("large_E2-E4", [r for r in results if r["edit_class"] != "E1" and r["size_bucket"] == "large"]),
    ]
    strata = {sname: {m: _collect_slice(sub, m) for m in methods_order} for sname, sub in slices}

    with (ev_dir / "tables" / "T5_github_stratified.csv").open("w", newline="", encoding="utf-8") as f:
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
        for sname, sub in slices:
            if not sub:
                continue
            for m in methods_order:
                st = strata[sname][m]
                if st["is_arch"]:
                    w.writerow([
                        sname, m, st["n"], "",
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
                        sname, m, st["n"], round(st["fail_rate"], 4),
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

    # Hard Conflict Scorecard (anchored vs B0) & Wilcoxon tests -> T6_github_stats_hv.csv
    e24 = [r for r in results if r["edit_class"] != "E1"]
    hard_cases = [r for r in e24 if _is_github_hard_conflict(r)]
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
    }
    best_win_candidates: List[Tuple[float, Dict]] = []
    for r in hard_cases:
        m0 = r["methods"]["B0"]["metrics"]
        m4 = r["methods"]["B4"]["metrics"]
        mpf = r["methods"]["B4_prefilt"]["metrics"]
        mb6a = r["methods"]["B6a"]["metrics"]
        mb6c = r["methods"]["B6c_best"]["metrics"]
        mg = r["methods"]["B6c_guard"]["metrics"]

        if _is_collapse_to_b1(mb6a, m0):
            hc["b6a_collapse"] += 1
        if _is_collapse_to_b1(mb6c, m0):
            hc["b6c_best_collapse"] += 1
        if _is_collapse_to_b1(mg, m0):
            hc["b6c_guard_collapse"] += 1

        if _passes_intermediate_criteria(mpf, m0, m4)[0] and not _is_collapse_to_b1(mpf, m0):
            hc["prefilt_solved"] += 1
        if _passes_intermediate_criteria(mb6a, m0, m4)[0] and not _is_collapse_to_b1(mb6a, m0):
            hc["b6a_inter_win"] += 1
        if _passes_intermediate_criteria(mb6c, m0, m4)[0] and not _is_collapse_to_b1(mb6c, m0):
            hc["b6c_best_inter_win"] += 1
        if _passes_intermediate_criteria(mg, m0, m4)[0] and not _is_collapse_to_b1(mg, m0):
            hc["b6c_guard_inter_win"] += 1
            if _beats_prefilt(mg, mpf):
                hc["b6c_guard_beats_pf"] += 1
            best_win_candidates.append(
                (float(r["methods"]["B6c_guard"]["hv_single"]) - float(r["methods"]["B0"]["hv_single"]), r)
            )

        arch_ok = False
        arch_bpf = False
        for ent in r["methods"]["B6c_guard"].get("archive_metrics", []):
            mm = ent["metrics"]
            if _is_collapse_to_b1(mm, m0):
                continue
            if _passes_intermediate_criteria(mm, m0, m4)[0]:
                arch_ok = True
                if _beats_prefilt(mm, mpf):
                    arch_bpf = True
        if arch_ok:
            hc["b6c_arch_inter_win"] += 1
        if arch_bpf:
            hc["b6c_arch_beats_pf"] += 1

    cut = intermediate_cutoff_counts(hard_cases, "B0", "B6c_best", prefilt_collapse_check=True)
    legacy = {"b4_prefilt": hc["prefilt_solved"], "b6a": hc["b6a_inter_win"], "b6c_best": hc["b6c_best_inter_win"],
              "b6c_guard": hc["b6c_guard_inter_win"], "b6c_arch": hc["b6c_arch_inter_win"]}
    assert cut[0.60] == legacy, ("0.60 cutoff does not reproduce legacy counts", cut[0.60], legacy)
    hc["inter_cutoffs"] = {f"{k:.2f}": v for k, v in cut.items()}

    paired = {}
    for scope_name, subset in [("E2-E4", e24), ("HardConflicts", hard_cases)]:
        if not subset:
            paired[scope_name] = {"hv_means": {}, "hv_medians": {}, "hv_tests": {}, "nested": {}, "metric_tests": {}}
            continue
        hv_b0 = [float(r["methods"]["B0"]["hv_single"]) for r in subset]
        hv_b1 = [float(r["methods"]["B1"]["hv_single"]) for r in subset]
        hv_b4 = [float(r["methods"]["B4"]["hv_single"]) for r in subset]
        hv_pf = [float(r["methods"]["B4_prefilt"]["hv_single"]) for r in subset]
        hv_s3 = [float(r["hv_static3"]) for r in subset]
        hv_b6a = [float(r["methods"]["B6a"]["hv_single"]) for r in subset]
        hv_b6c_b = [float(r["methods"]["B6c_best"]["hv_single"]) for r in subset]
        hv_g = [float(r["methods"]["B6c_guard"]["hv_single"]) for r in subset]
        hv_6a_a = [float(r["methods"]["B6a"]["hv_arch"]) for r in subset]
        hv_a = [float(r["methods"]["B6c_guard"]["hv_arch"]) for r in subset]

        def _pm(ma: str, mb: str) -> Dict:
            rows = [
                (r["methods"][ma]["metrics"], r["methods"][mb]["metrics"])
                for r in subset
                if r["methods"][ma]["metrics"].get("ok", 0.0) > 0.5
                and r["methods"][mb]["metrics"].get("ok", 0.0) > 0.5
            ]
            return {
                "d_pos": _wilcoxon_paired([a["d_pos"] for a, _ in rows], [b["d_pos"] for _, b in rows], False),
                "delta_cross": _wilcoxon_paired([a["delta_cross"] for a, _ in rows], [b["delta_cross"] for _, b in rows], False),
                "q_area_dist": _wilcoxon_paired([a["q_area_dist"] for a, _ in rows], [b["q_area_dist"] for _, b in rows], False),
                "q_len": _wilcoxon_paired([a["q_len"] for a, _ in rows], [b["q_len"] for _, b in rows], False),
            }

        paired[scope_name] = {
            "hv_means": {
                "B0": float(np.mean(hv_b0)),
                "B1": float(np.mean(hv_b1)),
                "B4": float(np.mean(hv_b4)),
                "B4_prefilt": float(np.mean(hv_pf)),
                "Static3_{B0,B4,PF}": float(np.mean(hv_s3)),
                "B6a": float(np.mean(hv_b6a)),
                "B6c_best": float(np.mean(hv_b6c_b)),
                "B6c_guard": float(np.mean(hv_g)),
                "B6a_arch": float(np.mean(hv_6a_a)),
                "B6c_arch": float(np.mean(hv_a)),
            },
            "hv_medians": {
                "B0": float(np.median(hv_b0)),
                "B1": float(np.median(hv_b1)),
                "B4": float(np.median(hv_b4)),
                "B4_prefilt": float(np.median(hv_pf)),
                "Static3_{B0,B4,PF}": float(np.median(hv_s3)),
                "B6a": float(np.median(hv_b6a)),
                "B6c_best": float(np.median(hv_b6c_b)),
                "B6c_guard": float(np.median(hv_g)),
                "B6a_arch": float(np.median(hv_6a_a)),
                "B6c_arch": float(np.median(hv_a)),
            },
            "hv_tests": {
                "B4_prefilt_vs_B4": _wilcoxon_paired(hv_pf, hv_b4, True),
                "B6c_best_vs_B0": _wilcoxon_paired(hv_b6c_b, hv_b0, True),
                "B6c_best_vs_B4": _wilcoxon_paired(hv_b6c_b, hv_b4, True),
                "B6c_best_vs_B4_prefilt": _wilcoxon_paired(hv_b6c_b, hv_pf, True),
                "B6c_guard_vs_B0": _wilcoxon_paired(hv_g, hv_b0, True),
                "B6c_guard_vs_B4": _wilcoxon_paired(hv_g, hv_b4, True),
                "B6c_guard_vs_B4_prefilt": _wilcoxon_paired(hv_g, hv_pf, True),
                "B6c_guard_vs_B6c_best": _wilcoxon_paired(hv_g, hv_b6c_b, True),
                "B6c_arch_vs_B6a_arch": _wilcoxon_paired(hv_a, hv_6a_a, True),
            },
            "nested": {
                "B6c_arch_vs_Static3": nested_summary(hv_a, hv_s3),
            },
            "metric_tests": {
                "B6c_best_vs_B0": _pm("B6c_best", "B0"),
                "B6c_best_vs_B4": _pm("B6c_best", "B4"),
                "B6c_best_vs_B4_prefilt": _pm("B6c_best", "B4_prefilt"),
                "B6c_guard_vs_B0": _pm("B6c_guard", "B0"),
                "B6c_guard_vs_B4": _pm("B6c_guard", "B4"),
                "B6c_guard_vs_B4_prefilt": _pm("B6c_guard", "B4_prefilt"),
            },
        }

    with (ev_dir / "tables" / "T6_github_stats_hv.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["scope", "category", "comparison_or_metric", "value_or_wtl", "med_diff", "rank_biserial", "p_value", "ci95_lo", "ci95_hi"])
        nh = max(1, hc["total_hard"])
        w.writerow(["HardConflicts", "anti_collapse", "hard_conflict_count", f"{hc['total_hard']}/{hc['total_e24']}", "", "", "", "", ""])
        for mk, cnt in [
            ("b6a_collapse_to_B0", hc["b6a_collapse"]),
            ("b6c_best_collapse_to_B0", hc["b6c_best_collapse"]),
            ("b6c_guard_collapse_to_B0", hc["b6c_guard_collapse"]),
            ("b4_prefilt_inter_win", hc["prefilt_solved"]),
            ("b6a_inter_win", hc["b6a_inter_win"]),
            ("b6c_best_inter_win", hc["b6c_best_inter_win"]),
            ("b6c_guard_inter_win", hc["b6c_guard_inter_win"]),
            ("b6c_guard_beats_prefilt", hc["b6c_guard_beats_pf"]),
            ("b6c_arch_inter_win", hc["b6c_arch_inter_win"]),
            ("b6c_arch_beats_prefilt", hc["b6c_arch_beats_pf"]),
        ]:
            w.writerow(["HardConflicts", "anti_collapse", mk, f"{cnt}/{nh} ({100*cnt/nh:.1f}%)", "", "", "", "", ""])
        for ret_lbl, cnts in hc["inter_cutoffs"].items():
            for mk in METHOD_KEYS_INTER:
                c = cnts[mk]
                w.writerow(["HardConflicts", "inter_win_cutoff", f"{mk}@{ret_lbl}", f"{c}/{nh} ({100*c/nh:.1f}%)", "", "", "", "", ""])
        lat_stats = _stats_summary([r["wall_ms"] for r in results])
        w.writerow(["ALL", "latency_ms", "total_pipeline_per_pair", f"med={lat_stats['med']:.1f}", f"p90={lat_stats['p90']:.1f}", "", "", "", ""])

        for sc in ["E2-E4", "HardConflicts"]:
            ps = paired[sc]
            for mk, hv_val in ps["hv_means"].items():
                w.writerow([sc, "hv_mean", mk, f"{hv_val:.4f}", f"{ps['hv_medians'][mk]:.4f}", "", "", "", ""])
            for tk, wt in ps["hv_tests"].items():
                w.writerow([sc, "wilcoxon_hv", tk, f"{wt['wins']}/{wt['ties']}/{wt['losses']}", f"{wt['med_diff']:+.4f}", f"{wt['rbc']:+.3f}", f"{wt['p']:.4g}", "", ""])
            for ck, md in ps["metric_tests"].items():
                for met, wt in md.items():
                    w.writerow([sc, f"wilcoxon_{ck}", met, f"{wt['wins']}/{wt['ties']}/{wt['losses']}", f"{wt['med_diff']:+.4f}", f"{wt['rbc']:+.3f}", f"{wt['p']:.4g}", "", ""])
            for nk, ns in ps["nested"].items():
                n = ns["n"]
                for lbl, key in (("strict_gain_frac", "strict"), ("gain_ge_0.01", "ge_001"), ("gain_ge_0.05", "ge_005")):
                    w.writerow([sc, "nested_gain", f"{nk}_{lbl}", f"{ns[key]}/{n} ({100*ns[key]/max(1,n):.1f}%)", "", "", "", "", ""])
                w.writerow([sc, "nested_gain", f"{nk}_negative_diffs", f"{ns['n_negative']}/{n}", "", "", "", "", ""])
                w.writerow([sc, "nested_gain", f"{nk}_mean_dHV", f"{ns['mean']:.4f}", "", "", "", f"{ns['mean_ci'][0]:.4f}", f"{ns['mean_ci'][1]:.4f}"])
                w.writerow([sc, "nested_gain", f"{nk}_median_dHV", f"{ns['median']:.4f}", "", "", "", f"{ns['median_ci'][0]:.4f}", f"{ns['median_ci'][1]:.4f}"])

    # Choose clean flagship real-world case for fig6
    if best_win_candidates:
        best_win_candidates.sort(key=lambda x: (-x[0], x[1]["pair_id"]))
        flag_rec = best_win_candidates[0][1]
    elif hard_cases:
        flag_rec = hard_cases[0]
    else:
        flag_rec = results[0]
    _compose_github_fig6(strata, paired, pmap[flag_rec["pair_id"]], flag_rec, ev_dir / "figures" / "fig6_github_pareto.svg")

    print("\n=== GITHUB CORPUS SUMMARY (B0-BASE + RECORD GUARD) ===")
    print(f"Valid pairs: {len(results)} | E2-E4: {len(e24)} | Hard Conflicts (vs B0): {len(hard_cases)}")
    print(f"Fail rates E2-E4: B2={strata['E2-E4']['B2']['fail_rate']:.4f}, B4={strata['E2-E4']['B4']['fail_rate']:.4f}, PF={strata['E2-E4']['B4_prefilt']['fail_rate']:.4f}, B6c_guard={strata['E2-E4']['B6c_guard']['fail_rate']:.4f}")
    print(f"Collapse-to-B0: B6a={hc['b6a_collapse']}/{nh}, B6c_guard={hc['b6c_guard_collapse']}/{nh}")
    print(f"Genuine Inter Win: PF={hc['prefilt_solved']}/{nh}, B6c_guard={hc['b6c_guard_inter_win']}/{nh}, B6c_arch={hc['b6c_arch_inter_win']}/{nh}")
    if paired["HardConflicts"]["hv_means"]:
        print("HardConflicts HV means:", {k: round(v, 4) for k, v in paired["HardConflicts"]["hv_means"].items()})
    print("E2-E4 HV means:", {k: round(v, 4) for k, v in paired["E2-E4"]["hv_means"].items()})


if __name__ == "__main__":
    main()
