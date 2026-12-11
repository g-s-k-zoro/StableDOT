#!/usr/bin/env python3
"""Experiment 1: Mechanistic diagnosis of B6c_guard Turn-1 R_order = 0.80 drop on LLM benchmark.

Re-runs Turn 1 locally with Graphviz 14.1.2 on the saved Turn-1 DOT files (zero LLM API calls)
to inspect the Pareto archive, g = D_pos(B1) - D_pos(B4), guard tier, selected candidate origin,
and exact tie-breaker/branch decisions relative to B6c_best.
Exports paper_evidence/tables/T11_llm_turn1_diagnosis.csv.
"""

from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "stabledot-killtest"))
sys.path.insert(0, str(ROOT / "src"))

from dot_io import serialize_dot
from methods import run_sequential_step, select_b6c_guard
from metrics import render_dot
from real_dot_parser import parse_real_dot

GV_141 = "/home/avalopizzaro/.local/gv12/bin/dot"


def _same_metrics(a: Dict, b: Dict) -> bool:
    if a.get("ok", 0.0) < 0.5 or b.get("ok", 0.0) < 0.5:
        return False
    return (
        abs(float(a["d_pos"] or 0.0) - float(b["d_pos"] or 0.0)) < 1e-6
        and abs(float(a["q_cross"] or 0.0) - float(b["q_cross"] or 0.0)) < 1e-6
        and abs(float(a["q_area_dist"] or 0.0) - float(b["q_area_dist"] or 0.0)) < 1e-6
        and abs(float(a["r_order"] if a["r_order"] is not None else 1.0) - float(b["r_order"] if b["r_order"] is not None else 1.0)) < 1e-6
    )


def _identify_origin(out_dot: str, out_met: Dict, outcomes: Dict) -> str:
    exact = [k for k in ("B1", "B4_prefilt", "B4") if out_dot == outcomes[k].dot_src]
    if exact:
        return "+".join(exact)
    tags = [k for k in ("B1", "B4_prefilt", "B4") if _same_metrics(out_met, outcomes[k].metrics)]
    if tags:
        return "+".join(tags)
    return "intermediate"


def main() -> None:
    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    raw_dir = ROOT / "runs" / "llm_raw" / "gemini-3.5-flash-lite"
    eval_res = json.loads((raw_dir / "llm_eval_results.json").read_text(encoding="utf-8"))
    eval_map = {r["scenario_id"]: r for r in eval_res}

    methods_order = ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c", "B6c_guard"]

    scenario_rows: List[Dict] = []
    for idx in range(30):
        sid = f"llm_seq_{idx:02d}"
        sc_raw = json.loads((raw_dir / f"{sid}.json").read_text(encoding="utf-8"))
        g0_dot = sc_raw["seed_dot"]
        g0_raw = parse_real_dot(g0_dot)
        assert g0_raw is not None
        g0_canon = g0_raw.canonicalize()
        s0_canon_dot = serialize_dot(g0_canon, sort_keys=True)
        l0_raw = render_dot(g0_dot)
        l0_canon = render_dot(s0_canon_dot)
        prev_layouts = {m: (l0_raw if m == "B0" else l0_canon) for m in methods_order}

        tr1 = sc_raw["turns"][0]
        cur_dot = tr1["dot_src"]
        cur_g = parse_real_dot(cur_dot)
        assert cur_g is not None
        cur_canon = cur_g.canonicalize()

        outcomes = run_sequential_step(
            gt_canon=g0_canon,
            gt1_raw_dot=cur_dot,
            gt1_canon=cur_canon,
            prev_layouts=prev_layouts,
            fallback_canon_lt=l0_canon,
        )

        # Verify consistency with frozen llm_eval_results.json
        frozen_t1 = eval_map[sid]["turns"][0]["methods"]
        for m in ("B1", "B4", "B4_prefilt", "B6c", "B6c_guard"):
            fm = frozen_t1[m]["step_metrics"]
            om = outcomes[m].metrics
            assert abs(float(fm["d_pos"]) - float(om["d_pos"])) < 1e-6, (sid, m)
            assert abs(float(fm["r_order"] or 1.0) - float(om["r_order"] or 1.0)) < 1e-6, (sid, m)

        m_b1 = outcomes["B1"].metrics
        m_b4 = outcomes["B4"].metrics
        m_pf = outcomes["B4_prefilt"].metrics
        m_best = outcomes["B6c"].metrics
        m_guard = outcomes["B6c_guard"].metrics

        dp_b1 = float(m_b1["d_pos"] or 0.0)
        dp_b4 = float(m_b4["d_pos"] or 0.0)
        g = dp_b1 - dp_b4
        ro_b1 = float(m_b1["r_order"]) if m_b1["r_order"] is not None else 1.0
        ro_best = float(m_best["r_order"]) if m_best["r_order"] is not None else 1.0
        ro_guard = float(m_guard["r_order"]) if m_guard["r_order"] is not None else 1.0

        pareto = outcomes["B6c_guard"].pareto_archive
        _, tier = select_b6c_guard(pareto, m_b1, m_b4)
        assert tier == outcomes["B6c_guard"].notes[0]

        def _passes_stab(m: Dict) -> bool:
            dp = float(m["d_pos"] or 0.0)
            r_ord = float(m["r_order"]) if m["r_order"] is not None else 1.0
            if g >= 0.03:
                return (dp <= dp_b1 - 0.60 * g + 1e-9) and (r_ord >= 0.85)
            return (dp <= max(0.03, dp_b1) + 1e-9) and (r_ord >= min(0.85, ro_b1) - 1e-9)

        def _passes_dist(m: Dict, thresh: float) -> bool:
            return (
                float(m.get("q_area_dist") or 0.0) <= thresh + 1e-9
                and float(m.get("q_ar_dist") or 0.0) <= thresh + 1e-9
            )

        tier1_pts = [p for p in pareto if _passes_stab(p.metrics) and _passes_dist(p.metrics, 0.35)]
        best_in_tier1 = any(_same_metrics(p.metrics, m_best) for p in tier1_pts)
        max_ro_in_arch = max(
            (float(p.metrics["r_order"]) if p.metrics["r_order"] is not None else 1.0)
            for p in pareto
        )

        guard_origin = _identify_origin(outcomes["B6c_guard"].dot_src, m_guard, outcomes)
        best_origin = _identify_origin(outcomes["B6c"].dot_src, m_best, outcomes)

        reason = "equal_r_order"
        if ro_guard < ro_best - 1e-9:
            g_branch = "g<0.03" if g < 0.03 else "g>=0.03"
            if tier == "tier1":
                if not best_in_tier1:
                    if not _passes_stab(m_best):
                        reason = f"{g_branch}|tier1|best_failed_stab_floor"
                    else:
                        reason = f"{g_branch}|tier1|best_failed_dist_cap"
                else:
                    k_g = (
                        float(m_guard["delta_cross"] or 0.0),
                        float(m_guard["q_area_dist"] or 0.0) + max(0.0, float(m_guard["q_len"] or 1.0) - 1.0),
                        float(m_guard["d_pos"] or 0.0),
                    )
                    k_b = (
                        float(m_best["delta_cross"] or 0.0),
                        float(m_best["q_area_dist"] or 0.0) + max(0.0, float(m_best["q_len"] or 1.0) - 1.0),
                        float(m_best["d_pos"] or 0.0),
                    )
                    if k_g[0] < k_b[0] - 1e-9:
                        reason = f"{g_branch}|tier1|lower_delta_cross({k_g[0]:.0f}_vs_{k_b[0]:.0f})"
                    elif abs(k_g[0] - k_b[0]) <= 1e-9 and k_g[1] < k_b[1] - 1e-9:
                        reason = f"{g_branch}|tier1|lower_dist_plus_len({k_g[1]:.4f}_vs_{k_b[1]:.4f})"
                    elif abs(k_g[0] - k_b[0]) <= 1e-9 and abs(k_g[1] - k_b[1]) <= 1e-9 and k_g[2] < k_b[2] - 1e-9:
                        reason = f"{g_branch}|tier1|lower_d_pos({k_g[2]:.4f}_vs_{k_b[2]:.4f})"
                    else:
                        reason = f"{g_branch}|tier1|more_active_constraints"
            else:
                reason = f"{g_branch}|{tier}"

        scenario_rows.append({
            "scenario_id": sid,
            "domain": sc_raw["domain"],
            "g": round(g, 4),
            "g_regime": "lt_0.03" if g < 0.03 else "ge_0.03",
            "guard_tier": tier,
            "guard_pick_origin": guard_origin,
            "best_pick_origin": best_origin,
            "archive_size": len(pareto),
            "max_arch_r_order": round(max_ro_in_arch, 4),
            "b1_d_pos": round(dp_b1, 4),
            "b1_r_order": round(ro_b1, 4),
            "b4_d_pos": round(dp_b4, 4),
            "best_d_pos": round(float(m_best["d_pos"] or 0.0), 4),
            "best_r_order": round(ro_best, 4),
            "best_delta_cross": int(round(float(m_best["delta_cross"] or 0.0))),
            "best_q_area_dist": round(float(m_best["q_area_dist"] or 0.0), 4),
            "guard_d_pos": round(float(m_guard["d_pos"] or 0.0), 4),
            "guard_r_order": round(ro_guard, 4),
            "guard_delta_cross": int(round(float(m_guard["delta_cross"] or 0.0))),
            "guard_q_area_dist": round(float(m_guard["q_area_dist"] or 0.0), 4),
            "guard_lt_best_r_order": int(ro_guard < ro_best - 1e-9),
            "best_in_tier1": int(best_in_tier1),
            "guard_reason": reason,
        })

    out_csv = ROOT / "paper_evidence" / "tables" / "T11_llm_turn1_diagnosis.csv"
    fields = list(scenario_rows[0].keys())
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(scenario_rows)

    print(f"Wrote {out_csv} ({len(scenario_rows)} rows)")
    print("Median guard_r_order:", float(np.median([r["guard_r_order"] for r in scenario_rows])))
    print("Median best_r_order:", float(np.median([r["best_r_order"] for r in scenario_rows])))
    print("Best in tier1 for guard_lt_best cases:", [
        (r["scenario_id"], r["best_in_tier1"], r["guard_reason"])
        for r in scenario_rows if r["guard_lt_best_r_order"]
    ])
    print("Cloud max_arch_r_order:", [
        (r["scenario_id"], r["max_arch_r_order"], r["b1_r_order"], r["best_r_order"], r["guard_r_order"])
        for r in scenario_rows if r["domain"] == "cloud_microservices"
    ])


if __name__ == "__main__":
    main()
