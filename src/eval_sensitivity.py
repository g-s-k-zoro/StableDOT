#!/usr/bin/env python3
"""T10: sensitivity of synthetic, GitHub, and LLM results to scoring/guard/search constants.

1. Synthetic E2-E4 (n=90): HV drift mapping, guard floor, guard distortion cap (saved archives).
2. GitHub E2-E4 (n=123): HV drift mapping, guard floor, guard distortion cap (saved archives).
3. LLM Multi-Turn (n=150 transitions): HV drift mapping on fixed cumulative trajectory metrics.
4. Synthetic E2-E4 (n=90, Graphviz 14.1.2): isolated single-factor B6c internal search weight/gate ablations.
"""

from __future__ import annotations

import concurrent.futures
import csv
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "stabledot-killtest"))

from dot_io import parse_dot, serialize_dot  # noqa: E402
from evaluate import compute_hv_4d  # noqa: E402
from evaluate_v2 import NORM_HV_REF, _is_hard_conflict  # noqa: E402
from extra_stats import CUTOFFS, Pt, hv_vec, is_collapse, passes_intermediate, select_guard  # noqa: E402
from methods import (  # noqa: E402
    ArchivePoint,
    _build_prefilt_config,
    _edit_neighborhood,
    _filter_norm_pareto,
    _tarjan_cycle_nodes,
    apply_constraints,
    extract_candidate_constraints,
    select_b6c_guard,
    serialize_config,
)
from metrics import compute_pair_metrics, normalized_pareto_vec, render_dot  # noqa: E402

GV_141 = "/home/avalopizzaro/.local/gv12/bin/dot"

SYNTH_SINGLE = [
    ("B0", "B0"), ("B1", "B1"), ("B2", "B2"), ("B3", "B3"), ("B4", "B4"),
    ("B4_prefilt", "B4_prefilt"), ("B6a", "B6a"), ("B6c_best", "B6c"), ("B6c_guard", "B6c_guard"),
]
SYNTH_ARCHIVES = ["B6a_arch", "B6c_arch", "Static3"]

GH_SINGLE = [
    ("B0", "B0"), ("B1", "B1"), ("B2", "B2"), ("B3", "B3"), ("B4", "B4"),
    ("B4_prefilt", "B4_prefilt"), ("B6a", "B6a"), ("B6c_best", "B6c_best"), ("B6c_guard", "B6c_guard"),
]
GH_ARCHIVES = ["B6a_arch", "B6c_arch", "Static3"]

LLM_METHODS = [
    ("B0", "B0"), ("B1", "B1"), ("B2", "B2"), ("B3", "B3"), ("B4", "B4"),
    ("B4_prefilt", "B4_prefilt"), ("B6a", "B6a"), ("B6c_best", "B6c"), ("B6c_guard", "B6c_guard"),
]

DRIFT_MAPS: List[Tuple[str, Dict]] = [
    ("D_cap=0.25", {"d_cap": 0.25}),
    ("D_cap=0.35 (default)", {"d_cap": 0.35}),
    ("D_cap=0.50", {"d_cap": 0.50}),
    ("exp(-D_pos/0.20)", {"smooth_scale": 0.20}),
]
FLOORS = [0.50, 0.60, 0.70]
DIST_CAPS = [0.25, 0.35, 0.45]

HEADER = [
    "sweep", "setting", "method", "group", "n", "mean_hv", "rank_in_group", "zero_hv_frac",
    "n_hard", "collapse_hard", "inter_win_050", "inter_win_060", "inter_win_070",
    "median_q_area_dist", "mean_hv_hard", "dot_calls_med",
]


def _hv_single(m: Dict, **kw) -> float:
    v = hv_vec(m, **kw)
    return compute_hv_4d([v], NORM_HV_REF) if v is not None else 0.0


def _hv_set(ms: List[Dict], **kw) -> float:
    vs = [v for v in (hv_vec(m, **kw) for m in ms) if v is not None]
    return compute_hv_4d(vs, NORM_HV_REF)


def _archive_pts(rec: Dict) -> List[Pt]:
    return [Pt(e["metrics"], int(e["active"])) for e in rec.get("archive_metrics", [])]


def _is_gh_hard_conflict(r: Dict) -> bool:
    if r["edit_class"] == "E1":
        return False
    m0 = r["methods"]["B0"]["metrics"]
    m4 = r["methods"]["B4"]["metrics"]
    if m0.get("ok", 0.0) < 0.5:
        return False
    b0_unstable = float(m0["d_pos"] or 0.0) >= 0.10 or (
        m0["r_order"] is not None and float(m0["r_order"]) <= 0.85
    )
    if not b0_unstable:
        return False
    if m4.get("ok", 0.0) < 0.5:
        return True
    return (
        float(m4["delta_cross"] or 0.0) >= 3.0
        or float(m4["q_area_dist"] or 0.0) >= 0.25
        or float(m4["q_len"] or 1.0) >= 1.15
    )


def _guard_summary(e24: List[Dict], hard: List[Dict], anchor_key: str, floor: float, cap1: float) -> Dict:
    hv, hv_hard, qad, collapse = [], [], [], 0
    wins = {c: 0 for c in CUTOFFS}
    hard_ids = {h["pair_id"] for h in hard}
    for r in e24:
        M = r["methods"]
        pts = _archive_pts(M["B6c_guard"])
        ch, _ = select_guard(pts, M[anchor_key]["metrics"], M["B4"]["metrics"], floor=floor, cap1=cap1)
        hval = _hv_single(ch.metrics)
        hv.append(hval)
        qad.append(float(ch.metrics["q_area_dist"] or 0.0))
        if r["pair_id"] in hard_ids:
            hv_hard.append(hval)
            m1, m4 = M[anchor_key]["metrics"], M["B4"]["metrics"]
            collapse += int(is_collapse(ch.metrics, m1))
            for c in CUTOFFS:
                wins[c] += int(passes_intermediate(ch.metrics, m1, m4, c) and not is_collapse(ch.metrics, m1))
    return {
        "hv": float(np.mean(hv)),
        "hv_hard": float(np.mean(hv_hard)) if hv_hard else 0.0,
        "qad": float(np.median(qad)),
        "collapse": collapse,
        "wins": wins,
        "hv_list": hv,
    }


def _fixed_summary(e24: List[Dict], hard: List[Dict], anchor_key: str, key: str) -> Dict:
    hv = [float(r["methods"][key]["hv_single"]) for r in e24]
    hv_hard = [float(r["methods"][key]["hv_single"]) for r in hard]
    qad = [float(r["methods"][key]["metrics"]["q_area_dist"] or 0.0) for r in e24]
    collapse = 0
    wins = {c: 0 for c in CUTOFFS}
    for r in hard:
        M = r["methods"]
        m1, m4, mm = M[anchor_key]["metrics"], M["B4"]["metrics"], M[key]["metrics"]
        collapse += int(is_collapse(mm, m1))
        for c in CUTOFFS:
            wins[c] += int(passes_intermediate(mm, m1, m4, c) and not is_collapse(mm, m1))
    return {
        "hv": float(np.mean(hv)),
        "hv_hard": float(np.mean(hv_hard)) if hv_hard else 0.0,
        "qad": float(np.median(qad)),
        "collapse": collapse,
        "wins": wins,
    }


def build_synthetic_rows(results: List[Dict]) -> List[List]:
    e24 = [r for r in results if r["edit_class"] != "E1"]
    hard = [r for r in e24 if _is_hard_conflict(r)]
    n, nh = len(e24), len(hard)
    rows: List[List] = []

    for label, kw in DRIFT_MAPS:
        scores: Dict[str, List[float]] = {}
        for name, key in SYNTH_SINGLE:
            scores[name] = [_hv_single(r["methods"][key]["metrics"], **kw) for r in e24]
        scores["B6a_arch"] = [_hv_set([e["metrics"] for e in r["methods"]["B6a"]["archive_metrics"]], **kw) for r in e24]
        scores["B6c_arch"] = [_hv_set([e["metrics"] for e in r["methods"]["B6c"]["archive_metrics"]], **kw) for r in e24]
        scores["Static3"] = [_hv_set([r["methods"][k]["metrics"] for k in ("B1", "B4", "B4_prefilt")], **kw) for r in e24]
        for group, names in (("single", [s[0] for s in SYNTH_SINGLE]), ("archive", SYNTH_ARCHIVES)):
            means = {m: float(np.mean(scores[m])) for m in names}
            for m in names:
                rank = 1 + sum(1 for o in names if means[o] > means[m] + 1e-12)
                zero = float(np.mean([1.0 if x <= 0.0 else 0.0 for x in scores[m]]))
                rows.append(["hv_drift_map", label, m, group, n, round(means[m], 4), rank, round(zero, 4),
                             "", "", "", "", "", "", "", ""])

    def srow(sweep, setting, method, s):
        return [sweep, setting, method, "single", n, round(s["hv"], 4), "", "", nh, s["collapse"],
                s["wins"][0.50], s["wins"][0.60], s["wins"][0.70], round(s["qad"], 4), "", ""]

    ref_best = _fixed_summary(e24, hard, "B1", "B6c")
    ref_guard_stored = _fixed_summary(e24, hard, "B1", "B6c_guard")
    rows.append(srow("reference", "stored", "B6c_best", ref_best))
    rows.append(srow("reference", "stored", "B6c_guard", ref_guard_stored))

    default = _guard_summary(e24, hard, "B1", 0.60, 0.35)
    stored_hv = [float(r["methods"]["B6c_guard"]["hv_single"]) for r in e24]
    assert max(abs(a - b) for a, b in zip(default["hv_list"], stored_hv)) < 1e-6
    assert default["collapse"] == ref_guard_stored["collapse"] and default["wins"] == ref_guard_stored["wins"]

    for f in FLOORS:
        s = _guard_summary(e24, hard, "B1", f, 0.35)
        rows.append(srow("guard_floor", f"{f:.2f}g" + (" (default)" if f == 0.60 else ""), "B6c_guard", s))
    for c in DIST_CAPS:
        s = _guard_summary(e24, hard, "B1", 0.60, c)
        rows.append(srow("guard_dist_cap", f"{c:.2f}" + (" (default)" if c == 0.35 else ""), "B6c_guard", s))
    return rows


def build_github_rows(gh_results: List[Dict]) -> List[List]:
    e24 = [r for r in gh_results if r["edit_class"] != "E1"]
    hard = [r for r in e24 if _is_gh_hard_conflict(r)]
    n, nh = len(e24), len(hard)
    assert n == 123 and nh == 46, (n, nh)
    rows: List[List] = []

    for label, kw in DRIFT_MAPS:
        scores: Dict[str, List[float]] = {}
        for name, key in GH_SINGLE:
            scores[name] = [_hv_single(r["methods"][key]["metrics"], **kw) for r in e24]
        scores["B6a_arch"] = [_hv_set([e["metrics"] for e in r["methods"]["B6a"]["archive_metrics"]], **kw) for r in e24]
        scores["B6c_arch"] = [_hv_set([e["metrics"] for e in r["methods"]["B6c_guard"]["archive_metrics"]], **kw) for r in e24]
        scores["Static3"] = [_hv_set([r["methods"][k]["metrics"] for k in ("B0", "B4", "B4_prefilt")], **kw) for r in e24]
        for group, names in (("single", [s[0] for s in GH_SINGLE]), ("archive", GH_ARCHIVES)):
            means = {m: float(np.mean(scores[m])) for m in names}
            for m in names:
                rank = 1 + sum(1 for o in names if means[o] > means[m] + 1e-12)
                zero = float(np.mean([1.0 if x <= 0.0 else 0.0 for x in scores[m]]))
                rows.append(["github_hv_drift_map", label, m, group, n, round(means[m], 4), rank, round(zero, 4),
                             "", "", "", "", "", "", "", ""])

    def grow(sweep, setting, method, s):
        return [sweep, setting, method, "single", n, round(s["hv"], 4), "", "", nh, s["collapse"],
                s["wins"][0.50], s["wins"][0.60], s["wins"][0.70], round(s["qad"], 4), round(s["hv_hard"], 4), ""]

    ref_guard_stored = _fixed_summary(e24, hard, "B0", "B6c_guard")
    default = _guard_summary(e24, hard, "B0", 0.60, 0.35)
    stored_hv = [float(r["methods"]["B6c_guard"]["hv_single"]) for r in e24]
    assert max(abs(a - b) for a, b in zip(default["hv_list"], stored_hv)) < 1e-6, "GitHub default guard mismatch"
    assert default["collapse"] == ref_guard_stored["collapse"] and default["wins"] == ref_guard_stored["wins"]

    for f in FLOORS:
        s = _guard_summary(e24, hard, "B0", f, 0.35)
        rows.append(grow("github_guard_floor", f"{f:.2f}g" + (" (default)" if f == 0.60 else ""), "B6c_guard", s))
    for c in DIST_CAPS:
        s = _guard_summary(e24, hard, "B0", 0.60, c)
        rows.append(grow("github_guard_dist_cap", f"{c:.2f}" + (" (default)" if c == 0.35 else ""), "B6c_guard", s))
    return rows


def build_llm_rows(llm_results: List[Dict]) -> List[List]:
    all_tr = [tr for sc in llm_results for tr in sc["turns"]]
    n = len(all_tr)
    assert n == 150, n
    rows: List[List] = []

    for label, kw in DRIFT_MAPS:
        means: Dict[str, float] = {}
        zeros: Dict[str, float] = {}
        for name, key in LLM_METHODS:
            vals = [_hv_single(tr["methods"][key]["cum_metrics"], **kw) for tr in all_tr]
            means[name] = float(np.mean(vals))
            zeros[name] = float(np.mean([1.0 if x <= 0.0 else 0.0 for x in vals]))
        names = [m[0] for m in LLM_METHODS]
        for m in names:
            rank = 1 + sum(1 for o in names if means[o] > means[m] + 1e-12)
            rows.append(["llm_hv_drift_map", label, m, "single", n, round(means[m], 4), rank, round(zeros[m], 4),
                         "", "", "", "", "", "", "", ""])
    return rows


# ---------------------------------------------------------------------------------------------
# Experiment 3B: Compact Internal Search Scoring & Gate Ablation (Synthetic E2-E4, n=90)
# ---------------------------------------------------------------------------------------------

ABLATION_CONFIGS = [
    ("default", (2.0, 1.5, 2.0, 1.5), (1.0, 1.5, 2.0, 1.5), (0.65, 0.35), (0.55, 0.45), 0.60),
    ("uniform_unit_scores", (1.0, 1.0, 1.0, 1.0), (1.0, 1.0, 1.0, 1.0), (0.65, 0.35), (0.55, 0.45), 0.60),
    ("equal_SR_weights", (2.0, 1.5, 2.0, 1.5), (1.0, 1.5, 2.0, 1.5), (0.50, 0.50), (0.50, 0.50), 0.60),
    ("gate_looser_0.50", (2.0, 1.5, 2.0, 1.5), (1.0, 1.5, 2.0, 1.5), (0.65, 0.35), (0.55, 0.45), 0.50),
    ("gate_tighter_0.70", (2.0, 1.5, 2.0, 1.5), (1.0, 1.5, 2.0, 1.5), (0.65, 0.35), (0.55, 0.45), 0.70),
]


def _init_worker(dot_bin: str) -> None:
    os.environ["STABLEDOT_DOT_BIN"] = dot_bin


def _run_b6c_variant_on_pair(args: Tuple[Dict, Tuple]) -> Dict:
    pair_info, cfg_spec = args
    name, node_w, rank_w, s_w, r_w, stab_gate = cfg_spec

    gt_dot = Path(pair_info["gt_path"]).read_text(encoding="utf-8")
    gt1_dot = Path(pair_info["gt1_path"]).read_text(encoding="utf-8")
    gt_canon = parse_dot(gt_dot).canonicalize()
    gt1_canon = parse_dot(gt1_dot).canonicalize()
    gt_canon_dot = serialize_dot(gt_canon, sort_keys=True)
    gt1_canon_dot = serialize_dot(gt1_canon, sort_keys=True)

    lt_canon = render_dot(gt_canon_dot)
    l_b0 = render_dot(gt1_dot)
    l_b1 = render_dot(gt1_canon_dot)
    m_b1 = compute_pair_metrics(lt_canon, l_b1, l_b0)

    candidates = extract_candidate_constraints(lt_canon, gt1_canon)
    all_cids = {c.cid for c in candidates}
    s_b4, _ = apply_constraints(gt1_canon, candidates, all_cids)
    l_b4 = render_dot(s_b4)
    m_b4 = compute_pair_metrics(lt_canon, l_b4, l_b0)

    n1_edit, _ = _edit_neighborhood(gt_canon, gt1_canon)
    base_cfg, prefilt_cfg = _build_prefilt_config(lt_canon, gt_canon, gt1_canon)
    s_pf, pf_cnt, _ = serialize_config(gt1_canon, prefilt_cfg)
    l_pf = render_dot(s_pf)
    m_pf = compute_pair_metrics(lt_canon, l_pf, l_b0)

    def _norm_scores_var(m: Dict[str, Optional[float]]) -> Tuple[float, float, float, float]:
        vec = normalized_pareto_vec(m)
        if vec is None:
            return (0.0, 0.0, 0.0, 0.0)
        s_pos, s_ord, q_cross, q_geom = vec
        s_stab = s_w[0] * s_pos + s_w[1] * s_ord
        r_read = r_w[0] * q_cross + r_w[1] * q_geom
        return (s_stab, r_read, q_cross, q_geom)

    def _bal_util_var(m: Dict[str, Optional[float]]) -> float:
        if m.get("ok", 0.0) < 0.5:
            return -1.0
        s_stab, r_read, _, _ = _norm_scores_var(m)
        return 0.50 * s_stab + 0.50 * r_read + 0.20 * min(s_stab, r_read)

    archive: List[ArchivePoint] = []
    if l_b1.ok:
        archive.append(ArchivePoint(gt1_canon_dot, l_b1, m_b1, (), 0))
    if l_b4.ok:
        archive.append(ArchivePoint(s_b4, l_b4, m_b4, (), base_cfg.total_constraints()))
    if l_pf.ok:
        archive.append(ArchivePoint(s_pf, l_pf, m_pf, (), pf_cnt))

    cur_cfg = prefilt_cfg.clone()
    cur_layout = l_pf
    cur_metrics = m_pf
    cur_dot = s_pf
    calls = 1
    seen_sigs = {cur_cfg.signature()}
    cycle_nodes = _tarjan_cycle_nodes(gt1_canon)
    max_calls = 20

    nw_c, nw_s, nw_e, nw_k = node_w
    rw_c, rw_s, rw_e, rw_k = rank_w

    while calls < max_calls:
        cur_s, cur_r, cur_qc, cur_qg = _norm_scores_var(cur_metrics)
        if cur_layout.ok and cur_qc >= 0.96 and cur_qg >= 0.92:
            break
        if cur_cfg.total_constraints() == 0:
            break

        cross_counts = cur_layout.crossing_node_counts if cur_layout.ok else {}
        stretch_counts: Dict[str, float] = {}
        if cur_layout.ok:
            for eg in cur_layout.visible_edges:
                ru = cur_layout.ranks.get(eg.src_name, 0)
                rv = cur_layout.ranks.get(eg.dst_name, 0)
                st = 2.0 if rv < ru else (1.0 if (rv - ru) >= 2 else 0.0)
                if st > 0.0:
                    stretch_counts[eg.src_name] = stretch_counts.get(eg.src_name, 0.0) + st
                    stretch_counts[eg.dst_name] = stretch_counts.get(eg.dst_name, 0.0) + st

        is_distorted = (
            not cur_layout.ok
            or float(cur_metrics.get("q_area_dist") or 0.0) >= 0.20
            or float(cur_metrics.get("q_ar_dist") or 0.0) >= 0.25
            or float(cur_metrics.get("q_len") or 1.0) >= 1.12
        )

        rank_scores: List[Tuple[float, int]] = []
        for r_idx, rg in enumerate(cur_cfg.rank_nodes):
            has_rank = len(cur_cfg.rank_active[r_idx]) >= 2
            has_ord = len(cur_cfg.order_active[r_idx]) >= 2
            if not has_rank and not has_ord:
                continue
            sc = 0.0
            for n in rg:
                if n in cur_cfg.rank_active[r_idx] or n in cur_cfg.order_active[r_idx]:
                    sc += (
                        float(cross_counts.get(n, 0)) * rw_c
                        + stretch_counts.get(n, 0.0) * rw_s
                        + (rw_e if n in n1_edit else 0.0)
                        + (rw_k if n in cycle_nodes else 0.0)
                    )
            if sc > 0.0 or is_distorted:
                rank_scores.append((sc + (2.0 if is_distorted else 0.0), r_idx))
        rank_scores.sort(key=lambda x: (-x[0], x[1]))

        node_scores: List[Tuple[float, str]] = []
        for r_idx, rg in enumerate(cur_cfg.rank_nodes):
            for n in rg:
                if n in cur_cfg.rank_active[r_idx] or n in cur_cfg.order_active[r_idx]:
                    sc = (
                        float(cross_counts.get(n, 0)) * nw_c
                        + stretch_counts.get(n, 0.0) * nw_s
                        + (nw_e if n in n1_edit else 0.0)
                        + (nw_k if n in cycle_nodes else 0.0)
                    )
                    if sc > 0.0:
                        node_scores.append((sc, n))
        node_scores.sort(key=lambda x: (-x[0], x[1]))

        proposals = []
        if calls <= 4 and (cycle_nodes or is_distorted):
            if cycle_nodes:
                c_cyc = cur_cfg.clone()
                for r_idx, rg in enumerate(c_cyc.rank_nodes):
                    if any(n in cycle_nodes for n in rg):
                        c_cyc.release_rank_lock(r_idx)
                proposals.append(("U_cycle_ranks_order_keep", c_cyc))

                c_cyc_base = base_cfg.clone()
                for r_idx, rg in enumerate(c_cyc_base.rank_nodes):
                    if any(n in cycle_nodes for n in rg):
                        c_cyc_base.release_rank_lock(r_idx)
                proposals.append(("U_cycle_ranks_base_order_keep", c_cyc_base))

            c_rfree = cur_cfg.clone()
            for r_idx in range(len(c_rfree.rank_nodes)):
                c_rfree.release_rank_lock(r_idx)
            proposals.append(("rank_free_order_keep", c_rfree))

            c_rfree_base = base_cfg.clone()
            for r_idx in range(len(c_rfree_base.rank_nodes)):
                c_rfree_base.release_rank_lock(r_idx)
            proposals.append(("rank_free_base_order_keep", c_rfree_base))

        for _, r_idx in rank_scores[:2]:
            if len(cur_cfg.rank_active[r_idx]) >= 2:
                c1 = cur_cfg.clone()
                c1.release_rank_lock(r_idx)
                proposals.append((f"U_rank({r_idx})", c1))

        for _, v in node_scores[:2]:
            c2 = cur_cfg.clone()
            c2.release_node(v)
            proposals.append((f"U_node({v})", c2))

        if cur_layout.ok and cur_layout.crossing_edge_pairs:
            e1, e2, _ = cur_layout.crossing_edge_pairs[0]
            c3 = cur_cfg.clone()
            for nd in (e1[0], e1[1], e2[0], e2[1]):
                c3.release_node(nd)
            proposals.append(("U_cross", c3))

        if rank_scores:
            top_r = rank_scores[0][1]
            if len(cur_cfg.order_active[top_r]) >= 2:
                c4 = cur_cfg.clone()
                c4.release_order_chain(top_r)
                proposals.append((f"U_order({top_r})", c4))

        if n1_edit and calls <= 6:
            c5 = cur_cfg.clone()
            for nd in n1_edit:
                c5.release_node(nd)
            proposals.append(("U_edit(N1)", c5))

        best_safe = None
        best_fallback = None
        cur_dpos = float(cur_metrics.get("d_pos") or 0.0) if cur_layout.ok else 1.0

        for _, cand_cfg in proposals:
            if calls >= max_calls:
                break
            sig = cand_cfg.signature()
            if sig in seen_sigs:
                continue
            seen_sigs.add(sig)

            c_dot, c_cnt, _ = serialize_config(gt1_canon, cand_cfg)
            c_lay = render_dot(c_dot)
            calls += 1
            c_met = compute_pair_metrics(lt_canon, c_lay, l_b0)
            if c_lay.ok:
                archive.append(ArchivePoint(c_dot, c_lay, c_met, (), c_cnt))

            cand_s, cand_r, _, _ = _norm_scores_var(c_met)
            if cand_r > cur_r + 0.005:
                s_loss = max(0.02, cur_s - cand_s)
                ratio = (cand_r - cur_r) / s_loss
                cand_dpos = float(c_met.get("d_pos") or 1.0)
                if cand_s >= stab_gate * cur_s and (cand_dpos - cur_dpos) <= 0.10:
                    if best_safe is None or ratio > best_safe[0]:
                        best_safe = (ratio, cand_cfg, c_dot, c_lay, c_met)
                elif cand_s >= 0.45 * cur_s and (cand_r - cur_r) >= 0.03:
                    if best_fallback is None or ratio > best_fallback[0]:
                        best_fallback = (ratio, cand_cfg, c_dot, c_lay, c_met)

        chosen_step = best_safe if best_safe is not None else best_fallback
        if chosen_step is None:
            break
        _, cur_cfg, cur_dot, cur_layout, cur_metrics = chosen_step

    pareto = _filter_norm_pareto(archive)
    if pareto:
        chosen_best = max(pareto, key=lambda pt: (_bal_util_var(pt.metrics), -pt.active_count))
        chosen_guard, _ = select_b6c_guard(pareto, m_b1, m_b4)
    else:
        chosen_best = ArchivePoint(cur_dot, cur_layout, cur_metrics, (), cur_cfg.total_constraints())
        chosen_guard = chosen_best

    arch_vecs = [v for v in (normalized_pareto_vec(pt.metrics) for pt in pareto) if v is not None]
    return {
        "pair_id": pair_info["pair_id"],
        "dot_calls": calls,
        "m_b1": m_b1,
        "m_b4": m_b4,
        "best_metrics": chosen_best.metrics,
        "guard_metrics": chosen_guard.metrics,
        "hv_best": _hv_single(chosen_best.metrics),
        "hv_guard": _hv_single(chosen_guard.metrics),
        "hv_arch": compute_hv_4d(arch_vecs, NORM_HV_REF),
    }


def build_search_ablation_rows(synth_results: List[Dict]) -> List[List]:
    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    manifest = json.loads((ROOT / "stabledot-killtest" / "benchmarks" / "manifest.json").read_text(encoding="utf-8"))
    e24_pairs = [p for p in manifest["pairs"] if p["edit_class"] != "E1"]
    assert len(e24_pairs) == 90, len(e24_pairs)

    e24_res = [r for r in synth_results if r["edit_class"] != "E1"]
    hard_ids = {r["pair_id"] for r in e24_res if _is_hard_conflict(r)}
    nh = len(hard_ids)
    assert nh == 47, nh

    rows: List[List] = []
    with concurrent.futures.ProcessPoolExecutor(
        max_workers=6, initializer=_init_worker, initargs=(GV_141,)
    ) as ex:
        for cfg in ABLATION_CONFIGS:
            vname = cfg[0]
            t0 = time.time()
            out = list(ex.map(_run_b6c_variant_on_pair, [(p, cfg) for p in e24_pairs]))
            elapsed = time.time() - t0
            med_calls = float(np.median([x["dot_calls"] for x in out]))

            hv_best = [x["hv_best"] for x in out]
            hv_guard = [x["hv_guard"] for x in out]
            hv_arch = [x["hv_arch"] for x in out]

            if vname == "default":
                ref_best = [float(r["methods"]["B6c"]["hv_single"]) for r in e24_res]
                ref_guard = [float(r["methods"]["B6c_guard"]["hv_single"]) for r in e24_res]
                ref_arch = [float(r["methods"]["B6c"]["hv_arch"]) for r in e24_res]
                assert max(abs(a - b) for a, b in zip(hv_best, ref_best)) < 1e-6, "Ablation default B6c_best mismatch"
                assert max(abs(a - b) for a, b in zip(hv_guard, ref_guard)) < 1e-6, "Ablation default B6c_guard mismatch"
                assert max(abs(a - b) for a, b in zip(hv_arch, ref_arch)) < 1e-6, "Ablation default B6c_arch mismatch"

            # Hard-conflict stats for B6c_guard and B6c_best
            for m_lbl, m_key, grp in [
                ("B6c_best", "best_metrics", "single"),
                ("B6c_guard", "guard_metrics", "single"),
                ("B6c_arch", None, "archive"),
            ]:
                if grp == "archive":
                    hv_all = float(np.mean(hv_arch))
                    hv_hc = float(np.mean([x["hv_arch"] for x in out if x["pair_id"] in hard_ids]))
                    rows.append([
                        "synth_search_ablation", vname, m_lbl, grp, len(out), round(hv_all, 4), "", "",
                        nh, "", "", "", "", "", round(hv_hc, 4), round(med_calls, 1),
                    ])
                else:
                    hvs = hv_best if m_lbl == "B6c_best" else hv_guard
                    hv_hc_list = [
                        h for x, h in zip(out, hvs) if x["pair_id"] in hard_ids
                    ]
                    qad_med = float(np.median([float(x[m_key]["q_area_dist"] or 0.0) for x in out]))
                    collapse = 0
                    wins = {c: 0 for c in CUTOFFS}
                    for x in out:
                        if x["pair_id"] not in hard_ids:
                            continue
                        mm, m1, m4 = x[m_key], x["m_b1"], x["m_b4"]
                        collapse += int(is_collapse(mm, m1))
                        for c in CUTOFFS:
                            wins[c] += int(passes_intermediate(mm, m1, m4, c) and not is_collapse(mm, m1))
                    rows.append([
                        "synth_search_ablation", vname, m_lbl, grp, len(out), round(float(np.mean(hvs)), 4), "", "",
                        nh, collapse, wins[0.50], wins[0.60], wins[0.70], round(qad_med, 4),
                        round(float(np.mean(hv_hc_list)), 4), round(med_calls, 1),
                    ])
            print(
                f"  ablation[{vname}] ({elapsed:.1f}s): best={np.mean(hv_best):.4f}, "
                f"guard={np.mean(hv_guard):.4f}, arch={np.mean(hv_arch):.4f}, med_calls={med_calls:.1f}",
                flush=True,
            )
    return rows


def build_rows(synth_res: List[Dict], gh_res: List[Dict], llm_res: List[Dict]) -> List[List]:
    rows: List[List] = []
    rows.extend(build_synthetic_rows(synth_res))
    rows.extend(build_github_rows(gh_res))
    rows.extend(build_llm_rows(llm_res))
    rows.extend(build_search_ablation_rows(synth_res))
    return rows


def main() -> None:
    synth_res = json.loads((ROOT / "stabledot-killtest" / "results" / "stage0_gv141.json").read_text(encoding="utf-8"))
    gh_res = json.loads((ROOT / "runs" / "github" / "github_eval_results.json").read_text(encoding="utf-8"))
    llm_res = json.loads((ROOT / "runs" / "llm_raw" / "gemini-3.5-flash-lite" / "llm_eval_results.json").read_text(encoding="utf-8"))

    rows = build_rows(synth_res, gh_res, llm_res)
    out = ROOT / "paper_evidence" / "tables" / "T10_sensitivity.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"Wrote {out} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
