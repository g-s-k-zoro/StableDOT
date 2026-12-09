import json, pathlib
r = json.loads((pathlib.Path(__file__).parent / "fig1_search_results.json").read_text())
n = len(r)
prob = [x for x in r if x["B0"]["r_order"] is not None and x["B0"]["r_order"] <= 0.6 and x["B0"]["d_pos"] >= 0.10]
b4_fine = [x for x in prob if x["B4"]["delta_cross"] == 0 and (x["B4"]["q_area_dist"] or 0) < 0.1 and x["B4"]["r_order"] >= 0.99]
b4_cross = [x for x in prob if (x["B4"]["delta_cross"] or 0) >= 1]
print("variants:", n)
print("default dot flips order and moves nodes (R_ord<=0.6, D_pos>=0.10):", len(prob))
print("  of these, B4 fixes it cleanly (order kept, no extra crossing, area<0.1):", len(b4_fine))
print("  of these, B4 adds >=1 crossing:", len(b4_cross))
print("  of these, strict hit:", sum(x["ok"] for x in prob))
