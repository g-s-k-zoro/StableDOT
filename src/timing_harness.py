#!/usr/bin/env python3
"""Uniform and deployed wall-clock timing for every DOT method (feeds T9).

Two measurements per method and pair, each with time.perf_counter():

* UNIFORM block (``wall_ms``, ``search_calls``). Every method pays for the same stages
  inside the timer: parse G_t and G_{t+1}, canonicalise, emit DOT, render with ``dot``, and
  evaluate the metrics of its own output. Historical layouts (L_t) and the seed layouts
  that the search methods start from (B0 reference, B1 anchor, B4) are rendered before the
  timer starts, as in the evaluation pipeline. ``search_calls`` counts the real ``dot``
  invocations inside the block (the counter wraps ``render_dot``), so for B6a/B6c it counts
  the search loop, and for B6c it starts at the B4_prefilt render.

* DEPLOYED block (``deployed_ms``, ``deployed_calls``). Search methods only. Nothing but L_t
  is pre-rendered: the block also renders the B0 reference, the B1 anchor (canonical mode),
  and the B4 seed that a standalone run needs. Single-render baselines are unchanged.
"""

from __future__ import annotations

import os
import statistics
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stabledot-killtest"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import methods as M  # noqa: E402
import metrics as MT  # noqa: E402
from dot_io import parse_dot, serialize_dot  # noqa: E402
from real_dot_parser import parse_real_dot  # noqa: E402

METHODS = ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c"]
REPS = 3
WARMUP = 3


class _Counter:
    n = 0


_ORIG_RENDER = MT.render_dot


def _counted_render(src, *a, **k):
    _Counter.n += 1
    return _ORIG_RENDER(src, *a, **k)


M.render_dot = _counted_render  # methods.py resolves render_dot at call time


def _timed(fn: Callable[[], None]) -> Tuple[float, int]:
    _Counter.n = 0
    t0 = time.perf_counter()
    fn()
    dt = (time.perf_counter() - t0) * 1000.0
    return dt, _Counter.n


def _med(xs: List[float]) -> float:
    return float(statistics.median(xs))


def measure_pairs(pairs: List[Dict], is_real_dot: bool, preserve_raw_order: bool, gv_bin: str,
                  reps: int = REPS, progress: bool = True) -> Dict[str, Dict]:
    os.environ["STABLEDOT_DOT_BIN"] = gv_bin
    parse_fn = parse_real_dot if is_real_dot else parse_dot
    render = _counted_render

    for wp in pairs[: min(WARMUP, len(pairs))]:
        _ORIG_RENDER(Path(wp["gt1_path"]).read_text(encoding="utf-8"))

    out: Dict[str, Dict] = {}
    for idx, p in enumerate(pairs):
        gt_dot = Path(p["gt_path"]).read_text(encoding="utf-8")
        gt1_dot = Path(p["gt1_path"]).read_text(encoding="utf-8")
        pid = p["pair_id"]
        raw = preserve_raw_order
        base_raw_dot = gt1_dot if raw else None

        # ---- pre-rendered evaluation context (outside every timer) ----
        gt_c0 = parse_fn(gt_dot).canonicalize()
        gt1_c0 = parse_fn(gt1_dot).canonicalize()
        lt_raw = _ORIG_RENDER(gt_dot)
        lt_canon = _ORIG_RENDER(serialize_dot(gt_c0, sort_keys=True))
        lt_base = lt_raw if raw else lt_canon
        l_b0 = _ORIG_RENDER(gt1_dot)
        m_b0 = MT.compute_pair_metrics(lt_raw, l_b0, l_b0)
        s_b1 = serialize_dot(gt1_c0, sort_keys=True)
        l_b1 = _ORIG_RENDER(s_b1)
        cands0 = M.extract_candidate_constraints(lt_base, gt1_c0)
        s_b4, _ = M.apply_constraints(gt1_c0, cands0, {c.cid for c in cands0}, base_raw_dot=base_raw_dot)
        l_b4 = _ORIG_RENDER(s_b4)
        m_b4 = MT.compute_pair_metrics(lt_base, l_b4, l_b0)
        if raw:
            anchor_dot, anchor_lay, anchor_met = gt1_dot, l_b0, m_b0
        else:
            anchor_dot, anchor_lay = s_b1, l_b1
            anchor_met = MT.compute_pair_metrics(lt_canon, l_b1, l_b0)

        def parse_both():
            g_t = parse_fn(gt_dot).canonicalize()
            g_t1 = parse_fn(gt1_dot).canonicalize()
            return g_t, g_t1

        def b0():
            parse_both()
            lay = render(gt1_dot)
            MT.compute_pair_metrics(lt_raw, lay, l_b0)

        def b1():
            _, g1 = parse_both()
            lay = render(serialize_dot(g1, sort_keys=True))
            MT.compute_pair_metrics(lt_canon, lay, l_b0)

        def constrained(kind):
            def fn():
                g, g1 = parse_both()
                cands = M.extract_candidate_constraints(lt_base, g1)
                keep = {c.cid for c in cands if kind == "both" or c.kind == kind}
                s, _ = M.apply_constraints(g1, cands, keep, base_raw_dot=base_raw_dot)
                lay = render(s)
                MT.compute_pair_metrics(lt_base, lay, l_b0)
            return fn

        def b4_prefilt():
            g, g1 = parse_both()
            _, pf_cfg = M._build_prefilt_config(lt_base, g, g1)
            s_pf, _, _ = M.serialize_config(g1, pf_cfg, base_raw_dot=base_raw_dot)
            lay = render(s_pf)
            MT.compute_pair_metrics(lt_base, lay, l_b0)

        def b6a(seeds_prerendered: bool):
            def fn():
                g, g1 = parse_both()
                n1, n2 = M._edit_neighborhood(g, g1)
                es1, _, ed1 = M._reachability_and_edges(g1)
                n2c1 = g1.node_to_cluster()
                cands = M.extract_candidate_constraints(lt_base, g1)
                if seeds_prerendered:
                    s4, l4, m4 = s_b4, l_b4, m_b4
                    l0 = l_b0
                else:
                    l0 = render(gt1_dot)
                    s4, _ = M.apply_constraints(g1, cands, {c.cid for c in cands}, base_raw_dot=base_raw_dot)
                    l4 = render(s4)
                    m4 = MT.compute_pair_metrics(lt_base, l4, l0)
                M._run_b6a_backward(
                    lt_canon=lt_base, gt1_canon=g1, l_b0=l0, s_b4=s4, l_b4=l4, m_b4=m4, candidates=cands,
                    n1_edit=n1, n2_edit=n2, edge_set_1=es1, edges_1=ed1, n2c_1=n2c1,
                    max_calls=25, base_raw_dot=base_raw_dot,
                )
            return fn

        def b6c(seeds_prerendered: bool):
            def fn():
                g, g1 = parse_both()
                n1, _ = M._edit_neighborhood(g, g1)
                if seeds_prerendered:
                    l0, a_dot, a_lay, a_met = l_b0, anchor_dot, anchor_lay, anchor_met
                    s4, l4, m4 = s_b4, l_b4, m_b4
                else:
                    l0 = render(gt1_dot)
                    if raw:
                        a_dot, a_lay = gt1_dot, l0
                        a_met = MT.compute_pair_metrics(lt_raw, l0, l0)
                    else:
                        a_dot = serialize_dot(g1, sort_keys=True)
                        a_lay = render(a_dot)
                        a_met = MT.compute_pair_metrics(lt_canon, a_lay, l0)
                    cands = M.extract_candidate_constraints(lt_base, g1)
                    s4, _ = M.apply_constraints(g1, cands, {c.cid for c in cands}, base_raw_dot=base_raw_dot)
                    l4 = render(s4)
                    m4 = MT.compute_pair_metrics(lt_base, l4, l0)
                base_cfg, pf_cfg = M._build_prefilt_config(lt_base, g, g1)
                s_pf, pf_cnt, _ = M.serialize_config(g1, pf_cfg, base_raw_dot=base_raw_dot)
                l_pf = render(s_pf)
                m_pf = MT.compute_pair_metrics(lt_base, l_pf, l0)
                M._run_b6c_coupled(
                    lt_canon=lt_base, gt1_canon=g1, l_b0=l0,
                    s_b1=a_dot, l_b1=a_lay, m_b1=a_met,
                    s_b4=s4, l_b4=l4, m_b4=m4,
                    base_cfg=base_cfg, prefilt_cfg=pf_cfg,
                    s_pf=s_pf, l_pf=l_pf, m_pf=m_pf, pf_cnt=pf_cnt,
                    n1_edit=n1, max_calls=20, base_raw_dot=base_raw_dot,
                )
            return fn

        blocks = {
            "B0": b0, "B1": b1, "B2": constrained("order"), "B3": constrained("rank"),
            "B4": constrained("both"), "B4_prefilt": b4_prefilt,
            "B6a": b6a(True), "B6c": b6c(True),
        }
        deployed_blocks = {"B6a": b6a(False), "B6c": b6c(False)}

        res: Dict[str, Dict[str, float]] = {}
        for name, fn in blocks.items():
            runs = [_timed(fn) for _ in range(reps)]
            res[name] = {"ms": _med([r[0] for r in runs]), "calls": float(runs[0][1])}
        dep: Dict[str, Dict[str, float]] = {}
        for name, fn in deployed_blocks.items():
            runs = [_timed(fn) for _ in range(reps)]
            dep[name] = {"ms": _med([r[0] for r in runs]), "calls": float(runs[0][1])}
        for name in METHODS:
            if name not in dep:
                dep[name] = dict(res[name])  # single-render baselines: nothing extra is rendered
        out[pid] = {"uniform": res, "deployed": dep}
        if progress and ((idx + 1) % 20 == 0 or idx + 1 == len(pairs)):
            print(f"    timed {idx + 1}/{len(pairs)} pairs", flush=True)
    return out
