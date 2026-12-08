import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from methods import run_all_methods
from metrics import render_dot
from dot_io import parse_dot, serialize_dot

m = json.loads((Path(__file__).resolve().parent / "benchmarks" / "manifest.json").read_text())
pmap = {p["pair_id"]: p for p in m["pairs"]}
for pid in ["pair_024", "pair_054", "pair_052", "pair_025", "pair_102"]:
    p = pmap[pid]
    gt_s = Path(p["gt_path"]).read_text()
    gt1_s = Path(p["gt1_path"]).read_text()
    lt = render_dot(serialize_dot(parse_dot(gt_s).canonicalize(), sort_keys=True))
    res = run_all_methods(gt_s, gt1_s)
    bbt = lt.visible_bbox
    print(f"=== {pid} ({p['topology']} / {p['edit_class']}) === Gt_canon: W={bbt[2]-bbt[0]:.1f} H={bbt[3]-bbt[1]:.1f} AR={(bbt[2]-bbt[0])/max(1,bbt[3]-bbt[1]):.2f} cross={lt.q_cross}")
    for k in ["B0", "B1", "B4", "B4_prefilt", "B6c"]:
        l = res[k].layout
        bb = l.visible_bbox
        mm = res[k].metrics
        print(f"  {k:10s} W={bb[2]-bb[0]:6.1f} H={bb[3]-bb[1]:6.1f} AR={(bb[2]-bb[0])/max(1,bb[3]-bb[1]):.2f} "
              f"cross={l.q_cross:3d} d_pos={mm['d_pos']:.3f} r_ord={mm['r_order']:.3f} ad={mm['q_area_dist']:.2f} ar_d={mm['q_ar_dist']:.2f} len={mm['q_len']:.2f}")
    if res["B6c"].pareto_archive:
        print("  B6c archive:")
        for pt in res["B6c"].pareto_archive:
            bb = pt.layout.visible_bbox
            mm = pt.metrics
            print(f"    |C|={pt.active_count:2d} W={bb[2]-bb[0]:6.1f} H={bb[3]-bb[1]:6.1f} cross={pt.layout.q_cross:3d} d_pos={mm['d_pos']:.3f} r_ord={mm['r_order']:.3f} ad={mm['q_area_dist']:.2f} ar_d={mm['q_ar_dist']:.2f}")
