#!/usr/bin/env python3
"""Baseline (B0-B4) and Adaptive Constraint Selection (B6a, B6b) methods for black-box Graphviz dot."""

from __future__ import annotations

import math
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from dot_io import DotEdge, DotGraph, inject_constraints_raw_dot, parse_dot, serialize_dot
from metrics import LayoutResult, compute_pair_metrics, normalized_pareto_vec, per_node_aligned_disp, render_dot


@dataclass(frozen=True)
class CandidateConstraint:
    cid: int
    kind: str  # "rank" or "order"
    u: str
    v: str
    cluster: Optional[str]  # cluster name if both u, v belong to same cluster, else None


@dataclass
class ArchivePoint:
    dot_src: str
    layout: LayoutResult
    metrics: Dict[str, Optional[float]]
    active_cids: Tuple[int, ...]
    active_count: int


@dataclass
class MethodOutcome:
    method: str
    dot_src: str
    layout: LayoutResult
    metrics: Dict[str, Optional[float]]
    dot_calls: int
    active_constraints: int
    candidate_constraints: int
    metrics_vs_raw: Optional[Dict[str, Optional[float]]] = None
    pareto_archive: List[ArchivePoint] = field(default_factory=list)
    budget_snapshots: Dict[str, Dict] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)


def extract_candidate_constraints(lt: LayoutResult, g1: DotGraph) -> List[CandidateConstraint]:
    """Extract atomic adjacent rank and order constraints from L_t over surviving nodes in G_{t+1}."""
    surviving = set(lt.nodes.keys()) & set(g1.nodes.keys())
    n2c = g1.node_to_cluster()
    rec_nodes = g1.record_nodes() | {
        n for n, s in lt.node_shapes.items() if str(s).lower() in ("record", "mrecord")
    }
    candidates: List[CandidateConstraint] = []
    cid = 0
    for rg in lt.rank_groups:
        surv_rg = [n for n in rg if n in surviving]
        if len(surv_rg) < 2:
            continue
        for i in range(len(surv_rg) - 1):
            u, v = surv_rg[i], surv_rg[i + 1]
            cu, cv = n2c.get(u), n2c.get(v)
            shared_c = cu if (cu is not None and cu == cv) else None
            candidates.append(CandidateConstraint(cid=cid, kind="rank", u=u, v=v, cluster=shared_c))
            cid += 1
            # Respect cluster boundaries AND exclude shape=record/Mrecord flat edges (Probe P5)
            if cu == cv and u not in rec_nodes and v not in rec_nodes:
                candidates.append(CandidateConstraint(cid=cid, kind="order", u=u, v=v, cluster=shared_c))
                cid += 1
    return candidates


def apply_constraints(
    g1_canon: DotGraph,
    candidates: List[CandidateConstraint],
    active_cids: Set[int],
    base_raw_dot: Optional[str] = None,
) -> Tuple[str, bool]:
    """Inject active rank and order constraints into G_{t+1} (canonical or developer raw DOT)."""
    if base_raw_dot is not None:
        n2c = g1_canon.node_to_cluster()
        existing_clusters = {c.name for c in g1_canon.clusters}
        rank_adj: Dict[str, Set[str]] = {}
        for c in candidates:
            if c.cid in active_cids and c.kind == "rank":
                rank_adj.setdefault(c.u, set()).add(c.v)
                rank_adj.setdefault(c.v, set()).add(c.u)
        visited: Set[str] = set()
        rank_components: List[List[str]] = []
        for start in sorted(rank_adj.keys()):
            if start in visited:
                continue
            comp: List[str] = []
            q = deque([start])
            visited.add(start)
            while q:
                cur = q.popleft()
                comp.append(cur)
                for nb in sorted(rank_adj[cur]):
                    if nb not in visited:
                        visited.add(nb)
                        q.append(nb)
            if len(comp) >= 2:
                rank_components.append(sorted(comp))

        needs_newrank = False
        root_ranks: List[List[str]] = []
        cluster_ranks: Dict[str, List[List[str]]] = {}
        for comp in rank_components:
            clusters_involved = {n2c.get(n) for n in comp}
            if len(clusters_involved) == 1:
                cname = next(iter(clusters_involved))
                if cname is not None and cname in existing_clusters:
                    cluster_ranks.setdefault(cname, []).append(comp)
                else:
                    root_ranks.append(comp)
                    if existing_clusters:
                        needs_newrank = True
            else:
                root_ranks.append(comp)
                if existing_clusters:
                    needs_newrank = True

        root_edges: List[Tuple[str, str]] = []
        cluster_edges: Dict[str, List[Tuple[str, str]]] = {}
        for c in candidates:
            if c.cid in active_cids and c.kind == "order":
                if c.cluster is not None and c.cluster in existing_clusters:
                    cluster_edges.setdefault(c.cluster, []).append((c.u, c.v))
                else:
                    root_edges.append((c.u, c.v))

        out_dot = inject_constraints_raw_dot(
            base_raw_dot,
            root_ranks=root_ranks,
            root_edges=root_edges,
            cluster_ranks=cluster_ranks,
            cluster_edges=cluster_edges,
            needs_newrank=needs_newrank,
        )
        return out_dot, needs_newrank
    g = g1_canon.clone()
    n2c = g.node_to_cluster()

    # Build connected components of active "rank" constraints
    rank_adj: Dict[str, Set[str]] = {}
    for c in candidates:
        if c.cid in active_cids and c.kind == "rank":
            rank_adj.setdefault(c.u, set()).add(c.v)
            rank_adj.setdefault(c.v, set()).add(c.u)

    visited: Set[str] = set()
    rank_components: List[List[str]] = []
    for start in sorted(rank_adj.keys()):
        if start in visited:
            continue
        comp: List[str] = []
        q = deque([start])
        visited.add(start)
        while q:
            cur = q.popleft()
            comp.append(cur)
            for nb in sorted(rank_adj[cur]):
                if nb not in visited:
                    visited.add(nb)
                    q.append(nb)
        if len(comp) >= 2:
            rank_components.append(sorted(comp))

    needs_newrank = False
    cluster_map = {cl.name: cl for cl in g.clusters}
    for comp in rank_components:
        clusters_involved = {n2c.get(n) for n in comp}
        if len(clusters_involved) == 1:
            cname = next(iter(clusters_involved))
            if cname is not None and cname in cluster_map:
                cluster_map[cname].rank_groups.append(comp)
            else:
                g.rank_groups.append(comp)
                if g.clusters:
                    needs_newrank = True
        else:
            g.rank_groups.append(comp)
            if g.clusters:
                needs_newrank = True

    if needs_newrank:
        g.graph_attrs["newrank"] = "true"

    # Inject active "order" constraints as invisible minlen=0 edges
    for c in candidates:
        if c.cid in active_cids and c.kind == "order":
            edge = DotEdge(
                src=c.u,
                dst=c.v,
                attrs={"style": "invis", "minlen": "0", "stabledot_invis": "true"},
            )
            if c.cluster is not None and c.cluster in cluster_map:
                cluster_map[c.cluster].edges.append(edge)
            else:
                g.edges.append(edge)

    return serialize_dot(g, sort_keys=True), needs_newrank


def _pareto_obj(m: Dict[str, Optional[float]]) -> Tuple[float, float, float, float]:
    """4D maximization objective vector: (1 - D_pos, R_order, -delta_cross, -Q_area)."""
    d_pos = float(m["d_pos"]) if m["d_pos"] is not None else 1e6
    r_ord = float(m["r_order"]) if m["r_order"] is not None else 1.0
    d_cross = float(m["delta_cross"]) if m["delta_cross"] is not None else 1e6
    q_area = float(m["q_area"]) if m["q_area"] is not None else 1e6
    return (1.0 - d_pos, r_ord, -d_cross, -q_area)


def _dominates(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> bool:
    return all(x >= y - 1e-12 for x, y in zip(a, b)) and any(x > y + 1e-12 for x, y in zip(a, b))


def filter_pareto_archive(points: List[ArchivePoint]) -> List[ArchivePoint]:
    valid = [p for p in points if p.layout.ok]
    if not valid:
        return []
    objs = [_pareto_obj(p.metrics) for p in valid]
    kept: List[ArchivePoint] = []
    seen_sigs: Set[Tuple[float, float, float, float]] = set()
    for i, p in enumerate(valid):
        oi = objs[i]
        dominated = False
        for j, oj in enumerate(objs):
            if i != j and _dominates(oj, oi):
                dominated = True
                break
        if not dominated:
            sig = tuple(round(x, 6) for x in oi)
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                kept.append(p)
    return kept


def _readability_penalty(m: Dict[str, Optional[float]]) -> float:
    if m.get("ok", 0.0) < 0.5:
        return 1e6
    rel_c = max(0.0, float(m["rel_delta_cross"] or 0.0))
    rel_l = max(0.0, float(m["rel_delta_len"] or 0.0))
    area_ex = max(0.0, float(m["q_area"] or 1.0) - 1.0)
    return rel_c + 0.5 * rel_l + 0.5 * area_ex


def _stability_score(m: Dict[str, Optional[float]]) -> float:
    if m.get("ok", 0.0) < 0.5:
        return 0.0
    d_pos = min(1.0, float(m["d_pos"] or 0.0))
    r_rank = float(m["r_rank"] or 0.0)
    r_ord = float(m["r_order"]) if m["r_order"] is not None else 1.0
    return 0.5 * (1.0 - d_pos) + 0.25 * r_rank + 0.25 * r_ord


def _edit_neighborhood(gt: DotGraph, gt1: DotGraph) -> Tuple[Set[str], Set[str]]:
    """Compute 1-hop and 2-hop neighborhoods of edited nodes/edges in G_t U G_{t+1}."""
    nodes_t = set(gt.nodes.keys())
    nodes_1 = set(gt1.nodes.keys())
    changed: Set[str] = (nodes_t ^ nodes_1)

    edges_t = {(e.src, e.dst) for e in gt.all_visible_edges()}
    edges_1 = {(e.src, e.dst) for e in gt1.all_visible_edges()}
    for u, v in (edges_t ^ edges_1):
        changed.add(u)
        changed.add(v)

    c_t = gt.node_to_cluster()
    c_1 = gt1.node_to_cluster()
    for n in (nodes_t & nodes_1):
        if c_t.get(n) != c_1.get(n):
            changed.add(n)

    adj: Dict[str, Set[str]] = {}
    for u, v in (edges_t | edges_1):
        adj.setdefault(u, set()).add(v)
        adj.setdefault(v, set()).add(u)

    n1 = set(changed)
    for n in changed:
        n1.update(adj.get(n, ()))
    n2 = set(n1)
    for n in n1:
        n2.update(adj.get(n, ()))
    return n1, n2


def _reachability_and_edges(g1: DotGraph) -> Tuple[Set[Tuple[str, str]], Dict[str, int], List[Tuple[str, str]]]:
    edges = [(e.src, e.dst) for e in g1.all_visible_edges()]
    edge_set = set(edges)
    deg: Dict[str, int] = {n: 0 for n in g1.nodes}
    for u, v in edges:
        deg[u] = deg.get(u, 0) + 1
        deg[v] = deg.get(v, 0) + 1
    return edge_set, deg, edges


def run_all_methods(
    gt_dot: str,
    gt1_dot: str,
    gt_graph: Optional[DotGraph] = None,
    gt1_graph: Optional[DotGraph] = None,
    run_b6b: bool = True,
    preserve_raw_order: bool = False,
) -> Dict[str, MethodOutcome]:
    """Run B0..B6c_guard (on canonical B1 base or raw B0 declaration-order base)."""
    gt = gt_graph if gt_graph is not None else parse_dot(gt_dot)
    gt1 = gt1_graph if gt1_graph is not None else parse_dot(gt1_dot)
    gt_canon = gt.canonicalize()
    gt1_canon = gt1.canonicalize()
    gt_canon_dot = serialize_dot(gt_canon, sort_keys=True)
    gt1_canon_dot = serialize_dot(gt1_canon, sort_keys=True)

    lt_raw = render_dot(gt_dot)
    lt_canon = render_dot(gt_canon_dot)

    # B0: Raw dot on G_{t+1} (evaluated vs raw G_t)
    l_b0 = render_dot(gt1_dot)
    m_b0_raw = compute_pair_metrics(lt_raw, l_b0, l_b0)
    outcomes: Dict[str, MethodOutcome] = {}
    outcomes["B0"] = MethodOutcome(
        method="B0",
        dot_src=gt1_dot,
        layout=l_b0,
        metrics=m_b0_raw,
        metrics_vs_raw=m_b0_raw,
        dot_calls=1,
        active_constraints=0,
        candidate_constraints=0,
    )

    # B1: Canonical DOT (standalone baseline)
    l_b1 = render_dot(gt1_canon_dot)
    m_b1_canon = compute_pair_metrics(lt_canon, l_b1, l_b0)
    m_b1_raw = compute_pair_metrics(lt_raw, l_b1, l_b0)
    outcomes["B1"] = MethodOutcome(
        method="B1",
        dot_src=gt1_canon_dot,
        layout=l_b1,
        metrics=m_b1_canon,
        metrics_vs_raw=m_b1_raw,
        dot_calls=1,
        active_constraints=0,
        candidate_constraints=0,
    )

    # Select regime base: developer raw B0-base (GitHub commits) vs canonical B1-base (Synthetic/LLM)
    if preserve_raw_order:
        lt_base = lt_raw
        base_raw_dot: Optional[str] = gt1_dot
        anchor_dot = gt1_dot
        anchor_lay = l_b0
        anchor_met = m_b0_raw
    else:
        lt_base = lt_canon
        base_raw_dot = None
        anchor_dot = gt1_canon_dot
        anchor_lay = l_b1
        anchor_met = m_b1_canon

    # Candidate constraint set C extracted from L_t base over surviving nodes in G_{t+1}
    candidates = extract_candidate_constraints(lt_base, gt1_canon)
    n_cand = len(candidates)
    order_cids = {c.cid for c in candidates if c.kind == "order"}
    rank_cids = {c.cid for c in candidates if c.kind == "rank"}
    all_cids = {c.cid for c in candidates}

    # B2: Static Ordering Only
    s_b2, _ = apply_constraints(gt1_canon, candidates, order_cids, base_raw_dot=base_raw_dot)
    l_b2 = render_dot(s_b2)
    m_b2 = compute_pair_metrics(lt_base, l_b2, l_b0)
    outcomes["B2"] = MethodOutcome(
        method="B2",
        dot_src=s_b2,
        layout=l_b2,
        metrics=m_b2,
        dot_calls=1,
        active_constraints=len(order_cids),
        candidate_constraints=n_cand,
    )

    # B3: Static Ranks Only
    s_b3, used_newrank_b3 = apply_constraints(gt1_canon, candidates, rank_cids, base_raw_dot=base_raw_dot)
    l_b3 = render_dot(s_b3)
    m_b3 = compute_pair_metrics(lt_base, l_b3, l_b0)
    notes_b3 = []
    if used_newrank_b3:
        notes_b3.append("used_newrank_for_clusters")
    if not l_b3.ok:
        notes_b3.append(f"render_failed:{l_b3.error}")
    outcomes["B3"] = MethodOutcome(
        method="B3",
        dot_src=s_b3,
        layout=l_b3,
        metrics=m_b3,
        dot_calls=1,
        active_constraints=len(rank_cids),
        candidate_constraints=n_cand,
        notes=notes_b3,
    )

    # B4: Static Combined (order + rank)
    s_b4, used_newrank_b4 = apply_constraints(gt1_canon, candidates, all_cids, base_raw_dot=base_raw_dot)
    l_b4 = render_dot(s_b4)
    m_b4 = compute_pair_metrics(lt_base, l_b4, l_b0)
    notes_b4 = []
    if used_newrank_b4:
        notes_b4.append("used_newrank_for_clusters")
    if not l_b4.ok:
        notes_b4.append(f"render_failed:{l_b4.error}")
    outcomes["B4"] = MethodOutcome(
        method="B4",
        dot_src=s_b4,
        layout=l_b4,
        metrics=m_b4,
        dot_calls=1,
        active_constraints=len(all_cids),
        candidate_constraints=n_cand,
        notes=notes_b4,
    )

    # Precompute structural signals for adaptive algorithms
    n1_edit, n2_edit = _edit_neighborhood(gt_canon, gt1_canon)
    edge_set_1, deg_1, edges_1 = _reachability_and_edges(gt1_canon)
    n2c_1 = gt1_canon.node_to_cluster()

    # B6a: Adaptive Backward Relaxation (budget <= 25 dot calls)
    outcomes["B6a"] = _run_b6a_backward(
        lt_canon=lt_base,
        gt1_canon=gt1_canon,
        l_b0=l_b0,
        s_b4=s_b4,
        l_b4=l_b4,
        m_b4=m_b4,
        candidates=candidates,
        n1_edit=n1_edit,
        n2_edit=n2_edit,
        edge_set_1=edge_set_1,
        edges_1=edges_1,
        n2c_1=n2c_1,
        max_calls=25,
        base_raw_dot=base_raw_dot,
    )

    # B6b: Adaptive Forward Budgeted Selection (Tests H5 / Gate 2b)
    if run_b6b:
        outcomes["B6b"] = _run_b6b_forward(
            lt_canon=lt_base,
            gt1_canon=gt1_canon,
            l_b0=l_b0,
            l_b1=anchor_lay,
            m_b1=anchor_met,
            s_b1=anchor_dot,
            candidates=candidates,
            edge_set_1=edge_set_1,
            deg_1=deg_1,
            max_calls=25,
        )

    # B4_prefilt: 1-call Zero-Search Structural Conflict Pre-Filtering
    base_cfg, prefilt_cfg = _build_prefilt_config(lt_base, gt_canon, gt1_canon)
    s_pf, pf_cnt, _ = serialize_config(gt1_canon, prefilt_cfg, base_raw_dot=base_raw_dot)
    l_pf = render_dot(s_pf)
    m_pf = compute_pair_metrics(lt_base, l_pf, l_b0)
    outcomes["B4_prefilt"] = MethodOutcome(
        method="B4_prefilt",
        dot_src=s_pf,
        layout=l_pf,
        metrics=m_pf,
        dot_calls=1,
        active_constraints=pf_cnt,
        candidate_constraints=base_cfg.total_constraints(),
    )

    # B6c: Coupled Conflict-Unit Black-Box Relaxation (max 20 dot calls, starting from B4_prefilt)
    b6c_best_out, b6c_guard_out = _run_b6c_coupled(
        lt_canon=lt_base,
        gt1_canon=gt1_canon,
        l_b0=l_b0,
        s_b1=anchor_dot,
        l_b1=anchor_lay,
        m_b1=anchor_met,
        s_b4=s_b4,
        l_b4=l_b4,
        m_b4=m_b4,
        base_cfg=base_cfg,
        prefilt_cfg=prefilt_cfg,
        s_pf=s_pf,
        l_pf=l_pf,
        m_pf=m_pf,
        pf_cnt=pf_cnt,
        n1_edit=n1_edit,
        max_calls=20,
        base_raw_dot=base_raw_dot,
    )
    outcomes["B6c"] = b6c_best_out
    outcomes["B6c_guard"] = b6c_guard_out

    return outcomes


def _score_suspects(
    candidates: List[CandidateConstraint],
    active: Set[int],
    layout: LayoutResult,
    n1_edit: Set[str],
    n2_edit: Set[str],
    edge_set_1: Set[Tuple[str, str]],
    edges_1: List[Tuple[str, str]],
    n2c_1: Dict[str, Optional[str]],
) -> List[Tuple[float, int]]:
    """Rank active constraints by likelihood of causing crossings/bloat/rank conflicts."""
    crossing_nodes = layout.crossing_nodes if layout.ok else set()
    stretched_nodes: Set[str] = set()
    if layout.ok:
        for u, v in edges_1:
            ru = layout.ranks.get(u, 0)
            rv = layout.ranks.get(v, 0)
            if rv < ru or (rv - ru) >= 2:
                stretched_nodes.add(u)
                stretched_nodes.add(v)

    scored: List[Tuple[float, int]] = []
    for c in candidates:
        if c.cid not in active:
            continue
        sc = 0.0
        if c.u in crossing_nodes or c.v in crossing_nodes:
            sc += 3.0
        if c.kind == "rank" and ((c.u, c.v) in edge_set_1 or (c.v, c.u) in edge_set_1):
            sc += 2.8
        if c.u in stretched_nodes or c.v in stretched_nodes:
            sc += 1.5
        if c.u in n1_edit or c.v in n1_edit:
            sc += 2.0
        elif c.u in n2_edit or c.v in n2_edit:
            sc += 1.0
        if c.kind == "rank" and n2c_1.get(c.u) != n2c_1.get(c.v):
            sc += 1.2
        if c.kind == "order":
            sc += 0.2
        scored.append((sc, c.cid))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return scored


def _run_b6a_backward(
    lt_canon: LayoutResult,
    gt1_canon: DotGraph,
    l_b0: LayoutResult,
    s_b4: str,
    l_b4: LayoutResult,
    m_b4: Dict[str, Optional[float]],
    candidates: List[CandidateConstraint],
    n1_edit: Set[str],
    n2_edit: Set[str],
    edge_set_1: Set[Tuple[str, str]],
    edges_1: List[Tuple[str, str]],
    n2c_1: Dict[str, Optional[str]],
    max_calls: int = 25,
    base_raw_dot: Optional[str] = None,
) -> MethodOutcome:
    all_cids = {c.cid for c in candidates}
    cur_active = set(all_cids)
    cur_dot = s_b4
    cur_layout = l_b4
    cur_metrics = m_b4
    calls = 1  # Initial B4 render

    archive: List[ArchivePoint] = []
    if l_b4.ok:
        archive.append(
            ArchivePoint(
                dot_src=s_b4,
                layout=l_b4,
                metrics=m_b4,
                active_cids=tuple(sorted(cur_active)),
                active_count=len(cur_active),
            )
        )

    evaluated_sets: Set[Tuple[int, ...]] = {tuple(sorted(cur_active))}
    cur_pen = _readability_penalty(cur_metrics)

    # If B4 failed or has noticeable readability penalty, run targeted relaxation loop
    while calls < max_calls and cur_active and cur_pen > 0.02:
        ranked_suspects = _score_suspects(
            candidates, cur_active, cur_layout, n1_edit, n2_edit, edge_set_1, edges_1, n2c_1
        )
        if not ranked_suspects:
            break

        probe_sets: List[Set[int]] = []
        # 1) Top individual suspects (up to 4)
        for _, cid in ranked_suspects[:4]:
            probe_sets.append(cur_active - {cid})

        # 2) On first two steps, also probe batch relaxation of high-suspect group (>= 2.0) or N1(edit)
        high_suspects = {cid for sc, cid in ranked_suspects if sc >= 2.0}
        if high_suspects and len(high_suspects) > 1 and len(high_suspects) < len(cur_active):
            probe_sets.append(cur_active - high_suspects)

        # 3) Probe dropping all remaining rank constraints or empty set if penalty is still high
        rem_ranks = {c.cid for c in candidates if c.cid in cur_active and c.kind == "rank"}
        if rem_ranks and len(rem_ranks) < len(cur_active):
            probe_sets.append(cur_active - rem_ranks)
        if (max_calls - calls) >= 2 and len(cur_active) > 1 and cur_pen > 0.15:
            probe_sets.append(set())

        best_next: Optional[Tuple[float, Set[int], str, LayoutResult, Dict[str, Optional[float]]]] = None
        cur_stab = _stability_score(cur_metrics)

        for p_set in probe_sets:
            if calls >= max_calls:
                break
            sig = tuple(sorted(p_set))
            if sig in evaluated_sets:
                continue
            evaluated_sets.add(sig)

            p_dot, _ = apply_constraints(gt1_canon, candidates, p_set, base_raw_dot=base_raw_dot)
            p_layout = render_dot(p_dot)
            calls += 1
            p_metrics = compute_pair_metrics(lt_canon, p_layout, l_b0)
            if p_layout.ok:
                archive.append(
                    ArchivePoint(
                        dot_src=p_dot,
                        layout=p_layout,
                        metrics=p_metrics,
                        active_cids=sig,
                        active_count=len(p_set),
                    )
                )

            p_pen = _readability_penalty(p_metrics)
            if p_pen < cur_pen - 1e-4:
                p_stab = _stability_score(p_metrics)
                stab_loss = max(0.01, cur_stab - p_stab)
                ratio = (cur_pen - p_pen) / stab_loss
                if best_next is None or ratio > best_next[0]:
                    best_next = (ratio, p_set, p_dot, p_layout, p_metrics)

        if best_next is None:
            break
        _, cur_active, cur_dot, cur_layout, cur_metrics = best_next
        cur_pen = _readability_penalty(cur_metrics)

    pareto = filter_pareto_archive(archive)
    # Pick balanced knee point from Pareto archive for single-point evaluation
    chosen: Optional[ArchivePoint] = None
    if pareto:
        # Minimize combined cost: D_pos + 0.5*(1 - R_order) + 0.75*readability_penalty
        def _knee_cost(pt: ArchivePoint) -> Tuple[float, int]:
            m = pt.metrics
            dp = float(m["d_pos"] or 0.0)
            ro = float(m["r_order"]) if m["r_order"] is not None else 1.0
            pen = _readability_penalty(m)
            return (dp + 0.5 * (1.0 - ro) + 0.75 * pen, pt.active_count)

        chosen = min(pareto, key=_knee_cost)
    elif cur_layout.ok:
        chosen = ArchivePoint(cur_dot, cur_layout, cur_metrics, tuple(sorted(cur_active)), len(cur_active))

    if chosen is not None:
        return MethodOutcome(
            method="B6a",
            dot_src=chosen.dot_src,
            layout=chosen.layout,
            metrics=chosen.metrics,
            dot_calls=calls,
            active_constraints=chosen.active_count,
            candidate_constraints=len(candidates),
            pareto_archive=pareto,
        )
    return MethodOutcome(
        method="B6a",
        dot_src=cur_dot,
        layout=cur_layout,
        metrics=cur_metrics,
        dot_calls=calls,
        active_constraints=len(cur_active),
        candidate_constraints=len(candidates),
        pareto_archive=pareto,
    )


def _run_b6b_forward(
    lt_canon: LayoutResult,
    gt1_canon: DotGraph,
    l_b0: LayoutResult,
    l_b1: LayoutResult,
    m_b1: Dict[str, Optional[float]],
    s_b1: str,
    candidates: List[CandidateConstraint],
    edge_set_1: Set[Tuple[str, str]],
    deg_1: Dict[str, int],
    max_calls: int = 25,
) -> MethodOutcome:
    """Greedy forward budgeted constraint selection from B1 up to 50% budget, with spike rejection."""
    m_total = len(candidates)
    disp_b1 = per_node_aligned_disp(lt_canon, l_b1)

    # Score candidate constraints on high-displacement, high-degree, flipped/shifted nodes
    scored: List[Tuple[float, CandidateConstraint]] = []
    for c in candidates:
        du = disp_b1.get(c.u, 0.0)
        dv = disp_b1.get(c.v, 0.0)
        deg_sum = deg_1.get(c.u, 0) + deg_1.get(c.v, 0)
        bonus = 0.0
        if l_b1.ok and c.u in l_b1.nodes and c.v in l_b1.nodes:
            ru, rv = l_b1.ranks.get(c.u, 0), l_b1.ranks.get(c.v, 0)
            if c.kind == "order" and l_b1.nodes[c.u].x > l_b1.nodes[c.v].x:
                bonus += 0.35
            if c.kind == "rank" and ru != rv:
                bonus += 0.25
        # Avoid guaranteed rank conflicts
        conflict_pen = 0.0
        if c.kind == "rank" and ((c.u, c.v) in edge_set_1 or (c.v, c.u) in edge_set_1):
            conflict_pen = 2.0
        priority = (du + dv) + 0.04 * deg_sum + bonus - conflict_pen
        scored.append((priority, c))

    scored.sort(key=lambda x: (-x[0], x[1].cid))
    ordered_cands = [c for _, c in scored]

    budgets = {
        "10%": max(1, round(0.10 * m_total)) if m_total > 0 else 0,
        "25%": max(1, round(0.25 * m_total)) if m_total > 0 else 0,
        "50%": max(1, round(0.50 * m_total)) if m_total > 0 else 0,
    }

    snapshots: Dict[str, Dict] = {
        "0%": {"metrics": m_b1, "active": 0, "dot_src": s_b1, "layout": l_b1},
    }

    active: Set[int] = set()
    cur_dot = s_b1
    cur_layout = l_b1
    cur_metrics = m_b1
    calls = 0  # Starts from B1 (already computed)

    def _passes_spike_guard(m_cand: Dict[str, Optional[float]]) -> bool:
        if m_cand.get("ok", 0.0) < 0.5:
            return False
        rel_c = float(m_cand["rel_delta_cross"] or 0.0)
        d_c = float(m_cand["delta_cross"] or 0.0)
        q_a = float(m_cand["q_area"] or 1.0)
        # Reject if crossings spike (> +25% and >= +2 crossings) or area bloats > +25%
        if rel_c > 0.25 and d_c >= 2.0:
            return False
        if q_a > 1.25:
            return False
        return True

    max_budget = budgets["50%"]
    if m_total > 0 and max_budget > 0:
        # Step through ordered candidates in small batches, stopping at checkpoints
        step_size = max(1, math.ceil(max_budget / 12))
        idx = 0
        checkpoints = sorted(set(budgets.values()))
        while idx < len(ordered_cands) and len(active) < max_budget and calls < max_calls:
            # Don't overshoot next checkpoint
            next_cp = min((cp for cp in checkpoints if cp > len(active)), default=max_budget)
            take = min(step_size, next_cp - len(active), len(ordered_cands) - idx)
            batch = [ordered_cands[idx + k].cid for k in range(take)]
            idx += take

            trial = active | set(batch)
            t_dot, _ = apply_constraints(gt1_canon, candidates, trial)
            t_layout = render_dot(t_dot)
            calls += 1
            t_metrics = compute_pair_metrics(lt_canon, t_layout, l_b0)

            if _passes_spike_guard(t_metrics):
                active = trial
                cur_dot = t_dot
                cur_layout = t_layout
                cur_metrics = t_metrics
            elif len(batch) > 1 and calls < max_calls:
                # Try individual items in the rejected batch if budget permits
                for cid in batch:
                    if len(active) >= max_budget or calls >= max_calls:
                        break
                    t1 = active | {cid}
                    t1_dot, _ = apply_constraints(gt1_canon, candidates, t1)
                    t1_layout = render_dot(t1_dot)
                    calls += 1
                    t1_metrics = compute_pair_metrics(lt_canon, t1_layout, l_b0)
                    if _passes_spike_guard(t1_metrics):
                        active = t1
                        cur_dot = t1_dot
                        cur_layout = t1_layout
                        cur_metrics = t1_metrics

            for label, b_cnt in budgets.items():
                if label not in snapshots and len(active) >= b_cnt:
                    snapshots[label] = {
                        "metrics": cur_metrics,
                        "active": len(active),
                        "dot_src": cur_dot,
                        "layout": cur_layout,
                    }

    # Fill any unreached checkpoints with current state
    for label in ["10%", "25%", "50%"]:
        if label not in snapshots:
            snapshots[label] = {
                "metrics": cur_metrics,
                "active": len(active),
                "dot_src": cur_dot,
                "layout": cur_layout,
            }

    # Default B6b outcome reported at 25% budget (tests H5: <= 25% constraints!)
    snap_25 = snapshots["25%"]
    return MethodOutcome(
        method="B6b",
        dot_src=snap_25["dot_src"],
        layout=snap_25["layout"],
        metrics=snap_25["metrics"],
        dot_calls=calls,
        active_constraints=snap_25["active"],
        candidate_constraints=m_total,
        budget_snapshots=snapshots,
    )


# ---------------------------------------------------------------------------
# Stateful Coupled Constraint Config, B4_prefilt, and B6c (v2 Anti-Collapse)
# ---------------------------------------------------------------------------

@dataclass
class ConstraintConfig:
    """Stateful per-rank rank-lock membership and order-chain membership (supports node release + stitching)."""
    rank_nodes: List[List[str]]  # ordered surviving nodes per historical rank r
    rank_active: List[Set[str]]  # nodes pinned to {rank=same} for rank r
    order_active: List[Set[str]]  # nodes included in horizontal minlen=0 chain for rank r
    node_to_rank: Dict[str, int]
    node_to_cluster: Dict[str, Optional[str]]

    def clone(self) -> "ConstraintConfig":
        return ConstraintConfig(
            rank_nodes=self.rank_nodes,
            rank_active=[set(s) for s in self.rank_active],
            order_active=[set(s) for s in self.order_active],
            node_to_rank=self.node_to_rank,
            node_to_cluster=self.node_to_cluster,
        )

    def signature(self) -> Tuple[Tuple[Tuple[str, ...], Tuple[str, ...]], ...]:
        return tuple(
            (tuple(sorted(self.rank_active[r])), tuple(sorted(self.order_active[r])))
            for r in range(len(self.rank_nodes))
        )

    def total_constraints(self) -> int:
        cnt = 0
        for r, rg in enumerate(self.rank_nodes):
            ra = [n for n in rg if n in self.rank_active[r]]
            if len(ra) >= 2:
                cnt += len(ra) - 1
            # Count intra-cluster order edges
            by_cl: Dict[Optional[str], int] = {}
            for n in rg:
                if n in self.order_active[r]:
                    cl = self.node_to_cluster.get(n)
                    by_cl[cl] = by_cl.get(cl, 0) + 1
            for c_cnt in by_cl.values():
                if c_cnt >= 2:
                    cnt += c_cnt - 1
        return cnt

    def release_node(self, v: str) -> None:
        r = self.node_to_rank.get(v)
        if r is not None:
            self.rank_active[r].discard(v)
            self.order_active[r].discard(v)

    def release_rank_lock(self, r: int) -> None:
        if 0 <= r < len(self.rank_active):
            self.rank_active[r].clear()

    def release_order_chain(self, r: int) -> None:
        if 0 <= r < len(self.order_active):
            self.order_active[r].clear()


def serialize_config(
    g1_canon: DotGraph, cfg: ConstraintConfig, base_raw_dot: Optional[str] = None
) -> Tuple[str, int, bool]:
    """Emit DOT with rank_active {rank=same} groups and stitched intra-cluster order_active minlen=0 chains."""
    if base_raw_dot is not None:
        existing_clusters = {c.name for c in g1_canon.clusters}
        needs_newrank = False
        active_count = 0
        root_ranks: List[List[str]] = []
        cluster_ranks: Dict[str, List[List[str]]] = {}
        root_edges: List[Tuple[str, str]] = []
        cluster_edges: Dict[str, List[Tuple[str, str]]] = {}

        for r, rg in enumerate(cfg.rank_nodes):
            ra = [n for n in rg if n in cfg.rank_active[r]]
            if len(ra) >= 2:
                active_count += len(ra) - 1
                clusters_involved = {cfg.node_to_cluster.get(n) for n in ra}
                if len(clusters_involved) == 1:
                    cname = next(iter(clusters_involved))
                    if cname is not None and cname in existing_clusters:
                        cluster_ranks.setdefault(cname, []).append(sorted(ra))
                    else:
                        root_ranks.append(sorted(ra))
                        if existing_clusters:
                            needs_newrank = True
                else:
                    root_ranks.append(sorted(ra))
                    if existing_clusters:
                        needs_newrank = True

            last_in_cluster: Dict[Optional[str], str] = {}
            for n in rg:
                if n not in cfg.order_active[r]:
                    continue
                cl = cfg.node_to_cluster.get(n)
                if cl in last_in_cluster:
                    u = last_in_cluster[cl]
                    if cl is not None and cl in existing_clusters:
                        cluster_edges.setdefault(cl, []).append((u, n))
                    else:
                        root_edges.append((u, n))
                    active_count += 1
                last_in_cluster[cl] = n

        out_dot = inject_constraints_raw_dot(
            base_raw_dot,
            root_ranks=root_ranks,
            root_edges=root_edges,
            cluster_ranks=cluster_ranks,
            cluster_edges=cluster_edges,
            needs_newrank=needs_newrank,
        )
        return out_dot, active_count, needs_newrank

    g = g1_canon.clone()
    cluster_map = {cl.name: cl for cl in g.clusters}
    needs_newrank = False
    active_count = 0

    for r, rg in enumerate(cfg.rank_nodes):
        ra = [n for n in rg if n in cfg.rank_active[r]]
        if len(ra) >= 2:
            active_count += len(ra) - 1
            clusters_involved = {cfg.node_to_cluster.get(n) for n in ra}
            if len(clusters_involved) == 1:
                cname = next(iter(clusters_involved))
                if cname is not None and cname in cluster_map:
                    cluster_map[cname].rank_groups.append(sorted(ra))
                else:
                    g.rank_groups.append(sorted(ra))
                    if g.clusters:
                        needs_newrank = True
            else:
                g.rank_groups.append(sorted(ra))
                if g.clusters:
                    needs_newrank = True

        # Stitch horizontal order edges within each cluster boundary
        last_in_cluster: Dict[Optional[str], str] = {}
        for n in rg:
            if n not in cfg.order_active[r]:
                continue
            cl = cfg.node_to_cluster.get(n)
            if cl in last_in_cluster:
                u = last_in_cluster[cl]
                edge = DotEdge(
                    src=u,
                    dst=n,
                    attrs={"style": "invis", "minlen": "0", "stabledot_invis": "true"},
                )
                if cl is not None and cl in cluster_map:
                    cluster_map[cl].edges.append(edge)
                else:
                    g.edges.append(edge)
                active_count += 1
            last_in_cluster[cl] = n

    if needs_newrank:
        g.graph_attrs["newrank"] = "true"
    return serialize_dot(g, sort_keys=True), active_count, needs_newrank


def _dfs_dag_longest_ranks(g: DotGraph) -> Tuple[Dict[str, int], Set[Tuple[str, str]]]:
    """Deterministically break cycles via DFS (dot-style) and compute topological longest-path ranks."""
    nodes = sorted(g.nodes.keys())
    adj: Dict[str, List[str]] = {n: [] for n in nodes}
    indeg: Dict[str, int] = {n: 0 for n in nodes}
    for e in g.all_visible_edges():
        if e.src != e.dst and e.src in adj and e.dst in adj:
            adj[e.src].append(e.dst)
            indeg[e.dst] += 1
    for n in nodes:
        adj[n].sort()

    # DFS starting from zero-indegree sources first, then remaining nodes
    state: Dict[str, int] = {n: 0 for n in nodes}  # 0=unvisited, 1=visiting, 2=done
    back_edges: Set[Tuple[str, str]] = set()
    dag_adj: Dict[str, List[str]] = {n: [] for n in nodes}

    roots = [n for n in nodes if indeg[n] == 0] + [n for n in nodes if indeg[n] > 0]
    for start in roots:
        if state[start] != 0:
            continue
        stack: List[Tuple[str, int]] = [(start, 0)]
        state[start] = 1
        while stack:
            u, idx = stack[-1]
            if idx < len(adj[u]):
                stack[-1] = (u, idx + 1)
                v = adj[u][idx]
                if state[v] == 0:
                    state[v] = 1
                    dag_adj[u].append(v)
                    stack.append((v, 0))
                elif state[v] == 1:
                    back_edges.add((u, v))
                else:
                    dag_adj[u].append(v)
            else:
                state[u] = 2
                stack.pop()

    # Longest-path topological ranks on dag_adj
    dag_indeg = {n: 0 for n in nodes}
    for u in nodes:
        for v in dag_adj[u]:
            dag_indeg[v] += 1
    q = deque(sorted(n for n in nodes if dag_indeg[n] == 0))
    rank = {n: 0 for n in nodes}
    while q:
        u = q.popleft()
        for v in dag_adj[u]:
            if rank[u] + 1 > rank[v]:
                rank[v] = rank[u] + 1
            dag_indeg[v] -= 1
            if dag_indeg[v] == 0:
                q.append(v)
    return rank, back_edges


def _build_prefilt_config(
    lt_canon: LayoutResult,
    gt_canon: DotGraph,
    gt1_canon: DotGraph,
) -> Tuple[ConstraintConfig, ConstraintConfig]:
    """Build full ConstraintConfig (B4) and zero-search pre-filtered ConstraintConfig (B4_prefilt)."""
    surviving = set(lt_canon.nodes.keys()) & set(gt1_canon.nodes.keys())
    n2c_t = gt_canon.node_to_cluster()
    n2c_1 = gt1_canon.node_to_cluster()
    rec_nodes = gt1_canon.record_nodes() | {
        n for n, s in lt_canon.node_shapes.items() if str(s).lower() in ("record", "mrecord")
    }

    rank_nodes: List[List[str]] = []
    node_to_rank: Dict[str, int] = {}
    for rg in lt_canon.rank_groups:
        surv = [n for n in rg if n in surviving]
        if len(surv) >= 2:
            r_idx = len(rank_nodes)
            rank_nodes.append(surv)
            for n in surv:
                node_to_rank[n] = r_idx

    full_cfg = ConstraintConfig(
        rank_nodes=rank_nodes,
        rank_active=[set(rg) for rg in rank_nodes],
        order_active=[{n for n in rg if n not in rec_nodes} for rg in rank_nodes],
        node_to_rank=node_to_rank,
        node_to_cluster=n2c_1,
    )

    prefilt = full_cfg.clone()
    edges_t = {(e.src, e.dst) for e in gt_canon.all_visible_edges()}
    edges_1 = {(e.src, e.dst) for e in gt1_canon.all_visible_edges()}
    changed_edges = edges_t ^ edges_1

    gt_dag_ranks, _ = _dfs_dag_longest_ranks(gt_canon)
    gt1_dag_ranks, gt1_back = _dfs_dag_longest_ranks(gt1_canon)
    back_nodes = {u for u, _ in gt1_back} | {v for _, v in gt1_back}
    moved_cluster = {n for n in surviving if n2c_t.get(n) != n2c_1.get(n)}

    for r_idx, rg in enumerate(rank_nodes):
        rg_set = set(rg)
        pred_ranks = [gt1_dag_ranks.get(n, 0) for n in rg]
        mode_r = Counter(pred_ranks).most_common(1)[0][0]
        hist_ranks = [gt_dag_ranks.get(n, 0) for n in rg]
        mode_hist = Counter(hist_ranks).most_common(1)[0][0]

        to_drop_rank: Set[str] = set()
        # 1) Direct intra-rank directed edges in G_{t+1} (especially newly added/reversed edges)
        for u in rg:
            for v in rg:
                if u != v and (u, v) in edges_1:
                    if (u, v) in changed_edges or gt1_dag_ranks.get(u, 0) != gt1_dag_ranks.get(v, 0):
                        to_drop_rank.add(u)
                        to_drop_rank.add(v)
                    else:
                        # Any directed edge between same-rank nodes conflicts with rank=same
                        to_drop_rank.add(v)

        # 2) Predicted topological rank shift or cluster move or newly introduced cycle endpoint
        for n in rg:
            if n in moved_cluster:
                to_drop_rank.add(n)
            elif gt1_dag_ranks.get(n, 0) != mode_r and (
                gt_dag_ranks.get(n, 0) == mode_hist or abs(gt1_dag_ranks.get(n, 0) - mode_r) >= 1
            ):
                to_drop_rank.add(n)
            elif n in back_nodes and any((n == e[0] or n == e[1]) for e in changed_edges):
                to_drop_rank.add(n)

        for n in to_drop_rank:
            prefilt.rank_active[r_idx].discard(n)
            prefilt.order_active[r_idx].discard(n)

        # Also drop cluster-moved nodes from order_active
        for n in moved_cluster:
            prefilt.order_active[r_idx].discard(n)

    return full_cfg, prefilt


def _norm_scores(m: Dict[str, Optional[float]]) -> Tuple[float, float, float, float]:
    """Return (S_stab, R_read, q_cross, q_geom) all in [0, 1]."""
    vec = normalized_pareto_vec(m)
    if vec is None:
        return (0.0, 0.0, 0.0, 0.0)
    s_pos, s_ord, q_cross, q_geom = vec
    s_stab = 0.65 * s_pos + 0.35 * s_ord
    r_read = 0.55 * q_cross + 0.45 * q_geom
    return (s_stab, r_read, q_cross, q_geom)


def _balanced_utility(m: Dict[str, Optional[float]]) -> float:
    """Anti-collapse balanced normalized utility in [0, 1.2]."""
    if m.get("ok", 0.0) < 0.5:
        return -1.0
    s_stab, r_read, _, _ = _norm_scores(m)
    return 0.50 * s_stab + 0.50 * r_read + 0.20 * min(s_stab, r_read)


def _filter_norm_pareto(points: List[ArchivePoint]) -> List[ArchivePoint]:
    valid = [p for p in points if p.layout.ok]
    if not valid:
        return []
    vecs = [normalized_pareto_vec(p.metrics) for p in valid]
    kept: List[ArchivePoint] = []
    seen: Set[Tuple[float, ...]] = set()
    for i, p in enumerate(valid):
        vi = vecs[i]
        if vi is None:
            continue
        dom = False
        for j, vj in enumerate(vecs):
            if i != j and vj is not None:
                if all(x >= y - 1e-12 for x, y in zip(vj, vi)) and any(x > y + 1e-12 for x, y in zip(vj, vi)):
                    dom = True
                    break
        if not dom:
            sig = tuple(round(x, 6) for x in vi)
            if sig not in seen:
                seen.add(sig)
                kept.append(p)
    return kept


def _tarjan_cycle_nodes(g: DotGraph) -> Set[str]:
    """Return all nodes belonging to any directed cycle (SCC size >= 2 or self-loop) in g."""
    nodes = sorted(g.nodes.keys())
    adj: Dict[str, List[str]] = {n: [] for n in nodes}
    cyc: Set[str] = set()
    for e in g.all_visible_edges():
        if e.src == e.dst:
            cyc.add(e.src)
        elif e.src in adj and e.dst in adj:
            adj[e.src].append(e.dst)
    index_counter = 0
    indices: Dict[str, int] = {}
    lowlink: Dict[str, int] = {}
    stack: List[str] = []
    on_stack: Set[str] = set()

    def strongconnect(v: str) -> None:
        nonlocal index_counter
        indices[v] = index_counter
        lowlink[v] = index_counter
        index_counter += 1
        stack.append(v)
        on_stack.add(v)
        for w in adj[v]:
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            comp = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) >= 2:
                cyc.update(comp)

    for n in nodes:
        if n not in indices:
            strongconnect(n)
    return cyc


def select_b6c_guard(
    pareto: List[ArchivePoint],
    m_b1: Dict[str, Optional[float]],
    m_b4: Dict[str, Optional[float]],
) -> Tuple[ArchivePoint, str]:
    """3-tier lexicographic guardrailed operating-point selector over B6c Pareto archive."""
    valid = [p for p in pareto if p.layout.ok]
    dp_b1 = float(m_b1["d_pos"] or 0.0)
    b4_ok = m_b4.get("ok", 0.0) > 0.5 and m_b4.get("d_pos") is not None
    dp_b4 = float(m_b4["d_pos"]) if b4_ok else dp_b1
    gain_b4 = dp_b1 - dp_b4
    r_ord_b1 = float(m_b1["r_order"]) if m_b1["r_order"] is not None else 1.0
    cross_b1 = float(m_b1["q_cross"] or 0.0)

    def _passes_stab(m: Dict[str, Optional[float]]) -> bool:
        dp = float(m["d_pos"] or 0.0)
        r_ord = float(m["r_order"]) if m["r_order"] is not None else 1.0
        if gain_b4 >= 0.03:
            return (dp <= dp_b1 - 0.60 * gain_b4 + 1e-9) and (r_ord >= 0.85)
        return (dp <= max(0.03, dp_b1) + 1e-9) and (r_ord >= min(0.85, r_ord_b1) - 1e-9)

    def _passes_dist(m: Dict[str, Optional[float]], thresh: float) -> bool:
        return (
            float(m.get("q_area_dist") or 0.0) <= thresh + 1e-9
            and float(m.get("q_ar_dist") or 0.0) <= thresh + 1e-9
        )

    # Tier 1: Stability Floor + Distortion Guardrail (<= 0.35)
    tier1 = [p for p in valid if _passes_stab(p.metrics) and _passes_dist(p.metrics, 0.35)]
    if tier1:
        chosen = min(
            tier1,
            key=lambda p: (
                float(p.metrics["delta_cross"] or 0.0),
                float(p.metrics["q_area_dist"] or 0.0) + max(0.0, float(p.metrics["q_len"] or 1.0) - 1.0),
                float(p.metrics["d_pos"] or 0.0),
                -p.active_count,
            ),
        )
        return chosen, "tier1"

    # Tier 2: Stability Floor + Relaxed Distortion Guardrail (<= 0.55)
    tier2 = [p for p in valid if _passes_stab(p.metrics) and _passes_dist(p.metrics, 0.55)]
    if tier2:
        chosen = min(
            tier2,
            key=lambda p: (
                max(0.0, float(p.metrics["delta_cross"] or 0.0)) / max(5.0, float(p.metrics.get("b0_cross") or 0.0))
                + float(p.metrics["q_area_dist"] or 0.0)
                + 0.5 * float(p.metrics["q_ar_dist"] or 0.0),
                float(p.metrics["delta_cross"] or 0.0),
                float(p.metrics["d_pos"] or 0.0),
            ),
        )
        return chosen, "tier2"

    # Tier 3: Max normalized 4D HV contribution while prohibiting exact B1 collapse if a >=25% stab gain exists
    def _is_b1_collapse(m: Dict[str, Optional[float]]) -> bool:
        return abs(float(m["d_pos"] or 0.0) - dp_b1) < 0.01 and abs(float(m["q_cross"] or 0.0) - cross_b1) <= 1.0

    non_collapse = [
        p
        for p in valid
        if not _is_b1_collapse(p.metrics)
        and (
            (gain_b4 > 0.01 and float(p.metrics["d_pos"] or 0.0) <= dp_b1 - 0.25 * gain_b4 + 1e-9)
            or (gain_b4 <= 0.01 and float(p.metrics["d_pos"] or 0.0) <= 0.75 * dp_b1 + 1e-9)
        )
        and float(p.metrics["q_cross"] or 0.0) <= max(2.0, 2.0 * cross_b1)
    ]
    pool = non_collapse if non_collapse else valid

    def _hv_contrib(p: ArchivePoint) -> Tuple[float, float]:
        v = normalized_pareto_vec(p.metrics) or (0.0, 0.0, 0.0, 0.0)
        return (v[0] * v[1] * v[2] * v[3], -float(p.metrics["d_pos"] or 0.0))

    return max(pool, key=_hv_contrib), "tier3"


def _run_b6c_coupled(
    lt_canon: LayoutResult,
    gt1_canon: DotGraph,
    l_b0: LayoutResult,
    s_b1: str,
    l_b1: LayoutResult,
    m_b1: Dict[str, Optional[float]],
    s_b4: str,
    l_b4: LayoutResult,
    m_b4: Dict[str, Optional[float]],
    base_cfg: ConstraintConfig,
    prefilt_cfg: ConstraintConfig,
    s_pf: str,
    l_pf: LayoutResult,
    m_pf: Dict[str, Optional[float]],
    pf_cnt: int,
    n1_edit: Set[str],
    max_calls: int = 20,
    base_raw_dot: Optional[str] = None,
) -> Tuple[MethodOutcome, MethodOutcome]:
    """Coupled conflict-unit black-box relaxation (max 20 dot calls, starting from B4_prefilt)."""
    archive: List[ArchivePoint] = []
    if l_b1.ok:
        archive.append(ArchivePoint(s_b1, l_b1, m_b1, (), 0))
    if l_b4.ok:
        archive.append(ArchivePoint(s_b4, l_b4, m_b4, (), base_cfg.total_constraints()))
    if l_pf.ok:
        archive.append(ArchivePoint(s_pf, l_pf, m_pf, (), pf_cnt))

    cur_cfg = prefilt_cfg.clone()
    cur_layout = l_pf
    cur_metrics = m_pf
    cur_dot = s_pf
    calls = 1  # B4_prefilt render
    seen_sigs = {cur_cfg.signature()}

    cycle_nodes = _tarjan_cycle_nodes(gt1_canon)

    while calls < max_calls:
        cur_s, cur_r, cur_qc, cur_qg = _norm_scores(cur_metrics)
        if cur_layout.ok and cur_qc >= 0.96 and cur_qg >= 0.92:
            break
        if cur_cfg.total_constraints() == 0:
            break

        # Score node & rank conflict signals from current layout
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

        # Rank scores for U_rank(r) and U_order(r)
        rank_scores: List[Tuple[float, int]] = []
        for r_idx, rg in enumerate(cur_cfg.rank_nodes):
            has_rank = len(cur_cfg.rank_active[r_idx]) >= 2
            has_ord = len(cur_cfg.order_active[r_idx]) >= 2
            if not has_rank and not has_ord:
                continue
            sc = 0.0
            for n in rg:
                if n in cur_cfg.rank_active[r_idx] or n in cur_cfg.order_active[r_idx]:
                    sc += float(cross_counts.get(n, 0)) + 1.5 * stretch_counts.get(n, 0.0)
                    if n in n1_edit:
                        sc += 2.0
                    if n in cycle_nodes:
                        sc += 1.5
            if sc > 0.0 or is_distorted:
                rank_scores.append((sc + (2.0 if is_distorted else 0.0), r_idx))
        rank_scores.sort(key=lambda x: (-x[0], x[1]))

        # Node scores for U_node(v)
        node_scores: List[Tuple[float, str]] = []
        for r_idx, rg in enumerate(cur_cfg.rank_nodes):
            for n in rg:
                if n in cur_cfg.rank_active[r_idx] or n in cur_cfg.order_active[r_idx]:
                    sc = (
                        float(cross_counts.get(n, 0)) * 2.0
                        + stretch_counts.get(n, 0.0) * 1.5
                        + (2.0 if n in n1_edit else 0.0)
                        + (1.5 if n in cycle_nodes else 0.0)
                    )
                    if sc > 0.0:
                        node_scores.append((sc, n))
        node_scores.sort(key=lambda x: (-x[0], x[1]))

        proposals: List[Tuple[str, ConstraintConfig]] = []

        # Early pancake/cycle escape units (keep horizontal minlen=0 order, release conflicting rank=same locks)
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

        # 1) Rank-Group Release U_rank(r) (frees vertical lock while keeping horizontal order)
        for _, r_idx in rank_scores[:2]:
            if len(cur_cfg.rank_active[r_idx]) >= 2:
                c1 = cur_cfg.clone()
                c1.release_rank_lock(r_idx)
                proposals.append((f"U_rank({r_idx})", c1))

        # 2) Node-Release U_node(v) (simultaneously releases rank + stitched order for v)
        for _, v in node_scores[:2]:
            c2 = cur_cfg.clone()
            c2.release_node(v)
            proposals.append((f"U_node({v})", c2))

        # 3) Crossing-Edge-Pair Unit U_cross(e1, e2)
        if cur_layout.ok and cur_layout.crossing_edge_pairs:
            e1, e2, _ = cur_layout.crossing_edge_pairs[0]
            c3 = cur_cfg.clone()
            for nd in (e1[0], e1[1], e2[0], e2[1]):
                c3.release_node(nd)
            proposals.append((f"U_cross({e1[0]}-{e1[1]}x{e2[0]}-{e2[1]})", c3))

        # 4) Order-Chain Release U_order(r) on top conflicted rank (keeps rank=same, frees horizontal flip)
        if rank_scores:
            top_r = rank_scores[0][1]
            if len(cur_cfg.order_active[top_r]) >= 2:
                c4 = cur_cfg.clone()
                c4.release_order_chain(top_r)
                proposals.append((f"U_order({top_r})", c4))

        # 5) Edit-Neighborhood Unit U_edit(dG) on early step
        if n1_edit and calls <= 6:
            c5 = cur_cfg.clone()
            for nd in n1_edit:
                c5.release_node(nd)
            proposals.append(("U_edit(N1)", c5))

        best_safe = None
        best_fallback = None
        cur_dpos = float(cur_metrics.get("d_pos") or 0.0) if cur_layout.ok else 1.0

        for lbl, cand_cfg in proposals:
            if calls >= max_calls:
                break
            sig = cand_cfg.signature()
            if sig in seen_sigs:
                continue
            seen_sigs.add(sig)

            c_dot, c_cnt, _ = serialize_config(gt1_canon, cand_cfg, base_raw_dot=base_raw_dot)
            c_lay = render_dot(c_dot)
            calls += 1
            c_met = compute_pair_metrics(lt_canon, c_lay, l_b0)
            if c_lay.ok:
                archive.append(ArchivePoint(c_dot, c_lay, c_met, (), c_cnt))

            cand_s, cand_r, _, _ = _norm_scores(c_met)
            if cand_r > cur_r + 0.005:
                s_loss = max(0.02, cur_s - cand_s)
                ratio = (cand_r - cur_r) / s_loss
                cand_dpos = float(c_met.get("d_pos") or 1.0)
                if cand_s >= 0.60 * cur_s and (cand_dpos - cur_dpos) <= 0.10:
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
        chosen_best = max(pareto, key=lambda pt: (_balanced_utility(pt.metrics), -pt.active_count))
        chosen_guard, guard_tier = select_b6c_guard(pareto, m_b1, m_b4)
    else:
        chosen_best = ArchivePoint(cur_dot, cur_layout, cur_metrics, (), cur_cfg.total_constraints())
        chosen_guard, guard_tier = chosen_best, "fallback"

    out_best = MethodOutcome(
        method="B6c",
        dot_src=chosen_best.dot_src,
        layout=chosen_best.layout,
        metrics=chosen_best.metrics,
        dot_calls=calls,
        active_constraints=chosen_best.active_count,
        candidate_constraints=base_cfg.total_constraints(),
        pareto_archive=pareto,
    )
    out_guard = MethodOutcome(
        method="B6c_guard",
        dot_src=chosen_guard.dot_src,
        layout=chosen_guard.layout,
        metrics=chosen_guard.metrics,
        dot_calls=calls,
        active_constraints=chosen_guard.active_count,
        candidate_constraints=base_cfg.total_constraints(),
        pareto_archive=pareto,
        notes=[guard_tier],
    )
    return out_best, out_guard


def run_sequential_step(
    gt_canon: DotGraph,
    gt1_raw_dot: str,
    gt1_canon: DotGraph,
    prev_layouts: Dict[str, LayoutResult],
    fallback_canon_lt: LayoutResult,
) -> Dict[str, MethodOutcome]:
    """Run one sequential multi-turn transition where each method constrains from its own prior layout L_{t-1}."""
    gt1_canon_dot = serialize_dot(gt1_canon, sort_keys=True)
    l_b0 = render_dot(gt1_raw_dot)
    lt_b0_prev = prev_layouts.get("B0", fallback_canon_lt)
    m_b0 = compute_pair_metrics(lt_b0_prev, l_b0, l_b0)

    outcomes: Dict[str, MethodOutcome] = {
        "B0": MethodOutcome(
            method="B0",
            dot_src=gt1_raw_dot,
            layout=l_b0,
            metrics=m_b0,
            dot_calls=1,
            active_constraints=0,
            candidate_constraints=0,
        )
    }

    # B1: Canonical stateless DOT relative to B1's own prior canonical layout
    lt_b1_prev = prev_layouts.get("B1", fallback_canon_lt)
    if not lt_b1_prev.ok:
        lt_b1_prev = fallback_canon_lt
    l_b1 = render_dot(gt1_canon_dot)
    m_b1 = compute_pair_metrics(lt_b1_prev, l_b1, l_b0)
    outcomes["B1"] = MethodOutcome(
        method="B1",
        dot_src=gt1_canon_dot,
        layout=l_b1,
        metrics=m_b1,
        dot_calls=1,
        active_constraints=0,
        candidate_constraints=0,
    )

    def _prev_for(mname: str) -> LayoutResult:
        lt_m = prev_layouts.get(mname, fallback_canon_lt)
        return lt_m if lt_m.ok else fallback_canon_lt

    # Static methods: B2 (order), B3 (rank), B4 (all)
    for mname, kind_filter in [("B2", {"order"}), ("B3", {"rank"}), ("B4", {"order", "rank"})]:
        lt_m = _prev_for(mname)
        cands_m = extract_candidate_constraints(lt_m, gt1_canon)
        sel = {c.cid for c in cands_m if c.kind in kind_filter}
        s_m, used_nr = apply_constraints(gt1_canon, cands_m, sel)
        l_m = render_dot(s_m)
        met_m = compute_pair_metrics(lt_m, l_m, l_b0)
        notes_m = []
        if used_nr:
            notes_m.append("used_newrank_for_clusters")
        if not l_m.ok:
            notes_m.append(f"render_failed:{l_m.error}")
        outcomes[mname] = MethodOutcome(
            method=mname,
            dot_src=s_m,
            layout=l_m,
            metrics=met_m,
            dot_calls=1,
            active_constraints=len(sel),
            candidate_constraints=len(cands_m),
            notes=notes_m,
        )

    n1_edit, n2_edit = _edit_neighborhood(gt_canon, gt1_canon)
    edge_set_1, _, edges_1 = _reachability_and_edges(gt1_canon)
    n2c_1 = gt1_canon.node_to_cluster()

    # B6a from B6a's own previous layout
    lt_6a = _prev_for("B6a")
    cands_6a = extract_candidate_constraints(lt_6a, gt1_canon)
    all_6a = {c.cid for c in cands_6a}
    s_b4_6a, _ = apply_constraints(gt1_canon, cands_6a, all_6a)
    l_b4_6a = render_dot(s_b4_6a)
    m_b4_6a = compute_pair_metrics(lt_6a, l_b4_6a, l_b0)
    outcomes["B6a"] = _run_b6a_backward(
        lt_canon=lt_6a,
        gt1_canon=gt1_canon,
        l_b0=l_b0,
        s_b4=s_b4_6a,
        l_b4=l_b4_6a,
        m_b4=m_b4_6a,
        candidates=cands_6a,
        n1_edit=n1_edit,
        n2_edit=n2_edit,
        edge_set_1=edge_set_1,
        edges_1=edges_1,
        n2c_1=n2c_1,
        max_calls=25,
    )

    # B4_prefilt from its own previous layout
    lt_pf = _prev_for("B4_prefilt")
    base_cfg_pf, pf_cfg = _build_prefilt_config(lt_pf, gt_canon, gt1_canon)
    s_pf, pf_cnt, _ = serialize_config(gt1_canon, pf_cfg)
    l_pf = render_dot(s_pf)
    m_pf = compute_pair_metrics(lt_pf, l_pf, l_b0)
    outcomes["B4_prefilt"] = MethodOutcome(
        method="B4_prefilt",
        dot_src=s_pf,
        layout=l_pf,
        metrics=m_pf,
        dot_calls=1,
        active_constraints=pf_cnt,
        candidate_constraints=base_cfg_pf.total_constraints(),
    )

    # B6c & B6c_guard from B6c_guard's own previous layout (keeps sequential trajectory clean)
    lt_6c = _prev_for("B6c_guard")
    base_cfg_6c, pf_cfg_6c = _build_prefilt_config(lt_6c, gt_canon, gt1_canon)
    cands_6c = extract_candidate_constraints(lt_6c, gt1_canon)
    s_b4_6c, _ = apply_constraints(gt1_canon, cands_6c, {c.cid for c in cands_6c})
    l_b4_6c = render_dot(s_b4_6c)
    m_b4_6c = compute_pair_metrics(lt_6c, l_b4_6c, l_b0)
    m_b1_for_6c = compute_pair_metrics(lt_6c, l_b1, l_b0)
    s_pf_6c, pf_cnt_6c, _ = serialize_config(gt1_canon, pf_cfg_6c)
    l_pf_6c = render_dot(s_pf_6c)
    m_pf_6c = compute_pair_metrics(lt_6c, l_pf_6c, l_b0)
    b6c_best_out, b6c_guard_out = _run_b6c_coupled(
        lt_canon=lt_6c,
        gt1_canon=gt1_canon,
        l_b0=l_b0,
        s_b1=gt1_canon_dot,
        l_b1=l_b1,
        m_b1=m_b1_for_6c,
        s_b4=s_b4_6c,
        l_b4=l_b4_6c,
        m_b4=m_b4_6c,
        base_cfg=base_cfg_6c,
        prefilt_cfg=pf_cfg_6c,
        s_pf=s_pf_6c,
        l_pf=l_pf_6c,
        m_pf=m_pf_6c,
        pf_cnt=pf_cnt_6c,
        n1_edit=n1_edit,
        max_calls=20,
    )
    outcomes["B6c"] = b6c_best_out
    outcomes["B6c_guard"] = b6c_guard_out
    return outcomes
