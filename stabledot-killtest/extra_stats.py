#!/usr/bin/env python3
"""Statistics added in the pre-arXiv revision (all deterministic, computed from cached results).

* ``nested_summary``: effect of an archive that contains the Static3 seed set. The archive's
  hypervolume cannot be lower than the seed set's, so every paired difference is >= 0 by
  construction and a signed-rank test is degenerate. We report the strict-gain fraction, the
  rates of gains >= 0.01 and >= 0.05, and the mean and median gain with 95% bootstrap CIs.
* ``passes_intermediate`` / ``intermediate_cutoff_counts``: the genuine-intermediate-win test with
  a parameterised stability-retention cutoff (the legacy test hard-codes 0.60).
* ``select_guard``: the B6c_guard selector with a configurable stability floor and distortion cap,
  working on cached archive metrics (used by the sensitivity study).
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np

BOOT_N = 10_000
BOOT_SEED = 20260607
CUTOFFS = (0.50, 0.60, 0.70)
STRICT_EPS = 1e-6


def bootstrap_ci(values: Sequence[float], stat: str = "mean", n_boot: int = BOOT_N,
                 seed: int = BOOT_SEED, level: float = 0.95) -> Tuple[float, float]:
    """Nonparametric percentile bootstrap CI of the mean or median (fixed seed)."""
    arr = np.asarray(values, dtype=float)
    n = len(arr)
    if n == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    samp = arr[idx]
    st = samp.mean(axis=1) if stat == "mean" else np.median(samp, axis=1)
    a = (1.0 - level) / 2.0
    lo, hi = np.percentile(st, [100 * a, 100 * (1 - a)])
    return float(lo), float(hi)


def nested_summary(hv_arch: Sequence[float], hv_seed: Sequence[float]) -> Dict:
    d = np.asarray(hv_arch, dtype=float) - np.asarray(hv_seed, dtype=float)
    n = len(d)
    n_neg = int(np.sum(d < -1e-9))
    out = {
        "n": n,
        "n_negative": n_neg,
        "strict": int(np.sum(d > STRICT_EPS)),
        "ge_001": int(np.sum(d >= 0.01 - 1e-12)),
        "ge_005": int(np.sum(d >= 0.05 - 1e-12)),
        "mean": float(d.mean()),
        "median": float(np.median(d)),
    }
    out["mean_ci"] = bootstrap_ci(d, "mean")
    out["median_ci"] = bootstrap_ci(d, "median")
    return out


def nested_rows(summary: Dict, label: str) -> List[Tuple[str, str, str, str, str, str]]:
    """Rows as (comparison_or_metric, value, med_diff, rank_biserial, p_value, ci) -- see writers."""
    n = summary["n"]
    pct = lambda k: f"{summary[k]}/{n} ({100.0 * summary[k] / max(1, n):.1f}%)"
    return [
        (f"{label}_strict_gain_frac", pct("strict")),
        (f"{label}_gain_ge_0.01", pct("ge_001")),
        (f"{label}_gain_ge_0.05", pct("ge_005")),
    ]


def passes_intermediate(m: Dict, m_b1: Dict, m_b4: Dict, retention: float = 0.60) -> bool:
    """Genuine intermediate win with stability retention `retention` of the B4 gain g.

    Identical to evaluate_v2._passes_intermediate_criteria except that the 0.60 factor is a parameter.
    """
    if m.get("ok", 0.0) < 0.5:
        return False
    dp_b1 = float(m_b1["d_pos"] or 0.0)
    dp_b4 = float(m_b4["d_pos"] or 0.0)
    dp = float(m["d_pos"] or 0.0)
    gain_b4 = dp_b1 - dp_b4
    if gain_b4 > 0.015:
        stab_dp_ok = (dp <= dp_b1 - retention * gain_b4 + 1e-9) and (dp <= dp_b1 - 0.015)
    else:
        stab_dp_ok = dp <= dp_b1 - 0.015
    r_ord = float(m["r_order"]) if m["r_order"] is not None else 1.0
    stab_ok = stab_dp_ok and (r_ord >= 0.85)

    dc_b4 = max(0.0, float(m_b4["delta_cross"] or 0.0))
    qc_b4 = float(m_b4["q_cross"] or 0.0)
    qc = float(m["q_cross"] or 0.0)
    dist_b4 = float(m_b4["q_area_dist"] or 0.0) + 0.5 * float(m_b4["q_ar_dist"] or 0.0)
    dist = float(m["q_area_dist"] or 0.0) + 0.5 * float(m["q_ar_dist"] or 0.0)
    len_b4 = float(m_b4["q_len"] or 1.0)
    ql = float(m["q_len"] or 1.0)

    cross_cut_ok = (dc_b4 >= 3.0) and ((qc_b4 - qc) >= 0.40 * dc_b4 - 1e-9)
    dist_cut_ok = (dist_b4 >= 0.25) and ((dist_b4 - dist) >= 0.40 * dist_b4 - 1e-9)
    len_cut_ok = (len_b4 >= 1.15) and ((len_b4 - ql) >= 0.40 * (len_b4 - 1.0) - 1e-9)

    no_worse_dist = (float(m["q_area_dist"] or 0.0) <= max(0.05, 1.10 * float(m_b4["q_area_dist"] or 0.0))) and (
        float(m["q_ar_dist"] or 0.0) <= max(0.05, 1.10 * float(m_b4["q_ar_dist"] or 0.0))
    )
    no_worse_cross = qc <= max(qc_b4 + 1.0, 1.10 * qc_b4)
    no_worse_len = ql <= max(1.05, 1.10 * len_b4)
    read_ok = (
        (cross_cut_ok and no_worse_dist and no_worse_len)
        or (dist_cut_ok and no_worse_cross and no_worse_len)
        or (len_cut_ok and no_worse_cross and no_worse_dist)
    )
    return bool(stab_ok and read_ok)


def is_collapse(m: Dict, m_anchor: Dict) -> bool:
    if m.get("ok", 0.0) < 0.5 or m_anchor.get("ok", 0.0) < 0.5:
        return False
    return (
        abs(float(m["d_pos"]) - float(m_anchor["d_pos"])) < 0.01
        and abs(float(m["q_cross"]) - float(m_anchor["q_cross"])) <= 1.0
    )


METHOD_KEYS_INTER = ("b4_prefilt", "b6a", "b6c_best", "b6c_guard", "b6c_arch")


def intermediate_cutoff_counts(hard_cases: List[Dict], anchor: str, best_key: str,
                               prefilt_collapse_check: bool, cutoffs: Iterable[float] = CUTOFFS) -> Dict[float, Dict[str, int]]:
    """Genuine intermediate wins per method at each retention cutoff (mirrors the legacy counters)."""
    out: Dict[float, Dict[str, int]] = {}
    for ret in cutoffs:
        c = {k: 0 for k in METHOD_KEYS_INTER}
        for r in hard_cases:
            M = r["methods"]
            m_a = M[anchor]["metrics"]
            m4 = M["B4"]["metrics"]
            mpf = M["B4_prefilt"]["metrics"]
            ok_pf = passes_intermediate(mpf, m_a, m4, ret)
            if prefilt_collapse_check:
                ok_pf = ok_pf and not is_collapse(mpf, m_a)
            c["b4_prefilt"] += int(ok_pf)
            for key, mk in (("b6a", "B6a"), ("b6c_best", best_key), ("b6c_guard", "B6c_guard")):
                mm = M[mk]["metrics"]
                c[key] += int(passes_intermediate(mm, m_a, m4, ret) and not is_collapse(mm, m_a))
            arch_ok = False
            for ent in M["B6c_guard"].get("archive_metrics", []):
                mm = ent["metrics"]
                if is_collapse(mm, m_a):
                    continue
                if passes_intermediate(mm, m_a, m4, ret):
                    arch_ok = True
                    break
            c["b6c_arch"] += int(arch_ok)
        out[round(float(ret), 2)] = c
    return out


# ---------------------------------------------------------------------------------------------
# Sensitivity helpers (cached archives only)
# ---------------------------------------------------------------------------------------------

class Pt(NamedTuple):
    metrics: Dict
    active_count: int


def hv_vec(m: Dict, d_cap: float = 0.35, smooth_scale: Optional[float] = None) -> Optional[Tuple[float, float, float, float]]:
    """normalized_pareto_vec with a configurable drift mapping.

    Default: s_pos = clip(1 - D_pos / d_cap). Smooth variant: s_pos = exp(-D_pos / smooth_scale).
    """
    if m.get("ok", 0.0) < 0.5:
        return None
    d_pos = float(m["d_pos"] or 0.0)
    if smooth_scale is not None:
        s_pos = math.exp(-d_pos / smooth_scale)
    else:
        s_pos = max(0.0, min(1.0, 1.0 - d_pos / d_cap))
    s_ord = float(m["r_order"]) if m["r_order"] is not None else 1.0
    s_ord = max(0.0, min(1.0, s_ord))
    b0_c = float(m.get("b0_cross") or 0.0)
    d_cross = max(0.0, float(m["delta_cross"] or 0.0))
    q_cross = 1.0 / (1.0 + d_cross / max(5.0, b0_c))
    area_d = float(m.get("q_area_dist") or 0.0)
    ar_d = float(m.get("q_ar_dist") or 0.0)
    q_len = float(m.get("q_len") or 1.0)
    q_geom = math.exp(-area_d - 0.5 * ar_d - max(0.0, q_len - 1.0))
    return (s_pos, s_ord, q_cross, q_geom)


def select_guard(points: List[Pt], m_b1: Dict, m_b4: Dict, floor: float = 0.60,
                 cap1: float = 0.35, cap2: float = 0.55) -> Tuple[Pt, str]:
    """B6c_guard selector (methods.select_b6c_guard) with configurable floor and tier-1/2 distortion caps."""
    valid = [p for p in points if p.metrics.get("ok", 0.0) > 0.5]
    dp_b1 = float(m_b1["d_pos"] or 0.0)
    b4_ok = m_b4.get("ok", 0.0) > 0.5 and m_b4.get("d_pos") is not None
    dp_b4 = float(m_b4["d_pos"]) if b4_ok else dp_b1
    gain_b4 = dp_b1 - dp_b4
    r_ord_b1 = float(m_b1["r_order"]) if m_b1["r_order"] is not None else 1.0
    cross_b1 = float(m_b1["q_cross"] or 0.0)

    def passes_stab(m: Dict) -> bool:
        dp = float(m["d_pos"] or 0.0)
        r_ord = float(m["r_order"]) if m["r_order"] is not None else 1.0
        if gain_b4 >= 0.03:
            return (dp <= dp_b1 - floor * gain_b4 + 1e-9) and (r_ord >= 0.85)
        return (dp <= max(0.03, dp_b1) + 1e-9) and (r_ord >= min(0.85, r_ord_b1) - 1e-9)

    def passes_dist(m: Dict, thresh: float) -> bool:
        return (float(m.get("q_area_dist") or 0.0) <= thresh + 1e-9
                and float(m.get("q_ar_dist") or 0.0) <= thresh + 1e-9)

    tier1 = [p for p in valid if passes_stab(p.metrics) and passes_dist(p.metrics, cap1)]
    if tier1:
        return min(tier1, key=lambda p: (
            float(p.metrics["delta_cross"] or 0.0),
            float(p.metrics["q_area_dist"] or 0.0) + max(0.0, float(p.metrics["q_len"] or 1.0) - 1.0),
            float(p.metrics["d_pos"] or 0.0),
            -p.active_count,
        )), "tier1"

    tier2 = [p for p in valid if passes_stab(p.metrics) and passes_dist(p.metrics, cap2)]
    if tier2:
        return min(tier2, key=lambda p: (
            max(0.0, float(p.metrics["delta_cross"] or 0.0)) / max(5.0, float(p.metrics.get("b0_cross") or 0.0))
            + float(p.metrics["q_area_dist"] or 0.0) + 0.5 * float(p.metrics["q_ar_dist"] or 0.0),
            float(p.metrics["delta_cross"] or 0.0),
            float(p.metrics["d_pos"] or 0.0),
        )), "tier2"

    def is_b1_collapse(m: Dict) -> bool:
        return abs(float(m["d_pos"] or 0.0) - dp_b1) < 0.01 and abs(float(m["q_cross"] or 0.0) - cross_b1) <= 1.0

    non_collapse = [
        p for p in valid
        if not is_b1_collapse(p.metrics)
        and (
            (gain_b4 > 0.01 and float(p.metrics["d_pos"] or 0.0) <= dp_b1 - 0.25 * gain_b4 + 1e-9)
            or (gain_b4 <= 0.01 and float(p.metrics["d_pos"] or 0.0) <= 0.75 * dp_b1 + 1e-9)
        )
        and float(p.metrics["q_cross"] or 0.0) <= max(2.0, 2.0 * cross_b1)
    ]
    pool = non_collapse if non_collapse else valid

    def hv_contrib(p: Pt) -> Tuple[float, float]:
        v = hv_vec(p.metrics) or (0.0, 0.0, 0.0, 0.0)
        return (v[0] * v[1] * v[2] * v[3], -float(p.metrics["d_pos"] or 0.0))

    return max(pool, key=hv_contrib), "tier3"
