#!/usr/bin/env python3
"""Render side-by-side PNG visual audit panels via dot -Tpng + matplotlib for inspection."""
import json, subprocess, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dot_io import parse_dot, serialize_dot
from methods import run_all_methods

base = Path(__file__).resolve().parent
m = json.loads((base / "benchmarks" / "manifest.json").read_text())
pmap = {p["pair_id"]: p for p in m["pairs"]}
out_dir = base / "results" / "visual_audit_png"
out_dir.mkdir(parents=True, exist_ok=True)

for pid in ["pair_024", "pair_054", "pair_102", "pair_052", "pair_025"]:
    p = pmap[pid]
    gt_s = Path(p["gt_path"]).read_text()
    gt1_s = Path(p["gt1_path"]).read_text()
    gt_canon = serialize_dot(parse_dot(gt_s).canonicalize(), sort_keys=True)
    res = run_all_methods(gt_s, gt1_s)

    srcs = [
        ("Gt", gt_canon, None),
        ("B1", res["B1"].dot_src, res["B1"].metrics),
        ("B4", res["B4"].dot_src, res["B4"].metrics),
        ("PF", res["B4_prefilt"].dot_src, res["B4_prefilt"].metrics),
        ("B6c", res["B6c"].dot_src, res["B6c"].metrics),
    ]
    fig, axes = plt.subplots(1, 5, figsize=(22, 5.5), dpi=140)
    for ax, (lbl, src, mm) in zip(axes, srcs):
        png_bytes = subprocess.check_output(["dot", "-Tpng", "-Gdpi=100"], input=src.encode("utf-8"))
        tmp = out_dir / f"{pid}_{lbl}.png"
        tmp.write_bytes(png_bytes)
        img = mpimg.imread(str(tmp))
        ax.imshow(img)
        ax.axis("off")
        if mm is None:
            ax.set_title(f"{lbl} ({p['topology']}/{p['edit_class']})", fontsize=9)
        else:
            ax.set_title(
                f"{lbl}: D={mm['d_pos']:.3f}, Ro={mm['r_order'] or 1:.2f}\nc={int(mm['q_cross'])}, ad={mm['q_area_dist']:.2f}, len={mm['q_len']:.2f}",
                fontsize=8,
            )
    fig.suptitle(f"{pid} ({p['topology']} / {p['edit_class']}) ops={p['edit_meta']['ops']}", fontsize=10)
    fig.tight_layout()
    fig.savefig(out_dir / f"{pid}_panel.png")
    plt.close(fig)
print("Saved PNG panels to", out_dir)
