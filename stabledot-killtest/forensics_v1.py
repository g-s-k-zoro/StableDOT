#!/usr/bin/env python3
"""Step 1: Root-cause forensics on v1 problem pairs (pair_102, pair_099, pair_024, pair_054, pair_072)
and verification of the 98.2% vs 34/48 reporting bug + Graphviz version check."""

from __future__ import annotations

import json
import statistics
import subprocess
from pathlib import Path

from dot_io import parse_dot, serialize_dot
from methods import (
    _edit_neighborhood,
    _reachability_and_edges,
    _readability_penalty,
    _score_suspects,
    _stability_score,
    apply_constraints,
    extract_candidate_constraints,
    run_all_methods,
)
from metrics import compute_pair_metrics, render_dot

TARGET_PIDS = ["pair_102", "pair_099", "pair_024", "pair_054", "pair_072"]


def trace_b6a(gt_dot: str, gt1_dot: str):
    gt = parse_dot(gt_dot).canonicalize()
    gt1 = parse_dot(gt1_dot).canonicalize()
    lt = render_dot(serialize_dot(gt, sort_keys=True))
    l_b0 = render_dot(gt1_dot)
    l_b1 = render_dot(serialize_dot(gt1, sort_keys=True))
    m_b1 = compute_pair_metrics(lt, l_b1, l_b0)

    cands = extract_candidate_constraints(lt, gt1)
    all_cids = {c.cid for c in cands}
    s_b4, _ = apply_constraints(gt1, cands, all_cids)
    l_b4 = render_dot(s_b4)
    m_b4 = compute_pair_metrics(lt, l_b4, l_b0)

    n1, n2 = _edit_neighborhood(gt, gt1)
    edge_set_1, _, edges_1 = _reachability_and_edges(gt1)
    n2c_1 = gt1.node_to_cluster()

    print(f"  B1: d_pos={m_b1['d_pos']:.3f}, r_ord={m_b1['r_order']}, cross={m_b1['q_cross']}, area={m_b1['q_area']:.3f}")
    print(f"  B4: d_pos={m_b4['d_pos']:.3f}, r_ord={m_b4['r_order']}, cross={m_b4['q_cross']}, area={m_b4['q_area']:.3f}, |C|={len(cands)}")

    # Check direct rank conflicts (edge u->v or v->u where rank(u,v) in C)
    direct_conflicts = [c for c in cands if c.kind == "rank" and ((c.u, c.v) in edge_set_1 or (c.v, c.u) in edge_set_1)]
    print(f"  Direct rank-edge conflicts in C: {[(c.u, c.v) for c in direct_conflicts]}")

    # Trace B6a steps
    cur_active = set(all_cids)
    cur_layout = l_b4
    cur_metrics = m_b4
    cur_pen = _readability_penalty(cur_metrics)
    calls = 1
    evaluated = {tuple(sorted(cur_active))}
    step = 0
    while calls < 25 and cur_active and cur_pen > 0.02:
        step += 1
        suspects = _score_suspects(cands, cur_active, cur_layout, n1, n2, edge_set_1, edges_1, n2c_1)
        probes = []
        for sc, cid in suspects[:4]:
            probes.append((f"drop_{cid}({cands[cid].kind}:{cands[cid].u}-{cands[cid].v},sc={sc:.1f})", cur_active - {cid}))
        hi = {cid for sc, cid in suspects if sc >= 2.0}
        if hi and 1 < len(hi) < len(cur_active):
            probes.append((f"drop_hi({len(hi)})", cur_active - hi))
        rem_ranks = {c.cid for c in cands if c.cid in cur_active and c.kind == "rank"}
        if rem_ranks and len(rem_ranks) < len(cur_active):
            probes.append((f"drop_all_ranks({len(rem_ranks)})", cur_active - rem_ranks))
        if (25 - calls) >= 2 and len(cur_active) > 1 and cur_pen > 0.15:
            probes.append(("drop_all_empty", set()))

        cur_stab = _stability_score(cur_metrics)
        best = None
        print(f"  Step {step} (cur_pen={cur_pen:.3f}, cur_stab={cur_stab:.3f}, |A|={len(cur_active)}):")
        for lbl, p_set in probes:
            if calls >= 25:
                break
            sig = tuple(sorted(p_set))
            if sig in evaluated:
                continue
            evaluated.add(sig)
            p_dot, _ = apply_constraints(gt1, cands, p_set)
            p_lay = render_dot(p_dot)
            calls += 1
            p_met = compute_pair_metrics(lt, p_lay, l_b0)
            p_pen = _readability_penalty(p_met)
            p_stab = _stability_score(p_met)
            ratio = (cur_pen - p_pen) / max(0.01, cur_stab - p_stab) if p_pen < cur_pen - 1e-4 else -999.0
            print(
                f"    probe {lbl:30s} -> d_pos={p_met['d_pos']:.3f}, cross={p_met['q_cross']}, area={p_met['q_area']:.2f}, pen={p_pen:.3f}, ratio={ratio:.2f}"
            )
            if p_pen < cur_pen - 1e-4 and (best is None or ratio > best[0]):
                best = (ratio, lbl, p_set, p_lay, p_met)
        if best is None:
            print("    -> No improving probe found; stopping.")
            break
        print(f"    => COMMIT {best[1]}")
        _, _, cur_active, cur_layout, cur_metrics = best
        cur_pen = _readability_penalty(cur_metrics)

    # Probe what happens if we keep ONLY rank constraints vs ONLY order constraints vs drop coupled rank+order on conflict nodes
    s_ranks, _ = apply_constraints(gt1, cands, {c.cid for c in cands if c.kind == "rank"})
    m_ranks = compute_pair_metrics(lt, render_dot(s_ranks), l_b0)
    s_ord, _ = apply_constraints(gt1, cands, {c.cid for c in cands if c.kind == "order"})
    m_ord = compute_pair_metrics(lt, render_dot(s_ord), l_b0)
    print(f"  Ranks-only: d_pos={m_ranks['d_pos']:.3f}, cross={m_ranks['q_cross']}, area={m_ranks['q_area']:.2f}")
    print(f"  Order-only: d_pos={m_ord['d_pos']:.3f}, cross={m_ord['q_cross']}, area={m_ord['q_area']:.2f}")

    # On pair_102, check whether releasing ONLY N1(edit) or ONLY rank constraints on single ranks gives an intermediate solution!
    # Check each rank group r individually dropped, or each N1 node released (rank+order coupled)
    print("  Coupled rank-group / node probes:")
    for rg in lt.rank_groups:
        surv = [n for n in rg if n in gt1.nodes]
        if len(surv) < 2:
            continue
        # Drop order+rank for this rank, or just rank for this rank
        rg_set = set(surv)
        drop_rg_all = {c.cid for c in cands if c.u in rg_set and c.v in rg_set}
        keep = all_cids - drop_rg_all
        sd, _ = apply_constraints(gt1, cands, keep)
        md = compute_pair_metrics(lt, render_dot(sd), l_b0)
        if md["q_cross"] < m_b4["q_cross"] or abs(md["q_area"] - 1.0) < abs(m_b4["q_area"] - 1.0) - 0.1:
            print(f"    drop_rank_all {surv}: d_pos={md['d_pos']:.3f}, r_ord={md['r_order']}, cross={md['q_cross']}, area={md['q_area']:.2f}, |A|={len(keep)}")
    # Also try keeping ONLY constraints OUTSIDE N1(edit) or OUTSIDE N2(edit)
    for hop_name, hset in [("N1_edit", n1), ("N2_edit", n2)]:
        keep = {c.cid for c in cands if c.u not in hset and c.v not in hset}
        sd, _ = apply_constraints(gt1, cands, keep)
        md = compute_pair_metrics(lt, render_dot(sd), l_b0)
        print(f"    keep_outside_{hop_name}: d_pos={md['d_pos']:.3f}, r_ord={md['r_order']}, cross={md['q_cross']}, area={md['q_area']:.2f}, |A|={len(keep)}/{len(cands)}")


def main():
    base = Path(__file__).resolve().parent
    manifest = json.loads((base / "benchmarks" / "manifest.json").read_text())
    pmap = {p["pair_id"]: p for p in manifest["pairs"]}

    for pid in TARGET_PIDS:
        p = pmap[pid]
        print(f"\n==================== {pid} ({p['topology']} / {p['edit_class']}) ====================")
        print(f"Edit meta: {p['edit_meta']}")
        gt_dot = Path(p["gt_path"]).read_text()
        gt1_dot = Path(p["gt1_path"]).read_text()
        trace_b6a(gt_dot, gt1_dot)

    # Check the 98.2% vs 34/48 reporting discrepancy
    print("\n==================== 98.2% vs 34/48 Reporting Discrepancy ====================")
    res = json.loads((base / "results" / "per_pair_metrics.json").read_text())
    e24 = [r for r in res if r["edit_class"] != "E1"]
    fracs = [r["methods"]["B6a"]["active_constraints"] / max(1, r["methods"]["B6a"]["candidate_constraints"]) for r in e24]
    act_b6a = [r["methods"]["B6a"]["active_constraints"] for r in e24]
    cand_b4 = [r["methods"]["B4"]["active_constraints"] for r in e24]
    print("E2-E4 B6a active_c median:", statistics.median(act_b6a), "mean:", statistics.mean(act_b6a))
    print("E2-E4 B4 candidate_c median:", statistics.median(cand_b4), "mean:", statistics.mean(cand_b4))
    print("E2-E4 per-pair fraction (active/cand) median:", statistics.median(fracs), "mean:", statistics.mean(fracs))
    print("Exact count of E2-E4 pairs where active == cand (100%):", sum(1 for f in fracs if f > 0.999), "/", len(fracs))
    print("Sample sorted fracs (every 10th):", [round(x, 3) for x in sorted(fracs)[::9]])

    # Check Graphviz versions / apt availability
    print("\n==================== Graphviz Environment Check ====================")
    print("which dot:", subprocess.getoutput("which dot"))
    print("dot -V:", subprocess.getoutput("dot -V"))
    print("apt-cache policy graphviz:")
    print(subprocess.getoutput("apt-cache policy graphviz 2>&1 | head -n 10"))


if __name__ == "__main__":
    main()
