#!/usr/bin/env python3
"""Strict integrity & zero-pollution verifier for paper_evidence/."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Set

STAGE0_ALLOWLIST: Set[str] = {
    "EVIDENCE_MANIFEST.md",
    "env_and_versions.json",
    "algorithm_spec.md",
    "failure_taxonomy.md",
    "datasets/synthetic_summary.json",
    "tables/T1_graphviz_semantics.csv",
    "tables/T2_synthetic_stratified.csv",
    "tables/T3_synthetic_stats_hv.csv",
    "tables/T4_cross_version_gv.csv",
    "figures/fig1_pareto_synthetic.svg",
    "figures/fig2_case_study_pair102.svg",
    "figures/fig3_case_study_pair024.svg",
    "figures/fig4_case_study_pair052.svg",
    "figures/fig5_failure_compound.svg",
}

FINAL_ALLOWLIST: Set[str] = STAGE0_ALLOWLIST | {
    "datasets/github_corpus_manifest.csv",
    "datasets/llm_scenarios_manifest.json",
    "tables/T5_github_stratified.csv",
    "tables/T6_github_stats_hv.csv",
    "tables/T7_llm_multiturn.csv",
    "tables/T8_elk_comparison.csv",
    "tables/T9_runtime_and_ablation.csv",
    "tables/T10_sensitivity.csv",
    "tables/T11_llm_turn1_diagnosis.csv",
    "tables/T12_github_shuffle_control.csv",
    "figures/fig6_github_pareto.svg",
    "figures/fig7_llm_drift_curve.svg",
    "figures/fig8_elk_vs_stabledot.svg",
}


def _check_csv(path: Path, errors: List[str]) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            errors.append(f"{path.name}: missing CSV header")
            return []
        rows = list(reader)
        if not rows:
            errors.append(f"{path.name}: CSV has 0 data rows")
            return []
        for idx, row in enumerate(rows, 1):
            for k, v in row.items():
                if v is None:
                    errors.append(f"{path.name} row {idx} col {k}: None value")
                    continue
                low = v.strip().lower()
                if low in ("nan", "inf", "-inf", "none"):
                    errors.append(f"{path.name} row {idx} col {k}: invalid value '{v}'")
    return rows


def _index_rows(rows: List[Dict[str, str]], keys: List[str]) -> Dict[tuple, Dict[str, str]]:
    out: Dict[tuple, Dict[str, str]] = {}
    for r in rows:
        out[tuple(r[k] for k in keys)] = r
    return out


def _assert_close(
    a_str: str,
    b_str: str,
    label: str,
    errors: List[str],
    tol: float = 1e-4,
) -> None:
    if not a_str or not b_str:
        errors.append(f"Cross-table missing value for {label}: a='{a_str}' b='{b_str}'")
        return
    try:
        a = float(a_str)
        b = float(b_str)
    except ValueError:
        errors.append(f"Cross-table non-numeric value for {label}: a='{a_str}' b='{b_str}'")
        return
    if abs(a - b) > tol:
        errors.append(f"Cross-table mismatch for {label}: {a} vs {b} (diff={abs(a - b):.6g} > {tol})")


def _check_cross_table_consistency(
    loaded_tables: Dict[str, List[Dict[str, str]]],
    errors: List[str],
) -> None:
    # 1. Ambiguous B6c check & archive-row hygiene across all tables
    for tname, rows in loaded_tables.items():
        for idx, r in enumerate(rows, 1):
            m = r.get("method", r.get("comparison_or_metric", ""))
            if m == "B6c":
                errors.append(f"{tname} row {idx}: ambiguous method 'B6c' (must be B6c_best, B6c_guard, or B6c_arch)")
            if m in ("B6a_arch", "B6c_arch"):
                for forbidden_col in ("d_pos_med", "r_order_med", "gv141_d_pos_med", "d_pos_e24_med"):
                    if forbidden_col in r and r[forbidden_col] != "":
                        errors.append(
                            f"{tname} row {idx}: archive row {m} must not populate single-point {forbidden_col}"
                        )

    t2 = _index_rows(loaded_tables.get("tables/T2_synthetic_stratified.csv", []), ["slice", "method"])
    t3 = _index_rows(
        loaded_tables.get("tables/T3_synthetic_stats_hv.csv", []),
        ["gv_version", "scope", "category", "comparison_or_metric"],
    )
    t4 = _index_rows(loaded_tables.get("tables/T4_cross_version_gv.csv", []), ["scope", "method"])
    t5 = _index_rows(loaded_tables.get("tables/T5_github_stratified.csv", []), ["slice", "method"])
    t6 = _index_rows(
        loaded_tables.get("tables/T6_github_stats_hv.csv", []),
        ["scope", "category", "comparison_or_metric"],
    )
    t8 = _index_rows(
        loaded_tables.get("tables/T8_elk_comparison.csv", []),
        ["dataset", "scope", "engine", "method"],
    )
    t9 = _index_rows(loaded_tables.get("tables/T9_runtime_and_ablation.csv", []), ["dataset", "method"])

    # 2. T2 vs T4 (Graphviz 14.1.2 synthetic stratified)
    if t2 and t4:
        for (scope, method), r4 in t4.items():
            r2 = t2.get((scope, method))
            if r2 is None:
                errors.append(f"T2 vs T4: missing ({scope}, {method}) in T2")
                continue
            _assert_close(r2["norm_hv_med"], r4["gv141_hv_med"], f"T2/T4 {scope}.{method}.norm_hv_med", errors)
            if method not in ("B6a_arch", "B6c_arch"):
                for c2, c4 in (
                    ("d_pos_med", "gv141_d_pos_med"),
                    ("r_order_med", "gv141_r_order_med"),
                    ("delta_cross_med", "gv141_dcross_med"),
                    ("q_area_dist_med", "gv141_adist_med"),
                    ("fail_rate", "gv141_fail_rate"),
                ):
                    _assert_close(r2[c2], r4[c4], f"T2/T4 {scope}.{method}.{c2}", errors)

    # 3. T2 & T4 vs T3 (Synthetic HV means/medians on 14.1.2 & 2.43.0)
    if t3 and t2 and t4:
        for m in ("B1", "B4", "B4_prefilt", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch"):
            r3_14 = t3.get(("14.1.2", "E2-E4", "hv_mean", m))
            r2 = t2.get(("E2-E4", m))
            if r3_14 and r2:
                _assert_close(r2["norm_hv_mean"], r3_14["value_or_wtl"], f"T2/T3 E2-E4.{m}.hv_mean", errors)
                _assert_close(r2["norm_hv_med"], r3_14["med_diff"], f"T2/T3 E2-E4.{m}.hv_med", errors)
            else:
                errors.append(f"T2/T3 missing E2-E4 hv_mean row for {m} on 14.1.2")

            r3_243 = t3.get(("2.43.0", "E2-E4", "hv_mean", m))
            r4 = t4.get(("E2-E4", m))
            if r3_243 and r4:
                _assert_close(r4["gv243_hv_med"], r3_243["med_diff"], f"T4/T3 gv243 E2-E4.{m}.hv_med", errors)
            else:
                errors.append(f"T4/T3 missing E2-E4 hv_mean row for {m} on 2.43.0")

    # 4. T5 vs T6 (GitHub E2-E4 HV means/medians)
    if t5 and t6:
        for m in ("B0", "B1", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch"):
            r5 = t5.get(("E2-E4", m))
            r6 = t6.get(("E2-E4", "hv_mean", m))
            if r5 and r6:
                _assert_close(r5["norm_hv_mean"], r6["value_or_wtl"], f"T5/T6 E2-E4.{m}.hv_mean", errors)
                _assert_close(r5["norm_hv_med"], r6["med_diff"], f"T5/T6 E2-E4.{m}.hv_med", errors)
            else:
                errors.append(f"T5/T6 missing E2-E4 hv_mean row for {m}")

    # 5. T2 & T5 vs T8 (Graphviz 14.1.2 rows in T8)
    if t8 and t2 and t5:
        for (dataset, scope, engine, method), r8 in t8.items():
            if engine != "Graphviz_14.1.2":
                continue
            src = t2 if dataset == "synthetic" else t5
            r_src = src.get((scope, method))
            if r_src is None:
                errors.append(f"T8 vs {'T2' if dataset == 'synthetic' else 'T5'}: missing ({scope}, {method})")
                continue
            for c_src, c8 in (
                ("n", "n"),
                ("fail_rate", "fail_rate"),
                ("d_pos_med", "d_pos_med"),
                ("d_pos_iqr", "d_pos_iqr"),
                ("r_order_med", "r_order_med"),
                ("delta_cross_med", "delta_cross_vs_own_stateless_med"),
                ("q_area_dist_med", "q_area_dist_med"),
                ("norm_hv_med", "norm_hv_med"),
                ("norm_hv_mean", "norm_hv_mean"),
            ):
                _assert_close(r_src[c_src], r8[c8], f"T8/{dataset} {scope}.{method}.{c_src}", errors)

    # 6. T2, T5 & T8 vs T9 (Runtime & ablation quality consistency)
    if t9:
        t9_scope_map = {
            "synthetic": (t2, "E2-E4"),
            "github": (t5, "E2-E4"),
            "github_small_E2-E4": (t5, "small_E2-E4"),
            "github_medium_E2-E4": (t5, "medium_E2-E4"),
            "github_large_E2-E4": (t5, "large_E2-E4"),
        }
        for (ds, method), r9 in t9.items():
            if ds in t9_scope_map and not method.startswith("ELK_"):
                src_tbl, sl = t9_scope_map[ds]
                r_src = src_tbl.get((sl, method))
                if r_src is None:
                    errors.append(f"T9 cross-check: missing ({sl}, {method}) in source table for {ds}")
                    continue
                _assert_close(r9["n"], r_src["n"], f"T9 {ds}.{method}.n", errors)
                # T2/T5 dot_calls_med counts the B4 seed render for B6a (call 1); T9 search_calls does not.
                seed_offset = 1.0 if method in ("B6a", "B6a_arch") else 0.0
                try:
                    expected_calls = float(r_src["dot_calls_med"]) - seed_offset
                    _assert_close(r9["search_calls_med"], f"{expected_calls}", f"T9 {ds}.{method}.search_calls_med", errors)
                except ValueError:
                    errors.append(f"T9 {ds}.{method}: non-numeric dot_calls_med in source table")
                # deployed cost can only add renders, never remove them
                if float(r9["deployed_calls_med"]) + 1e-9 < float(r9["search_calls_med"]):
                    errors.append(f"T9 {ds}.{method}: deployed_calls_med < search_calls_med")
                _assert_close(r9["norm_hv_e24_mean"], r_src["norm_hv_mean"], f"T9 {ds}.{method}.norm_hv_e24_mean", errors)
                if method not in ("B6a_arch", "B6c_arch"):
                    for c9, c_src in (
                        ("d_pos_e24_med", "d_pos_med"),
                        ("r_order_e24_med", "r_order_med"),
                        ("delta_cross_e24_med", "delta_cross_med"),
                        ("q_area_dist_e24_med", "q_area_dist_med"),
                    ):
                        _assert_close(r9[c9], r_src[c_src], f"T9 {ds}.{method}.{c9}", errors)
            elif ds in ("synthetic", "github") and method.startswith("ELK_") and t8:
                r8 = t8.get((ds, "E2-E4", "elkjs 0.12.2", method))
                if r8 is None:
                    errors.append(f"T9 vs T8: missing ({ds}, E2-E4, elkjs 0.12.2, {method})")
                    continue
                for c9, c8 in (
                    ("n", "n"),
                    ("d_pos_e24_med", "d_pos_med"),
                    ("r_order_e24_med", "r_order_med"),
                    ("delta_cross_e24_med", "delta_cross_vs_own_stateless_med"),
                    ("q_area_dist_e24_med", "q_area_dist_med"),
                    ("norm_hv_e24_mean", "norm_hv_mean"),
                ):
                    _assert_close(r9[c9], r8[c8], f"T9/T8 {ds}.{method}.{c9}", errors)


def _frac_count(s: str) -> str:
    """'18/47 (38.3%)' -> '18'."""
    return s.split("/")[0].strip()


def _check_revision_tables(loaded_tables: Dict[str, List[Dict[str, str]]], errors: List[str]) -> None:
    """T3/T6 cutoff + nested rows and T10 defaults must agree with the legacy rows and with T2."""
    t2 = _index_rows(loaded_tables.get("tables/T2_synthetic_stratified.csv", []), ["slice", "method"])
    t3_rows = loaded_tables.get("tables/T3_synthetic_stats_hv.csv", [])
    t6_rows = loaded_tables.get("tables/T6_github_stats_hv.csv", [])

    def legacy_vs_cutoff(rows: List[Dict[str, str]], keys: List[str], tag: str) -> None:
        idx = {tuple(r[k] for k in keys): r for r in rows}
        for method in ("b4_prefilt", "b6a", "b6c_best", "b6c_guard", "b6c_arch"):
            legacy_name = "b4_prefilt_inter_win" if method == "b4_prefilt" else f"{method}_inter_win"
            for r in rows:
                if r["comparison_or_metric"] != legacy_name:
                    continue
                key = tuple(r[k] for k in keys[:-1]) + (f"{method}@0.60",)
                # swap category for the cutoff rows
                cand = [x for x in rows if x["comparison_or_metric"] == f"{method}@0.60"
                        and all(x[k] == r[k] for k in keys[:-1] if k not in ("category",))]
                if not cand:
                    errors.append(f"{tag}: missing cutoff row {method}@0.60")
                    continue
                if _frac_count(cand[0]["value_or_wtl"]) != _frac_count(r["value_or_wtl"]):
                    errors.append(f"{tag}: {method}@0.60 ({cand[0]['value_or_wtl']}) != legacy {legacy_name} ({r['value_or_wtl']})")

    if t3_rows:
        legacy_vs_cutoff(t3_rows, ["gv_version", "scope", "category", "comparison_or_metric"], "T3")
        for r in t3_rows:
            if r["comparison_or_metric"].endswith("_negative_diffs") and _frac_count(r["value_or_wtl"]) != "0":
                errors.append(f"T3 nested archive has negative HV differences: {r['value_or_wtl']}")
            if "B6c_arch_vs_Static3" in r["comparison_or_metric"] and r["category"].startswith("wilcoxon"):
                errors.append("T3 still reports a Wilcoxon test for the nested B6c_arch vs Static3 comparison")
    if t6_rows:
        legacy_vs_cutoff(t6_rows, ["scope", "category", "comparison_or_metric"], "T6")
        for r in t6_rows:
            if r["comparison_or_metric"].endswith("_negative_diffs") and _frac_count(r["value_or_wtl"]) != "0":
                errors.append(f"T6 nested archive has negative HV differences: {r['value_or_wtl']}")
            if "B6c_arch_vs_Static3" in r["comparison_or_metric"] and r["category"].startswith("wilcoxon"):
                errors.append("T6 still reports a Wilcoxon test for the nested B6c_arch vs Static3 comparison")

    t10 = loaded_tables.get("tables/T10_sensitivity.csv", [])
    if t10 and t2:
        for r in t10:
            if r["sweep"] == "hv_drift_map" and r["setting"] == "D_cap=0.35 (default)" and r["method"] in (
                "B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch",
            ):
                src = t2.get(("E2-E4", r["method"]))
                if src is None:
                    errors.append(f"T10 vs T2: missing E2-E4 {r['method']}")
                    continue
                _assert_close(r["mean_hv"], src["norm_hv_mean"], f"T10/T2 default D_cap {r['method']}.mean_hv", errors)
        by = {(r["sweep"], r["setting"], r["method"]): r for r in t10}
        ref = by.get(("reference", "stored", "B6c_guard"))
        for key in (("guard_floor", "0.60g (default)", "B6c_guard"), ("guard_dist_cap", "0.35 (default)", "B6c_guard")):
            row = by.get(key)
            if ref is None or row is None:
                errors.append(f"T10: missing default/reference guard row {key}")
                continue
            for col in ("mean_hv", "collapse_hard", "inter_win_050", "inter_win_060", "inter_win_070", "median_q_area_dist"):
                _assert_close(row[col], ref[col], f"T10 default {key[0]}.{col} vs stored guard", errors)
        t3_guard = {r["comparison_or_metric"]: r["value_or_wtl"] for r in t3_rows if r["gv_version"] == "14.1.2"}
        if ref is not None and t3_guard:
            if "b6c_guard_collapse_to_B1" in t3_guard:
                _assert_close(ref["collapse_hard"], _frac_count(t3_guard["b6c_guard_collapse_to_B1"]), "T10/T3 guard collapse", errors)
            if "b6c_guard_inter_win" in t3_guard:
                _assert_close(ref["inter_win_060"], _frac_count(t3_guard["b6c_guard_inter_win"]), "T10/T3 guard inter_win", errors)

        # Expanded T10 cross-checks: GitHub, LLM, and synthetic search ablation
        t5 = _index_rows(loaded_tables.get("tables/T5_github_stratified.csv", []), ["slice", "method"])
        t7 = _index_rows(loaded_tables.get("tables/T7_llm_multiturn.csv", []), ["turn_scope", "method"])
        if t5 and t6_rows:
            t6_idx = _index_rows(t6_rows, ["scope", "category", "comparison_or_metric"])
            for r in t10:
                if r["sweep"] == "github_hv_drift_map" and r["setting"] == "D_cap=0.35 (default)":
                    if r["group"] == "single":
                        src = t5.get(("E2-E4", r["method"]))
                        if src:
                            _assert_close(r["mean_hv"], src["norm_hv_mean"], f"T10/T5 GH D_cap {r['method']}.mean_hv", errors)
                    else:
                        k_t6 = "Static3_{B0,B4,PF}" if r["method"] == "Static3" else r["method"]
                        src6 = t6_idx.get(("E2-E4", "hv_mean", k_t6))
                        if src6:
                            _assert_close(r["mean_hv"], src6["value_or_wtl"], f"T10/T6 GH D_cap {r['method']}.mean_hv", errors)
            for key in (("github_guard_floor", "0.60g (default)", "B6c_guard"), ("github_guard_dist_cap", "0.35 (default)", "B6c_guard")):
                row = by.get(key)
                src5 = t5.get(("E2-E4", "B6c_guard"))
                src6_hc = t6_idx.get(("HardConflicts", "hv_mean", "B6c_guard"))
                src6_col = t6_idx.get(("HardConflicts", "anti_collapse", "b6c_guard_collapse_to_B0"))
                src6_win = t6_idx.get(("HardConflicts", "anti_collapse", "b6c_guard_inter_win"))
                if row and src5 and src6_hc and src6_col and src6_win:
                    _assert_close(row["mean_hv"], src5["norm_hv_mean"], f"T10/T5 {key[0]}.mean_hv", errors)
                    _assert_close(row["mean_hv_hard"], src6_hc["value_or_wtl"], f"T10/T6 {key[0]}.mean_hv_hard", errors)
                    _assert_close(row["collapse_hard"], _frac_count(src6_col["value_or_wtl"]), f"T10/T6 {key[0]}.collapse", errors)
                    _assert_close(row["inter_win_060"], _frac_count(src6_win["value_or_wtl"]), f"T10/T6 {key[0]}.win60", errors)
                else:
                    errors.append(f"T10: missing GitHub default guard row {key}")

        if t7:
            for r in t10:
                if r["sweep"] == "llm_hv_drift_map" and r["setting"] == "D_cap=0.35 (default)":
                    src7 = t7.get(("ALL_TURNS", r["method"]))
                    if src7:
                        _assert_close(r["mean_hv"], src7["cum_norm_hv_mean"], f"T10/T7 LLM D_cap {r['method']}.mean_hv", errors)

        if t2 and t3_rows:
            t3_idx = _index_rows(t3_rows, ["gv_version", "scope", "category", "comparison_or_metric"])
            for m in ("B6c_best", "B6c_guard", "B6c_arch"):
                row = by.get(("synth_search_ablation", "default", m))
                src2 = t2.get(("E2-E4", m))
                src3_hc = t3_idx.get(("14.1.2", "HardConflicts", "hv_mean", m))
                if row and src2 and src3_hc:
                    _assert_close(row["mean_hv"], src2["norm_hv_mean"], f"T10/T2 ablation default {m}.mean_hv", errors)
                    _assert_close(row["mean_hv_hard"], src3_hc["value_or_wtl"], f"T10/T3 ablation default {m}.mean_hv_hard", errors)
                    _assert_close(row["dot_calls_med"], src2["dot_calls_med"], f"T10/T2 ablation default {m}.dot_calls_med", errors)
                else:
                    errors.append(f"T10: missing synth_search_ablation default row for {m}")

    # T11 cross-checks against T7 Turn 1
    t11 = loaded_tables.get("tables/T11_llm_turn1_diagnosis.csv", [])
    if t11:
        if len(t11) != 30:
            errors.append(f"T11: expected 30 Turn-1 scenarios, found {len(t11)}")
        t7 = _index_rows(loaded_tables.get("tables/T7_llm_multiturn.csv", []), ["turn_scope", "method"])
        if t7:
            import statistics
            g_ro = statistics.median(float(r["guard_r_order"]) for r in t11)
            b_ro = statistics.median(float(r["best_r_order"]) for r in t11)
            g_dp = statistics.median(float(r["guard_d_pos"]) for r in t11)
            _assert_close(f"{g_ro}", t7[("T1", "B6c_guard")]["step_r_order_med"], "T11/T7 T1 guard step_r_order_med", errors)
            _assert_close(f"{b_ro}", t7[("T1", "B6c_best")]["step_r_order_med"], "T11/T7 T1 best step_r_order_med", errors)
            _assert_close(f"{g_dp}", t7[("T1", "B6c_guard")]["step_d_pos_med"], "T11/T7 T1 guard step_d_pos_med", errors)

    # T12 hygiene & internal consistency
    t12 = loaded_tables.get("tables/T12_github_shuffle_control.csv", [])
    if t12:
        t12_idx = _index_rows(t12, ["section", "scope", "method_or_comparison"])
        b0s = t12_idx.get(("stratified", "E2-E4", "B0_shuf"))
        if not b0s or b0s["n"] != "123" or float(b0s["fail_rate"]) != 0.0:
            errors.append("T12: B0_shuf must have n=123 and fail_rate=0.0")
        for r in t12:
            if r["section"] == "nested_gain" and r["method_or_comparison"].endswith("_negative_diffs"):
                if _frac_count(r["value_or_wtl"]) != "0":
                    errors.append(f"T12 nested archive has negative HV differences: {r['value_or_wtl']}")
        for mk in ("b4_prefilt", "b6a", "b6c_best", "b6c_guard", "b6c_arch"):
            r_leg = t12_idx.get(("anti_collapse", "HardConflicts", "b4_prefilt_inter_win" if mk == "b4_prefilt" else f"{mk}_inter_win"))
            r_cut = t12_idx.get(("inter_win_cutoff", "HardConflicts", f"{mk}@0.60"))
            if not r_leg or not r_cut or _frac_count(r_leg["value_or_wtl"]) != _frac_count(r_cut["value_or_wtl"]):
                errors.append(f"T12: mismatch between legacy inter_win and @0.60 for {mk}")


def _check_json_no_nan(obj, path_str: str, errors: List[str]) -> None:
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        errors.append(f"{path_str}: NaN/Inf float detected")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _check_json_no_nan(v, f"{path_str}.{k}", errors)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _check_json_no_nan(v, f"{path_str}[{i}]", errors)


def verify_bundle(ev_dir: Path, stage: str) -> int:
    errors: List[str] = []
    warnings: List[str] = []
    if not ev_dir.exists():
        print(f"FAIL: {ev_dir} does not exist")
        return 1

    allow = STAGE0_ALLOWLIST if stage == "0" else FINAL_ALLOWLIST
    present: Set[str] = set()
    for p in ev_dir.rglob("*"):
        if p.is_file():
            rel = p.relative_to(ev_dir).as_posix()
            present.add(rel)
            if rel not in allow:
                errors.append(f"DISALLOWED EXTRA FILE in paper_evidence/: {rel}")

    if stage == "0":
        missing = sorted(STAGE0_ALLOWLIST - present)
        for m in missing:
            errors.append(f"MISSING Stage 0 file: {m}")
    else:
        req_no_llm = FINAL_ALLOWLIST - {
            "tables/T7_llm_multiturn.csv",
            "datasets/llm_scenarios_manifest.json",
            "figures/fig7_llm_drift_curve.svg",
        }
        for m in sorted(req_no_llm - present):
            errors.append(f"MISSING required final file: {m}")
        for m in sorted((FINAL_ALLOWLIST - req_no_llm) - present):
            warnings.append(f"Optional/Blocked Step 2 file absent: {m}")

    # Validate CSVs & JSONs
    loaded_tables: Dict[str, List[Dict[str, str]]] = {}
    for rel in sorted(present):
        fp = ev_dir / rel
        if rel.endswith(".csv"):
            rows = _check_csv(fp, errors)
            loaded_tables[rel] = rows
        elif rel.endswith(".json"):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                _check_json_no_nan(data, rel, errors)
            except Exception as exc:
                errors.append(f"{rel}: JSON parse error: {exc}")

    # Check sample counts consistency in T2 & T5 if present
    for tname in ("tables/T2_synthetic_stratified.csv", "tables/T5_github_stratified.csv"):
        if tname in loaded_tables:
            by_slice: Dict[str, Set[str]] = {}
            for r in loaded_tables[tname]:
                by_slice.setdefault(r["slice"], set()).add(r["n"])
            for sl, nset in by_slice.items():
                if len(nset) != 1:
                    errors.append(f"{tname}: mismatched sample counts in slice {sl}: {nset}")

    _check_cross_table_consistency(loaded_tables, errors)
    _check_revision_tables(loaded_tables, errors)

    # Cross-check SHA256s in EVIDENCE_MANIFEST.md
    manifest_p = ev_dir / "EVIDENCE_MANIFEST.md"
    if manifest_p.exists():
        mtext = manifest_p.read_text(encoding="utf-8")
        sha_matches = re.findall(r"^\|\s*`([^`]+)`\s*\|.*\|\s*`([0-9a-f]{64})`\s*\|", mtext, flags=re.MULTILINE)
        listed_files = set()
        for rel, expected_sha in sha_matches:
            listed_files.add(rel)
            fp = ev_dir / rel
            if not fp.exists():
                errors.append(f"EVIDENCE_MANIFEST.md lists missing file: {rel}")
            else:
                actual_sha = hashlib.sha256(fp.read_bytes()).hexdigest()
                if actual_sha != expected_sha:
                    errors.append(f"SHA256 mismatch for {rel}: manifest={expected_sha[:12]} actual={actual_sha[:12]}")
        for rel in sorted(present - {"EVIDENCE_MANIFEST.md"}):
            if rel not in listed_files:
                errors.append(f"File present in paper_evidence/ but missing from EVIDENCE_MANIFEST.md: {rel}")

    # Cross-check key numbers between T3 and failure_taxonomy.md
    if "tables/T3_synthetic_stats_hv.csv" in loaded_tables and (ev_dir / "failure_taxonomy.md").exists():
        ft_text = (ev_dir / "failure_taxonomy.md").read_text(encoding="utf-8")
        t3_141 = {
            r["comparison_or_metric"]: r["value_or_wtl"]
            for r in loaded_tables["tables/T3_synthetic_stats_hv.csv"]
            if r["gv_version"] == "14.1.2"
        }
        hc_cnt = t3_141.get("hard_conflict_count", "")
        if hc_cnt and hc_cnt.split("/")[0] not in ft_text:
            errors.append(f"failure_taxonomy.md does not match T3 hard_conflict_count={hc_cnt}")
        guard_win = t3_141.get("b6c_guard_inter_win", "")
        if guard_win and guard_win.split()[0] not in ft_text:
            errors.append(f"failure_taxonomy.md does not match T3 b6c_guard_inter_win={guard_win}")

    print(f"=== verify_evidence_bundle.py --stage {stage} ===")
    print(f"Files verified: {len(present)}")
    for w in warnings:
        print(f"  WARN: {w}")
    if errors:
        for e in errors:
            print(f"  ERROR: {e}")
        print("FAILED!")
        return 1
    print("PASSED (zero extra files, zero NaNs, SHA256s & cross-checks verified).")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["0", "final"], required=True)
    parser.add_argument("--evidence-dir", default=str(Path(__file__).resolve().parent.parent / "paper_evidence"))
    args = parser.parse_args()
    sys.exit(verify_bundle(Path(args.evidence_dir), args.stage))


if __name__ == "__main__":
    main()
