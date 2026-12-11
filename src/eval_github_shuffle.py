#!/usr/bin/env python3
"""Experiment 2: GitHub Declaration-Order Shuffle Control (seed=20261211, Graphviz 14.1.2).

Keeps G_t and L_t unchanged (developer-ordered reference) and shuffles top-level node
declarations, edge declarations, and intra-cluster statement order in G_{t+1} to produce
isomorphic G_{t+1}^{shuf}. Blocks that set `node [...]` defaults are pinned in place (Graphviz applies a
default only to nodes created inside its scope), and every shuffled file is asserted to have the same
effective node, edge, cluster, and rank-group attributes as the original (effective_signature()). Evaluates B0_shuf, B1, B2, B3, B4, B4_prefilt, B6a, B6c_best,
B6c_guard, Static3_{B0_shuf,B4,PF}, B6a_arch, B6c_arch on all 123 GitHub E2-E4 pairs.
Exports runs/github/github_shuffle_eval_results.json and paper_evidence/tables/T12_github_shuffle_control.csv.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import json
import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "stabledot-killtest"))
sys.path.insert(0, str(ROOT / "src"))

from evaluate import _stats_summary, _wilcoxon_paired, compute_hv_4d
from evaluate_v2 import NORM_HV_REF, _beats_prefilt, _is_collapse_to_b1, _passes_intermediate_criteria
from extra_stats import METHOD_KEYS_INTER, intermediate_cutoff_counts, nested_summary
from methods import run_all_methods
from metrics import get_graphviz_version, normalized_pareto_vec, render_dot
from real_dot_parser import parse_real_dot

GV_141 = "/home/avalopizzaro/.local/gv12/bin/dot"
SHUFFLE_SEED = 20261211


def _find_top_arrow(st: str) -> bool:
    in_q = False
    bd = 0
    hd = 0
    i = 0
    n = len(st)
    while i < n - 1:
        ch = st[i]
        if in_q:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_q = False
        elif hd > 0:
            if ch == "<":
                hd += 1
            elif ch == ">":
                hd -= 1
        else:
            if ch == '"':
                in_q = True
            elif ch == "<" and bd > 0:
                hd = 1
            elif ch == "[":
                bd += 1
            elif ch == "]":
                bd = max(0, bd - 1)
            elif bd == 0 and st[i : i + 2] == "->":
                return True
        i += 1
    return False


def _tokenize_raw_body(text: str) -> List[str]:
    stmts: List[str] = []
    buf: List[str] = []
    depth = 0
    in_q = False
    html_d = 0
    bracket_d = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if in_q:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                i += 1
                buf.append(text[i])
            elif ch == '"':
                in_q = False
            i += 1
            continue
        if html_d > 0:
            buf.append(ch)
            if ch == "<":
                html_d += 1
            elif ch == ">":
                html_d -= 1
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        if ch == "#" and (i == 0 or text[i - 1] == "\n"):
            nl = text.find("\n", i + 1)
            i = n if nl == -1 else nl + 1
            continue

        if ch == '"':
            in_q = True
            buf.append(ch)
        elif ch == "<" and bracket_d > 0:
            html_d = 1
            buf.append(ch)
        elif ch == "[":
            bracket_d += 1
            buf.append(ch)
        elif ch == "]":
            bracket_d = max(0, bracket_d - 1)
            buf.append(ch)
        elif ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth -= 1
            buf.append(ch)
            if depth == 0:
                cur = "".join(buf).strip()
                if cur.startswith("{") or cur.lower().startswith("subgraph"):
                    stmts.append(cur)
                    buf = []
        elif ch == ";" and depth == 0 and bracket_d == 0:
            s = "".join(buf).strip()
            if s:
                stmts.append(s)
            buf = []
        elif ch == "\n" and depth == 0 and bracket_d == 0:
            cur = "".join(buf).strip()
            if cur and not cur.endswith(("->", "[", ",", "=", "\\")):
                j = i + 1
                while j < n and text[j] in " \t\r\n":
                    j += 1
                if j >= n or (text[j] not in ("[", "-") and text[j : j + 2] != "->"):
                    stmts.append(cur)
                    buf = []
                else:
                    buf.append(ch)
            else:
                buf.append(ch)
        else:
            buf.append(ch)
        i += 1
    rem = "".join(buf).strip()
    if rem:
        stmts.append(rem)
    return stmts


def _split_header_body(dot_src: str) -> Tuple[str, str]:
    i = 0
    n = len(dot_src)
    while i < n:
        ch = dot_src[i]
        if ch == "/" and i + 1 < n and dot_src[i + 1] == "/":
            nl = dot_src.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
            continue
        if ch == "/" and i + 1 < n and dot_src[i + 1] == "*":
            end = dot_src.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        if ch == "{":
            break
        i += 1
    close_i = dot_src.rfind("}")
    return dot_src[: i + 1], dot_src[i + 1 : close_i]


_NODE_DEFAULT_RE = re.compile(r"(?<![A-Za-z0-9_])node\s*\[", re.IGNORECASE)


def _sets_node_defaults(block: str) -> bool:
    """True if a {...} block contains a ``node [...]`` default statement at any depth.

    Graphviz applies a default only to nodes *created* inside its scope, so moving such a
    block relative to other statements can change which defaults a node receives.  These
    blocks are treated as barriers: nothing is reordered across them.
    """
    return bool(_NODE_DEFAULT_RE.search(block))


def _shuffle_raw_block(stmts: List[str], rng: random.Random, indent: str = "  ") -> str:
    segments: List[Tuple[List[str], List[str], List[str], List[str]]] = [([], [], [], [])]
    for st in stmts:
        st_s = st.strip()
        if not st_s:
            continue
        if st_s.endswith("}") and "{" in st_s:
            b = st_s.index("{")
            pref = st_s[:b].strip()
            inner = _tokenize_raw_body(st_s[b + 1 : -1])
            barrier = _sets_node_defaults(st_s)
            if pref.lower().startswith("subgraph "):
                sh_inner = _shuffle_raw_block(inner, rng, indent + "  ")
                blk = f"{pref} {{\n{sh_inner}\n{indent}}}"
            else:
                blk = st_s
            if barrier:
                # Pinned in place: start a new segment before it, and keep it in `attrs`
                # (emitted first in its segment, in original order).
                if segments[-1][1] or segments[-1][2] or segments[-1][3]:
                    segments.append(([], [], [], []))
                segments[-1][0].append(blk)
            elif pref.lower().startswith("subgraph "):
                segments[-1][2].append(blk)
            elif _find_top_arrow(st_s):
                segments[-1][3].append(st_s + ("" if st_s.endswith(";") else ";"))
            else:
                segments[-1][2].append(st_s)
        else:
            low = st_s.lower()
            is_kw_attr = bool(re.match(r"^(graph|node|edge)\s*\[", low))
            is_kv = (
                bool(re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", st_s))
                and not _find_top_arrow(st_s)
                and "[" not in st_s.split("=", 1)[0]
            )
            if is_kw_attr or is_kv:
                if segments[-1][1] or segments[-1][2] or segments[-1][3]:
                    segments.append(([], [], [], []))
                segments[-1][0].append(st_s + ("" if st_s.endswith(";") else ";"))
            elif _find_top_arrow(st_s):
                segments[-1][3].append(st_s + ("" if st_s.endswith(";") else ";"))
            else:
                segments[-1][1].append(st_s + ("" if st_s.endswith(";") else ";"))

    out_lines: List[str] = []
    for attrs, nodes, subs, edges in segments:
        rng.shuffle(nodes)
        rng.shuffle(edges)
        for x in attrs + nodes + subs + edges:
            out_lines.append(indent + x)
    return "\n".join(out_lines)


def shuffle_dot(dot_src: str, rng: random.Random) -> str:
    hdr, body = _split_header_body(dot_src)
    stmts = _tokenize_raw_body(body)
    sh_body = _shuffle_raw_block(stmts, rng)
    return hdr + "\n" + sh_body + "\n}\n"


_LAYOUT_KEYS = {
    "pos", "bb", "lp", "xlp", "head_lp", "tail_lp", "rects", "width", "height", "vertices",
    "lwidth", "lheight",
}


def _json_clean(o: Dict) -> Dict:
    return {
        k: v for k, v in o.items()
        if k not in _LAYOUT_KEYS and not k.startswith("_")
        and k not in ("nodes", "edges", "subgraphs", "objects")
        and not (k in ("head", "tail") and isinstance(v, int))
    }


def effective_signature(dot_src: str, dot_bin: str):
    """Order-independent signature of the *effective* graph as Graphviz itself resolves it:
    per-node attributes, edge multiset with attributes, cluster attrs + members, and anonymous
    subgraph (rank=same, ...) attrs + members.  Layout output and creation-order ids are dropped.
    """
    import subprocess

    p = subprocess.run([dot_bin, "-Tjson0"], input=dot_src.encode("utf-8"), capture_output=True, timeout=120)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[:300].decode("utf-8", "replace"))
    j = json.loads(p.stdout)
    objs = j["objects"]
    name = {o["_gvid"]: o["name"] for o in objs}
    nodes, clusters, anon = {}, {}, []
    for o in objs:
        members = tuple(sorted(name[g] for g in o.get("nodes", [])))
        if o["name"].startswith("%"):
            a = _json_clean(o)
            a.pop("name", None)
            anon.append(json.dumps([a, members], sort_keys=True))
        elif "nodes" in o:
            clusters[o["name"]] = (_json_clean(o), members)
        else:
            nodes[o["name"]] = _json_clean(o)
    edges = sorted(
        (name[e["tail"]], name[e["head"]], json.dumps(_json_clean(e), sort_keys=True))
        for e in j.get("edges", [])
    )
    return (_json_clean(j), nodes, edges, clusters, sorted(anon))


def _init_worker(dot_bin: str) -> None:
    os.environ["STABLEDOT_DOT_BIN"] = dot_bin


def _eval_shuffled_pair(task: Tuple[Dict, str]) -> Dict:
    pair_info, gt1_shuf_dot = task
    gt_dot = Path(pair_info["gt_path"]).read_text(encoding="utf-8")
    gt_g = parse_real_dot(gt_dot)
    gt1_shuf_g = parse_real_dot(gt1_shuf_dot)
    if gt_g is None or gt1_shuf_g is None:
        raise RuntimeError(f"Failed parse on {pair_info['pair_id']}")

    t0 = time.time()
    outcomes = run_all_methods(
        gt_dot,
        gt1_shuf_dot,
        gt_graph=gt_g,
        gt1_graph=gt1_shuf_g,
        run_b6b=False,
        preserve_raw_order=True,
    )
    total_ms = (time.time() - t0) * 1000.0

    # Verify B0_shuf rendered cleanly (0% fail rate requirement)
    if not outcomes["B0"].layout.ok:
        raise RuntimeError(f"B0_shuf render failed on {pair_info['pair_id']}: {outcomes['B0'].layout.error}")

    method_records: Dict[str, Dict] = {}
    for mname, out in outcomes.items():
        rec = {
            "metrics": out.metrics,
            "metrics_vs_raw": out.metrics_vs_raw,
            "dot_calls": out.dot_calls,
            "active_constraints": out.active_constraints,
            "candidate_constraints": out.candidate_constraints,
            "notes": out.notes,
        }
        if mname in ("B6a", "B6c", "B6c_guard"):
            arch_vecs = [
                v for v in (normalized_pareto_vec(pt.metrics) for pt in out.pareto_archive) if v is not None
            ]
            rec["archive_size"] = len(out.pareto_archive)
            rec["archive_vecs"] = arch_vecs
            rec["archive_metrics"] = [
                {"metrics": pt.metrics, "active": pt.active_count}
                for pt in out.pareto_archive
                if pt.layout.ok
            ]
            rec["hv_arch"] = compute_hv_4d(arch_vecs, NORM_HV_REF)
            v_single = normalized_pareto_vec(out.metrics)
            rec["hv_single"] = compute_hv_4d([v_single], NORM_HV_REF) if v_single is not None else 0.0
        else:
            v = normalized_pareto_vec(out.metrics)
            rec["hv_single"] = compute_hv_4d([v], NORM_HV_REF) if v is not None else 0.0
        method_records[mname] = rec

    if "B6c" in method_records:
        method_records["B6c_best"] = method_records["B6c"]

    # Also record B1_vs_raw_Lt explicitly
    v_b1_raw = normalized_pareto_vec(method_records["B1"]["metrics_vs_raw"])
    method_records["B1_vs_raw_Lt"] = {
        "metrics": method_records["B1"]["metrics_vs_raw"],
        "dot_calls": 1,
        "active_constraints": 0,
        "candidate_constraints": 0,
        "hv_single": compute_hv_4d([v_b1_raw], NORM_HV_REF) if v_b1_raw is not None else 0.0,
    }

    static_vecs = [
        v
        for v in (normalized_pareto_vec(method_records[m]["metrics"]) for m in ("B0", "B4", "B4_prefilt"))
        if v is not None
    ]
    hv_static3 = compute_hv_4d(static_vecs, NORM_HV_REF)

    return {
        "valid": True,
        "pair_id": pair_info["pair_id"],
        "repo": pair_info["repo"],
        "edit_class": pair_info["edit_class"],
        "size_bucket": pair_info["size_bucket"],
        "wall_ms": total_ms,
        "hv_static3": hv_static3,
        "methods": method_records,
    }


def _is_shuf_hard_conflict(r: Dict) -> bool:
    m0 = r["methods"]["B0"]["metrics"]
    m4 = r["methods"]["B4"]["metrics"]
    if m0.get("ok", 0.0) < 0.5:
        return False
    b0_unstable = float(m0["d_pos"] or 0.0) >= 0.10 or (
        m0["r_order"] is not None and float(m0["r_order"]) <= 0.85
    )
    if not b0_unstable:
        return False
    if m4.get("ok", 0.0) < 0.5:
        return True
    return (
        float(m4["delta_cross"] or 0.0) >= 3.0
        or float(m4["q_area_dist"] or 0.0) >= 0.25
        or float(m4["q_len"] or 1.0) >= 1.15
    )


def _collect_slice(subset: List[Dict], mname: str) -> Dict:
    is_arch = mname in ("Static3", "B6a_arch", "B6c_arch")
    if mname == "Static3":
        hvs = [float(r["hv_static3"]) for r in subset]
        return {"is_arch": True, "n": len(subset), "norm_hv": _stats_summary(hvs)}
    if mname in ("B6a_arch", "B6c_arch"):
        src_m = "B6a" if mname == "B6a_arch" else "B6c_guard"
        hvs = [float(r["methods"][src_m]["hv_arch"]) for r in subset]
        return {"is_arch": True, "n": len(subset), "norm_hv": _stats_summary(hvs)}

    src_m = "B0" if mname == "B0_shuf" else mname
    d_pos, r_rank, r_ord, q_cross_abs, d_cross, adist, ardist, qlen, hvs = (
        [], [], [], [], [], [], [], [], []
    )
    fails = 0
    for r in subset:
        rec = r["methods"][src_m]
        m = rec["metrics"]
        hvs.append(float(rec["hv_single"]))
        if m.get("ok", 0.0) < 0.5:
            fails += 1
            continue
        d_pos.append(float(m["d_pos"]))
        r_rank.append(float(m["r_rank"]))
        if m["r_order"] is not None:
            r_ord.append(float(m["r_order"]))
        q_cross_abs.append(float(m["q_cross"]))
        d_cross.append(float(m["delta_cross"]))
        adist.append(float(m["q_area_dist"]))
        ardist.append(float(m["q_ar_dist"]))
        qlen.append(float(m["q_len"]))
    return {
        "is_arch": False,
        "n": len(subset),
        "fail_rate": fails / max(1, len(subset)),
        "d_pos": _stats_summary(d_pos),
        "r_rank": _stats_summary(r_rank),
        "r_order": _stats_summary(r_ord),
        "q_cross_abs": _stats_summary(q_cross_abs),
        "delta_cross": _stats_summary(d_cross),
        "q_area_dist": _stats_summary(adist),
        "q_ar_dist": _stats_summary(ardist),
        "q_len": _stats_summary(qlen),
        "norm_hv": _stats_summary(hvs),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables-only", action="store_true")
    tables_only = ap.parse_args().tables_only

    os.environ["STABLEDOT_DOT_BIN"] = GV_141
    manifest = json.loads((ROOT / "data_raw" / "github_pairs" / "github_manifest.json").read_text(encoding="utf-8"))
    e24_pairs = [p for p in manifest["pairs"] if p["edit_class"] != "E1"]
    assert len(e24_pairs) == 123, len(e24_pairs)

    runs_dir = ROOT / "runs" / "github"
    runs_dir.mkdir(parents=True, exist_ok=True)
    cache_path = runs_dir / "github_shuffle_eval_results.json"

    if tables_only and cache_path.exists():
        results = json.loads(cache_path.read_text(encoding="utf-8"))
        print(f"Loaded {len(results)} cached shuffle results.")
    else:
        rng = random.Random(SHUFFLE_SEED)
        tasks: List[Tuple[Dict, str]] = []
        for p in e24_pairs:
            gt1_dot = Path(p["gt1_path"]).read_text(encoding="utf-8")
            gt1_shuf = shuffle_dot(gt1_dot, rng)
            # Verify isomorphism and clean render
            g_orig = parse_real_dot(gt1_dot).canonicalize()
            g_shuf = parse_real_dot(gt1_shuf)
            l_shuf = render_dot(gt1_shuf)
            if g_shuf is None or not l_shuf.ok:
                raise RuntimeError(f"Shuffled G_{{t+1}} failed on {p['pair_id']}")
            g_shuf = g_shuf.canonicalize()
            assert set(g_orig.nodes.keys()) == set(g_shuf.nodes.keys()), p["pair_id"]
            assert len(g_orig.all_visible_edges()) == len(g_shuf.all_visible_edges()), p["pair_id"]
            assert effective_signature(gt1_dot, GV_141) == effective_signature(gt1_shuf, GV_141), (
                f"shuffle changed effective node/edge/cluster attributes on {p['pair_id']}"
            )
            tasks.append((p, gt1_shuf))

        gv_ver = get_graphviz_version(GV_141)
        print(f"Evaluating {len(tasks)} shuffled GitHub E2-E4 pairs (seed={SHUFFLE_SEED}) on {gv_ver}...")
        t0 = time.time()
        with concurrent.futures.ProcessPoolExecutor(
            max_workers=6, initializer=_init_worker, initargs=(GV_141,)
        ) as ex:
            results = list(ex.map(_eval_shuffled_pair, tasks))
        elapsed = time.time() - t0
        print(f"Completed {len(results)} shuffled pairs in {elapsed:.1f}s.")
        cache_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    hard_cases = [r for r in results if _is_shuf_hard_conflict(r)]
    nh = max(1, len(hard_cases))

    # Anti-collapse & intermediate wins
    hc = {
        "total_e24": len(results),
        "total_hard": len(hard_cases),
        "b6a_collapse": 0,
        "b6c_best_collapse": 0,
        "b6c_guard_collapse": 0,
        "prefilt_solved": 0,
        "b6a_inter_win": 0,
        "b6c_best_inter_win": 0,
        "b6c_guard_inter_win": 0,
        "b6c_guard_beats_pf": 0,
        "b6c_arch_inter_win": 0,
        "b6c_arch_beats_pf": 0,
    }
    for r in hard_cases:
        m0 = r["methods"]["B0"]["metrics"]
        m4 = r["methods"]["B4"]["metrics"]
        mpf = r["methods"]["B4_prefilt"]["metrics"]
        mb6a = r["methods"]["B6a"]["metrics"]
        mb6c = r["methods"]["B6c_best"]["metrics"]
        mg = r["methods"]["B6c_guard"]["metrics"]

        hc["b6a_collapse"] += int(_is_collapse_to_b1(mb6a, m0))
        hc["b6c_best_collapse"] += int(_is_collapse_to_b1(mb6c, m0))
        hc["b6c_guard_collapse"] += int(_is_collapse_to_b1(mg, m0))

        if _passes_intermediate_criteria(mpf, m0, m4)[0] and not _is_collapse_to_b1(mpf, m0):
            hc["prefilt_solved"] += 1
        if _passes_intermediate_criteria(mb6a, m0, m4)[0] and not _is_collapse_to_b1(mb6a, m0):
            hc["b6a_inter_win"] += 1
        if _passes_intermediate_criteria(mb6c, m0, m4)[0] and not _is_collapse_to_b1(mb6c, m0):
            hc["b6c_best_inter_win"] += 1
        if _passes_intermediate_criteria(mg, m0, m4)[0] and not _is_collapse_to_b1(mg, m0):
            hc["b6c_guard_inter_win"] += 1
            if _beats_prefilt(mg, mpf):
                hc["b6c_guard_beats_pf"] += 1

        arch_ok = False
        arch_bpf = False
        for ent in r["methods"]["B6c_guard"].get("archive_metrics", []):
            mm = ent["metrics"]
            if _is_collapse_to_b1(mm, m0):
                continue
            if _passes_intermediate_criteria(mm, m0, m4)[0]:
                arch_ok = True
                if _beats_prefilt(mm, mpf):
                    arch_bpf = True
        hc["b6c_arch_inter_win"] += int(arch_ok)
        hc["b6c_arch_beats_pf"] += int(arch_bpf)

    cut = intermediate_cutoff_counts(hard_cases, "B0", "B6c_best", prefilt_collapse_check=True)

    # Write T12_github_shuffle_control.csv
    header = [
        "section", "scope", "method_or_comparison", "n", "fail_rate",
        "d_pos_med", "d_pos_iqr", "r_order_med", "q_cross_abs_med",
        "delta_cross_med", "delta_cross_p90", "q_area_dist_med", "q_ar_dist_med", "q_len_med",
        "norm_hv_med", "norm_hv_mean",
        "value_or_wtl", "med_diff", "rank_biserial", "p_value", "ci95_lo", "ci95_hi",
    ]
    rows: List[List] = []

    methods_strat = [
        "B0_shuf", "B1", "B1_vs_raw_Lt", "B2", "B3", "B4", "B4_prefilt",
        "B6a", "B6c_best", "B6c_guard", "Static3", "B6a_arch", "B6c_arch",
    ]
    for sc_lbl, subset in [("E2-E4", results), ("HardConflicts", hard_cases)]:
        for m in methods_strat:
            st = _collect_slice(subset, m)
            if st["is_arch"]:
                rows.append([
                    "stratified", sc_lbl, m, st["n"], "",
                    "", "", "", "",
                    "", "", "", "", "",
                    round(st["norm_hv"]["med"] or 0.0, 4), round(st["norm_hv"]["mean"] or 0.0, 4),
                    "", "", "", "", "", "",
                ])
            else:
                rows.append([
                    "stratified", sc_lbl, m, st["n"], round(st["fail_rate"], 4),
                    round(st["d_pos"]["med"] or 0.0, 4), round(st["d_pos"]["iqr"] or 0.0, 4),
                    round(st["r_order"]["med"], 4) if st["r_order"]["med"] is not None else "",
                    round(st["q_cross_abs"]["med"] or 0.0, 1),
                    round(st["delta_cross"]["med"] or 0.0, 2), round(st["delta_cross"]["p90"] or 0.0, 2),
                    round(st["q_area_dist"]["med"] or 0.0, 4),
                    round(st["q_ar_dist"]["med"] or 0.0, 4),
                    round(st["q_len"]["med"] or 1.0, 4),
                    round(st["norm_hv"]["med"] or 0.0, 4), round(st["norm_hv"]["mean"] or 0.0, 4),
                    "", "", "", "", "", "",
                ])

    # Anti-collapse rows
    rows.append([
        "anti_collapse", "HardConflicts", "hard_conflict_count", len(results), "",
        "", "", "", "", "", "", "", "", "", "", "",
        f"{hc['total_hard']}/{hc['total_e24']}", "", "", "", "", "",
    ])
    for mk, cnt in [
        ("b6a_collapse_to_B0_shuf", hc["b6a_collapse"]),
        ("b6c_best_collapse_to_B0_shuf", hc["b6c_best_collapse"]),
        ("b6c_guard_collapse_to_B0_shuf", hc["b6c_guard_collapse"]),
        ("b4_prefilt_inter_win", hc["prefilt_solved"]),
        ("b6a_inter_win", hc["b6a_inter_win"]),
        ("b6c_best_inter_win", hc["b6c_best_inter_win"]),
        ("b6c_guard_inter_win", hc["b6c_guard_inter_win"]),
        ("b6c_guard_beats_prefilt", hc["b6c_guard_beats_pf"]),
        ("b6c_arch_inter_win", hc["b6c_arch_inter_win"]),
        ("b6c_arch_beats_prefilt", hc["b6c_arch_beats_pf"]),
    ]:
        rows.append([
            "anti_collapse", "HardConflicts", mk, nh, "",
            "", "", "", "", "", "", "", "", "", "", "",
            f"{cnt}/{nh} ({100*cnt/nh:.1f}%)", "", "", "", "", "",
        ])
    for ret_val, cnts in cut.items():
        for mk in METHOD_KEYS_INTER:
            c = cnts[mk]
            rows.append([
                "inter_win_cutoff", "HardConflicts", f"{mk}@{ret_val:.2f}", nh, "",
                "", "", "", "", "", "", "", "", "", "", "",
                f"{c}/{nh} ({100*c/nh:.1f}%)", "", "", "", "", "",
            ])

    # Wilcoxon & Nested Bootstrap
    for sc_lbl, subset in [("E2-E4", results), ("HardConflicts", hard_cases)]:
        hv_b0 = [float(r["methods"]["B0"]["hv_single"]) for r in subset]
        hv_b4 = [float(r["methods"]["B4"]["hv_single"]) for r in subset]
        hv_pf = [float(r["methods"]["B4_prefilt"]["hv_single"]) for r in subset]
        hv_s3 = [float(r["hv_static3"]) for r in subset]
        hv_best = [float(r["methods"]["B6c_best"]["hv_single"]) for r in subset]
        hv_guard = [float(r["methods"]["B6c_guard"]["hv_single"]) for r in subset]
        hv_6aa = [float(r["methods"]["B6a"]["hv_arch"]) for r in subset]
        hv_6ca = [float(r["methods"]["B6c_guard"]["hv_arch"]) for r in subset]

        tests = [
            ("B6c_best_vs_B0_shuf", hv_best, hv_b0),
            ("B6c_guard_vs_B0_shuf", hv_guard, hv_b0),
            ("B6c_best_vs_B4", hv_best, hv_b4),
            ("B6c_guard_vs_B4", hv_guard, hv_b4),
            ("B6c_best_vs_B4_prefilt", hv_best, hv_pf),
            ("B6c_guard_vs_B4_prefilt", hv_guard, hv_pf),
            ("B6c_guard_vs_B6c_best", hv_guard, hv_best),
            ("B4_prefilt_vs_B4", hv_pf, hv_b4),
            ("B6c_arch_vs_B6a_arch", hv_6ca, hv_6aa),
        ]
        for tk, va, vb in tests:
            wt = _wilcoxon_paired(va, vb, True)
            rows.append([
                "wilcoxon_hv", sc_lbl, tk, len(subset), "",
                "", "", "", "", "", "", "", "", "", "", "",
                f"{wt['wins']}/{wt['ties']}/{wt['losses']}", f"{wt['med_diff']:+.4f}",
                f"{wt['rbc']:+.3f}", f"{wt['p']:.4g}", "", "",
            ])

        ns = nested_summary(hv_6ca, hv_s3)
        n_ns = ns["n"]
        for lbl, key in (("strict_gain_frac", "strict"), ("gain_ge_0.01", "ge_001"), ("gain_ge_0.05", "ge_005")):
            rows.append([
                "nested_gain", sc_lbl, f"B6c_arch_vs_Static3_{lbl}", n_ns, "",
                "", "", "", "", "", "", "", "", "", "", "",
                f"{ns[key]}/{n_ns} ({100*ns[key]/max(1,n_ns):.1f}%)", "", "", "", "", "",
            ])
        rows.append([
            "nested_gain", sc_lbl, "B6c_arch_vs_Static3_negative_diffs", n_ns, "",
            "", "", "", "", "", "", "", "", "", "", "",
            f"{ns['n_negative']}/{n_ns}", "", "", "", "", "",
        ])
        rows.append([
            "nested_gain", sc_lbl, "B6c_arch_vs_Static3_mean_dHV", n_ns, "",
            "", "", "", "", "", "", "", "", "", "", "",
            f"{ns['mean']:.4f}", "", "", "", f"{ns['mean_ci'][0]:.4f}", f"{ns['mean_ci'][1]:.4f}",
        ])
        rows.append([
            "nested_gain", sc_lbl, "B6c_arch_vs_Static3_median_dHV", n_ns, "",
            "", "", "", "", "", "", "", "", "", "", "",
            f"{ns['median']:.4f}", "", "", "", f"{ns['median_ci'][0]:.4f}", f"{ns['median_ci'][1]:.4f}",
        ])

    out_csv = ROOT / "paper_evidence" / "tables" / "T12_github_shuffle_control.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)

    print(f"\nWrote {out_csv} ({len(rows)} rows)")
    print(f"Hard conflicts (vs B0_shuf): {len(hard_cases)}/{len(results)}")
    print(f"Collapse-to-B0_shuf: best={hc['b6c_best_collapse']}/{nh}, guard={hc['b6c_guard_collapse']}/{nh}")
    print(f"Inter wins @50/@60/@70 (guard): {cut[0.50]['b6c_guard']}/{cut[0.60]['b6c_guard']}/{cut[0.70]['b6c_guard']} (arch={cut[0.60]['b6c_arch']})")


if __name__ == "__main__":
    main()
