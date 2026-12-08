import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from methods import run_all_methods
from metrics import get_graphviz_version

base = Path(__file__).resolve().parent
m = json.loads((base / "benchmarks" / "manifest.json").read_text())
pmap = {p["pair_id"]: p for p in m["pairs"]}

for label, dot_bin in [("2.43.0", "/usr/bin/dot"), ("14.1.2", "/home/avalopizzaro/.local/gv12/bin/dot")]:
    os.environ["STABLEDOT_DOT_BIN"] = dot_bin
    print(f"\n================ {get_graphviz_version()} ================")
    for pid in ["pair_102", "pair_099", "pair_024", "pair_054", "pair_072"]:
        p = pmap[pid]
        res = run_all_methods(Path(p["gt_path"]).read_text(), Path(p["gt1_path"]).read_text())
        print(f"{pid} ({p['topology']}/{p['edit_class']}):")
        for k in ["B1", "B4", "B4_prefilt", "B6c", "B6c_guard"]:
            mm = res[k].metrics
            extra = f" tier={res[k].notes}" if res[k].notes else ""
            print(f"  {k:10s} D={mm['d_pos']:.3f} Ro={mm['r_order'] or 1:.3f} c={int(mm['q_cross']):3d} ad={mm['q_area_dist']:.2f} ard={mm['q_ar_dist']:.2f} len={mm['q_len']:.2f} |C|={res[k].active_constraints}{extra}")
