#!/usr/bin/env python3
"""Black-box Graphviz dot -Tjson renderer, Bézier spline crossing counter, and layout metrics."""

from __future__ import annotations

import json
import math
import os
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

import numpy as np


@dataclass
class NodeGeom:
    name: str
    x: float
    y: float
    w: float
    h: float


@dataclass
class EdgeGeom:
    src_name: str
    dst_name: str
    polylines: List[List[Tuple[float, float]]]
    length: float
    bbox: Tuple[float, float, float, float]


@dataclass
class LayoutResult:
    ok: bool
    error: str = ""
    nodes: Dict[str, NodeGeom] = None  # type: ignore
    visible_edges: List[EdgeGeom] = None  # type: ignore
    visible_bbox: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    ranks: Dict[str, int] = None  # type: ignore
    rank_groups: List[List[str]] = None  # type: ignore
    q_cross: int = 0
    q_len_raw: float = 0.0
    q_len: float = 0.0
    q_area_raw: float = 0.0
    q_ar_raw: float = 1.0
    crossing_nodes: Set[str] = field(default_factory=set)
    crossing_node_counts: Dict[str, int] = field(default_factory=dict)
    crossing_edge_pairs: List[Tuple[Tuple[str, str], Tuple[str, str], int]] = field(default_factory=list)
    rankdir: str = "TB"
    order_coords: Dict[str, float] = field(default_factory=dict)
    node_shapes: Dict[str, str] = field(default_factory=dict)


def get_dot_bin() -> str:
    return os.environ.get("STABLEDOT_DOT_BIN", "dot")


def get_graphviz_version(dot_bin: Optional[str] = None) -> str:
    proc = subprocess.run([dot_bin or get_dot_bin(), "-V"], capture_output=True, text=True, timeout=5.0)
    return (proc.stdout + proc.stderr).strip()


def _parse_xy(token: str) -> Tuple[float, float]:
    xs, ys = token.split(",")
    return float(xs), float(ys)


def _sample_cubic_bezier(
    p0: Tuple[float, float],
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    p3: Tuple[float, float],
    steps: int = 20,
) -> List[Tuple[float, float]]:
    pts: List[Tuple[float, float]] = []
    for k in range(steps + 1):
        t = k / steps
        mt = 1.0 - t
        mt2 = mt * mt
        t2 = t * t
        c0 = mt2 * mt
        c1 = 3.0 * mt2 * t
        c2 = 3.0 * mt * t2
        c3 = t2 * t
        x = c0 * p0[0] + c1 * p1[0] + c2 * p2[0] + c3 * p3[0]
        y = c0 * p0[1] + c1 * p1[1] + c2 * p2[1] + c3 * p3[1]
        pts.append((x, y))
    return pts


def parse_spline_pos(pos_str: str, steps_per_piece: int = 20) -> List[List[Tuple[float, float]]]:
    """Parse Graphviz edge `pos` attribute into dense discretized polylines."""
    polylines: List[List[Tuple[float, float]]] = []
    for part in pos_str.strip().split(";"):
        part = part.strip()
        if not part:
            continue
        tokens = part.split()
        start_pt: Optional[Tuple[float, float]] = None
        end_pt: Optional[Tuple[float, float]] = None
        ctrl: List[Tuple[float, float]] = []
        for tok in tokens:
            if tok.startswith("s,"):
                start_pt = _parse_xy(tok[2:])
            elif tok.startswith("e,"):
                end_pt = _parse_xy(tok[2:])
            else:
                ctrl.append(_parse_xy(tok))

        poly: List[Tuple[float, float]] = []
        if start_pt is not None:
            poly.append(start_pt)

        if len(ctrl) >= 4 and (len(ctrl) - 1) % 3 == 0:
            n_pieces = (len(ctrl) - 1) // 3
            for i in range(n_pieces):
                seg_pts = _sample_cubic_bezier(
                    ctrl[3 * i], ctrl[3 * i + 1], ctrl[3 * i + 2], ctrl[3 * i + 3], steps=steps_per_piece
                )
                if not poly:
                    poly.extend(seg_pts)
                else:
                    if poly[-1] == seg_pts[0]:
                        poly.extend(seg_pts[1:])
                    else:
                        poly.extend(seg_pts)
        else:
            for pt in ctrl:
                if not poly or poly[-1] != pt:
                    poly.append(pt)

        if end_pt is not None and (not poly or poly[-1] != end_pt):
            poly.append(end_pt)

        if len(poly) >= 2:
            polylines.append(poly)
    return polylines


def _polyline_length(poly: List[Tuple[float, float]]) -> float:
    total = 0.0
    for i in range(len(poly) - 1):
        dx = poly[i + 1][0] - poly[i][0]
        dy = poly[i + 1][1] - poly[i][1]
        total += math.hypot(dx, dy)
    return total


def _segments_intersect(
    a: Tuple[float, float],
    b: Tuple[float, float],
    c: Tuple[float, float],
    d: Tuple[float, float],
    allow_end_1: bool,
    allow_end_2: bool,
) -> bool:
    """Test non-collinear intersection between segments (a,b) and (c,d) using half-open interior semantics."""
    # Quick AABB reject
    if max(a[0], b[0]) < min(c[0], d[0]) or max(c[0], d[0]) < min(a[0], b[0]):
        return False
    if max(a[1], b[1]) < min(c[1], d[1]) or max(c[1], d[1]) < min(a[1], b[1]):
        return False

    abx = b[0] - a[0]
    aby = b[1] - a[1]
    cdx = d[0] - c[0]
    cdy = d[1] - c[1]
    denom = abx * cdy - aby * cdx
    if abs(denom) < 1e-12:
        return False

    acx = c[0] - a[0]
    acy = c[1] - a[1]
    t = (acx * cdy - acy * cdx) / denom
    u = (acx * aby - acy * abx) / denom

    t_ok = (0.0 <= t <= 1.0) if allow_end_1 else (0.0 <= t < 1.0)
    u_ok = (0.0 <= u <= 1.0) if allow_end_2 else (0.0 <= u < 1.0)
    return t_ok and u_ok


def count_spline_crossings_detailed(
    edges: List[EdgeGeom],
) -> Tuple[int, Set[str], Dict[str, int], List[Tuple[Tuple[str, str], Tuple[str, str], int]]]:
    """Count visible spline-spline crossings with per-node and per-edge-pair incidence."""
    n = len(edges)
    crossings = 0
    crossing_nodes: Set[str] = set()
    node_counts: Dict[str, int] = {}
    edge_pairs: List[Tuple[Tuple[str, str], Tuple[str, str], int]] = []

    # Precompute per-edge segment NumPy arrays for fast vectorized AABB pruning
    seg_data: List[Optional[Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, List[bool]]]] = []
    for e in edges:
        if e.src_name == e.dst_name or not e.polylines:
            seg_data.append(None)
            continue
        ax_l: List[float] = []
        ay_l: List[float] = []
        bx_l: List[float] = []
        by_l: List[float] = []
        last_l: List[bool] = []
        for p in e.polylines:
            m = len(p) - 1
            for k in range(m):
                ax_l.append(p[k][0])
                ay_l.append(p[k][1])
                bx_l.append(p[k + 1][0])
                by_l.append(p[k + 1][1])
                last_l.append(k == m - 1)
        if not ax_l:
            seg_data.append(None)
            continue
        ax = np.asarray(ax_l, dtype=np.float64)
        ay = np.asarray(ay_l, dtype=np.float64)
        bx = np.asarray(bx_l, dtype=np.float64)
        by = np.asarray(by_l, dtype=np.float64)
        xmin = np.minimum(ax, bx)
        xmax = np.maximum(ax, bx)
        ymin = np.minimum(ay, by)
        ymax = np.maximum(ay, by)
        seg_data.append((ax, ay, bx, by, xmin, xmax, ymin, ymax, last_l))

    for i in range(n):
        sd1 = seg_data[i]
        if sd1 is None:
            continue
        e1 = edges[i]
        bb1 = e1.bbox
        ax1, ay1, bx1, by1, xmin1, xmax1, ymin1, ymax1, last1 = sd1
        for j in range(i + 1, n):
            sd2 = seg_data[j]
            if sd2 is None:
                continue
            e2 = edges[j]
            # Exclude edges sharing source or target endpoint
            if (
                e1.src_name == e2.src_name
                or e1.src_name == e2.dst_name
                or e1.dst_name == e2.src_name
                or e1.dst_name == e2.dst_name
            ):
                continue
            bb2 = e2.bbox
            if bb1[2] < bb2[0] or bb2[2] < bb1[0] or bb1[3] < bb2[1] or bb2[3] < bb1[1]:
                continue
            ax2, ay2, bx2, by2, xmin2, xmax2, ymin2, ymax2, last2 = sd2
            mask = (
                (xmax1[:, None] >= xmin2[None, :])
                & (xmax2[None, :] >= xmin1[:, None])
                & (ymax1[:, None] >= ymin2[None, :])
                & (ymax2[None, :] >= ymin1[:, None])
            )
            rows, cols = np.nonzero(mask)
            if len(rows) == 0:
                continue
            pair_hits = 0
            for r, c_idx in zip(rows.tolist(), cols.tolist()):
                if _segments_intersect(
                    (float(ax1[r]), float(ay1[r])),
                    (float(bx1[r]), float(by1[r])),
                    (float(ax2[c_idx]), float(ay2[c_idx])),
                    (float(bx2[c_idx]), float(by2[c_idx])),
                    last1[r],
                    last2[c_idx],
                ):
                    crossings += 1
                    pair_hits += 1
            if pair_hits > 0:
                for nd in (e1.src_name, e1.dst_name, e2.src_name, e2.dst_name):
                    crossing_nodes.add(nd)
                    node_counts[nd] = node_counts.get(nd, 0) + pair_hits
                edge_pairs.append(((e1.src_name, e1.dst_name), (e2.src_name, e2.dst_name), pair_hits))
    edge_pairs.sort(key=lambda x: (-x[2], x[0], x[1]))
    return crossings, crossing_nodes, node_counts, edge_pairs


def count_spline_crossings_with_nodes(edges: List[EdgeGeom]) -> Tuple[int, Set[str]]:
    c, cn, _, _ = count_spline_crossings_detailed(edges)
    return c, cn


def count_spline_crossings(edges: List[EdgeGeom]) -> int:
    """Count visible spline-spline crossings, excluding self-loops and shared-endpoint pairs."""
    c, _ = count_spline_crossings_with_nodes(edges)
    return c


def cluster_ranks(
    nodes: Dict[str, NodeGeom], tol_pt: float = 5.0, rankdir: str = "TB"
) -> Tuple[Dict[str, int], List[List[str]], Dict[str, float]]:
    """Cluster node primary-axis coordinates into discrete ranks and order-axis coords."""
    if not nodes:
        return {}, [], {}
    rd = rankdir.upper()
    if rd == "LR":
        key_fn = lambda nd: (nd.x, -nd.y, nd.name)
        prim = lambda nd: nd.x
        sec = lambda nd: -nd.y
    elif rd == "RL":
        key_fn = lambda nd: (-nd.x, -nd.y, nd.name)
        prim = lambda nd: -nd.x
        sec = lambda nd: -nd.y
    elif rd == "BT":
        key_fn = lambda nd: (nd.y, nd.x, nd.name)
        prim = lambda nd: nd.y
        sec = lambda nd: nd.x
    else:  # TB default
        key_fn = lambda nd: (-nd.y, nd.x, nd.name)
        prim = lambda nd: -nd.y
        sec = lambda nd: nd.x

    ordered = sorted(nodes.values(), key=key_fn)
    groups: List[List[NodeGeom]] = []
    cur_group: List[NodeGeom] = [ordered[0]]
    cur_p_sum = prim(ordered[0])

    for nd in ordered[1:]:
        mean_p = cur_p_sum / len(cur_group)
        if abs(prim(nd) - mean_p) <= tol_pt:
            cur_group.append(nd)
            cur_p_sum += prim(nd)
        else:
            groups.append(cur_group)
            cur_group = [nd]
            cur_p_sum = prim(nd)
    groups.append(cur_group)

    ranks: Dict[str, int] = {}
    rank_groups: List[List[str]] = []
    order_coords: Dict[str, float] = {}
    for r_idx, grp in enumerate(groups):
        grp_sorted = sorted(grp, key=lambda nd: (sec(nd), nd.name))
        names: List[str] = []
        for nd in grp_sorted:
            ranks[nd.name] = r_idx
            order_coords[nd.name] = sec(nd)
            names.append(nd.name)
        rank_groups.append(names)
    return ranks, rank_groups, order_coords


def render_dot(dot_src: str, timeout: float = 5.0, steps_per_piece: int = 20) -> LayoutResult:
    """Run `dot -Tjson` with strict timeout and parse visible nodes, splines, and readability metrics."""
    try:
        proc = subprocess.run(
            [get_dot_bin(), "-Tjson"],
            input=dot_src,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return LayoutResult(ok=False, error="timeout")
    except Exception as exc:
        return LayoutResult(ok=False, error=str(exc))

    if proc.returncode != 0:
        return LayoutResult(ok=False, error=proc.stderr.strip() or f"returncode={proc.returncode}")

    try:
        j = json.loads(proc.stdout)
    except Exception as exc:
        return LayoutResult(ok=False, error=f"json_parse_error: {exc}")

    gvid_to_name: Dict[int, str] = {}
    nodes: Dict[str, NodeGeom] = {}
    node_shapes: Dict[str, str] = {}
    for obj in j.get("objects", []):
        gvid = obj.get("_gvid")
        name = obj.get("name", "")
        # Subgraphs/clusters have "nodes" or "subgraphs" or start with "cluster" without being a node
        if "nodes" in obj or "subgraphs" in obj:
            continue
        if "pos" not in obj:
            continue
        if gvid is not None:
            gvid_to_name[int(gvid)] = name
        x, y = _parse_xy(obj["pos"])
        w = float(obj.get("width", 0.75)) * 72.0
        h = float(obj.get("height", 0.5)) * 72.0
        nodes[name] = NodeGeom(name=name, x=x, y=y, w=w, h=h)
        if "shape" in obj:
            node_shapes[name] = str(obj["shape"])

    visible_edges: List[EdgeGeom] = []
    for e in j.get("edges", []):
        if e.get("stabledot_invis") == "true" or e.get("style") == "invis":
            continue
        if "pos" not in e:
            continue
        tail_id = int(e["tail"])
        head_id = int(e["head"])
        src_name = gvid_to_name.get(tail_id, str(tail_id))
        dst_name = gvid_to_name.get(head_id, str(head_id))
        polylines = parse_spline_pos(e["pos"], steps_per_piece=steps_per_piece)
        if not polylines:
            continue
        length = sum(_polyline_length(p) for p in polylines)
        xs = [pt[0] for p in polylines for pt in p]
        ys = [pt[1] for p in polylines for pt in p]
        bbox = (min(xs), min(ys), max(xs), max(ys))
        visible_edges.append(
            EdgeGeom(src_name=src_name, dst_name=dst_name, polylines=polylines, length=length, bbox=bbox)
        )

    # Visible bounding box over visible nodes + visible edge polylines
    if nodes:
        xmin = min(nd.x - nd.w * 0.5 for nd in nodes.values())
        xmax = max(nd.x + nd.w * 0.5 for nd in nodes.values())
        ymin = min(nd.y - nd.h * 0.5 for nd in nodes.values())
        ymax = max(nd.y + nd.h * 0.5 for nd in nodes.values())
        for eg in visible_edges:
            xmin = min(xmin, eg.bbox[0])
            ymin = min(ymin, eg.bbox[1])
            xmax = max(xmax, eg.bbox[2])
            ymax = max(ymax, eg.bbox[3])
        vis_bb = (xmin, ymin, xmax, ymax)
    else:
        vis_bb = (0.0, 0.0, 0.0, 0.0)

    rankdir = str(j.get("rankdir", "TB")).upper()
    ranks, rank_groups, order_coords = cluster_ranks(nodes, tol_pt=5.0, rankdir=rankdir)
    q_cross, crossing_nodes, crossing_node_counts, crossing_edge_pairs = count_spline_crossings_detailed(visible_edges)
    q_len_raw = sum(eg.length for eg in visible_edges)
    mean_node_size = (
        sum(math.sqrt(nd.w * nd.h) for nd in nodes.values()) / len(nodes) if nodes else 44.0
    )
    q_len = q_len_raw / (max(1, len(nodes)) * max(1.0, mean_node_size))
    w_bb = max(1.0, vis_bb[2] - vis_bb[0])
    h_bb = max(1.0, vis_bb[3] - vis_bb[1])
    q_area_raw = w_bb * h_bb
    q_ar_raw = w_bb / h_bb

    return LayoutResult(
        ok=True,
        nodes=nodes,
        visible_edges=visible_edges,
        visible_bbox=vis_bb,
        ranks=ranks,
        rank_groups=rank_groups,
        q_cross=q_cross,
        q_len_raw=q_len_raw,
        q_len=q_len,
        q_area_raw=q_area_raw,
        q_ar_raw=q_ar_raw,
        crossing_nodes=crossing_nodes,
        crossing_node_counts=crossing_node_counts,
        crossing_edge_pairs=crossing_edge_pairs,
        rankdir=rankdir,
        order_coords=order_coords,
        node_shapes=node_shapes,
    )


def per_node_aligned_disp(lt: LayoutResult, lt1: LayoutResult) -> Dict[str, float]:
    """Compute per-surviving-node aligned displacement normalized by diag(lt)."""
    if not lt.ok or not lt1.ok:
        return {}
    surviving = sorted(set(lt.nodes.keys()) & set(lt1.nodes.keys()))
    if len(surviving) < 2:
        return {n: 0.0 for n in surviving}
    bb = lt.visible_bbox
    diag_lt = max(1e-6, math.hypot(bb[2] - bb[0], bb[3] - bb[1]))
    P = np.array([[lt.nodes[n].x, lt.nodes[n].y] for n in surviving], dtype=float)
    Q = np.array([[lt1.nodes[n].x, lt1.nodes[n].y] for n in surviving], dtype=float)
    p_mean = P.mean(axis=0)
    q_mean = Q.mean(axis=0)
    Pc = P - p_mean
    Qc = Q - q_mean
    denom = float(np.sum(Qc ** 2))
    s = max(float(np.sum(Pc * Qc)) / denom, 1e-6) if denom > 1e-9 else 1.0
    Q_aligned = s * Q + (p_mean - s * q_mean)
    dists = np.linalg.norm(P - Q_aligned, axis=1) / diag_lt
    return {n: float(d) for n, d in zip(surviving, dists)}


def render_svg(dot_src: str, timeout: float = 5.0) -> Optional[str]:
    try:
        proc = subprocess.run(
            [get_dot_bin(), "-Tsvg"],
            input=dot_src,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        if proc.returncode == 0:
            return proc.stdout
    except Exception:
        pass
    return None


def compute_pair_metrics(
    lt: LayoutResult,
    lt1: LayoutResult,
    b0_lt1: Optional[LayoutResult] = None,
) -> Dict[str, Optional[float]]:
    """Compute stability (relative to lt) and readability (relative to b0_lt1) metrics."""
    if not lt.ok or not lt1.ok:
        return {
            "ok": 0.0,
            "d_pos": None,
            "d_raw": None,
            "r_rank": None,
            "r_order": None,
            "order_pairs": 0,
            "q_cross": None,
            "b0_cross": None,
            "delta_cross": None,
            "rel_delta_cross": None,
            "q_len": None,
            "q_len_norm": None,
            "rel_delta_len": None,
            "q_area": None,
            "q_area_dist": None,
            "q_ar_dist": None,
            "q_area_raw": None,
        }

    surviving = sorted(set(lt.nodes.keys()) & set(lt1.nodes.keys()))
    bb = lt.visible_bbox
    diag_lt = math.hypot(bb[2] - bb[0], bb[3] - bb[1])
    if diag_lt < 1e-6:
        diag_lt = 1.0

    if len(surviving) >= 2:
        P = np.array([[lt.nodes[n].x, lt.nodes[n].y] for n in surviving], dtype=float)
        Q = np.array([[lt1.nodes[n].x, lt1.nodes[n].y] for n in surviving], dtype=float)
        d_raw = float(np.sqrt(np.mean(np.sum((P - Q) ** 2, axis=1)))) / diag_lt

        p_mean = P.mean(axis=0)
        q_mean = Q.mean(axis=0)
        Pc = P - p_mean
        Qc = Q - q_mean
        denom = float(np.sum(Qc ** 2))
        if denom > 1e-9:
            s_opt = float(np.sum(Pc * Qc)) / denom
            s = max(s_opt, 1e-6)
        else:
            s = 1.0
        t_vec = p_mean - s * q_mean
        Q_aligned = s * Q + t_vec
        d_pos = float(np.sqrt(np.mean(np.sum((P - Q_aligned) ** 2, axis=1)))) / diag_lt
    elif len(surviving) == 1:
        n0 = surviving[0]
        d_raw = math.hypot(lt.nodes[n0].x - lt1.nodes[n0].x, lt.nodes[n0].y - lt1.nodes[n0].y) / diag_lt
        d_pos = 0.0
    else:
        d_raw = 0.0
        d_pos = 0.0

    # Rank Retention (R_rank) and Horizontal Order Preservation (R_order)
    rank_matches = 0
    rank_total = 0
    order_matches = 0
    order_total = 0

    m = len(surviving)
    for i in range(m):
        u = surviving[i]
        ru_t = lt.ranks[u]
        ru_1 = lt1.ranks[u]
        xu_t = lt.order_coords[u] if lt.order_coords else lt.nodes[u].x
        xu_1 = lt1.order_coords[u] if lt1.order_coords else lt1.nodes[u].x
        for j in range(i + 1, m):
            v = surviving[j]
            rv_t = lt.ranks[v]
            rv_1 = lt1.ranks[v]
            xv_t = lt.order_coords[v] if lt.order_coords else lt.nodes[v].x
            xv_1 = lt1.order_coords[v] if lt1.order_coords else lt1.nodes[v].x
            rel_t = 0 if ru_t == rv_t else (-1 if ru_t < rv_t else 1)
            rel_1 = 0 if ru_1 == rv_1 else (-1 if ru_1 < rv_1 else 1)
            rank_total += 1
            if rel_t == rel_1:
                rank_matches += 1

            if ru_t == rv_t and abs(xu_t - xv_t) > 1e-3:
                if abs(ru_1 - rv_1) <= 1:
                    order_total += 1
                    if abs(xu_1 - xv_1) > 1e-6 and ((xu_t < xv_t) == (xu_1 < xv_1)):
                        order_matches += 1

    r_rank = (rank_matches / rank_total) if rank_total > 0 else 1.0
    r_order: Optional[float] = (order_matches / order_total) if order_total > 0 else None

    if b0_lt1 is not None and b0_lt1.ok:
        b0_cross = b0_lt1.q_cross
        b0_len_raw = b0_lt1.q_len_raw
        b0_area = b0_lt1.q_area_raw
        b0_ar = b0_lt1.q_ar_raw
        delta_cross = float(lt1.q_cross - b0_cross)
        rel_delta_cross = (lt1.q_cross - b0_cross) / max(1, b0_cross)
        q_len_ratio = lt1.q_len_raw / max(1.0, b0_len_raw) if b0_len_raw > 1.0 else 1.0
        rel_delta_len = q_len_ratio - 1.0
        q_area = lt1.q_area_raw / max(1.0, b0_area)
        q_area_dist = abs(math.log2(max(1e-6, q_area)))
        q_ar_ratio = lt1.q_ar_raw / max(1e-6, b0_ar)
        q_ar_dist = abs(math.log2(max(1e-6, q_ar_ratio)))
    else:
        b0_cross = lt1.q_cross
        delta_cross = 0.0
        rel_delta_cross = 0.0
        q_len_ratio = 1.0
        rel_delta_len = 0.0
        q_area = 1.0
        q_area_dist = 0.0
        q_ar_dist = 0.0

    return {
        "ok": 1.0,
        "d_pos": d_pos,
        "d_raw": d_raw,
        "r_rank": r_rank,
        "r_order": r_order,
        "order_pairs": order_total,
        "q_cross": float(lt1.q_cross),
        "b0_cross": float(b0_cross),
        "delta_cross": delta_cross,
        "rel_delta_cross": rel_delta_cross,
        "q_len": q_len_ratio,
        "q_len_norm": lt1.q_len,
        "rel_delta_len": rel_delta_len,
        "q_area": q_area,
        "q_area_dist": q_area_dist,
        "q_ar_dist": q_ar_dist,
        "q_area_raw": lt1.q_area_raw,
    }


def normalized_pareto_vec(m: Dict[str, Optional[float]]) -> Optional[Tuple[float, float, float, float]]:
    """Strict [0, 1]^4 normalized maximization objective vector with reference point (0, 0, 0, 0)."""
    if m.get("ok", 0.0) < 0.5:
        return None
    d_pos = float(m["d_pos"] or 0.0)
    s_pos = max(0.0, min(1.0, 1.0 - d_pos / 0.35))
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
