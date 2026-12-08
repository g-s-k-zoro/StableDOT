#!/usr/bin/env python3
"""Second diagnostic: minlen=0, cluster swapping, rank=same with newrank, and edge JSON format."""

import json
import subprocess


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


def pos_map(j):
    out = {}
    for o in j.get("objects", []):
        if "nodes" in o or o.get("name", "").startswith("cluster"):
            continue
        if "pos" in o:
            x, y = o["pos"].split(",")
            out[o["name"]] = (round(float(x), 1), round(float(y), 1))
    return out


tests = {
    "minlen=0 no rank=same": """digraph G {
      top -> b; top -> c; b -> bot; c -> bot;
      c -> b [style=invis, minlen=0];
    }""",
    "minlen=0 + constraint=true no rank=same (cross-rank)": """digraph G {
      top -> b; b -> b2; top -> c; b2 -> bot; c -> bot;
      c -> b [style=invis, minlen=0];
    }""",
    "rank=same + minlen=0": """digraph G {
      top -> b; top -> c; b -> bot; c -> bot;
      {rank=same; c; b;}
      c -> b [style=invis, minlen=0];
    }""",
    "cluster swap with cluster_1 -> cluster_0 invis?": """digraph G {
      newrank=true;
      subgraph cluster_0 { a1 -> a2; a1 -> a3; }
      subgraph cluster_1 { b1 -> b2; }
      a2 -> b2;
      {rank=same; b1; a1;}
      b1 -> a1 [style=invis, weight=100];
    }""",
    "cluster swap with compound=true and ltail/lhead": """digraph G {
      compound=true;
      newrank=true;
      subgraph cluster_0 { a1 -> a2; a1 -> a3; }
      subgraph cluster_1 { b1 -> b2; }
      a2 -> b2;
      {rank=same; b1; a1;}
      b1 -> a1 [style=invis, ltail=cluster_1, lhead=cluster_0, weight=100];
    }""",
    "cluster symmetric flip": """digraph G {
      subgraph cluster_0 { a1 -> a2; }
      subgraph cluster_1 { b1 -> b2; }
      root -> a1; root -> b1;
    }""",
    "cluster symmetric flip forced b1 left of a1 via b1->a1 rank=same": """digraph G {
      newrank=true;
      subgraph cluster_0 { a1 -> a2; }
      subgraph cluster_1 { b1 -> b2; }
      root -> a1; root -> b1;
      {rank=same; b1; a1;}
      b1 -> a1 [style=invis];
    }""",
    "cluster symmetric flip forced via edge weight=100 no newrank": """digraph G {
      subgraph cluster_0 { a1 -> a2; }
      subgraph cluster_1 { b1 -> b2; }
      root -> a1; root -> b1;
      {rank=same; b1; a1;}
      b1 -> a1 [style=invis, weight=100];
    }""",
    "cyclic rank=same conflict": """digraph G {
      a -> b -> c -> d;
      d -> a;
      {rank=same; a; c;}
    }""",
    "cyclic rank=same + invis ordering": """digraph G {
      a -> b -> c;
      b -> a;
      {rank=same; c; a;}
      c -> a [style=invis];
    }""",
}

for name, src in tests.items():
    j, err = run_dot_json(src)
    print(f"--- {name} ---")
    if j is None:
        print("FAILED:", err)
    else:
        print("pos:", pos_map(j))
        if err.strip():
            print("stderr:", err.strip())
