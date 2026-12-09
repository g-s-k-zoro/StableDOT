import json, pathlib
r = json.loads((pathlib.Path(__file__).parent / "fig1_search_results.json").read_text())
print("total", len(r), "hits", sum(x["ok"] for x in r))
def fmt(x):
    b0, b4, g = x["B0"], x["B4"], x["B6c_guard"]
    return (f'{x["kind"]:11s} {x["edit"]:16s} seed={x["order_seed"]!s:4s} ins={x.get("ins")!s:5s} '
            f'B0 Rord={b0["r_order"]} D={b0["d_pos"]} X={b0["q_cross"]} | B4 Rord={b4["r_order"]} D={b4["d_pos"]} dX={b4["delta_cross"]} | '
            f'G Rord={g["r_order"]} D={g["d_pos"]} dX={g["delta_cross"]} calls={g["calls"]}')
hits = [x for x in r if x["ok"]]
for x in hits:
    print("HIT", fmt(x))
near = [x for x in r if not x["ok"] and x["B0"]["r_order"] is not None and x["B0"]["r_order"] <= 0.7
        and x["B6c_guard"]["r_order"] is not None and x["B6c_guard"]["r_order"] >= 0.99]
print("near-misses (B0 Rord<=0.7, guard keeps order):", len(near))
for x in near[:12]:
    print("  ", fmt(x))
