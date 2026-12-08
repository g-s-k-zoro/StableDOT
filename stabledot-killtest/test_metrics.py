#!/usr/bin/env python3
"""Unit tests for spline crossing counter, invisible edge exclusion, and stability metrics."""

import math
from metrics import (
    EdgeGeom,
    LayoutResult,
    NodeGeom,
    compute_pair_metrics,
    count_spline_crossings,
    render_dot,
)


def _seg_edge(u: str, v: str, p0, p1) -> EdgeGeom:
    xmin = min(p0[0], p1[0])
    ymin = min(p0[1], p1[1])
    xmax = max(p0[0], p1[0])
    ymax = max(p0[1], p1[1])
    length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    return EdgeGeom(u, v, [[p0, p1]], length, (xmin, ymin, xmax, ymax))


def test_two_edge_x_crossing():
    e1 = _seg_edge("a", "b", (0.0, 0.0), (10.0, 10.0))
    e2 = _seg_edge("c", "d", (0.0, 10.0), (10.0, 0.0))
    assert count_spline_crossings([e1, e2]) == 1


def test_vertex_exact_crossing_not_double_counted():
    # Polyline 1 has a vertex right at (5, 5), where Polyline 2 crosses
    e1 = EdgeGeom("a", "b", [[(0.0, 0.0), (5.0, 5.0), (10.0, 10.0)]], 14.14, (0.0, 0.0, 10.0, 10.0))
    e2 = EdgeGeom("c", "d", [[(0.0, 10.0), (5.0, 5.0), (10.0, 0.0)]], 14.14, (0.0, 0.0, 10.0, 10.0))
    assert count_spline_crossings([e1, e2]) == 1


def test_shared_endpoint_v_shape_zero_crossings():
    e1 = _seg_edge("a", "b", (0.0, 0.0), (5.0, 10.0))
    e2 = _seg_edge("a", "c", (0.0, 0.0), (2.0, 10.0))
    e3 = _seg_edge("d", "b", (10.0, 0.0), (5.0, 10.0))
    assert count_spline_crossings([e1, e2, e3]) == 0


def test_self_loop_excluded():
    e1 = EdgeGeom("a", "a", [[(0.0, 0.0), (5.0, 5.0), (0.0, 10.0)]], 10.0, (0.0, 0.0, 5.0, 10.0))
    e2 = _seg_edge("b", "c", (2.0, 0.0), (2.0, 10.0))
    assert count_spline_crossings([e1, e2]) == 0


def test_k33_synthetic_and_dot_rendered():
    # Straight-line 2-layer K_{3,3}: 3 top nodes x in {0, 1, 2}, 3 bottom nodes x in {0, 1, 2}
    # Number of crossings is C(3,2) * C(3,2) = 9
    edges = []
    for i in range(3):
        for j in range(3):
            edges.append(_seg_edge(f"a{i}", f"b{j}", (float(i), 10.0), (float(j), 0.0)))
    assert count_spline_crossings(edges) == 9

    # Real Graphviz dot-rendered 2-layer K_{3,3} (non-planar -> crossings >= 1; in 2-rank dot usually 9)
    dot_k33 = """digraph K33 {
      {rank=same; a0; a1; a2;}
      {rank=same; b0; b1; b2;}
      a0 -> b0; a0 -> b1; a0 -> b2;
      a1 -> b0; a1 -> b1; a1 -> b2;
      a2 -> b0; a2 -> b1; a2 -> b2;
    }"""
    res = render_dot(dot_k33)
    assert res.ok
    assert res.q_cross >= 1

    # Explicit 2-edge X-crossing forced in dot via {rank=same} + invis ordering
    dot_x = """digraph X {
      {rank=same; a; b;}
      {rank=same; c; d;}
      a -> b [style=invis, stabledot_invis="true"];
      c -> d [style=invis, stabledot_invis="true"];
      a -> d;
      b -> c;
    }"""
    res_x = render_dot(dot_x)
    assert res_x.ok
    assert len(res_x.visible_edges) == 2
    assert res_x.q_cross == 1


def test_invisible_edges_excluded_from_metrics():
    dot_plain = """digraph G {
      {rank=same; b; c;}
      a -> b; a -> c;
      b -> d; c -> d;
    }"""
    dot_with_invis = """digraph G {
      {rank=same; b; c;}
      a -> b; a -> c;
      b -> d; c -> d;
      b -> c [style=invis, stabledot_invis="true"];
      c -> a [style=invis, stabledot_invis="true", constraint=false];
    }"""
    r1 = render_dot(dot_plain)
    r2 = render_dot(dot_with_invis)
    assert r1.ok and r2.ok
    assert len(r1.visible_edges) == 4
    assert len(r2.visible_edges) == 4
    assert r1.q_cross == r2.q_cross == 0


def test_similarity_alignment_invariance():
    # Pure translation + 2x uniform scale should give D_pos == 0
    nodes_t = {
        "n0": NodeGeom("n0", 10.0, 100.0, 54.0, 36.0),
        "n1": NodeGeom("n1", 60.0, 100.0, 54.0, 36.0),
        "n2": NodeGeom("n2", 35.0, 20.0, 54.0, 36.0),
    }
    nodes_t1 = {
        "n0": NodeGeom("n0", 2.0 * 10.0 + 30.0, 2.0 * 100.0 - 50.0, 54.0, 36.0),
        "n1": NodeGeom("n1", 2.0 * 60.0 + 30.0, 2.0 * 100.0 - 50.0, 54.0, 36.0),
        "n2": NodeGeom("n2", 2.0 * 35.0 + 30.0, 2.0 * 20.0 - 50.0, 54.0, 36.0),
    }
    lt = LayoutResult(ok=True, nodes=nodes_t, visible_edges=[], visible_bbox=(0.0, 0.0, 100.0, 120.0),
                      ranks={"n0": 0, "n1": 0, "n2": 1}, rank_groups=[["n0", "n1"], ["n2"]])
    lt1 = LayoutResult(ok=True, nodes=nodes_t1, visible_edges=[], visible_bbox=(0.0, 0.0, 200.0, 240.0),
                       ranks={"n0": 0, "n1": 0, "n2": 1}, rank_groups=[["n0", "n1"], ["n2"]])
    m = compute_pair_metrics(lt, lt1, lt1)
    assert m["d_pos"] < 1e-9
    assert m["r_rank"] == 1.0
    assert m["r_order"] == 1.0

    # Horizontal flip of n0 and n1 should give R_order == 0.0 and D_pos > 0
    nodes_flip = {
        "n0": NodeGeom("n0", 60.0, 100.0, 54.0, 36.0),
        "n1": NodeGeom("n1", 10.0, 100.0, 54.0, 36.0),
        "n2": NodeGeom("n2", 35.0, 20.0, 54.0, 36.0),
    }
    lt_flip = LayoutResult(ok=True, nodes=nodes_flip, visible_edges=[], visible_bbox=(0.0, 0.0, 100.0, 120.0),
                           ranks={"n0": 0, "n1": 0, "n2": 1}, rank_groups=[["n1", "n0"], ["n2"]])
    m_flip = compute_pair_metrics(lt, lt_flip, lt_flip)
    assert m_flip["r_order"] == 0.0
    assert m_flip["d_pos"] > 0.1


def test_hypervolume_4d_exact():
    from evaluate import compute_hv_4d

    ref = (0.0, 0.0, 0.0, 0.0)
    # Single point (2, 3, 4, 5) -> volume = 120
    assert abs(compute_hv_4d([(2.0, 3.0, 4.0, 5.0)], ref) - 120.0) < 1e-9
    # Two points: (2, 2, 2, 2) vol 16 + (1, 1, 1, 3) adds (3-2)*1*1*1 = 1 -> 17
    pts = [(2.0, 2.0, 2.0, 2.0), (1.0, 1.0, 1.0, 3.0)]
    assert abs(compute_hv_4d(pts, ref) - 17.0) < 1e-9


def test_symmetric_distortion_and_normalized_hv_bounds():
    from metrics import normalized_pareto_vec

    # B0 layout: 100 x 100 (area=10000, AR=1.0), 1 edge length 100
    n_b0 = {
        "a": NodeGeom("a", 0.0, 100.0, 20.0, 20.0),
        "b": NodeGeom("b", 80.0, 20.0, 20.0, 20.0),
    }
    b0 = LayoutResult(
        ok=True, nodes=n_b0, visible_edges=[_seg_edge("a", "b", (0.0, 100.0), (80.0, 20.0))],
        visible_bbox=(-10.0, 10.0, 90.0, 110.0), ranks={"a": 0, "b": 1}, rank_groups=[["a"], ["b"]],
        q_cross=2, q_len_raw=100.0, q_len=1.0, q_area_raw=10000.0, q_ar_raw=1.0,
    )
    # Squished pancake: 200 x 25 (area=5000 = 0.5x B0 -> area_dist = 1.0; AR=8.0 -> ar_dist = 3.0)
    pancake = LayoutResult(
        ok=True, nodes=n_b0, visible_edges=[_seg_edge("a", "b", (0.0, 100.0), (80.0, 20.0))],
        visible_bbox=(0.0, 0.0, 200.0, 25.0), ranks={"a": 0, "b": 1}, rank_groups=[["a"], ["b"]],
        q_cross=5, q_len_raw=150.0, q_len=1.5, q_area_raw=5000.0, q_ar_raw=8.0,
    )
    m_pan = compute_pair_metrics(b0, pancake, b0)
    assert abs(m_pan["q_area"] - 0.5) < 1e-9
    assert abs(m_pan["q_area_dist"] - 1.0) < 1e-9
    assert abs(m_pan["q_ar_dist"] - 3.0) < 1e-9
    assert abs(m_pan["q_len"] - 1.5) < 1e-9

    # Bloated layout: 2.0x area -> same q_area_dist = 1.0
    bloat = LayoutResult(
        ok=True, nodes=n_b0, visible_edges=[], visible_bbox=(0.0, 0.0, 100.0, 200.0),
        ranks={"a": 0, "b": 1}, rank_groups=[["a"], ["b"]],
        q_cross=2, q_len_raw=100.0, q_len=1.0, q_area_raw=20000.0, q_ar_raw=0.5,
    )
    m_bl = compute_pair_metrics(b0, bloat, b0)
    assert abs(m_bl["q_area_dist"] - 1.0) < 1e-9

    v = normalized_pareto_vec(m_pan)
    assert v is not None
    assert all(0.0 <= x <= 1.0 for x in v)


def test_b6c_guard_avoids_b1_collapse_and_pancake():
    from methods import ArchivePoint, select_b6c_guard

    dummy = LayoutResult(ok=True, nodes={}, visible_edges=[])
    m_b1 = {"ok": 1.0, "d_pos": 0.22, "r_order": 0.60, "q_cross": 1.0, "b0_cross": 0.0, "delta_cross": 1.0, "q_area_dist": 0.0, "q_ar_dist": 0.0, "q_len": 1.0}
    m_b4 = {"ok": 1.0, "d_pos": 0.06, "r_order": 1.00, "q_cross": 34.0, "b0_cross": 0.0, "delta_cross": 34.0, "q_area_dist": 0.90, "q_ar_dist": 0.80, "q_len": 2.1}
    m_inter = {"ok": 1.0, "d_pos": 0.10, "r_order": 0.93, "q_cross": 7.0, "b0_cross": 0.0, "delta_cross": 7.0, "q_area_dist": 0.05, "q_ar_dist": 0.05, "q_len": 1.2}
    arch = [
        ArchivePoint("b1", dummy, m_b1, (), 0),
        ArchivePoint("b4", dummy, m_b4, (), 50),
        ArchivePoint("inter", dummy, m_inter, (), 30),
    ]
    chosen, tier = select_b6c_guard(arch, m_b1, m_b4)
    assert tier == "tier1"
    assert chosen.dot_src == "inter"



