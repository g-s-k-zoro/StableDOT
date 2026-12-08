import json, subprocess

NODE = "/home/avalopizzaro/.local/elk_node/bin/node"
RUNNER = "/mnt/c/Users/ghana/Desktop/arXivAttempts/src/elk_runner.js"

def run_elk(g):
    out = subprocess.check_output([NODE, RUNNER], input=json.dumps(g), text=True, timeout=15)
    return json.loads(out)

for name, opts in [
    ("ELK_stateless", {"elk.algorithm": "layered", "elk.direction": "DOWN", "elk.edgeRouting": "POLYLINE"}),
    ("ELK_model_order", {
        "elk.algorithm": "layered",
        "elk.direction": "DOWN",
        "elk.edgeRouting": "POLYLINE",
        "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES",
        "elk.layered.crossingMinimization.strategy": "LAYER_SWEEP",
    }),
    ("ELK_interactive", {
        "elk.algorithm": "layered",
        "elk.direction": "DOWN",
        "elk.edgeRouting": "POLYLINE",
        "elk.layered.cycleBreaking.strategy": "INTERACTIVE",
        "elk.layered.layering.strategy": "INTERACTIVE",
        "elk.layered.crossingMinimization.strategy": "INTERACTIVE",
    }),
]:
    g = {
        "id": "root",
        "layoutOptions": opts,
        "children": [
            {"id": "a", "width": 54, "height": 36, "x": 100, "y": 20},
            {"id": "b", "width": 54, "height": 36, "x": 180, "y": 100},
            {"id": "c", "width": 54, "height": 36, "x": 40, "y": 100},
            {
                "id": "cluster_0",
                "layoutOptions": opts,
                "children": [
                    {"id": "d", "width": 54, "height": 36, "x": 10, "y": 10},
                    {"id": "e", "width": 54, "height": 36, "x": 10, "y": 80},
                ],
                "edges": [{"id": "ce0", "sources": ["d"], "targets": ["e"]}],
            },
        ],
        "edges": [
            {"id": "e0", "sources": ["a"], "targets": ["b"]},
            {"id": "e1", "sources": ["a"], "targets": ["c"]},
            {"id": "e2", "sources": ["b"], "targets": ["d"]},
            {"id": "e3", "sources": ["c"], "targets": ["d"]},
        ],
    }
    res = run_elk(g)
    print(name, "ok:", res["ok"], "ms:", round(res["ms"], 2))
    print("  children:", [(c["id"], round(c["x"],1), round(c["y"],1)) for c in res["graph"]["children"]])
    print("  edge0 sections:", res["graph"]["edges"][0].get("sections"))
