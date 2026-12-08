import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_v2 import _is_hard_conflict, _passes_intermediate_criteria, _is_collapse_to_b1, _beats_prefilt

data = json.loads((Path(__file__).resolve().parent / "results" / "per_pair_metrics_v2.json").read_text())
hcs = [r for r in data if _is_hard_conflict(r)]
print("Hard conflicts:", len(hcs))
pos_gain = [r for r in hcs if (r["methods"]["B1"]["metrics"]["d_pos"] - r["methods"]["B4"]["metrics"]["d_pos"]) > 0.02]
print("Hard conflicts where B4 actually improves D_pos over B1 by >0.02:", len(pos_gain))
for r in hcs:
    m1 = r["methods"]["B1"]["metrics"]
    m4 = r["methods"]["B4"]["metrics"]
    mpf = r["methods"]["B4_prefilt"]["metrics"]
    mb6 = r["methods"]["B6c"]["metrics"]
    gain = m1["d_pos"] - m4["d_pos"]
    ok, _ = _passes_intermediate_criteria(mb6, m1, m4)
    col = _is_collapse_to_b1(mb6, m1)
    bpf = _beats_prefilt(mb6, mpf)
    pf_ok, _ = _passes_intermediate_criteria(mpf, m1, m4)
    # Also check archive
    arch_ok = False
    arch_bpf = False
    for ent in r["methods"]["B6c"].get("archive_metrics", []):
        mm = ent["metrics"]
        if _is_collapse_to_b1(mm, m1):
            continue
        o, _ = _passes_intermediate_criteria(mm, m1, m4)
        if o:
            arch_ok = True
            if _beats_prefilt(mm, mpf):
                arch_bpf = True
    print(f"{r['pair_id']} {r['topology']:9s} {r['edit_class']} gB4={gain:+.3f} | "
          f"B1=({m1['d_pos']:.3f},{int(m1['q_cross']):3d}) "
          f"B4=({m4['d_pos']:.3f},{int(m4['q_cross']):3d},ad={m4['q_area_dist']:.2f}) "
          f"PF=({mpf['d_pos']:.3f},{int(mpf['q_cross']):3d},ad={mpf['q_area_dist']:.2f},ok={int(pf_ok)}) "
          f"B6c=({mb6['d_pos']:.3f},{int(mb6['q_cross']):3d},ad={mb6['q_area_dist']:.2f},ok={int(ok)},bpf={int(bpf)},col={int(col)}) "
          f"arch=(ok={int(arch_ok)},bpf={int(arch_bpf)})")
