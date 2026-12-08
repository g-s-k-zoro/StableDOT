#!/usr/bin/env python3
"""Third micro-diagnostic: cross-rank minlen=0 and cluster newrank/weight interaction."""
import json, subprocess

def run(src):
    p = subprocess.run(["dot", "-Tjson"], input=src, text=True, capture_output=True, timeout=5)
    j = json.loads(p.stdout)
    out = {}
    for o in j.get("objects", []):
        if "nodes" in o or o.get("name", "").startswith("cluster"):
            continue
        if "pos" in o:
            x, y = o["pos"].split(",")
            out[o["name"]] = (round(float(x), 1), round(float(y), 1))
    return out, p.stderr.strip()

cases = {
    "c naturally BELOW b, add c->b [minlen=0]": """digraph G {
      top -> b; top -> mid; mid -> c; b -> bot; c -> bot;
      c -> b [style=invis, minlen=0];
    }""",
    "c naturally BELOW b, add b->c [minlen=0]": """digraph G {
      top -> b; top -> mid; mid -> c; b -> bot; c -> bot;
      b -> c [style=invis, minlen=0];
    }""",
    "cluster swap with newrank=true + weight=100": """digraph G {
      newrank=true;
      subgraph cluster_0 { a1 -> a2; }
      subgraph cluster_1 { b1 -> b2; }
      root -> a1; root -> b1;
      {rank=same; b1; a1;}
      b1 -> a1 [style=invis, weight=100];
    }""",
    "cluster swap NO rank=same, b1->a1 [minlen=0, weight=100]": """digraph G {
      subgraph cluster_0 { a1 -> a2; }
      subgraph cluster_1 { b1 -> b2; }
      root -> a1; root -> b1;
      b1 -> a1 [style=invis, minlen=0, weight=100];
    }""",
    "cluster swap NO newrank, NO weight (just rank=same + b1->a1)": """digraph G {
      subgraph cluster_0 { a1 -> a2; }
      subgraph cluster_1 { b1 -> b2; }
      root -> a1; root -> b1;
      {rank=same; b1; a1;}
      b1 -> a1 [style=invis];
    }""",
    "cross-cluster rank=same on DIFFERENT natural ranks (newrank=false vs true)": """digraph G {
      subgraph cluster_0 { a1 -> a2 -> a3; }
      subgraph cluster_1 { b1 -> b2; }
      {rank=same; a2; b1;}
    }""",
    "cross-cluster rank=same on DIFFERENT natural ranks (newrank=true)": """digraph G {
      newrank=true;
      subgraph cluster_0 { a1 -> a2 -> a3; }
      subgraph cluster_1 { b1 -> b2; }
      {rank=same; a2; b1;}
    }""",
}
for k, s in cases.items():
    pos, err = run(s)
    print(f"=== {k} ===")
    print("pos:", pos)
    if err:
        print("err:", err)
