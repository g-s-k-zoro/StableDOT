import json, subprocess

NODE = "/home/avalopizzaro/.local/elk_node/bin/node"
RUNNER = "/mnt/c/Users/ghana/Desktop/arXivAttempts/src/elk_runner.js"

opts = {
    "elk.algorithm": "layered",
    "elk.direction": "DOWN",
    "elk.edgeRouting": "POLYLINE",
    "elk.hierarchyHandling": "INCLUDE_CHILDREN",
}
g = {
    "id": "root",
    "layoutOptions": opts,
    "children": [
        {
            "id": "cluster_0",
            "layoutOptions": {"elk.padding": "[top=24,left=12,bottom=12,right=12]"},
            "children": [{"id": "a", "width": 54, "height": 36}, {"id": "b", "width": 54, "height": 36}],
            "edges": [{"id": "ce0", "sources": ["a"], "targets": ["b"]}],
        },
        {
            "id": "cluster_1",
            "layoutOptions": {"elk.padding": "[top=24,left=12,bottom=12,right=12]"},
            "children": [{"id": "c", "width": 54, "height": 36}],
            "edges": [],
        },
    ],
    "edges": [{"id": "cross0", "sources": ["b"], "targets": ["c"]}],
}
res = json.loads(subprocess.check_output([NODE, RUNNER], input=json.dumps(g), text=True))
gr = res["graph"]
for cl in gr["children"]:
    print("Cluster", cl["id"], "pos=", cl["x"], cl["y"], "size=", cl["width"], cl["height"])
    for ch in cl["children"]:
        print("  node", ch["id"], "local=", ch["x"], ch["y"])
    for e in cl.get("edges", []):
        print("  cl_edge", e["id"], "container=", e.get("container"), "sec=", e.get("sections"))
for e in gr.get("edges", []):
    print("root_edge", e["id"], "container=", e.get("container"), "sec=", e.get("sections"))
