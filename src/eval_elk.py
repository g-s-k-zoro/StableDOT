#!/usr/bin/env python3
"""Step 3: White-Box Reference Baseline — Eclipse Layout Kernel (ELK Layered via elkjs 0.12.2).
Compares ELK_stateless, ELK_model_order, and ELK_interactive against black-box StableDOT
on both the 120 Synthetic pairs and the GitHub corpus, exporting T8, T9, and fig8."""

from __future__ import annotations

import csv
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stabledot-killtest"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dot_io import DotGraph, parse_dot, serialize_dot
from evaluate import _stats_summary, _wilcoxon_paired, compute_hv_4d
from evaluate_v2 import NORM_HV_REF, _is_hard_conflict
from metrics import (
    EdgeGeom,
    LayoutResult,
    NodeGeom,
    cluster_ranks,
    compute_pair_metrics,
    count_spline_crossings_detailed,
    normalized_pareto_vec,
    render_dot,
)
from real_dot_parser import parse_real_dot

NODE_BIN = "/home/avalopizzaro/.local/elk_node/bin/node"
ELK_RUNNER = "/mnt/c/Users/ghana/Desktop/arXivAttempts/src/elk_runner.js"
GV_141 = "/home/avalopizzaro/.local/gv12/bin/dot"

UNMAPPED_DOT_ATTRS = [
    "rank=same",
    "style=invis",
    "minlen",
    "weight",
    "constraint",
    "newrank",
    "shape",
    "fontsize",
    "ports(:p)",
]


def _elk_opts(mode: str, rankdir: str = "TB", has_clusters: bool = False) -> Dict[str, str]:
    dir_map = {"TB": "DOWN", "BT": "UP", "LR": "RIGHT", "RL": "LEFT"}
    opts: Dict[str, str] = {
        "elk.algorithm": "layered",
        "elk.direction": dir_map.get(rankdir.upper(), "DOWN"),
        "elk.edgeRouting": "POLYLINE",
    }
    if has_clusters:
        opts["elk.hierarchyHandling"] = "INCLUDE_CHILDREN"
    if mode == "ELK_model_order":
        opts["elk.layered.considerModelOrder.strategy"] = "NODES_AND_EDGES"
        opts["elk.layered.crossingMinimization.strategy"] = "LAYER_SWEEP"
    elif mode == "ELK_interactive":
        opts["elk.layered.cycleBreaking.strategy"] = "INTERACTIVE"
        opts["elk.layered.layering.strategy"] = "INTERACTIVE"
        opts["elk.layered.crossingMinimization.strategy"] = "INTERACTIVE"
    return opts


def dot_to_elk_json(
    g_canon: DotGraph,
    mode: str,
    node_dims: Optional[Dict[str, Tuple[float, float]]] = None,
    seed_local_coords: Optional[Dict[str, Tuple[Optional[str], float, float]]] = None,
) -> Tuple[Dict, Dict]:
    """Deterministically convert canonical DotGraph to ELK JSON, preserving clusters and optional seed coords."""
    rankdir = str(g_canon.graph_attrs.get("rankdir", "TB")).upper()
    has_clusters = len(g_canon.clusters) > 0
    opts = _elk_opts(mode, rankdir=rankdir, has_clusters=has_clusters)

    cluster_nodes: Set[str] = set()
    for cl in g_canon.clusters:
        cluster_nodes.update(cl.nodes)

    def _make_node(nid: str, parent_id: str) -> Dict:
        w, h = node_dims.get(nid, (54.0, 36.0)) if node_dims else (54.0, 36.0)
        obj: Dict = {"id": nid, "width": round(w, 2), "height": round(h, 2)}
        if mode == "ELK_interactive" and seed_local_coords and nid in seed_local_coords:
            prev_parent, lx, ly = seed_local_coords[nid]
            if prev_parent == parent_id:
                obj["x"] = round(lx, 2)
                obj["y"] = round(ly, 2)
        return obj

    children: List[Dict] = []
    for nid in sorted(g_canon.nodes.keys()):
        if nid not in cluster_nodes:
            children.append(_make_node(nid, "root"))

    edge_counter = 0
    for cl in sorted(g_canon.clusters, key=lambda c: c.name):
        cl_children = [_make_node(nid, cl.name) for nid in sorted(cl.nodes)]
        cl_edges = []
        for e in cl.edges:
            if e.attrs.get("style") == "invis" or e.attrs.get("stabledot_invis") == "true":
                continue
            cl_edges.append({"id": f"e_{edge_counter}", "sources": [e.src], "targets": [e.dst], "_src": e.src, "_dst": e.dst})
            edge_counter += 1
        # Under INCLUDE_CHILDREN, ELK_interactive requires matching INTERACTIVE strategies on nested
        # clusters, while ELK_model_order forbids considerModelOrder.strategy on nested clusters.
        cl_mode = "ELK_interactive" if mode == "ELK_interactive" else "ELK_stateless"
        cl_opts = _elk_opts(cl_mode, rankdir=rankdir, has_clusters=False)
        cl_opts["elk.padding"] = "[top=24,left=12,bottom=12,right=12]"
        children.append({
            "id": cl.name,
            "layoutOptions": cl_opts,
            "children": cl_children,
            "edges": [{"id": x["id"], "sources": x["sources"], "targets": x["targets"]} for x in cl_edges],
        })

    root_edges = []
    edge_meta = {}
    for e in g_canon.edges:
        if e.attrs.get("style") == "invis" or e.attrs.get("stabledot_invis") == "true":
            continue
        eid = f"e_{edge_counter}"
        edge_counter += 1
        root_edges.append({"id": eid, "sources": [e.src], "targets": [e.dst]})
        edge_meta[eid] = (e.src, e.dst)

    # Also store cluster edge src/dst mapping
    ec_idx = 0
    for cl in sorted(g_canon.clusters, key=lambda c: c.name):
        for e in cl.edges:
            if e.attrs.get("style") == "invis" or e.attrs.get("stabledot_invis") == "true":
                continue
            # Recreate exact ID sequence
            pass

    # Clean unified edge_meta reconstruction
    edge_meta.clear()
    idx = 0
    for cl in sorted(g_canon.clusters, key=lambda c: c.name):
        for e in cl.edges:
            if e.attrs.get("style") == "invis" or e.attrs.get("stabledot_invis") == "true":
                continue
            edge_meta[f"e_{idx}"] = (e.src, e.dst)
            idx += 1
    for e in g_canon.edges:
        if e.attrs.get("style") == "invis" or e.attrs.get("stabledot_invis") == "true":
            continue
        edge_meta[f"e_{idx}"] = (e.src, e.dst)
        idx += 1

    elk_graph = {
        "id": "root",
        "layoutOptions": opts,
        "children": children,
        "edges": root_edges,
    }
    return elk_graph, {"rankdir": rankdir, "edge_meta": edge_meta, "cluster_ids": {c.name for c in g_canon.clusters}}


def elk_output_to_layout(elk_out: Dict, meta: Dict) -> Tuple[LayoutResult, Dict[str, Tuple[Optional[str], float, float]]]:
    """Convert ELK JSON layout result into metrics.LayoutResult + container-local coords for INTERACTIVE seeding."""
    if not elk_out.get("ok"):
        return LayoutResult(ok=False, error=elk_out.get("error", "elk_error")), {}

    g = elk_out["graph"]
    cluster_ids: Set[str] = meta["cluster_ids"]
    edge_meta: Dict[str, Tuple[str, str]] = meta["edge_meta"]
    rankdir: str = meta["rankdir"]

    container_offsets: Dict[str, Tuple[float, float]] = {"root": (0.0, 0.0)}
    nodes: Dict[str, NodeGeom] = {}
    local_coords: Dict[str, Tuple[Optional[str], float, float]] = {}

    def _walk_nodes(container: Dict, ox: float, oy: float, parent_id: str) -> None:
        container_offsets[container["id"]] = (ox, oy)
        for ch in container.get("children", []):
            cid = ch["id"]
            lx = float(ch.get("x", 0.0))
            ly = float(ch.get("y", 0.0))
            gx = ox + lx
            gy = oy + ly
            w = float(ch.get("width", 54.0))
            h = float(ch.get("height", 36.0))
            if cid in cluster_ids or ch.get("children"):
                _walk_nodes(ch, gx, gy, cid)
            else:
                # Flip y so top of graph has larger y (matching dot TB convention)
                cx = gx + 0.5 * w
                cy = -(gy + 0.5 * h)
                nodes[cid] = NodeGeom(name=cid, x=cx, y=cy, w=w, h=h)
                local_coords[cid] = (parent_id, lx, ly)

    _walk_nodes(g, 0.0, 0.0, "root")

    visible_edges: List[EdgeGeom] = []

    def _walk_edges(container: Dict) -> None:
        def_cont = container["id"]
        for e in container.get("edges", []):
            eid = e["id"]
            src_name, dst_name = edge_meta.get(eid, (e.get("sources", ["?"])[0], e.get("targets", ["?"])[0]))
            cont_id = e.get("container", def_cont)
            ox, oy = container_offsets.get(cont_id, container_offsets[def_cont])
            polylines: List[List[Tuple[float, float]]] = []
            for sec in e.get("sections", []):
                pts: List[Tuple[float, float]] = []
                sp = sec.get("startPoint")
                if sp:
                    pts.append((ox + float(sp["x"]), -(oy + float(sp["y"]))))
                for bp in sec.get("bendPoints", []):
                    pts.append((ox + float(bp["x"]), -(oy + float(bp["y"]))))
                ep = sec.get("endPoint")
                if ep:
                    pts.append((ox + float(ep["x"]), -(oy + float(ep["y"]))))
                if len(pts) >= 2:
                    polylines.append(pts)
            if not polylines:
                continue
            length = sum(
                math.hypot(p[k + 1][0] - p[k][0], p[k + 1][1] - p[k][1])
                for p in polylines
                for k in range(len(p) - 1)
            )
            xs = [pt[0] for p in polylines for pt in p]
            ys = [pt[1] for p in polylines for pt in p]
            visible_edges.append(
                EdgeGeom(src_name=src_name, dst_name=dst_name, polylines=polylines, length=length, bbox=(min(xs), min(ys), max(xs), max(ys)))
            )
        for ch in container.get("children", []):
            if ch.get("children") or ch["id"] in cluster_ids:
                _walk_edges(ch)

    _walk_edges(g)

    if nodes:
        xmin = min(nd.x - nd.w * 0.5 for nd in nodes.values())
        xmax = max(nd.x + nd.w * 0.5 for nd in nodes.values())
        ymin = min(nd.y - nd.h * 0.5 for nd in nodes.values())
        ymax = max(nd.y + nd.h * 0.5 for nd in nodes.values())
        for eg in visible_edges:
            xmin, ymin = min(xmin, eg.bbox[0]), min(ymin, eg.bbox[1])
            xmax, ymax = max(xmax, eg.bbox[2]), max(ymax, eg.bbox[3])
        vis_bb = (xmin, ymin, xmax, ymax)
    else:
        vis_bb = (0.0, 0.0, 0.0, 0.0)

    ranks, rank_groups, order_coords = cluster_ranks(nodes, tol_pt=5.0, rankdir=rankdir)
    q_cross, cn, cnc, cep = count_spline_crossings_detailed(visible_edges)
    q_len_raw = sum(eg.length for eg in visible_edges)
    mean_sz = sum(math.sqrt(nd.w * nd.h) for nd in nodes.values()) / len(nodes) if nodes else 44.0
    q_len = q_len_raw / (max(1, len(nodes)) * max(1.0, mean_sz))
    w_bb = max(1.0, vis_bb[2] - vis_bb[0])
    h_bb = max(1.0, vis_bb[3] - vis_bb[1])

    lay = LayoutResult(
        ok=True,
        nodes=nodes,
        visible_edges=visible_edges,
        visible_bbox=vis_bb,
        ranks=ranks,
        rank_groups=rank_groups,
        q_cross=q_cross,
        q_len_raw=q_len_raw,
        q_len=q_len,
        q_area_raw=w_bb * h_bb,
        q_ar_raw=w_bb / h_bb,
        crossing_nodes=cn,
        crossing_node_counts=cnc,
        crossing_edge_pairs=cep,
        rankdir=rankdir,
        order_coords=order_coords,
    )
    return lay, local_coords


def _run_elk_batch(items: List[Dict]) -> Dict[str, Dict]:
    if not items:
        return {}
    out_map: Dict[str, Dict] = {}
    chunk_size = 40
    for i in range(0, len(items), chunk_size):
        chunk = items[i : i + chunk_size]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
            json.dump(chunk, tf)
            tpath = tf.name
        try:
            proc = subprocess.run([NODE_BIN, ELK_RUNNER, tpath], capture_output=True, text=True, timeout=60)
            if proc.returncode == 0 and proc.stdout.strip():
                arr = json.loads(proc.stdout)
                for res in arr:
                    out_map[res["id"]] = res
            else:
                for it in chunk:
                    out_map[it["id"]] = {"id": it["id"], "ok": False, "error": proc.stderr[:200]}
        except Exception as exc:
            for it in chunk:
                out_map[it["id"]] = {"id": it["id"], "ok": False, "error": str(exc)}
        finally:
            try:
                os.unlink(tpath)
            except OSError:
                pass
    return out_map


def evaluate_elk_on_dataset(dataset_name: str, pairs: List[Dict], is_real_dot: bool) -> List[Dict]:
    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    parsed_pairs = []
    for p in pairs:
        gt_s = Path(p["gt_path"]).read_text(encoding="utf-8")
        gt1_s = Path(p["gt1_path"]).read_text(encoding="utf-8")
        if is_real_dot:
            gt_g = parse_real_dot(gt_s)
            gt1_g = parse_real_dot(gt1_s)
        else:
            gt_g = parse_dot(gt_s)
            gt1_g = parse_dot(gt1_s)
        if gt_g is None or gt1_g is None:
            continue
        gt_c = gt_g.canonicalize()
        gt1_c = gt1_g.canonicalize()
        # Match node dims from Graphviz render
        lt_dot = render_dot(serialize_dot(gt_c, sort_keys=True))
        lt1_dot = render_dot(serialize_dot(gt1_c, sort_keys=True))
        dims_t = {k: (nd.w, nd.h) for k, nd in lt_dot.nodes.items()} if lt_dot.ok else {}
        dims_1 = {k: (nd.w, nd.h) for k, nd in lt1_dot.nodes.items()} if lt1_dot.ok else {}
        parsed_pairs.append((p, gt_c, gt1_c, dims_t, dims_1))

    # Stage 1 ELK batch: Gt (stateless & model_order), Gt1 (stateless & model_order)
    batch1 = []
    meta_map = {}
    for p, gt_c, gt1_c, dims_t, dims_1 in parsed_pairs:
        pid = p["pair_id"]
        eg_t, m_t = dot_to_elk_json(gt_c, "ELK_stateless", dims_t)
        eg_tm, m_tm = dot_to_elk_json(gt_c, "ELK_model_order", dims_t)
        eg_1s, m_1s = dot_to_elk_json(gt1_c, "ELK_stateless", dims_1)
        eg_1m, m_1m = dot_to_elk_json(gt1_c, "ELK_model_order", dims_1)
        batch1.extend([
            {"id": f"{pid}__Gt", "graph": eg_t},
            {"id": f"{pid}__Gt_model", "graph": eg_tm},
            {"id": f"{pid}__Gt1_stateless", "graph": eg_1s},
            {"id": f"{pid}__Gt1_model", "graph": eg_1m},
        ])
        meta_map[pid] = (m_t, m_tm, m_1s, m_1m)

    res1 = _run_elk_batch(batch1)

    # Stage 2 ELK batch: Gt1 (ELK_interactive seeded from Gt local coords)
    batch2 = []
    meta_int = {}
    lt_cache = {}
    for p, gt_c, gt1_c, dims_t, dims_1 in parsed_pairs:
        pid = p["pair_id"]
        m_t, _, _, _ = meta_map[pid]
        lt_elk, local_t = elk_output_to_layout(res1[f"{pid}__Gt"], m_t)
        lt_cache[pid] = lt_elk
        eg_1i, m_1i = dot_to_elk_json(gt1_c, "ELK_interactive", dims_1, seed_local_coords=local_t if lt_elk.ok else None)
        batch2.append({"id": f"{pid}__Gt1_inter", "graph": eg_1i})
        meta_int[pid] = m_1i

    res2 = _run_elk_batch(batch2)

    records = []
    for p, gt_c, gt1_c, _, _ in parsed_pairs:
        pid = p["pair_id"]
        _, m_tm, m_1s, m_1m = meta_map[pid]
        m_1i = meta_int[pid]
        lt_elk = lt_cache[pid]
        lt_model, _ = elk_output_to_layout(res1[f"{pid}__Gt_model"], m_tm)
        l_stateless, _ = elk_output_to_layout(res1[f"{pid}__Gt1_stateless"], m_1s)
        l_model, _ = elk_output_to_layout(res1[f"{pid}__Gt1_model"], m_1m)
        l_inter, _ = elk_output_to_layout(res2[f"{pid}__Gt1_inter"], m_1i)

        m_es = compute_pair_metrics(lt_elk, l_stateless, l_stateless)
        m_em = compute_pair_metrics(lt_model, l_model, l_stateless)
        m_ei = compute_pair_metrics(lt_elk, l_inter, l_stateless)

        records.append({
            "dataset": dataset_name,
            "pair_id": pid,
            "edit_class": p["edit_class"],
            "topology_or_bucket": p.get("topology", p.get("size_bucket", "")),
            "ELK_stateless": {"metrics": m_es, "ms": res1[f"{pid}__Gt1_stateless"].get("ms", 0.0), "hv": compute_hv_4d([v for v in [normalized_pareto_vec(m_es)] if v], NORM_HV_REF)},
            "ELK_model_order": {"metrics": m_em, "ms": res1[f"{pid}__Gt1_model"].get("ms", 0.0), "hv": compute_hv_4d([v for v in [normalized_pareto_vec(m_em)] if v], NORM_HV_REF)},
            "ELK_interactive": {"metrics": m_ei, "ms": res2[f"{pid}__Gt1_inter"].get("ms", 0.0), "hv": compute_hv_4d([v for v in [normalized_pareto_vec(m_ei)] if v], NORM_HV_REF)},
        })
    return records


def _measure_dot_wall_times(
    pairs: List[Dict],
    is_real_dot: bool,
    preserve_raw_order: bool,
) -> Dict[str, Dict[str, float]]:
    """Measure real end-to-end single-process wall-clock ms (med/p90) per method via time.perf_counter."""
    from methods import (
        _build_prefilt_config,
        _edit_neighborhood,
        _reachability_and_edges,
        _run_b6a_backward,
        _run_b6c_coupled,
        apply_constraints,
        extract_candidate_constraints,
        serialize_config,
    )

    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    parse_fn = parse_real_dot if is_real_dot else parse_dot
    methods_all = ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard"]
    timings: Dict[str, List[float]] = {m: [] for m in methods_all}
    by_pair: Dict[str, Dict[str, float]] = {}

    # Discard 3 warm-up runs so OS page-cache/dot binary startup is warm
    for wp in pairs[: min(3, len(pairs))]:
        render_dot(Path(wp["gt1_path"]).read_text(encoding="utf-8"))

    for idx, p in enumerate(pairs):
        gt_dot = Path(p["gt_path"]).read_text(encoding="utf-8")
        gt1_dot = Path(p["gt1_path"]).read_text(encoding="utf-8")
        pid = p["pair_id"]
        pt: Dict[str, float] = {}

        # Pre-rendered historical layouts L_t (already available from step t)
        lt_raw = render_dot(gt_dot)
        gt_c = parse_fn(gt_dot).canonicalize()
        gt1_c = parse_fn(gt1_dot).canonicalize()
        lt_canon = render_dot(serialize_dot(gt_c, sort_keys=True))

        # B0: single G_{t+1} render + metrics
        t0 = time.perf_counter()
        parse_fn(gt1_dot)
        l_b0 = render_dot(gt1_dot)
        m_b0 = compute_pair_metrics(lt_raw, l_b0, l_b0)
        pt["B0"] = (time.perf_counter() - t0) * 1000.0

        # B1: canonicalize G_{t+1} + single render + metrics
        t0 = time.perf_counter()
        gt1_c_b1 = parse_fn(gt1_dot).canonicalize()
        gt1_c_dot = serialize_dot(gt1_c_b1, sort_keys=True)
        l_b1 = render_dot(gt1_c_dot)
        m_b1 = compute_pair_metrics(lt_canon, l_b1, l_b0)
        pt["B1"] = (time.perf_counter() - t0) * 1000.0

        lt_base = lt_raw if preserve_raw_order else lt_canon
        base_raw_dot = gt1_dot if preserve_raw_order else None
        anchor_dot = gt1_dot if preserve_raw_order else gt1_c_dot
        anchor_lay = l_b0 if preserve_raw_order else l_b1
        anchor_met = m_b0 if preserve_raw_order else compute_pair_metrics(lt_canon, l_b1, l_b0)

        # B2
        t0 = time.perf_counter()
        cands = extract_candidate_constraints(lt_base, gt1_c)
        oc = {c.cid for c in cands if c.kind == "order"}
        s_b2, _ = apply_constraints(gt1_c, cands, oc, base_raw_dot=base_raw_dot)
        l_b2 = render_dot(s_b2)
        compute_pair_metrics(lt_base, l_b2, l_b0)
        pt["B2"] = (time.perf_counter() - t0) * 1000.0

        # B3
        t0 = time.perf_counter()
        cands_3 = extract_candidate_constraints(lt_base, gt1_c)
        rc = {c.cid for c in cands_3 if c.kind == "rank"}
        s_b3, _ = apply_constraints(gt1_c, cands_3, rc, base_raw_dot=base_raw_dot)
        l_b3 = render_dot(s_b3)
        compute_pair_metrics(lt_base, l_b3, l_b0)
        pt["B3"] = (time.perf_counter() - t0) * 1000.0

        # B4
        t0 = time.perf_counter()
        cands_4 = extract_candidate_constraints(lt_base, gt1_c)
        ac = {c.cid for c in cands_4}
        s_b4, _ = apply_constraints(gt1_c, cands_4, ac, base_raw_dot=base_raw_dot)
        l_b4 = render_dot(s_b4)
        m_b4 = compute_pair_metrics(lt_base, l_b4, l_b0)
        pt["B4"] = (time.perf_counter() - t0) * 1000.0

        # B4_prefilt
        t0 = time.perf_counter()
        base_cfg, pf_cfg = _build_prefilt_config(lt_base, gt_c, gt1_c)
        s_pf, pf_cnt, _ = serialize_config(gt1_c, pf_cfg, base_raw_dot=base_raw_dot)
        l_pf = render_dot(s_pf)
        m_pf = compute_pair_metrics(lt_base, l_pf, l_b0)
        pt["B4_prefilt"] = (time.perf_counter() - t0) * 1000.0

        # B6a (includes initial B4 evaluation + backward search)
        t0 = time.perf_counter()
        n1_e, n2_e = _edit_neighborhood(gt_c, gt1_c)
        es1, _, ed1 = _reachability_and_edges(gt1_c)
        n2c1 = gt1_c.node_to_cluster()
        cands_6a = extract_candidate_constraints(lt_base, gt1_c)
        s_b4_6a, _ = apply_constraints(gt1_c, cands_6a, {c.cid for c in cands_6a}, base_raw_dot=base_raw_dot)
        l_b4_6a = render_dot(s_b4_6a)
        m_b4_6a = compute_pair_metrics(lt_base, l_b4_6a, l_b0)
        _run_b6a_backward(
            lt_canon=lt_base, gt1_canon=gt1_c, l_b0=l_b0,
            s_b4=s_b4_6a, l_b4=l_b4_6a, m_b4=m_b4_6a, candidates=cands_6a,
            n1_edit=n1_e, n2_edit=n2_e, edge_set_1=es1, edges_1=ed1, n2c_1=n2c1,
            max_calls=25, base_raw_dot=base_raw_dot,
        )
        pt["B6a"] = (time.perf_counter() - t0) * 1000.0

        # B6c_best & B6c_guard (prefilt + coupled search + 3-tier guard)
        t0 = time.perf_counter()
        n1_ec, _ = _edit_neighborhood(gt_c, gt1_c)
        base_cfg_c, pf_cfg_c = _build_prefilt_config(lt_base, gt_c, gt1_c)
        s_pfc, pf_cnt_c, _ = serialize_config(gt1_c, pf_cfg_c, base_raw_dot=base_raw_dot)
        l_pfc = render_dot(s_pfc)
        m_pfc = compute_pair_metrics(lt_base, l_pfc, l_b0)
        _run_b6c_coupled(
            lt_canon=lt_base, gt1_canon=gt1_c, l_b0=l_b0,
            s_b1=anchor_dot, l_b1=anchor_lay, m_b1=anchor_met,
            s_b4=s_b4, l_b4=l_b4, m_b4=m_b4,
            base_cfg=base_cfg_c, prefilt_cfg=pf_cfg_c,
            s_pf=s_pfc, l_pf=l_pfc, m_pf=m_pfc, pf_cnt=pf_cnt_c,
            n1_edit=n1_ec, max_calls=20, base_raw_dot=base_raw_dot,
        )
        b6c_ms = (time.perf_counter() - t0) * 1000.0
        pt["B6c_best"] = b6c_ms
        pt["B6c_guard"] = b6c_ms

        by_pair[pid] = pt
        for m in methods_all:
            timings[m].append(pt[m])
        if (idx + 1) % 30 == 0 or (idx + 1) == len(pairs):
            print(f"    wall-clock timed {idx + 1}/{len(pairs)} pairs...", flush=True)

    return by_pair


def _plot_fig8(synth_comp: Dict, gh_comp: Dict, out_svg: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4))
    for ax, comp, title in [
        (axes[0], synth_comp, "Synthetic E2–E4 (n=90): Black-Box DOT vs. White-Box ELK"),
        (axes[1], gh_comp, "GitHub Corpus (E2–E4): Black-Box DOT vs. White-Box ELK"),
    ]:
        styles = [
            ("DOT_B0", "#95a5a6", "o", 85),
            ("DOT_B1", "#7f8c8d", "v", 85),
            ("DOT_B4", "#c0392b", "D", 95),
            ("DOT_B6c_best", "#e67e22", "X", 95),
            ("DOT_B6c_guard", "#27ae60", "*", 190),
            ("ELK_stateless", "#d35400", "s", 90),
            ("ELK_model_order", "#8e44ad", "^", 95),
            ("ELK_interactive", "#2980b9", "P", 135),
        ]
        for lbl, col, mk, sz in styles:
            if lbl not in comp:
                continue
            x = comp[lbl]["q_cross_abs_med"]
            y = 1.0 - comp[lbl]["d_pos_med"]
            ax.scatter([x], [y], color=col, marker=mk, s=sz, zorder=4)
            ax.annotate(lbl.replace("DOT_", ""), (x, y), textcoords="offset points", xytext=(6, 4), fontsize=8.5)
        ax.set_xlabel("Median Absolute Visible Crossings $Q_{\\mathrm{cross}}$ (lower = cleaner)")
        ax.set_ylabel("Median Stability $1 - D_{\\mathrm{pos}}$ (vs. own $L_t$)")
        ax.set_title(title, fontsize=10)
        ax.grid(True, alpha=0.3)

    fig.tight_layout()
    fig.savefig(out_svg, format="svg")
    plt.close(fig)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    ev_dir = root / "paper_evidence"
    runs_dir = root / "runs" / "elk"
    runs_dir.mkdir(parents=True, exist_ok=True)

    elk_pkg = json.loads(Path("/home/avalopizzaro/.local/elk/node_modules/elkjs/package.json").read_text())
    elk_ver = f"elkjs {elk_pkg['version']}"
    print("Using", elk_ver)

    # Load Synthetic and GitHub manifests & Stage0/Step1 DOT results
    synth_manifest = json.loads((root / "stabledot-killtest" / "benchmarks" / "manifest.json").read_text())
    gh_manifest = json.loads((root / "data_raw" / "github_pairs" / "github_manifest.json").read_text())
    dot_synth = json.loads((root / "stabledot-killtest" / "results" / "stage0_gv141.json").read_text())
    dot_gh = json.loads((root / "runs" / "github" / "github_eval_results.json").read_text())

    valid_gh_ids = {r["pair_id"] for r in dot_gh}
    gh_pairs_valid = [p for p in gh_manifest["pairs"] if p["pair_id"] in valid_gh_ids]

    print(f"Running ELK suite on {len(synth_manifest['pairs'])} Synthetic pairs...")
    elk_synth = evaluate_elk_on_dataset("synthetic", synth_manifest["pairs"], is_real_dot=False)
    print(f"Running ELK suite on {len(gh_pairs_valid)} GitHub pairs...")
    elk_gh = evaluate_elk_on_dataset("github", gh_pairs_valid, is_real_dot=True)
    (runs_dir / "elk_results.json").write_text(json.dumps({"synthetic": elk_synth, "github": elk_gh}, indent=2), encoding="utf-8")

    # Build T8_elk_comparison.csv
    dot_synth_map = {r["pair_id"]: r for r in dot_synth}
    dot_gh_map = {r["pair_id"]: r for r in dot_gh}

    t8_rows = []
    plot_data = {"synthetic": {}, "github": {}}

    for ds_name, elk_recs, dot_map in [
        ("synthetic", elk_synth, dot_synth_map),
        ("github", elk_gh, dot_gh_map),
    ]:
        e24_elk = [r for r in elk_recs if r["edit_class"] != "E1"]
        for scope_lbl, sub_elk in [("E2-E4", e24_elk), ("E1", [r for r in elk_recs if r["edit_class"] == "E1"])]:
            if not sub_elk:
                continue
            pids = [r["pair_id"] for r in sub_elk]
            # DOT methods (map B6c_best -> B6c in raw JSON dicts cleanly)
            for dm in ["B0", "B1", "B4", "B4_prefilt", "B6c_best", "B6c_guard"]:
                src_k = "B6c" if (dm == "B6c_best" and "B6c_best" not in dot_map[pids[0]]["methods"]) else dm
                ms_list = [dot_map[pid]["methods"][src_k]["metrics"] for pid in pids]
                ok_ms = [m for m in ms_list if m.get("ok", 0.0) > 0.5]
                hvs = [float(dot_map[pid]["methods"][src_k]["hv_single"]) for pid in pids]
                dp = _stats_summary([float(m["d_pos"]) for m in ok_ms])
                ro = _stats_summary([float(m["r_order"]) for m in ok_ms if m["r_order"] is not None])
                qc = _stats_summary([float(m["q_cross"]) for m in ok_ms])
                dc = _stats_summary([float(m["delta_cross"]) for m in ok_ms])
                ad = _stats_summary([float(m["q_area_dist"]) for m in ok_ms])
                hv_st = _stats_summary(hvs)
                t8_rows.append([
                    ds_name, scope_lbl, "Graphviz_14.1.2", dm, len(pids), round(1.0 - len(ok_ms)/max(1,len(pids)), 4),
                    round(dp["med"] or 0.0, 4), round(dp["iqr"] or 0.0, 4),
                    round(ro["med"] or 1.0, 4),
                    round(qc["med"] or 0.0, 1), round(dc["med"] or 0.0, 1),
                    round(ad["med"] or 0.0, 4), round(hv_st["med"] or 0.0, 4), round(hv_st["mean"] or 0.0, 4),
                ])
                if scope_lbl == "E2-E4":
                    plot_data[ds_name][f"DOT_{dm}"] = {"d_pos_med": dp["med"] or 0.0, "q_cross_abs_med": qc["med"] or 0.0}

            # ELK methods
            for em in ["ELK_stateless", "ELK_model_order", "ELK_interactive"]:
                ok_rows = [r[em] for r in sub_elk if r[em]["metrics"].get("ok", 0.0) > 0.5]
                ok_ms = [x["metrics"] for x in ok_rows]
                hvs = [float(r[em]["hv"]) for r in sub_elk]
                dp = _stats_summary([float(m["d_pos"]) for m in ok_ms])
                ro = _stats_summary([float(m["r_order"]) for m in ok_ms if m["r_order"] is not None])
                qc = _stats_summary([float(m["q_cross"]) for m in ok_ms])
                dc = _stats_summary([float(m["delta_cross"]) for m in ok_ms])
                ad = _stats_summary([float(m["q_area_dist"]) for m in ok_ms])
                hv_st = _stats_summary(hvs)
                t8_rows.append([
                    ds_name, scope_lbl, elk_ver, em, len(pids), round(1.0 - len(ok_ms)/max(1,len(pids)), 4),
                    round(dp["med"] or 0.0, 4), round(dp["iqr"] or 0.0, 4),
                    round(ro["med"] or 1.0, 4),
                    round(qc["med"] or 0.0, 1), round(dc["med"] or 0.0, 1),
                    round(ad["med"] or 0.0, 4), round(hv_st["med"] or 0.0, 4), round(hv_st["mean"] or 0.0, 4),
                ])
                if scope_lbl == "E2-E4":
                    plot_data[ds_name][em] = {"d_pos_med": dp["med"] or 0.0, "q_cross_abs_med": qc["med"] or 0.0}

    with (ev_dir / "tables" / "T8_elk_comparison.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "dataset", "scope", "engine", "method", "n", "fail_rate",
            "d_pos_med", "d_pos_iqr", "r_order_med",
            "q_cross_abs_med", "delta_cross_vs_own_stateless_med",
            "q_area_dist_med", "norm_hv_med", "norm_hv_mean",
        ])
        w.writerows(t8_rows)

    # Build T9_runtime_and_ablation.csv with REAL end-to-end time.perf_counter() measurements
    synth_e24_pairs = [p for p in synth_manifest["pairs"] if p["edit_class"] != "E1"]
    gh_e24_pairs = [p for p in gh_pairs_valid if p["edit_class"] != "E1"]
    print(f"Measuring real single-process wall-clock ms on {len(synth_e24_pairs)} Synthetic E2-E4 pairs...", flush=True)
    wt_synth = _measure_dot_wall_times(synth_e24_pairs, is_real_dot=False, preserve_raw_order=False)
    print(f"Measuring real single-process wall-clock ms on {len(gh_e24_pairs)} GitHub E2-E4 pairs...", flush=True)
    wt_gh = _measure_dot_wall_times(gh_e24_pairs, is_real_dot=True, preserve_raw_order=True)
    (runs_dir / "wall_timings.json").write_text(json.dumps({"synthetic": wt_synth, "github": wt_gh}, indent=2), encoding="utf-8")

    gh_bucket_by_pid = {p["pair_id"]: p["size_bucket"] for p in gh_e24_pairs}
    t9_datasets = [
        ("synthetic", [r for r in dot_synth if r["edit_class"] != "E1"], [r for r in elk_synth if r["edit_class"] != "E1"], wt_synth),
        ("github", [r for r in dot_gh if r["edit_class"] != "E1"], [r for r in elk_gh if r["edit_class"] != "E1"], wt_gh),
        ("github_small_E2-E4", [r for r in dot_gh if r["edit_class"] != "E1" and gh_bucket_by_pid.get(r["pair_id"]) == "small"], [r for r in elk_gh if r["edit_class"] != "E1" and r["topology_or_bucket"] == "small"], wt_gh),
        ("github_medium_E2-E4", [r for r in dot_gh if r["edit_class"] != "E1" and gh_bucket_by_pid.get(r["pair_id"]) == "medium"], [r for r in elk_gh if r["edit_class"] != "E1" and r["topology_or_bucket"] == "medium"], wt_gh),
        ("github_large_E2-E4", [r for r in dot_gh if r["edit_class"] != "E1" and gh_bucket_by_pid.get(r["pair_id"]) == "large"], [r for r in elk_gh if r["edit_class"] != "E1" and r["topology_or_bucket"] == "large"], wt_gh),
    ]

    with (ev_dir / "tables" / "T9_runtime_and_ablation.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "dataset", "method", "n",
            "dot_calls_med", "dot_calls_p90",
            "wall_ms_med", "wall_ms_p90",
            "d_pos_e24_med", "r_order_e24_med", "delta_cross_e24_med", "q_area_dist_e24_med", "norm_hv_e24_mean",
        ])
        for ds_name, e24_d, e24_e, wt_map in t9_datasets:
            dot_methods_t9 = ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch"]
            for m in dot_methods_t9:
                is_arch = m in ("B6a_arch", "B6c_arch")
                base_k = "B6a" if m == "B6a_arch" else ("B6c_guard" if m == "B6c_arch" else ("B6c" if (m == "B6c_best" and "B6c_best" not in e24_d[0]["methods"]) else m))
                calls = [float(r["methods"][base_k]["dot_calls"]) for r in e24_d]
                wtimes = [wt_map[r["pair_id"]]["B6c_guard" if is_arch and m == "B6c_arch" else ("B6a" if is_arch else m)] for r in e24_d]
                c_st = _stats_summary(calls)
                w_st = _stats_summary(wtimes)
                if is_arch:
                    hvs = [float(r["methods"][base_k]["hv_arch"]) for r in e24_d]
                    w.writerow([
                        ds_name, m, len(e24_d),
                        round(c_st["med"] or 1.0, 1), round(c_st["p90"] or 1.0, 1),
                        round(w_st["med"] or 0.0, 1), round(w_st["p90"] or 0.0, 1),
                        "", "", "", "",
                        round(float(np.mean(hvs)), 4),
                    ])
                else:
                    ms_list = [r["methods"][base_k]["metrics"] for r in e24_d if r["methods"][base_k]["metrics"].get("ok", 0.0) > 0.5]
                    hvs = [float(r["methods"][base_k]["hv_single"]) for r in e24_d]
                    dp = _stats_summary([float(x["d_pos"]) for x in ms_list])
                    ro = _stats_summary([float(x["r_order"]) for x in ms_list if x["r_order"] is not None])
                    dc = _stats_summary([float(x["delta_cross"]) for x in ms_list])
                    ad = _stats_summary([float(x["q_area_dist"]) for x in ms_list])
                    w.writerow([
                        ds_name, m, len(e24_d),
                        round(c_st["med"] or 1.0, 1), round(c_st["p90"] or 1.0, 1),
                        round(w_st["med"] or 0.0, 1), round(w_st["p90"] or 0.0, 1),
                        round(dp["med"] or 0.0, 4), round(ro["med"] or 1.0, 4),
                        round(dc["med"] or 0.0, 1), round(ad["med"] or 0.0, 4),
                        round(float(np.mean(hvs)), 4),
                    ])
            for em in ["ELK_stateless", "ELK_model_order", "ELK_interactive"]:
                ms_list = [r[em]["metrics"] for r in e24_e if r[em]["metrics"].get("ok", 0.0) > 0.5]
                wall = _stats_summary([float(r[em]["ms"]) for r in e24_e])
                hvs = [float(r[em]["hv"]) for r in e24_e]
                dp = _stats_summary([float(x["d_pos"]) for x in ms_list])
                ro = _stats_summary([float(x["r_order"]) for x in ms_list if x["r_order"] is not None])
                dc = _stats_summary([float(x["delta_cross"]) for x in ms_list])
                ad = _stats_summary([float(x["q_area_dist"]) for x in ms_list])
                w.writerow([
                    ds_name, em, len(e24_e),
                    0.0, 0.0,
                    round(wall["med"] or 0.0, 1), round(wall["p90"] or 0.0, 1),
                    round(dp["med"] or 0.0, 4), round(ro["med"] or 1.0, 4),
                    round(dc["med"] or 0.0, 1), round(ad["med"] or 0.0, 4),
                    round(float(np.mean(hvs)), 4),
                ])

    _plot_fig8(plot_data["synthetic"], plot_data["github"], ev_dir / "figures" / "fig8_elk_vs_stabledot.svg")

    # Update env_and_versions.json with ELK version & unmapped attributes
    env_p = ev_dir / "env_and_versions.json"
    env_j = json.loads(env_p.read_text(encoding="utf-8"))
    env_j["elk_version"] = elk_ver
    env_j["elk_unmapped_dot_attrs"] = UNMAPPED_DOT_ATTRS
    env_p.write_text(json.dumps(env_j, indent=2), encoding="utf-8")

    print("Saved T8_elk_comparison.csv, T9_runtime_and_ablation.csv, fig8_elk_vs_stabledot.svg.")


if __name__ == "__main__":
    main()
