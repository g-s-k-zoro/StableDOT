#!/usr/bin/env python3
"""Diagnostic script to inspect Graphviz 2.43.0 JSON output and empirical DOT constraint semantics."""

import json
import os
import subprocess
import sys


def run_dot_json(dot_src: str):
    proc = subprocess.run(
        ["dot", "-Tjson"],
        input=dot_src,
        text=True,
        capture_output=True,
        timeout=5,
    )
    if proc.returncode != 0:
        return None, proc.stderr
    return json.loads(proc.stdout), proc.stderr


def get_node_positions(j):
    pos = {}
    for obj in j.get("objects", []):
        if "nodes" in obj or obj.get("name", "").startswith("cluster"):
            # cluster subgraph
            continue
        if "pos" in obj:
            x_s, y_s = obj["pos"].split(",")
            pos[obj["name"]] = (float(x_s), float(y_s))
    return pos


def main():
    print("Python:", sys.version)
    print("CPU count:", os.cpu_count())
    for mod in ["numpy", "scipy", "matplotlib", "pytest"]:
        try:
            __import__(mod)
            print(f"  {mod}: available")
        except ImportError:
            print(f"  {mod}: NOT available")

    v = subprocess.run(["dot", "-V"], capture_output=True, text=True)
    print("Graphviz:", (v.stdout + v.stderr).strip())

    # 1. Inspect raw JSON structure on a small clustered graph with an invis edge
    sample = """digraph G {
  a -> b;
  a -> c;
  b -> d;
  c -> d;
  subgraph cluster_0 {
    label="C0";
    b; e;
    b -> e;
  }
  b -> c [style=invis, stabledot_invis="true"];
}"""
    j, err = run_dot_json(sample)
    print("\n=== JSON Keys ===")
    print("Top keys:", list(j.keys()))
    print("bb:", j.get("bb"))
    print("Objects sample:")
    for obj in j.get("objects", []):
        print(" ", {k: obj[k] for k in ["_gvid", "name", "pos", "width", "height", "bb"] if k in obj})
    print("Edges sample:")
    for e in j.get("edges", []):
        print(" ", {k: e[k] for k in ["_gvid", "tail", "head", "pos", "style", "stabledot_invis"] if k in e})

    # 2. Test same-rank ordering idioms
    print("\n=== Test A: Same-rank horizontal ordering (non-clustered) ===")
    # Without constraint, suppose c -> a? Let's make a diamond where natural order is b left, c right, then try to force c left of b
    base_diamond = """digraph G {
  top -> b;
  top -> c;
  b -> bot;
  c -> bot;
}"""
    j0, _ = run_dot_json(base_diamond)
    p0 = get_node_positions(j0)
    print("Base diamond:", {k: round(p0[k][0], 1) for k in ["b", "c"]})

    # Try forcing c left of b using rank=same + c -> b [style=invis]
    t1 = """digraph G {
  top -> b;
  top -> c;
  b -> bot;
  c -> bot;
  {rank=same; c; b;}
  c -> b [style=invis];
}"""
    j1, err1 = run_dot_json(t1)
    p1 = get_node_positions(j1) if j1 else {}
    print("rank=same + c->b[invis]:", {k: p1.get(k) for k in ["b", "c"]}, "err:", err1.strip())

    # Try forcing b left of c using rank=same + b -> c [style=invis]
    t2 = """digraph G {
  top -> b;
  top -> c;
  b -> bot;
  c -> bot;
  {rank=same; b; c;}
  b -> c [style=invis];
}"""
    j2, err2 = run_dot_json(t2)
    p2 = get_node_positions(j2) if j2 else {}
    print("rank=same + b->c[invis]:", {k: p2.get(k) for k in ["b", "c"]}, "err:", err2.strip())

    # Try constraint=false on c -> b [style=invis]
    t3 = """digraph G {
  top -> b;
  top -> c;
  b -> bot;
  c -> bot;
  {rank=same; c; b;}
  c -> b [style=invis, constraint=false];
}"""
    j3, _ = run_dot_json(t3)
    p3 = get_node_positions(j3) if j3 else {}
    print("rank=same + c->b[invis, constraint=false]:", {k: p3.get(k) for k in ["b", "c"]})

    # Test ordering="out"
    t4 = """digraph G {
  ordering="out";
  top -> c;
  top -> b;
  b -> bot;
  c -> bot;
}"""
    j4, _ = run_dot_json(t4)
    p4 = get_node_positions(j4) if j4 else {}
    print("ordering=out (top->c, top->b):", {k: p4.get(k) for k in ["b", "c"]})

    # 3. Test rank=same + invis edge when nodes are NOT naturally same-rank, e.g. with c->b [style=invis] WITHOUT rank=same
    print("\n=== Test B: Invis edge WITHOUT rank=same ===")
    t5 = """digraph G {
  top -> b;
  top -> c;
  b -> bot;
  c -> bot;
  c -> b [style=invis];
}"""
    j5, _ = run_dot_json(t5)
    p5 = get_node_positions(j5) if j5 else {}
    print("c->b[invis] NO rank=same:", {k: p5.get(k) for k in ["b", "c"]})

    # 4. Test inside clusters and across clusters (with and without newrank=true)
    print("\n=== Test C: Cluster interactions ===")
    c_base = """digraph G {
  subgraph cluster_0 {
    a1 -> a2;
    a1 -> a3;
  }
  subgraph cluster_1 {
    b1 -> b2;
  }
  a2 -> b2;
}"""
    jc0, _ = run_dot_json(c_base)
    pc0 = get_node_positions(jc0)
    print("Cluster base:", {k: (round(v[0], 1), round(v[1], 1)) for k, v in pc0.items()})

    # Cross-cluster rank=same WITHOUT newrank=true
    c_nr_off = """digraph G {
  subgraph cluster_0 {
    a1 -> a2;
    a1 -> a3;
  }
  subgraph cluster_1 {
    b1 -> b2;
  }
  a2 -> b2;
  {rank=same; a1; b1;}
}"""
    jc1, errc1 = run_dot_json(c_nr_off)
    pc1 = get_node_positions(jc1) if jc1 else {}
    print("Cross-cluster rank=same (newrank=false):", {k: (round(v[0], 1), round(v[1], 1)) for k, v in pc1.items()}, "err:", errc1.strip())

    # Cross-cluster rank=same WITH newrank=true
    c_nr_on = """digraph G {
  newrank=true;
  subgraph cluster_0 {
    a1 -> a2;
    a1 -> a3;
  }
  subgraph cluster_1 {
    b1 -> b2;
  }
  a2 -> b2;
  {rank=same; a1; b1;}
}"""
    jc2, errc2 = run_dot_json(c_nr_on)
    pc2 = get_node_positions(jc2) if jc2 else {}
    print("Cross-cluster rank=same (newrank=true):", {k: (round(v[0], 1), round(v[1], 1)) for k, v in pc2.items()}, "err:", errc2.strip())

    # Cross-cluster same-rank invis ordering edge WITH newrank=true
    c_ord = """digraph G {
  newrank=true;
  subgraph cluster_0 {
    a1 -> a2;
    a1 -> a3;
  }
  subgraph cluster_1 {
    b1 -> b2;
  }
  a2 -> b2;
  {rank=same; b1; a1;}
  b1 -> a1 [style=invis];
}"""
    jc3, errc3 = run_dot_json(c_ord)
    pc3 = get_node_positions(jc3) if jc3 else {}
    print("Cross-cluster rank=same + b1->a1[invis] (newrank=true):", {k: (round(v[0], 1), round(v[1], 1)) for k, v in pc3.items()}, "err:", errc3.strip())

    # Intra-cluster ordering
    c_intra = """digraph G {
  subgraph cluster_0 {
    a1 -> a2;
    a1 -> a3;
    {rank=same; a3; a2;}
    a3 -> a2 [style=invis];
  }
  subgraph cluster_1 {
    b1 -> b2;
  }
  a2 -> b2;
}"""
    jc4, errc4 = run_dot_json(c_intra)
    pc4 = get_node_positions(jc4) if jc4 else {}
    print("Intra-cluster rank=same + a3->a2[invis]:", {k: (round(v[0], 1), round(v[1], 1)) for k, v in pc4.items()}, "err:", errc4.strip())


if __name__ == "__main__":
    main()
