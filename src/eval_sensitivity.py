#!/usr/bin/env python3
"""T10: sensitivity of the synthetic E2-E4 results to three design choices.

1. HV drift mapping: s_pos = clip(1 - D_pos / D_cap) with D_cap in {0.25, 0.35, 0.50}, and the smooth
   s_pos = exp(-D_pos / 0.20). Every method is re-scored from its stored metrics (single points) or its
   stored archive (archives). The stored archives are the Pareto sets under the default (D_cap = 0.35)
   mapping, so scores for D_cap = 0.50 and the smooth map are lower bounds for archives (points the default
   map pruned are not stored). Single-point scores are exact.
2. Guard stability floor: dp <= dp_B1 - f * g with f in {0.50, 0.60, 0.70} (g = B1-to-B4 drift gain).
3. Guard distortion cap (tier 1): {0.25, 0.35, 0.45}.

The guard sweeps re-run the selector on the stored B6c archives; no `dot` call is made. The default
setting of each sweep is checked against the stored results and the script fails if it does not match.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "stabledot-killtest"))

from evaluate import compute_hv_4d  # noqa: E402
from evaluate_v2 import NORM_HV_REF, _is_hard_conflict  # noqa: E402
from extra_stats import CUTOFFS, Pt, hv_vec, is_collapse, passes_intermediate, select_guard  # noqa: E402

SINGLE = [("B0", "B0"), ("B1", "B1"), ("B2", "B2"), ("B3", "B3"), ("B4", "B4"), ("B4_prefilt", "B4_prefilt"),
          ("B6a", "B6a"), ("B6c_best", "B6c"), ("B6c_guard", "B6c_guard")]
ARCHIVES = ["B6a_arch", "B6c_arch", "Static3"]
DRIFT_MAPS: List[Tuple[str, Dict]] = [
    ("D_cap=0.25", {"d_cap": 0.25}),
    ("D_cap=0.35 (default)", {"d_cap": 0.35}),
    ("D_cap=0.50", {"d_cap": 0.50}),
    ("exp(-D_pos/0.20)", {"smooth_scale": 0.20}),
]
FLOORS = [0.50, 0.60, 0.70]
DIST_CAPS = [0.25, 0.35, 0.45]
HEADER = ["sweep", "setting", "method", "group", "n", "mean_hv", "rank_in_group", "zero_hv_frac",
          "n_hard", "collapse_hard", "inter_win_050", "inter_win_060", "inter_win_070", "median_q_area_dist"]


def _hv_single(m: Dict, **kw) -> float:
    v = hv_vec(m, **kw)
    return compute_hv_4d([v], NORM_HV_REF) if v is not None else 0.0


def _hv_set(ms: List[Dict], **kw) -> float:
    vs = [v for v in (hv_vec(m, **kw) for m in ms) if v is not None]
    return compute_hv_4d(vs, NORM_HV_REF)


def _archive_pts(rec: Dict) -> List[Pt]:
    return [Pt(e["metrics"], int(e["active"])) for e in rec.get("archive_metrics", [])]


def _guard_summary(e24: List[Dict], hard: List[Dict], floor: float, cap1: float) -> Dict:
    hv, qad, collapse = [], [], 0
    wins = {c: 0 for c in CUTOFFS}
    hard_ids = {h["pair_id"] for h in hard}
    for r in e24:
        M = r["methods"]
        pts = _archive_pts(M["B6c_guard"])
        ch, _ = select_guard(pts, M["B1"]["metrics"], M["B4"]["metrics"], floor=floor, cap1=cap1)
        hv.append(_hv_single(ch.metrics))
        qad.append(float(ch.metrics["q_area_dist"] or 0.0))
        if r["pair_id"] in hard_ids:
            m1, m4 = M["B1"]["metrics"], M["B4"]["metrics"]
            collapse += int(is_collapse(ch.metrics, m1))
            for c in CUTOFFS:
                wins[c] += int(passes_intermediate(ch.metrics, m1, m4, c) and not is_collapse(ch.metrics, m1))
    return {"hv": float(np.mean(hv)), "qad": float(np.median(qad)), "collapse": collapse, "wins": wins,
            "hv_list": hv}


def _fixed_summary(e24: List[Dict], hard: List[Dict], key: str) -> Dict:
    hv = [float(r["methods"][key]["hv_single"]) for r in e24]
    qad = [float(r["methods"][key]["metrics"]["q_area_dist"] or 0.0) for r in e24]
    collapse = 0
    wins = {c: 0 for c in CUTOFFS}
    for r in hard:
        M = r["methods"]
        m1, m4, mm = M["B1"]["metrics"], M["B4"]["metrics"], M[key]["metrics"]
        collapse += int(is_collapse(mm, m1))
        for c in CUTOFFS:
            wins[c] += int(passes_intermediate(mm, m1, m4, c) and not is_collapse(mm, m1))
    return {"hv": float(np.mean(hv)), "qad": float(np.median(qad)), "collapse": collapse, "wins": wins}


def build_rows(results: List[Dict]) -> List[List]:
    e24 = [r for r in results if r["edit_class"] != "E1"]
    hard = [r for r in e24 if _is_hard_conflict(r)]
    n, nh = len(e24), len(hard)
    rows: List[List] = []

    # ---- 1. HV drift mapping ----
    for label, kw in DRIFT_MAPS:
        scores: Dict[str, List[float]] = {}
        for name, key in SINGLE:
            scores[name] = [_hv_single(r["methods"][key]["metrics"], **kw) for r in e24]
        scores["B6a_arch"] = [_hv_set([e["metrics"] for e in r["methods"]["B6a"]["archive_metrics"]], **kw) for r in e24]
        scores["B6c_arch"] = [_hv_set([e["metrics"] for e in r["methods"]["B6c_guard"]["archive_metrics"]], **kw) for r in e24]
        scores["Static3"] = [_hv_set([r["methods"][k]["metrics"] for k in ("B1", "B4", "B4_prefilt")], **kw) for r in e24]
        for group, names in (("single", [s[0] for s in SINGLE]), ("archive", ARCHIVES)):
            means = {m: float(np.mean(scores[m])) for m in names}
            order = sorted(names, key=lambda m: -means[m])
            for m in names:
                rank = 1 + sum(1 for o in names if means[o] > means[m] + 1e-12)
                zero = float(np.mean([1.0 if x <= 0.0 else 0.0 for x in scores[m]]))
                rows.append(["hv_drift_map", label, m, group, n, round(means[m], 4), rank, round(zero, 4),
                             "", "", "", "", "", ""])

    # ---- 2/3. guard sweeps ----
    def srow(sweep, setting, method, s):
        return [sweep, setting, method, "single", n, round(s["hv"], 4), "", "", nh, s["collapse"],
                s["wins"][0.50], s["wins"][0.60], s["wins"][0.70], round(s["qad"], 4)]

    ref_best = _fixed_summary(e24, hard, "B6c")
    ref_guard_stored = _fixed_summary(e24, hard, "B6c_guard")
    rows.append(srow("reference", "stored", "B6c_best", ref_best))
    rows.append(srow("reference", "stored", "B6c_guard", ref_guard_stored))

    default = _guard_summary(e24, hard, 0.60, 0.35)
    stored_hv = [float(r["methods"]["B6c_guard"]["hv_single"]) for r in e24]
    assert max(abs(a - b) for a, b in zip(default["hv_list"], stored_hv)) < 1e-6, "default guard re-selection != stored guard"
    assert default["collapse"] == ref_guard_stored["collapse"] and default["wins"] == ref_guard_stored["wins"]

    for f in FLOORS:
        s = _guard_summary(e24, hard, f, 0.35)
        rows.append(srow("guard_floor", f"{f:.2f}g" + (" (default)" if f == 0.60 else ""), "B6c_guard", s))
    for c in DIST_CAPS:
        s = _guard_summary(e24, hard, 0.60, c)
        rows.append(srow("guard_dist_cap", f"{c:.2f}" + (" (default)" if c == 0.35 else ""), "B6c_guard", s))
    return rows


def main() -> None:
    res = json.loads((ROOT / "stabledot-killtest" / "results" / "stage0_gv141.json").read_text(encoding="utf-8"))
    rows = build_rows(res)
    out = ROOT / "paper_evidence" / "tables" / "T10_sensitivity.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(rows)
    print(f"Wrote {out} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
