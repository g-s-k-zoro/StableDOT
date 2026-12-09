#!/usr/bin/env python3
"""Run the 4 Diagnostic Constraint-Semantics Probes on both Graphviz 2.43.0 and 14.1.2."""

from __future__ import annotations

import csv
import json
import os
import subprocess
from pathlib import Path
from typing import Dict, Optional, Tuple


def run_probe(dot_bin: str, dot_src: str) -> Tuple[Optional[Dict[str, Tuple[float, float]]], int, str]:
    proc = subprocess.run([dot_bin, "-Tjson"], input=dot_src, text=True, capture_output=True, timeout=5)
    if proc.returncode != 0 or not proc.stdout.strip():
        return None, proc.returncode, proc.stderr.strip()
    j = json.loads(proc.stdout)
    out: Dict[str, Tuple[float, float]] = {}
    for o in j.get("objects", []):
        if "nodes" in o or "subgraphs" in o or "pos" not in o:
            continue
        xs, ys = o["pos"].split(",")
        out[o["name"]] = (round(float(xs), 1), round(float(ys), 1))
    return out, proc.returncode, proc.stderr.strip()


def probe_version(dot_bin: str) -> Tuple[str, list]:
    v = subprocess.run([dot_bin, "-V"], capture_output=True, text=True, timeout=5)
    ver = (v.stdout + v.stderr).strip()

    # Probe 1: constraint=false
    p1_src = """digraph G {
      top -> b; top -> c; b -> bot; c -> bot;
      {rank=same; c; b;}
      c -> b [style=invis, constraint=false];
    }"""
    p1, rc1, err1 = run_probe(dot_bin, p1_src)
    p1_ok = p1 is not None and p1["c"][0] < p1["b"][0]

    # Probe 2: Bare style=invis (no rank=same, no minlen=0)
    p2_src = """digraph G {
      top -> b; top -> c; b -> bot; c -> bot;
      c -> b [style=invis];
    }"""
    p2, rc2, err2 = run_probe(dot_bin, p2_src)
    p2_vert_pushed = p2 is not None and p2["c"][1] > p2["b"][1]

    # Probe 3a: minlen=0 (no rank=same) on same-rank diamond
    p3a_src = """digraph G {
      top -> b; top -> c; b -> bot; c -> bot;
      c -> b [style=invis, minlen=0];
    }"""
    p3a, rc3a, _ = run_probe(dot_bin, p3a_src)
    p3a_ordered = p3a is not None and (p3a["c"][0] < p3a["b"][0]) and (abs(p3a["c"][1] - p3a["b"][1]) < 5.0)

    # Probe 3b: minlen=0 when b is naturally 1 rank above c
    p3b_src = """digraph G {
      top -> b; top -> mid; mid -> c; b -> bot; c -> bot;
      b -> c [style=invis, minlen=0];
    }"""
    p3b, rc3b, _ = run_probe(dot_bin, p3b_src)
    p3b_ordered = p3b is not None and p3b["b"][0] < p3b["c"][0]

    # Probe 4a: Cross-cluster rank=same WITHOUT newrank=true
    p4a_src = """digraph G {
      subgraph cluster_0 { a1 -> a2 -> a3; }
      subgraph cluster_1 { b1 -> b2; }
      {rank=same; a2; b1;}
    }"""
    p4a, rc4a, err4a = run_probe(dot_bin, p4a_src)

    # Probe 4b: Cross-cluster rank=same WITH newrank=true
    p4b_src = """digraph G {
      newrank=true;
      subgraph cluster_0 { a1 -> a2 -> a3; }
      subgraph cluster_1 { b1 -> b2; }
      {rank=same; a2; b1;}
    }"""
    p4b, rc4b, err4b = run_probe(dot_bin, p4b_src)
    p4b_fixed = p4b is not None and (p4b["a1"][1] > p4b["a2"][1] > p4b["a3"][1]) and (abs(p4b["a2"][1] - p4b["b1"][1]) < 5.0)

    # Probe 4c: Inter-cluster flat ordering with newrank=true vs false
    p4c_nr_on = """digraph G {
      newrank=true;
      subgraph cluster_0 { a1 -> a2; }
      subgraph cluster_1 { b1 -> b2; }
      root -> a1; root -> b1;
      {rank=same; b1; a1;}
      b1 -> a1 [style=invis, minlen=0];
    }"""
    p4c_nr_off = """digraph G {
      subgraph cluster_0 { a1 -> a2; }
      subgraph cluster_1 { b1 -> b2; }
      root -> a1; root -> b1;
      {rank=same; b1; a1;}
      b1 -> a1 [style=invis, minlen=0];
    }"""
    r4c_on, rc4c_on, _ = run_probe(dot_bin, p4c_nr_on)
    r4c_off, rc4c_off, _ = run_probe(dot_bin, p4c_nr_off)
    inter_swapped_on = r4c_on is not None and r4c_on["b1"][0] < r4c_on["a1"][0]
    inter_swapped_off = r4c_off is not None and r4c_off["b1"][0] < r4c_off["a1"][0]

    # Probe 4d: Intra-cluster ordering WITH newrank=true
    p4d_src = """digraph G {
      newrank=true;
      subgraph cluster_0 {
        a1 -> a2; a1 -> a3;
        {rank=same; a3; a2;}
        a3 -> a2 [style=invis, minlen=0];
      }
      subgraph cluster_1 { b1 -> b2; }
    }"""
    r4d, rc4d, _ = run_probe(dot_bin, p4d_src)
    intra_ok = r4d is not None and r4d["a3"][0] < r4d["a2"][0]

    # Probe 5: record / Mrecord nodes. Three cases separate what fails and why.
    #   P5a: an invisible minlen=0 flat edge between two record nodes that are otherwise unconnected.
    #   P5b: {rank=same} on two unconnected record nodes.
    #   P5c: {rank=same} on two record nodes that an existing edge connects (the edge becomes flat).
    # Each probe is also run on shape=Mrecord, and P5c on ellipse nodes as a control.
    def _rec(shape: str, extra: str) -> str:
        return (f'digraph G {{ node [shape={shape}]; x -> a; x -> b; '
                f'a [label="{{a1|a2}}"]; b [label="{{b1|b2}}"]; {extra} }}')

    def _obs(label: str, res) -> Tuple[str, str]:
        pos, rc, err = res
        err1 = " / ".join(err.splitlines()) if err else "no stderr"
        return f"{label} rc={rc} [{err1}]", ("OK" if rc == 0 else f"FAIL_RC={rc}")

    p5a = {s: run_probe(dot_bin, _rec(s, "a -> b [style=invis, minlen=0];")) for s in ("record", "Mrecord")}
    p5b = {s: run_probe(dot_bin, _rec(s, "{rank=same; a; b;}")) for s in ("record", "Mrecord")}
    p5c = {s: run_probe(dot_bin, _rec(s, "a -> b; {rank=same; a; b;}")) for s in ("record", "Mrecord")}
    p5c_ctl = run_probe(
        dot_bin, "digraph G { x -> a; x -> b; a -> b; {rank=same; a; b;} }"
    )

    def _p5_row(pid: str, idiom: str, res: Dict, ctl=None):
        parts, stat = [], []
        for s, r in res.items():
            o, st = _obs(s, r)
            parts.append(o)
            stat.append(st)
        if ctl is not None:
            o, st = _obs("ellipse_control", ctl)
            parts.append(o)
        status = stat[0] if len(set(stat)) == 1 else "/".join(stat)
        return (pid, idiom, "; ".join(parts), status)

    p5a_row = _p5_row("P5a_record_flat_edge", "u->v [style=invis, minlen=0] on unconnected record/Mrecord nodes", p5a)
    p5b_row = _p5_row("P5b_record_rank_same", "{rank=same; u; v;} on unconnected record/Mrecord nodes", p5b)
    p5c_row = _p5_row("P5c_record_rank_same_connected", "{rank=same; u; v;} on record/Mrecord nodes joined by an existing edge u->v", p5c, p5c_ctl)

    p4a_obs = f"CRASH_RC={rc4a} ({err4a.splitlines()[0] if err4a else ''})" if p4a is None else f"a1.y={p4a['a1'][1]}, a2.y={p4a['a2'][1]}, a3.y={p4a['a3'][1]}"
    p4a_status = f"CRASH_RC={rc4a}" if p4a is None else ("INVERTS_CLUSTER_RANK" if p4a["a3"][1] > p4a["a2"][1] else "CLEAN")
    p4c_on_obs = f"CRASH({rc4c_on})" if r4c_on is None else f"b1.x={r4c_on['b1'][0]},a1.x={r4c_on['a1'][0]}"
    p4c_off_obs = f"CRASH({rc4c_off})" if r4c_off is None else f"b1.x={r4c_off['b1'][0]},a1.x={r4c_off['a1'][0]}"
    p4c_on_st = f"CRASH({rc4c_on})" if r4c_on is None else ("OK" if inter_swapped_on else "IGNORED")
    p4c_off_st = f"CRASH({rc4c_off})" if r4c_off is None else ("OK" if inter_swapped_off else "IGNORED")

    rows = [
        ("P1_constraint_false", "c->b [style=invis, constraint=false] with rank=same", f"c.x={p1['c'][0]}, b.x={p1['b'][0]}", "IGNORED" if not p1_ok else "ENFORCED"),
        ("P2_bare_invis", "c->b [style=invis] without rank=same/minlen=0", f"c.y={p2['c'][1]}, b.y={p2['b'][1]}", "FORCES_VERTICAL_RANK" if p2_vert_pushed else "SAME_RANK"),
        ("P3_minlen0_ordering", "c->b [style=invis, minlen=0] without rank=same", f"c={p3a['c']}, b={p3a['b']}; asym b={p3b['b']}, c={p3b['c']}", "ENFORCED_SAME_OR_BELOW" if (p3a_ordered and p3b_ordered) else "PARTIAL/FAILED"),
        ("P4a_cross_cluster_no_newrank", "{rank=same; a2; b1;} across clusters (newrank=false)", p4a_obs, p4a_status),
        ("P4b_cross_cluster_newrank", "{rank=same; a2; b1;} across clusters (newrank=true)", f"a2.y={p4b['a2'][1]}, b1.y={p4b['b1'][1]}, a3.y={p4b['a3'][1]}" if p4b else f"CRASH({rc4b})", "ENFORCED_CLEAN" if p4b_fixed else "BROKEN"),
        ("P4c_inter_cluster_order", "b1->a1 [minlen=0] across clusters (newrank=true vs false)", f"nr=true: {p4c_on_obs} | nr=false: {p4c_off_obs}", f"nr=true:{p4c_on_st} / nr=false:{p4c_off_st}"),
        ("P4d_intra_cluster_newrank", "Intra-cluster a3->a2 [minlen=0] with newrank=true", f"a3.x={r4d['a3'][0]}, a2.x={r4d['a2'][0]}" if r4d else f"CRASH({rc4d})", "ENFORCED" if intra_ok else "IGNORED"),
        p5a_row,
        p5b_row,
        p5c_row,
    ]
    return ver, rows


def main():
    bins = {
        "gv_2_43": "/usr/bin/dot",
        "gv_14_1": "/home/avalopizzaro/.local/gv12/bin/dot",
    }
    res = {}
    for k, b in bins.items():
        ver, rows = probe_version(b)
        res[k] = (ver, rows)
        print(f"\n=== {k}: {ver} ===")
        for pid, desc, obs, status in rows:
            print(f"  {pid:30s} | {status:25s} | {obs}")

    # Write table preview
    out_csv = Path(__file__).resolve().parent / "results" / "semantics_cross_version.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["probe_id", "dot_idiom", "gv_2_43_0_behavior", "gv_2_43_0_obs", "gv_14_1_2_behavior", "gv_14_1_2_obs"])
        for r1, r2 in zip(res["gv_2_43"][1], res["gv_14_1"][1]):
            w.writerow([r1[0], r1[1], r1[3], r1[2], r2[3], r2[2]])
    print("\nSaved:", out_csv)


if __name__ == "__main__":
    main()
