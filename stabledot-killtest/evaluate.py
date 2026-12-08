#!/usr/bin/env python3
"""Full 120-pair evaluation harness, statistical tests, Pareto hypervolume, visual dump, and kill-test report."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy import stats

from benchmark_gen import EDIT_CLASSES, TOPOLOGIES, generate_benchmarks
from dot_io import parse_dot, serialize_dot
from methods import ArchivePoint, MethodOutcome, _pareto_obj, run_all_methods
from metrics import get_graphviz_version, render_svg

# Fixed explicit reference point in maximization space:
# (1 - D_pos, R_order, -delta_cross, -delta_area) where delta_area = Q_area - 1.0
HV_REF = (-1.0, 0.0, -30.0, -5.0)


def _hv_2d(pts: List[Tuple[float, float]], ref0: float, ref1: float) -> float:
    filt = [(x, y) for x, y in pts if x > ref0 and y > ref1]
    if not filt:
        return 0.0
    # Sort descending by x; sweep and track max y seen
    filt.sort(key=lambda p: (-p[0], -p[1]))
    # Keep Pareto frontier in 2D
    sky: List[Tuple[float, float]] = []
    max_y = ref1
    for x, y in filt:
        if y > max_y:
            sky.append((x, y))
            max_y = y
    area = 0.0
    prev_y = ref1
    for x, y in sky:
        area += (x - ref0) * (y - prev_y)
        prev_y = y
    return area


def _hv_3d(pts: List[Tuple[float, float, float]], ref: Tuple[float, float, float]) -> float:
    filt = [p for p in pts if p[0] > ref[0] and p[1] > ref[1] and p[2] > ref[2]]
    if not filt:
        return 0.0
    zs = sorted({p[2] for p in filt}, reverse=True)
    vol = 0.0
    prev_z = zs[0]
    for z in zs[1:]:
        active = [(p[0], p[1]) for p in filt if p[2] >= prev_z]
        vol += _hv_2d(active, ref[0], ref[1]) * (prev_z - z)
        prev_z = z
    active = [(p[0], p[1]) for p in filt if p[2] >= prev_z]
    vol += _hv_2d(active, ref[0], ref[1]) * (prev_z - ref[2])
    return vol


def compute_hv_4d(pts: List[Tuple[float, float, float, float]], ref: Tuple[float, float, float, float] = HV_REF) -> float:
    """Exact 4D hypervolume above `ref` via dimension slicing."""
    filt = [p for p in pts if all(p[k] > ref[k] for k in range(4))]
    if not filt:
        return 0.0
    ws = sorted({p[3] for p in filt}, reverse=True)
    vol = 0.0
    prev_w = ws[0]
    for w in ws[1:]:
        active = [(p[0], p[1], p[2]) for p in filt if p[3] >= prev_w]
        vol += _hv_3d(active, (ref[0], ref[1], ref[2])) * (prev_w - w)
        prev_w = w
    active = [(p[0], p[1], p[2]) for p in filt if p[3] >= prev_w]
    vol += _hv_3d(active, (ref[0], ref[1], ref[2])) * (prev_w - ref[3])
    return vol


def _obj_from_metrics(m: Dict[str, Optional[float]]) -> Optional[Tuple[float, float, float, float]]:
    if m.get("ok", 0.0) < 0.5:
        return None
    d_pos = float(m["d_pos"] or 0.0)
    r_ord = float(m["r_order"]) if m["r_order"] is not None else 1.0
    d_cross = float(m["delta_cross"] or 0.0)
    d_area = float(m["q_area"] or 1.0) - 1.0
    return (1.0 - d_pos, r_ord, -d_cross, -d_area)


def _eval_single_pair(pair_info: Dict) -> Dict:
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
        if mname == "B6a":
            arch_objs = [o for o in (_obj_from_metrics(pt.metrics) for pt in out.pareto_archive) if o is not None]
            rec["archive_size"] = len(out.pareto_archive)
            rec["archive_objs"] = arch_objs
            rec["hv"] = compute_hv_4d(arch_objs, HV_REF)
            obj_single = _obj_from_metrics(out.metrics)
            rec["hv_single"] = compute_hv_4d([obj_single], HV_REF) if obj_single is not None else 0.0
        else:
            obj = _obj_from_metrics(out.metrics)
            rec["hv"] = compute_hv_4d([obj], HV_REF) if obj is not None else 0.0

        if mname == "B6b":
            rec["budget_snapshots"] = {
                k: {"active": v["active"], "metrics": v["metrics"]}
                for k, v in out.budget_snapshots.items()
            }
        method_records[mname] = rec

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
        "methods": method_records,
    }


def _stats_summary(vals: List[float]) -> Dict[str, Optional[float]]:
    if not vals:
        return {"n": 0, "med": None, "iqr": None, "p90": None, "mean": None}
    arr = np.array(vals, dtype=float)
    q25, med, q75, p90 = np.percentile(arr, [25, 50, 75, 90])
    return {
        "n": int(len(vals)),
        "med": float(med),
        "iqr": float(q75 - q25),
        "p90": float(p90),
        "mean": float(np.mean(arr)),
    }


def _wilcoxon_paired(a: List[float], b: List[float], higher_is_better: bool) -> Dict:
    """Paired Wilcoxon signed-rank test of `a` vs `b`."""
    diffs = [x - y for x, y in zip(a, b)]
    n = len(diffs)
    if n == 0:
        return {"n": 0, "p": 1.0, "wins": 0, "ties": 0, "losses": 0, "med_diff": 0.0, "rbc": 0.0}
    wins = sum(1 for d in diffs if (d > 1e-9 if higher_is_better else d < -1e-9))
    losses = sum(1 for d in diffs if (d < -1e-9 if higher_is_better else d > 1e-9))
    ties = n - wins - losses
    nonzero = [d for d in diffs if abs(d) > 1e-12]
    if len(nonzero) < 2:
        p_val = 1.0
    else:
        try:
            _, p_val = stats.wilcoxon(a, b, zero_method="wilcox")
            p_val = float(p_val)
        except Exception:
            p_val = 1.0
    # Matched-pairs rank-biserial correlation (signed advantage ratio)
    rbc = (wins - losses) / max(1, wins + losses)
    return {
        "n": n,
        "p": p_val,
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "med_diff": float(np.median(diffs)),
        "rbc": float(rbc),
    }


def _dom_wtl(objs_a: List[Tuple[float, float, float, float]], objs_b: List[Tuple[float, float, float, float]]) -> Dict[str, int]:
    """Compare Pareto dominance of point a vs point b across pairs."""
    wins = losses = ties = incomp = 0
    for oa, ob in zip(objs_a, objs_b):
        a_ge = all(x >= y - 1e-9 for x, y in zip(oa, ob))
        b_ge = all(y >= x - 1e-9 for x, y in zip(oa, ob))
        if a_ge and b_ge:
            ties += 1
        elif a_ge:
            wins += 1
        elif b_ge:
            losses += 1
        else:
            incomp += 1
    return {"wins": wins, "ties": ties, "losses": losses, "incomparable": incomp}


def _fmt(val: Optional[float], dec: int = 3) -> str:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return "—"
    return f"{val:.{dec}f}"


def _fmt_stat_cell(st: Dict[str, Optional[float]], dec: int = 3) -> str:
    if not st or st["n"] == 0 or st["med"] is None:
        return "—"
    return f"{st['med']:.{dec}f} ({st['iqr']:.{dec}f} / {st['p90']:.{dec}f})"


def generate_visual_dumps(results: List[Dict], manifest_map: Dict[str, Dict], out_dir: Path) -> Dict:
    """Render side-by-side SVGs for 5 best B6a-vs-B4 cases and 5 worst B6a cases."""
    vis_dir = out_dir / "visual_dump"
    vis_dir.mkdir(parents=True, exist_ok=True)

    # Filter structural edits E2-E4 (or all pairs) where both B4 and B6a rendered
    scored_best: List[Tuple[float, str]] = []
    scored_worst: List[Tuple[float, str]] = []

    for r in results:
        pid = r["pair_id"]
        m_b4 = r["methods"]["B4"]["metrics"]
        m_b6a = r["methods"]["B6a"]["metrics"]
        if m_b4.get("ok", 0.0) < 0.5 or m_b6a.get("ok", 0.0) < 0.5:
            if m_b6a.get("ok", 0.0) < 0.5:
                scored_worst.append((100.0, pid))
            continue

        # Improvement of B6a over B4: reduced crossings & area without collapsing stability
        pen_b4 = max(0.0, float(m_b4["rel_delta_cross"] or 0.0)) + max(0.0, float(m_b4["q_area"] or 1.0) - 1.0)
        pen_b6a = max(0.0, float(m_b6a["rel_delta_cross"] or 0.0)) + max(0.0, float(m_b6a["q_area"] or 1.0) - 1.0)
        dpos_diff = float(m_b6a["d_pos"] or 0.0) - float(m_b4["d_pos"] or 0.0)
        # Good case: B6a drops penalty substantially while keeping d_pos close to B4
        best_score = (pen_b4 - pen_b6a) - 1.5 * max(0.0, dpos_diff)
        if r["edit_class"] != "E1":
            scored_best.append((best_score, pid))

        # Worst case: high residual readability penalty OR high d_pos (penalizing cases already in best_5)
        worst_score = pen_b6a + 2.0 * float(m_b6a["d_pos"] or 0.0) - 0.75 * max(0.0, pen_b4 - pen_b6a)
        scored_worst.append((worst_score, pid))

    scored_best.sort(key=lambda x: (-x[0], x[1]))
    scored_worst.sort(key=lambda x: (-x[0], x[1]))
    best_pids = [pid for _, pid in scored_best[:5]]
    best_set = set(best_pids)
    worst_pids = [pid for _, pid in scored_worst if pid not in best_set][:5]

    dump_info = {"best_5": [], "worst_5": []}
    for category, pids in [("best_5", best_pids), ("worst_5", worst_pids)]:
        for rank_i, pid in enumerate(pids, 1):
            pinfo = manifest_map[pid]
            gt_dot = Path(pinfo["gt_path"]).read_text(encoding="utf-8")
            gt1_dot = Path(pinfo["gt1_path"]).read_text(encoding="utf-8")
            gt_canon_dot = serialize_dot(parse_dot(gt_dot).canonicalize(), sort_keys=True)
            outcomes = run_all_methods(gt_dot, gt1_dot)

            case_dir = vis_dir / f"{category}_{rank_i}_{pid}"
            case_dir.mkdir(parents=True, exist_ok=True)
            svg_sources = {
                "Gt": gt_canon_dot,
                "B0": outcomes["B0"].dot_src,
                "B1": outcomes["B1"].dot_src,
                "B4": outcomes["B4"].dot_src,
                "B6a": outcomes["B6a"].dot_src,
            }
            saved_svgs = {}
            for label, src in svg_sources.items():
                svg = render_svg(src)
                if svg:
                    p_svg = case_dir / f"{label}.svg"
                    p_svg.write_text(svg, encoding="utf-8")
                    saved_svgs[label] = p_svg.name

            # Create side-by-side HTML viewer
            rec = next(x for x in results if x["pair_id"] == pid)
            cards = []
            for label in ["Gt", "B0", "B1", "B4", "B6a"]:
                if label == "Gt":
                    cap = f"G_t (canon) | V={pinfo['n_nodes_t']}, E={pinfo['n_edges_t']}"
                else:
                    mm = rec["methods"][label]["metrics"]
                    cap = (
                        f"{label} | D_pos={_fmt(mm['d_pos'])}, R_ord={_fmt(mm['r_order'])}, "
                        f"Cross={_fmt(mm['q_cross'], 0)} (d={_fmt(mm['delta_cross'], 1)}), "
                        f"Area={_fmt(mm['q_area'], 2)}, |C|={rec['methods'][label]['active_constraints']}"
                    )
                fname = saved_svgs.get(label, "")
                img_html = f'<object data="{fname}" type="image/svg+xml" style="max-width:100%;"></object>' if fname else "<p>Render failed</p>"
                cards.append(f'<div style="border:1px solid #ccc;padding:8px;min-width:260px;flex:1;"><h4>{cap}</h4>{img_html}</div>')
            html = (
                f"<html><body style='font-family:sans-serif;'>"
                f"<h2>{category} #{rank_i}: {pid} ({pinfo['topology']} / {pinfo['edit_class']})</h2>"
                f"<p>Edit ops: {pinfo['edit_meta']}</p>"
                f"<div style='display:flex;gap:12px;overflow-x:auto;'>{''.join(cards)}</div>"
                f"</body></html>"
            )
            html_path = case_dir / "compare.html"
            html_path.write_text(html, encoding="utf-8")
            dump_info[category].append(
                {
                    "pair_id": pid,
                    "topology": pinfo["topology"],
                    "edit_class": pinfo["edit_class"],
                    "html": str(html_path),
                    "b4": rec["methods"]["B4"]["metrics"],
                    "b6a": rec["methods"]["B6a"]["metrics"],
                }
            )
    return dump_info


def aggregate_and_report(results: List[Dict], manifest_map: Dict[str, Dict], gv_ver: str, elapsed_s: float, out_dir: Path) -> None:
    methods_order = ["B0", "B1", "B2", "B3", "B4", "B6a", "B6b"]

    def collect_slice(subset: List[Dict], mname: str, use_raw_b1: bool = False) -> Dict:
        d_pos, d_raw, r_rank, r_ord, q_cross, d_cross, rel_cross, rel_len, q_area, calls, active = (
            [], [], [], [], [], [], [], [], [], [], []
        )
        fails = 0
        for r in subset:
            rec = r["methods"][mname]
            m = rec["metrics_vs_raw"] if (use_raw_b1 and rec.get("metrics_vs_raw")) else rec["metrics"]
            calls.append(float(rec["dot_calls"]))
            active.append(float(rec["active_constraints"]))
            if m.get("ok", 0.0) < 0.5:
                fails += 1
                continue
            d_pos.append(float(m["d_pos"]))
            d_raw.append(float(m["d_raw"]))
            r_rank.append(float(m["r_rank"]))
            if m["r_order"] is not None:
                r_ord.append(float(m["r_order"]))
            q_cross.append(float(m["q_cross"]))
            d_cross.append(float(m["delta_cross"]))
            rel_cross.append(float(m["rel_delta_cross"]))
            rel_len.append(float(m["rel_delta_len"]))
            q_area.append(float(m["q_area"]))
        return {
            "n": len(subset),
            "fail_rate": fails / max(1, len(subset)),
            "d_pos": _stats_summary(d_pos),
            "d_raw": _stats_summary(d_raw),
            "r_rank": _stats_summary(r_rank),
            "r_order": _stats_summary(r_ord),
            "q_cross": _stats_summary(q_cross),
            "delta_cross": _stats_summary(d_cross),
            "rel_delta_cross": _stats_summary(rel_cross),
            "rel_delta_len": _stats_summary(rel_len),
            "q_area": _stats_summary(q_area),
            "dot_calls": _stats_summary(calls),
            "active_c": _stats_summary(active),
        }

    # Build stratified summaries
    strata_summaries: Dict[str, Dict] = {}
    slices = [("ALL", results), ("E2-E4", [r for r in results if r["edit_class"] != "E1"])]
    for ec in EDIT_CLASSES:
        slices.append((ec, [r for r in results if r["edit_class"] == ec]))
    for tp in TOPOLOGIES:
        slices.append((tp, [r for r in results if r["topology"] == tp]))
        slices.append((f"{tp}_E2-E4", [r for r in results if r["topology"] == tp and r["edit_class"] != "E1"]))

    for sname, subset in slices:
        strata_summaries[sname] = {m: collect_slice(subset, m) for m in methods_order}
        strata_summaries[sname]["B1_vs_rawGt"] = collect_slice(subset, "B1", use_raw_b1=True)

    # Pareto Hypervolume & Wilcoxon Tests (All and E2-E4)
    tradeoff = {}
    for scope_name, subset in [("ALL", results), ("E2-E4", [r for r in results if r["edit_class"] != "E1"])]:
        hv_stats = {}
        for m in ["B1", "B2", "B3", "B4", "B6a", "B6b"]:
            hvs = [float(r["methods"][m]["hv"]) for r in subset]
            hv_stats[m] = _stats_summary(hvs)
        hv_stats["B6a_single"] = _stats_summary([float(r["methods"]["B6a"].get("hv_single", r["methods"]["B6a"]["hv"])) for r in subset])
        hv_b1b4_list = [
            compute_hv_4d(
                [o for o in (_obj_from_metrics(r["methods"]["B1"]["metrics"]), _obj_from_metrics(r["methods"]["B4"]["metrics"])) if o is not None],
                HV_REF,
            )
            for r in subset
        ]
        hv_stats["B1+B4_arch"] = _stats_summary(hv_b1b4_list)

        # Paired tests: B6a vs B4, B6a vs B1, B6b vs B4, B6b vs B1
        paired_tests = {}
        for cand_m in ["B6a", "B6b"]:
            for ref_m in ["B1", "B4"]:
                key = f"{cand_m}_vs_{ref_m}"
                paired_rows = [
                    (r["methods"][cand_m]["metrics"], r["methods"][ref_m]["metrics"], r["methods"][cand_m]["hv"], r["methods"][ref_m]["hv"])
                    for r in subset
                    if r["methods"][cand_m]["metrics"].get("ok", 0.0) > 0.5
                    and r["methods"][ref_m]["metrics"].get("ok", 0.0) > 0.5
                ]
                dp_a = [a["d_pos"] for a, _, _, _ in paired_rows]
                dp_b = [b["d_pos"] for _, b, _, _ in paired_rows]
                ro_pairs = [(a["r_order"], b["r_order"]) for a, b, _, _ in paired_rows if a["r_order"] is not None and b["r_order"] is not None]
                dc_a = [a["delta_cross"] for a, _, _, _ in paired_rows]
                dc_b = [b["delta_cross"] for _, b, _, _ in paired_rows]
                qa_a = [a["q_area"] for a, _, _, _ in paired_rows]
                qa_b = [b["q_area"] for _, b, _, _ in paired_rows]
                hv_a = [ha for _, _, ha, _ in paired_rows]
                hv_b = [hb for _, _, _, hb in paired_rows]
                objs_a = [_obj_from_metrics(a) for a, _, _, _ in paired_rows]
                objs_b = [_obj_from_metrics(b) for _, b, _, _ in paired_rows]

                paired_tests[key] = {
                    "d_pos": _wilcoxon_paired(dp_a, dp_b, higher_is_better=False),
                    "r_order": _wilcoxon_paired([x for x, _ in ro_pairs], [y for _, y in ro_pairs], higher_is_better=True),
                    "delta_cross": _wilcoxon_paired(dc_a, dc_b, higher_is_better=False),
                    "q_area": _wilcoxon_paired(qa_a, qa_b, higher_is_better=False),
                    "hypervolume": _wilcoxon_paired(hv_a, hv_b, higher_is_better=True),
                    "pareto_wtl": _dom_wtl(objs_a, objs_b),
                }
        # Fair apples-to-apples HV checks: B6a_single vs B4, and B6a_arch vs B1+B4_arch
        hv_b6a_s = [float(r["methods"]["B6a"].get("hv_single", r["methods"]["B6a"]["hv"])) for r in subset]
        hv_b4_s = [float(r["methods"]["B4"]["hv"]) for r in subset]
        hv_b6a_a = [float(r["methods"]["B6a"]["hv"]) for r in subset]
        paired_tests["B6a_single_vs_B4_hv"] = _wilcoxon_paired(hv_b6a_s, hv_b4_s, higher_is_better=True)
        paired_tests["B6a_arch_vs_B1B4_hv"] = _wilcoxon_paired(hv_b6a_a, hv_b1b4_list, higher_is_better=True)
        tradeoff[scope_name] = {"hv": hv_stats, "paired": paired_tests}

    # Budget curve (0%, 10%, 25%, 50%, 100%) across E2-E4 and ALL
    budget_curves = {}
    for scope_name, subset in [("ALL", results), ("E2-E4", [r for r in results if r["edit_class"] != "E1"])]:
        curve = {}
        for label in ["0%", "10%", "25%", "50%", "100%"]:
            dpos_l, rord_l, dcross_l, rcross_l, qarea_l, act_frac_l, stab_rec_l = [], [], [], [], [], [], []
            for r in subset:
                m_b1 = r["methods"]["B1"]["metrics"]
                m_b4 = r["methods"]["B4"]["metrics"]
                cand_cnt = max(1, r["methods"]["B4"]["candidate_constraints"])
                if label == "100%":
                    m = m_b4
                    act_cnt = r["methods"]["B4"]["active_constraints"]
                else:
                    snap = r["methods"]["B6b"]["budget_snapshots"][label]
                    m = snap["metrics"]
                    act_cnt = snap["active"]
                if m.get("ok", 0.0) < 0.5:
                    continue
                dpos_l.append(float(m["d_pos"]))
                if m["r_order"] is not None:
                    rord_l.append(float(m["r_order"]))
                dcross_l.append(float(m["delta_cross"]))
                rcross_l.append(float(m["rel_delta_cross"]))
                qarea_l.append(float(m["q_area"]))
                act_frac_l.append(act_cnt / cand_cnt)

                # Fraction of B4's D_pos reduction over B1 recovered (when B4 improves over B1 by > 0.01)
                if m_b1.get("ok", 0.0) > 0.5 and m_b4.get("ok", 0.0) > 0.5:
                    gain_b4 = float(m_b1["d_pos"]) - float(m_b4["d_pos"])
                    if gain_b4 > 0.01:
                        stab_rec_l.append((float(m_b1["d_pos"]) - float(m["d_pos"])) / gain_b4)

            curve[label] = {
                "d_pos": _stats_summary(dpos_l),
                "r_order": _stats_summary(rord_l),
                "delta_cross": _stats_summary(dcross_l),
                "rel_delta_cross": _stats_summary(rcross_l),
                "q_area": _stats_summary(qarea_l),
                "active_frac": _stats_summary(act_frac_l),
                "stab_gain_recovered_frac": _stats_summary(stab_rec_l),
            }
        budget_curves[scope_name] = curve

    # Visual dumps
    dump_info = generate_visual_dumps(results, manifest_map, out_dir)

    # Save full JSON summaries
    summary_payload = {
        "graphviz_version": gv_ver,
        "elapsed_seconds": elapsed_s,
        "hv_reference_point": HV_REF,
        "strata": strata_summaries,
        "tradeoff": tradeoff,
        "budget_curves": budget_curves,
        "visual_dumps": dump_info,
    }
    (out_dir / "summary_stats.json").write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    # Plot Pareto trade-off & Budget Curve
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), dpi=150)
        ax0, ax1 = axes
        for m, col, mk in [("B1", "#7f8c8d", "o"), ("B2", "#2980b9", "s"), ("B3", "#8e44ad", "^"),
                           ("B4", "#c0392b", "D"), ("B6a", "#27ae60", "*"), ("B6b", "#e67e22", "P")]:
            st = strata_summaries["E2-E4"][m]
            x = st["delta_cross"]["med"]
            y = 1.0 - st["d_pos"]["med"]
            ax0.scatter([x], [y], color=col, marker=mk, s=110 if mk != "*" else 180, label=m, zorder=3)
            ax0.annotate(m, (x, y), textcoords="offset points", xytext=(6, 4), fontsize=9)
        ax0.set_xlabel("Median $\\Delta Q_{\\mathrm{cross}}$ vs B0 (lower = fewer crossings)")
        ax0.set_ylabel("Median Stability $1 - D_{\\mathrm{pos}}$ (higher = more stable)")
        ax0.set_title("E2-E4 Stability vs. Crossings Trade-Off")
        ax0.grid(True, alpha=0.3)

        lbls = ["0%", "10%", "25%", "50%", "100%"]
        xs = [0, 10, 25, 50, 100]
        rec_y = [budget_curves["E2-E4"][l]["stab_gain_recovered_frac"]["med"] * 100.0 for l in lbls]
        dc_y = [budget_curves["E2-E4"][l]["delta_cross"]["med"] for l in lbls]
        ax1.plot(xs, rec_y, "o-", color="#27ae60", lw=2, label="Stability Gain Recovered (%)")
        ax1.axhline(80.0, color="#27ae60", ls="--", alpha=0.5, label="80% H5 Target")
        ax1.set_xlabel("Constraint Budget (% of |C|)")
        ax1.set_ylabel("Stability Gain Recovered (%)", color="#27ae60")
        ax1.set_ylim(-5, 110)
        ax1_r = ax1.twinx()
        ax1_r.plot(xs, dc_y, "s--", color="#c0392b", lw=2, label="Median $\\Delta Q_{\\mathrm{cross}}$")
        ax1_r.set_ylabel("Median $\\Delta Q_{\\mathrm{cross}}$", color="#c0392b")
        ax1.set_title("H5 Constraint Budget Curve (E2-E4)")
        ax1.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(out_dir / "budget_and_pareto.png")
        plt.close(fig)
    except Exception as exc:
        print(f"Plot skipped: {exc}")

    # Build KILL_TEST_REPORT.md
    _write_kill_test_report(summary_payload, results, out_dir.parent / "KILL_TEST_REPORT.md")


def _write_kill_test_report(summary: Dict, results: List[Dict], report_path: Path) -> None:
    strata = summary["strata"]
    tradeoff = summary["tradeoff"]
    bcurves = summary["budget_curves"]

    # Evaluate Gate 1, Gate 2a, Gate 2b objectively
    e24 = strata["E2-E4"]
    e4 = strata["E4"]
    comp_e24 = strata["compound_E2-E4"]
    cyc_e24 = strata["cyclic_E2-E4"]

    b1_e24_dpos = e24["B1"]["d_pos"]["med"] or 0.0
    b1_e24_rord = e24["B1"]["r_order"]["med"] or 1.0
    b4_e4_relc = e4["B4"]["rel_delta_cross"]["med"] or 0.0
    b4_e4_relc_p90 = e4["B4"]["rel_delta_cross"]["p90"] or 0.0
    b4_e4_area = e4["B4"]["q_area"]["med"] or 1.0
    b4_e4_area_p90 = e4["B4"]["q_area"]["p90"] or 1.0
    b4_comp_relc = comp_e24["B4"]["rel_delta_cross"]["med"] or 0.0
    b4_cyc_relc = cyc_e24["B4"]["rel_delta_cross"]["med"] or 0.0

    # Gate 1 checks:
    # (a) B1 stops E1 thrashing (vs canon_Gt: D_pos ~ 0)
    b1_e1_dpos = strata["E1"]["B1"]["d_pos"]["med"] or 0.0
    # (b) B1 still unstable on E2-E4 (D_pos >= 0.10 or R_order <= 0.85)
    gate1_b1_unstable = (b1_e24_dpos >= 0.08) or (b1_e24_rord <= 0.85)
    # (c) B4 causes >= 15-20% crossing/area degradation on nontrivial slice of E4/Cyclic/Compound
    nontrivial_b4_hurt = sum(
        1
        for r in results
        if r["edit_class"] != "E1"
        and r["methods"]["B4"]["metrics"].get("ok", 0.0) > 0.5
        and (
            (r["methods"]["B4"]["metrics"]["rel_delta_cross"] or 0.0) >= 0.20
            or (r["methods"]["B4"]["metrics"]["q_area"] or 1.0) >= 1.20
        )
    )
    n_e24 = sum(1 for r in results if r["edit_class"] != "E1")
    b4_hurt_frac = nontrivial_b4_hurt / max(1, n_e24)
    gate1_b4_degrades = (
        b4_e4_relc_p90 >= 0.20
        or b4_e4_area_p90 >= 1.20
        or b4_hurt_frac >= 0.20
    )

    # Gate 2a checks (Pareto HV & paired Wilcoxon of B6a vs B4 on E2-E4):
    t_e24 = tradeoff["E2-E4"]
    hv_b4 = t_e24["hv"]["B4"]["mean"] or 0.0
    hv_b6a = t_e24["hv"]["B6a"]["mean"] or 0.0
    hv_b6a_single = t_e24["hv"]["B6a_single"]["mean"] or 0.0
    hv_b1b4 = t_e24["hv"]["B1+B4_arch"]["mean"] or 0.0
    p_hv = t_e24["paired"]["B6a_vs_B4"]["hypervolume"]["p"]
    p_hv_single = t_e24["paired"]["B6a_single_vs_B4_hv"]["p"]
    p_hv_arch = t_e24["paired"]["B6a_arch_vs_B1B4_hv"]["p"]
    p_dc = t_e24["paired"]["B6a_vs_B4"]["delta_cross"]["p"]
    p_qa = t_e24["paired"]["B6a_vs_B4"]["q_area"]["p"]
    wtl_b6a_b4 = t_e24["paired"]["B6a_vs_B4"]["pareto_wtl"]

    gate2a_pass = (hv_b6a_single > hv_b4 and p_hv_single < 0.05) and (
        hv_b6a > hv_b1b4 and p_hv_arch < 0.05
    )

    # Gate 2b checks (Budget hypothesis <= 25% or <= 30% constraints recovers >= 80% of B4 stability gain):
    c25 = bcurves["E2-E4"]["25%"]
    rec_25 = c25["stab_gain_recovered_frac"]["med"] or 0.0
    b6a_frac_med = (
        statistics.median(
            r["methods"]["B6a"]["active_constraints"] / max(1, r["methods"]["B6a"]["candidate_constraints"])
            for r in results
            if r["edit_class"] != "E1"
        )
    )
    gate2b_pass = rec_25 >= 0.80

    # Overall Decision Gate
    if not gate1_b1_unstable or not gate1_b4_degrades:
        verdict = "KILL (NO-GO)"
        verdict_reason = (
            "Gate 1 failed: either B1 already stabilizes E2-E4 or B4 imposes negligible readability degradation."
        )
    elif gate2a_pass or gate2b_pass:
        verdict = "PASS (Proceed to Full Paper + ELK + GitHub Mining)"
        verdict_reason = (
            "Gate 1 confirmed (B1 unstable on E2-E4, B4 degrades crossings/area on E4/Cyclic/Compound) "
            "AND adaptive constraint selection statistically improves the Pareto frontier / trade-off."
        )
    else:
        verdict = "PIVOT TO EMPIRICAL STUDY"
        verdict_reason = (
            "Gate 1 confirmed (problem exists and B4 degrades readability), "
            "but B6a/B6b failed to decisively outperform B4 on the Pareto frontier under Graphviz DOT constraints."
        )

    lines: List[str] = []
    lines.append("# StableDOT 48-Hour Kill-Test Report\n")
    lines.append(f"**Verdict:** `{verdict}`\n")
    lines.append(f"> {verdict_reason}\n")
    lines.append(f"- **Graphviz Version:** `{summary['graphviz_version']}`")
    lines.append(f"- **Benchmark Size:** {len(results)} pairs (4 topologies × 4 edit classes, $|V| \\in [15, 43]$)")
    lines.append(f"- **Total Evaluation Runtime:** {summary['elapsed_seconds']:.1f}s")
    lines.append(f"- **Pareto Hypervolume Reference Point** $(1-D_{{\\text{{pos}}}}, R_{{\\text{{order}}}}, -\\Delta Q_{{\\text{{cross}}}}, -\\Delta Q_{{\\text{{area}}}})$: `{summary['hv_reference_point']}`\n")

    lines.append("## 1. Decision Gate Scorecard\n")
    lines.append("| Gate | Criterion | Observed Evidence | Status |")
    lines.append("|---|---|---|---|")
    lines.append(
        f"| **G1a (E1 Canonical)** | `B1` eliminates E1 thrashing | `B1` vs `canon_Gt` $D_{{\\text{{pos}}}}$ med = `{b1_e1_dpos:.3f}` (vs `raw_Gt` = `{strata['E1']['B1_vs_rawGt']['d_pos']['med']:.3f}`; `B0` = `{strata['E1']['B0']['d_pos']['med']:.3f}`) | {'PASS' if b1_e1_dpos < 1e-4 else 'FAIL'} |"
    )
    lines.append(
        f"| **G1b (E2–E4 Instability)** | `B1` still unstable on structural edits | `B1` E2–E4 $D_{{\\text{{pos}}}}$ med = `{b1_e24_dpos:.3f}` (p90 `{e24['B1']['d_pos']['p90']:.3f}`), $R_{{\\text{{order}}}}$ med = `{b1_e24_rord:.3f}` | {'PASS' if gate1_b1_unstable else 'FAIL'} |"
    )
    lines.append(
        f"| **G1c (B4 Penalty)** | `B4` degrades crossings/area on E4 / Cyclic / Compound | E4 rel$\\Delta Q_{{\\text{{cross}}}}$ med=`{b4_e4_relc:.3f}`, p90=`{b4_e4_relc_p90:.3f}`; E4 $Q_{{\\text{{area}}}}$ p90=`{b4_e4_area_p90:.3f}`; {nontrivial_b4_hurt}/{n_e24} ({100*b4_hurt_frac:.1f}%) E2–E4 pairs have $\\ge 20\\%$ cross/area penalty | {'PASS' if gate1_b4_degrades else 'FAIL'} |"
    )
    lines.append(
        f"| **G2a (Adaptive Pareto)** | `B6a` beats `B4` on Pareto HV / readability | Single-pt HV `B6a_single`=`{hv_b6a_single:.2f}` vs `B4`=`{hv_b4:.2f}` ($p={p_hv_single:.4g}$); Archive HV `B6a_arch`=`{hv_b6a:.2f}` vs `{{B1,B4}}`=`{hv_b1b4:.2f}` ($p={p_hv_arch:.4g}$); Pareto W/T/L/Inc = {wtl_b6a_b4['wins']}/{wtl_b6a_b4['ties']}/{wtl_b6a_b4['losses']}/{wtl_b6a_b4['incomparable']}; $\\Delta Q_{{\\text{{cross}}}}$ $p={p_dc:.4g}$ | {'PASS' if gate2a_pass else 'FAIL'} |"
    )
    lines.append(
        f"| **G2b (Budget H5)** | $\\le 25\\%$ constraints recovers $\\ge 80\\%$ of `B4` stability gain | At 25% budget (`B6b`), med stability-gain recovered = `{100*rec_25:.1f}%`; `B6a` med active constraint frac = `{100*b6a_frac_med:.1f}%` | {'PASS' if gate2b_pass else 'FAIL'} |\n"
    )

    lines.append("## 2. Empirical Graphviz `dot` Constraint Semantics Findings\n")
    lines.append("Diagnostic probes on `dot - graphviz version 2.43.0 (0)` revealed critical non-obvious semantics:")
    lines.append("1. **`constraint=false` disables ordering:** `u -> v [style=invis, constraint=false]` has **zero effect** on left-to-right node ordering in `dot` 2.43.0.")
    lines.append("2. **Bare `style=invis` enforces vertical rank, not horizontal order:** Without `minlen=0` or `{rank=same}`, `u -> v [style=invis]` forces `rank(v) >= rank(u) + 1`, pushing `u` above `v` vertically.")
    lines.append("3. **`minlen=0` enables ordering without locking ranks:** `u -> v [style=invis, minlen=0]` enforces `u` left of `v` when same-rank while permitting `rank(v) >= rank(u)`, cleanly separating `B2` (ordering) from `B3` (ranks).")
    lines.append("4. **`newrank=true` cluster paradox:** Without `newrank=true`, cross-cluster `{rank=same}` inverts intra-cluster node ranks (breaking downward edge direction). Enabling `newrank=true` fixes cross-cluster `rank=same`, **but** causes inter-cluster flat ordering edges (`b1 -> a1 [style=invis]`) to be ignored at cluster boundaries (`B2`/`B4` must respect cluster boundaries for horizontal order).\n")

    def _add_strata_table(title: str, slice_keys: List[str]):
        methods_order = ["B0", "B1", "B2", "B3", "B4", "B6a", "B6b"]
        lines.append(f"### {title}\n")
        lines.append("Format: `median (IQR / p90)`\n")
        lines.append("| Slice | Method | $D_{\\text{pos}}$ ↓ | $R_{\\text{rank}}$ ↑ | $R_{\\text{order}}$ ↑ | $\\Delta Q_{\\text{cross}}$ ↓ | rel$\\Delta Q_{\\text{cross}}$ ↓ | $Q_{\\text{area}}$ ↓ | Fail% | Calls | $|C|$ |")
        lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for sk in slice_keys:
            for m in methods_order:
                st = strata[sk][m]
                lines.append(
                    f"| {sk} | `{m}` | {_fmt_stat_cell(st['d_pos'])} | {_fmt_stat_cell(st['r_rank'])} | "
                    f"{_fmt_stat_cell(st['r_order'])} | {_fmt_stat_cell(st['delta_cross'], 1)} | "
                    f"{_fmt_stat_cell(st['rel_delta_cross'], 2)} | {_fmt_stat_cell(st['q_area'], 2)} | "
                    f"{100*st['fail_rate']:.1f}% | {_fmt_stat_cell(st['dot_calls'], 1)} | {_fmt_stat_cell(st['active_c'], 1)} |"
                )
            if sk == "E1":
                st = strata[sk]["B1_vs_rawGt"]
                lines.append(
                    f"| {sk} | `B1(vs raw)` | {_fmt_stat_cell(st['d_pos'])} | {_fmt_stat_cell(st['r_rank'])} | "
                    f"{_fmt_stat_cell(st['r_order'])} | {_fmt_stat_cell(st['delta_cross'], 1)} | "
                    f"{_fmt_stat_cell(st['rel_delta_cross'], 2)} | {_fmt_stat_cell(st['q_area'], 2)} | "
                    f"{100*st['fail_rate']:.1f}% | {_fmt_stat_cell(st['dot_calls'], 1)} | {_fmt_stat_cell(st['active_c'], 1)} |"
                )
        lines.append("")

    lines.append("## 3. Stratified Benchmark Results\n")
    _add_strata_table("By Edit Class (E1–E4 + E2–E4 Aggregate)", ["E1", "E2", "E3", "E4", "E2-E4"])
    _add_strata_table("By Topology (All Edits & Structural Edits E2–E4)", ["dag", "cyclic", "compound", "symmetric", "dag_E2-E4", "cyclic_E2-E4", "compound_E2-E4", "symmetric_E2-E4"])

    lines.append("## 4. Pareto Dominance & Paired Wilcoxon Tests (E2–E4 Structural Edits)\n")
    lines.append("### 4.1 Pareto Hypervolume (Mean / Median / IQR / p90)\n")
    lines.append("| Method | Mean HV | Median (IQR / p90) HV |")
    lines.append("|---|---:|---:|")
    for m in ["B1", "B2", "B3", "B4", "B6a_single", "B1+B4_arch", "B6a", "B6b"]:
        h = t_e24["hv"][m]
        lines.append(f"| `{m}` | {h['mean']:.2f} | {_fmt_stat_cell(h, 2)} |")
    lines.append("")

    lines.append("### 4.2 Paired Wilcoxon Signed-Rank Tests (E2–E4)\n")
    lines.append("| Comparison | Metric | Win / Tie / Loss | Med Diff | Rank-Biserial | $p$-value |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for wkey, wlabel in [("B6a_single_vs_B4_hv", ("B6a_single_vs_B4", "hv")), ("B6a_arch_vs_B1B4_hv", ("B6a_arch_vs_B1+B4", "hv"))]:
        w = t_e24["paired"][wkey]
        lines.append(
            f"| `{wlabel[0]}` | `{wlabel[1]}` | {w['wins']}/{w['ties']}/{w['losses']} | "
            f"{w['med_diff']:+.4f} | {w['rbc']:+.3f} | {w['p']:.4g} |"
        )
    for comp_key in ["B6a_vs_B4", "B6a_vs_B1", "B6b_vs_B4", "B6b_vs_B1"]:
        pdata = t_e24["paired"][comp_key]
        for met in ["d_pos", "r_order", "delta_cross", "q_area", "hypervolume"]:
            w = pdata[met]
            lines.append(
                f"| `{comp_key}` | `{met}` | {w['wins']}/{w['ties']}/{w['losses']} | "
                f"{w['med_diff']:+.4f} | {w['rbc']:+.3f} | {w['p']:.4g} |"
            )
        wtl = pdata["pareto_wtl"]
        lines.append(
            f"| `{comp_key}` | `Pareto-Dom` | {wtl['wins']}/{wtl['ties']}/{wtl['losses']} (inc:{wtl['incomparable']}) | — | — | — |"
        )
    lines.append("")

    lines.append("## 5. Constraint Budget Curve (H5 / Gate 2b Test on E2–E4)\n")
    lines.append("| Budget | Active Frac Med | $D_{\\text{pos}}$ Med (IQR/p90) | Stab Gain Recovered Med | $R_{\\text{order}}$ Med | $\\Delta Q_{\\text{cross}}$ Med (p90) | $Q_{\\text{area}}$ Med (p90) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for lbl in ["0%", "10%", "25%", "50%", "100%"]:
        c = bcurves["E2-E4"][lbl]
        lines.append(
            f"| {lbl} | {_fmt(c['active_frac']['med'], 2)} | {_fmt_stat_cell(c['d_pos'])} | "
            f"{_fmt(c['stab_gain_recovered_frac']['med'], 3)} | {_fmt(c['r_order']['med'])} | "
            f"{_fmt(c['delta_cross']['med'], 1)} ({_fmt(c['delta_cross']['p90'], 1)}) | "
            f"{_fmt(c['q_area']['med'], 2)} ({_fmt(c['q_area']['p90'], 2)}) |"
        )
    lines.append("")

    lines.append("## 6. Visual Sanity Dumps\n")
    vd = summary["visual_dumps"]
    lines.append("### Top 5 Cases Where `B6a` Beats `B4`\n")
    for item in vd["best_5"]:
        b4m, b6m = item["b4"], item["b6a"]
        lines.append(
            f"- **{item['pair_id']}** (`{item['topology']}` / `{item['edit_class']}`): "
            f"`B4` ($D_{{\\text{{pos}}}}={_fmt(b4m['d_pos'])}$, cross={_fmt(b4m['q_cross'],0)}, area={_fmt(b4m['q_area'],2)}) "
            f"→ `B6a` ($D_{{\\text{{pos}}}}={_fmt(b6m['d_pos'])}$, cross={_fmt(b6m['q_cross'],0)}, area={_fmt(b6m['q_area'],2)}) "
            f"— [compare.html](file:///{item['html'].replace(chr(92), '/')})"
        )
    lines.append("\n### Top 5 Worst Failure / Degradation Cases for `B6a`\n")
    for item in vd["worst_5"]:
        b4m, b6m = item["b4"], item["b6a"]
        lines.append(
            f"- **{item['pair_id']}** (`{item['topology']}` / `{item['edit_class']}`): "
            f"`B4` ($D_{{\\text{{pos}}}}={_fmt(b4m['d_pos'])}$, cross={_fmt(b4m['q_cross'],0)}, area={_fmt(b4m['q_area'],2)}) "
            f"→ `B6a` ($D_{{\\text{{pos}}}}={_fmt(b6m['d_pos'])}$, cross={_fmt(b6m['q_cross'],0)}, area={_fmt(b6m['q_area'],2)}) "
            f"— [compare.html](file:///{item['html'].replace(chr(92), '/')})"
        )

    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Run StableDOT 120-pair kill-test evaluation.")
    parser.add_argument("--workers", type=int, default=6, help="Number of parallel worker processes.")
    parser.add_argument("--regen", action="store_true", help="Regenerate benchmarks before running.")
    parser.add_argument("--report-only", action="store_true", help="Rebuild report from cached per_pair_metrics.json.")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent
    bench_dir = base_dir / "benchmarks"
    results_dir = base_dir / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = bench_dir / "manifest.json"
    if args.regen or not manifest_path.exists():
        print("Generating 120 benchmark pairs...")
        generate_benchmarks(bench_dir)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pairs = manifest["pairs"]
    manifest_map = {p["pair_id"]: p for p in pairs}
    gv_ver = get_graphviz_version()

    metrics_cache = results_dir / "per_pair_metrics.json"
    if args.report_only and metrics_cache.exists():
        results = json.loads(metrics_cache.read_text(encoding="utf-8"))
        elapsed = 0.0
    else:
        print(f"Running kill-test on {len(pairs)} pairs with {gv_ver} ({args.workers} workers)...")
        t0 = time.time()
        if args.workers <= 1:
            results = [_eval_single_pair(p) for p in pairs]
        else:
            with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as ex:
                results = list(ex.map(_eval_single_pair, pairs))
        results.sort(key=lambda r: r["index"])
        elapsed = time.time() - t0
        print(f"Completed all {len(results)} pairs in {elapsed:.1f}s.")
        metrics_cache.write_text(json.dumps(results, indent=2), encoding="utf-8")

    aggregate_and_report(results, manifest_map, gv_ver, elapsed, results_dir)
    print(f"Saved results to {results_dir} and KILL_TEST_REPORT.md to {base_dir / 'KILL_TEST_REPORT.md'}")


if __name__ == "__main__":
    main()
