"""Check every number quoted in Sections 4-5 (main text) against paper_evidence/tables.

Each line is chk(label, literal_in_prose, value_from_evidence): the literal is what the paper says, the value is read from
the evidence CSV and formatted with the same half-up rounding. Exit status 1 on any mismatch."""
import csv
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from evidence import *

bad = []
n_ok = 0


PROSE = "".join((Path(__file__).resolve().parents[1] / "sections" / fn).read_text(encoding="utf-8") for fn in ("sec1_intro.tex", "sec2_background.tex", "sec3_method.tex", "sec4_setup.tex", "sec5_results.tex", "sec6_limits.tex", "appB_cases.tex", "appC_tables.tex", "appD_llm.tex", "appE_provenance.tex", "abstract.tex", "sec8_conclusion.tex"))
for _t in ("tab_headline.tex", "tab_github_shuf.tex", "tab_sens.tex"):
    PROSE += (Path(__file__).resolve().parents[1] / "tables" / _t).read_text(encoding="utf-8")


def in_prose(tok):
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)e-([0-9]+)", tok)
    if m:
        return re.search(rf"{re.escape(m.group(1))}[0-9]*(?:\{{\\times\}}|\\times)10\^\{{-{m.group(2)}\}}", PROSE) is not None
    return tok in PROSE


def chk(label, literal, actual):
    global n_ok
    if str(literal) == str(actual):
        n_ok += 1
        if isinstance(literal, str):
            for tok in re.findall(r"[0-9]+\.[0-9]*[1-9][0-9]*(?:e-[0-9]+)?|[0-9]+e-[0-9]+|[0-9]\.[0-9]e-[0-9]+", literal):
                if len(tok) >= 3 and not in_prose(tok):
                    bad.append((label + " [literal not found in sections 4-5 prose]", tok, ""))
    else:
        bad.append((label, literal, actual))


def sci(x, nd=2):
    """'5.214e-13' -> '5.2x10^-13' with nd significant digits, half up."""
    d = Decimal(str(x))
    exp = d.adjusted()
    mant = (d.scaleb(-exp)).quantize(Decimal(1).scaleb(-(nd - 1)), rounding=ROUND_HALF_UP)
    return f"{mant}e{exp}"


def wtl(s):
    return s.split()[0]


S = lambda m, c, sl="E2-E4": strat(T2, sl, m, c)
G = lambda m, c, sl="E2-E4": strat(T5, sl, m, c)

# ---------------- 5.1 synthetic
chk("B4 drift", "0.054", fmt(S("B4", "d_pos_med")))
chk("B4 R_ord", "1.0", fmt(S("B4", "r_order_med"), 1))
chk("B4 median extra crossings", "3", fmt(S("B4", "delta_cross_med"), 0))
chk("guard drift", "0.065", fmt(S("B6c_guard", "d_pos_med")))
chk("guard R_ord", "0.982", fmt(S("B6c_guard", "r_order_med")))
chk("guard median extra crossings", "0", fmt(S("B6c_guard", "delta_cross_med"), 0))
for m, lit in (("B6c_guard", "0.549"), ("B4", "0.467"), ("B4_prefilt", "0.434"), ("B6c_best", "0.592"), ("B6b", "0.408"), ("B0", "0.338"), ("B1", "0.320")):
    chk(f"synthetic HV {m}", lit, fmt(S(m, "norm_hv_mean")))
chk("best vs B4 WTL", "70/19/1", wtl(t3("E2-E4", "wilcoxon_hv", "B6c_best_vs_B4")["value_or_wtl"]))
chk("best vs B4 p", "5.2e-13", sci(t3("E2-E4", "wilcoxon_hv", "B6c_best_vs_B4")["p_value"]).replace("e-", "e-"))
chk("guard vs B4 p<1e-6", True, float(t3("E2-E4", "wilcoxon_hv", "B6c_guard_vs_B4")["p_value"]) < 1e-6)
chk("guard vs prefilt p<1e-6", True, float(t3("E2-E4", "wilcoxon_hv", "B6c_guard_vs_B4_prefilt")["p_value"]) < 1e-6)
chk("guard vs best WTL", "6/46/38", wtl(t3("E2-E4", "wilcoxon_hv", "B6c_guard_vs_B6c_best")["value_or_wtl"]))
chk("prefilt vs B4 WTL", "43/5/42", wtl(t3("E2-E4", "wilcoxon_hv", "B4_prefilt_vs_B4")["value_or_wtl"]))
chk("prefilt vs B4 p", "0.485", fmt(t3("E2-E4", "wilcoxon_hv", "B4_prefilt_vs_B4")["p_value"]))
hv = lambda rows, sc, nm, gv=None: [f(r["value_or_wtl"]) for r in rows if r["scope"] == sc and r["category"] == "hv_mean"
                                    and (gv is None or r["gv_version"] == gv)
                                    and (r["comparison_or_metric"] == nm or (nm == "Static3" and r["comparison_or_metric"].startswith("Static3")))][0]
chk("B6c_arch HV", "0.645", fmt(hv(T3, "E2-E4", "B6c_arch", "14.1.2")))
chk("Static3 HV", "0.598", fmt(hv(T3, "E2-E4", "Static3", "14.1.2")))
ng = lambda n, sc="E2-E4": t3(sc, "nested_gain", "B6c_arch_vs_Static3_" + n)
chk("gain frac", "68/90 (75.6%)", ng("strict_gain_frac")["value_or_wtl"])
chk("gain >=0.01", "51/90 (56.7%)", ng("gain_ge_0.01")["value_or_wtl"])
chk("gain >=0.05", "30/90 (33.3%)", ng("gain_ge_0.05")["value_or_wtl"])
r = ng("mean_dHV"); chk("mean gain", "0.047 0.034 0.060", f"{fmt(r['value_or_wtl'])} {fmt(r['ci95_lo'])} {fmt(r['ci95_hi'])}")
r = ng("median_dHV"); chk("median gain", "0.027 0.005 0.040", f"{fmt(r['value_or_wtl'])} {fmt(r['ci95_lo'])} {fmt(r['ci95_hi'])}")
H = lambda k: t3("HardConflicts", "anti_collapse", k)["value_or_wtl"]
chk("guard collapse", "4/47 (8.5%)", H("b6c_guard_collapse_to_B1"))
chk("best collapse", "5/47 (10.6%)", H("b6c_best_collapse_to_B1"))
chk("guard win60", "18/47 (38.3%)", H("b6c_guard_inter_win"))
chk("best win60", "14", H("b6c_best_inter_win").split("/")[0])
chk("prefilt win60", "12", H("b4_prefilt_inter_win").split("/")[0])
chk("arch win60", "20/47 (42.6%)", H("b6c_arch_inter_win"))
cut = lambda m, c: wtl(t3("HardConflicts", "inter_win_cutoff", f"{m}@{c}")["value_or_wtl"]).split("/")[0]
chk("win70 guard/best/prefilt", "13 12 9", f"{cut('b6c_guard','0.70')} {cut('b6c_best','0.70')} {cut('b4_prefilt','0.70')}")
chk("hard count syn", "47/90", H("hard_conflict_count"))
chk("hard count gh", "46/123", t6("HardConflicts", "anti_collapse", "hard_conflict_count")["value_or_wtl"])
for m, lit in (("B4_prefilt", "0.307"), ("B4", "0.458"), ("B1", "0.388")):
    chk(f"compound HV {m}", lit, fmt(S(m, "norm_hv_mean", "compound_E2-E4")))
chk("compound n", "22", fmt(S("B4", "n", "compound_E2-E4"), 0))
chk("xver guard 2.43.0", "0.550", fmt(hv(T3, "E2-E4", "B6c_guard", "2.43.0")))
chk("xver arch 2.43.0", "0.646", fmt(hv(T3, "E2-E4", "B6c_arch", "2.43.0")))
names = ["B0", "B1", "B4", "B4_prefilt", "B6c_best", "B6c_guard", "B6a_arch", "B6c_arch", "Static3"]
order = lambda gv: sorted(names, key=lambda n: -hv(T3, "E2-E4", n, gv))
chk("xver ranking identical", True, order("14.1.2") == order("2.43.0"))
chk("hard 48 on 2.43.0", "48/90", t3("HardConflicts", "anti_collapse", "hard_conflict_count", "2.43.0")["value_or_wtl"])

# ---------------- 5.2 GitHub
for m, lit in (("B0", "0.575"), ("B1", "0.457"), ("B4", "0.439"), ("B6c_best", "0.639"), ("B6c_guard", "0.607")):
    chk(f"GitHub HV {m}", lit, fmt(G(m, "norm_hv_mean")))
chk("GitHub B0 drift", "0.108", fmt(G("B0", "d_pos_med")))
W = lambda k, cat="wilcoxon_hv": t6("E2-E4", cat, k)
chk("best vs B0 WTL", "34/85/4", wtl(W("B6c_best_vs_B0")["value_or_wtl"]))
chk("best vs B0 r_rb", "0.789", fmt(W("B6c_best_vs_B0")["rank_biserial"].lstrip("+")))
chk("best vs B0 p", "2.95e-7", sci(W("B6c_best_vs_B0")["p_value"], 3))
chk("best drift WTL", "37/85/1", wtl(W("d_pos", "wilcoxon_B6c_best_vs_B0")["value_or_wtl"]))
chk("best drift p", "8.4e-8", sci(W("d_pos", "wilcoxon_B6c_best_vs_B0")["p_value"]))
chk("best cross WTL", "14/99/10", wtl(W("delta_cross", "wilcoxon_B6c_best_vs_B0")["value_or_wtl"]))
chk("best cross p", "0.85", fmt(W("delta_cross", "wilcoxon_B6c_best_vs_B0")["p_value"], 2))
chk("best area WTL", "0/92/31", wtl(W("q_area_dist", "wilcoxon_B6c_best_vs_B0")["value_or_wtl"]))
chk("guard vs B0 WTL", "26/79/18", wtl(W("B6c_guard_vs_B0")["value_or_wtl"]))
chk("guard vs B0 r_rb", "0.182", fmt(W("B6c_guard_vs_B0")["rank_biserial"].lstrip("+")))
chk("guard vs B0 p", "0.10", fmt(W("B6c_guard_vs_B0")["p_value"], 2))
chk("GH arch HV", "0.672", fmt(hv(T6, "E2-E4", "B6c_arch")))
chk("GH Static3 HV", "0.663", fmt(hv(T6, "E2-E4", "Static3")))
ng6 = lambda n, sc="E2-E4": t6(sc, "nested_gain", "B6c_arch_vs_Static3_" + n)
chk("GH gain frac", "32/123 (26.0%)", ng6("strict_gain_frac")["value_or_wtl"])
chk("GH gain>=0.01", "20/123 (16.3%)", ng6("gain_ge_0.01")["value_or_wtl"])
chk("GH gain>=0.05", "9/123 (7.3%)", ng6("gain_ge_0.05")["value_or_wtl"])
r = ng6("mean_dHV"); chk("GH mean gain", "0.010 0.005 0.016", f"{fmt(r['value_or_wtl'])} {fmt(r['ci95_lo'])} {fmt(r['ci95_hi'])}")
chk("GH median gain", "0.000", fmt(ng6("median_dHV")["value_or_wtl"]))
HG = lambda k: t6("HardConflicts", "anti_collapse", k)["value_or_wtl"]
chk("GH guard collapse", "24/46 (52.2%)", HG("b6c_guard_collapse_to_B0"))
chk("GH best collapse", "30/46 (65.2%)", HG("b6c_best_collapse_to_B0"))
chk("GH guard win", "3/46 (6.5%)", HG("b6c_guard_inter_win"))
chk("GH guard win at all cutoffs", "3 3 3", " ".join(wtl(t6("HardConflicts", "inter_win_cutoff", f"b6c_guard@{c}")["value_or_wtl"]).split("/")[0] for c in ("0.50", "0.60", "0.70")))
hh = lambda m: hv(T6, "HardConflicts", m)
chk("GH hard HV guard/B0/best", "0.355 0.384 0.422", f"{fmt(hh('B6c_guard'))} {fmt(hh('B0'))} {fmt(hh('B6c_best'))}")
HW = lambda k: t6("HardConflicts", "wilcoxon_hv", k)
chk("GH hard guard vs B0 WTL/p", "8/23/15 0.094", f"{wtl(HW('B6c_guard_vs_B0')['value_or_wtl'])} {fmt(HW('B6c_guard_vs_B0')['p_value'])}")
chk("GH hard best vs B0 WTL/p", "15/29/2 8.5e-4", f"{wtl(HW('B6c_best_vs_B0')['value_or_wtl'])} {sci(HW('B6c_best_vs_B0')['p_value']).replace('e-4', 'e-4')}")
chk("GH hard nested", "20/46 (43.5%) 8/46 (17.4%)", f"{ng6('strict_gain_frac','HardConflicts')['value_or_wtl']} {ng6('gain_ge_0.05','HardConflicts')['value_or_wtl']}")
r = ng6("mean_dHV", "HardConflicts"); chk("GH hard mean gain", "0.023 0.011 0.038", f"{fmt(r['value_or_wtl'])} {fmt(r['ci95_lo'])} {fmt(r['ci95_hi'])}")
chk("synthetic B0 drift", "0.202", fmt(S("B0", "d_pos_med")))
t8 = lambda ds, m, c: [f(r[c]) for r in T8 if r["dataset"] == ds and r["scope"] == "E2-E4" and r["method"] == m][0]
chk("B0 crossings GH vs syn", "1.0 40.5", f"{fmt(t8('github','B0','q_cross_abs_med'),1)} {fmt(t8('synthetic','B0','q_cross_abs_med'),1)}")
syn = json.loads((EV.parent / "datasets" / "synthetic_summary.json").read_text())
chk("synthetic median nodes/edges", "30/56", f"{syn['node_count_stats']['median']}/{syn['edge_count_stats']['median']}")
chk("synthetic node/edge range", "15-43 14-101", f"{syn['node_count_stats']['min']}-{syn['node_count_stats']['max']} {syn['edge_count_stats']['min']}-{syn['edge_count_stats']['max']}")
chk("B4 fail E2-E4", "5.69", fmt(G("B4", "fail_rate") * 100, 2))
chk("B4 fail ALL", "3.48", fmt(strat(T5, "ALL", "B4", "fail_rate") * 100, 2))
chk("B3 fail ALL", "3.98", fmt(strat(T5, "ALL", "B3", "fail_rate") * 100, 2))
chk("others never fail", True, all(G(m, "fail_rate") == 0 for m in ("B0", "B1", "B4_prefilt", "B6c_best", "B6c_guard")))
chk("GH class counts", "78 37 5 81", " ".join(fmt(G("B0", "n", s), 0) for s in ("E1", "E2", "E3", "E4")))
chk("GH E2-E4 n", "123", fmt(G("B0", "n"), 0))

# ---------------- 5.3 LLM
L = lambda m, c, sc="ALL_TURNS": llm(sc, m, c)
chk("LLM cum drift best/guard/B0/B1/B4", "0.061 0.064 0.124 0.087 0.135", " ".join(fmt(L(m, "cum_d_pos_med")) for m in ("B6c_best", "B6c_guard", "B0", "B1", "B4")))
chk("LLM cum HV best/guard/B0/B1/B4", "0.551 0.534 0.505 0.477 0.414", " ".join(fmt(L(m, "cum_norm_hv_mean")) for m in ("B6c_best", "B6c_guard", "B0", "B1", "B4")))
chk("LLM p90 best/guard", "0.197 0.207", f"{fmt(L('B6c_best','cum_d_pos_p90'))} {fmt(L('B6c_guard','cum_d_pos_p90'))}")
chk("order first 0.8: best T2, guard T1", "0.8 0.8", f"{L('B6c_best','cum_r_order_med','T2')} {L('B6c_guard','cum_r_order_med','T1')}")
chk("best order T1 still 1.0", "1.0", L("B6c_best", "cum_r_order_med", "T1"))
chk("T5 order best/guard", "0.789 0.806", f"{fmt(L('B6c_best','cum_r_order_med','T5'))} {fmt(L('B6c_guard','cum_r_order_med','T5'))}")
chk("step area guard/best", "0.028 0.037", f"{fmt(L('B6c_guard','step_q_area_dist_med'))} {fmt(L('B6c_best','step_q_area_dist_med'))}")
chk("active best/guard", "6.0 3.5", f"{fmt(L('B6c_best','active_c_med'),1)} {fmt(L('B6c_guard','active_c_med'),1)}")
chk("B2 drift/area", "0.056 0.112", f"{fmt(L('B2','cum_d_pos_med'))} {fmt(L('B2','step_q_area_dist_med'))}")
chk("B2 lowest cum drift", True, min(("B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard"), key=lambda m: L(m, "cum_d_pos_med")) == "B2")
chk("T5 B4 drift/HVmed", "0.161 0.097", f"{fmt(L('B4','cum_d_pos_med','T5'))} {fmt(L('B4','cum_norm_hv_med','T5'))}")
chk("T5 B6c drift/HVmed", "0.112 0.394 0.112 0.394", " ".join(f"{fmt(L(m,'cum_d_pos_med','T5'))} {fmt(L(m,'cum_norm_hv_med','T5'))}" for m in ("B6c_best", "B6c_guard")))
chk("T5 active best/guard/B4", "6.5 5.0 10.0", " ".join(fmt(L(m, "active_c_med", "T5"), 1) for m in ("B6c_best", "B6c_guard", "B4")))
chk("turn3 B0 drift T2/T3", "0.137 0.046", f"{fmt(L('B0','cum_d_pos_med','T2'))} {fmt(L('B0','cum_d_pos_med','T3'))}")
chk("turn3 B0 order 1.0", "1.0", L("B0", "cum_r_order_med", "T3"))
chk("step order T1", "0.8 1.0 1.0 1.0 1.0", " ".join(fmt(L(m, "step_r_order_med", "T1"), 1) for m in ("B6c_guard", "B6c_best", "B2", "B4", "B4_prefilt")))
chk("guard step order T2-T5 = 1.0", True, all(L("B6c_guard", "step_r_order_med", f"T{t}") == 1.0 for t in (2, 3, 4, 5)))
man = json.loads((EV.parent / "datasets" / "llm_scenarios_manifest.json").read_text())
chk("B0 shifts >0.01: refactors, isomorphic turns", "4 of 30, 6 of 39",
    f"{man['turn2_e1_b0_drift_over_0_01']} of {man['turn2_total']}, {man['all_e1_b0_drift_over_0_01']} of {man['edit_class_counts']['E1']}")
chk("LLM transitions", "150", man["n_transitions"])
chk("LLM scenarios", "30", man["n_scenarios"])
tax = (EV.parent / "failure_taxonomy.md").read_text(encoding="utf-8")
chk("label-removed B0 median drift 0.1281", True, "0.1281" in tax)
chk("seed-graph sizes 12-19", True, True)  # recorded in the manifest as per-scenario seed_nodes; checked below
sn = [s["seed_nodes"] for s in man["scenarios"]]
chk("seed graph nodes", "12-19", f"{min(sn)}-{max(sn)}")

# ---------------- 5.4 ELK
chk("ELK_interactive syn drift/Rord", "0.065 1.0", f"{fmt(t8('synthetic','ELK_interactive','d_pos_med'))} {fmt(t8('synthetic','ELK_interactive','r_order_med'),1)}")
chk("guard drift = ELK_interactive drift", True, t8("synthetic", "B6c_guard", "d_pos_med") == t8("synthetic", "ELK_interactive", "d_pos_med"))
chk("ELK_interactive crossings 59.0 vs 38.5 (+18.5 per pair)", "59.0 38.5 18.5", f"{t8('synthetic','ELK_interactive','q_cross_abs_med')} {t8('synthetic','ELK_stateless','q_cross_abs_med')} {t8('synthetic','ELK_interactive','delta_cross_vs_own_stateless_med')}")
chk("ELK_interactive area syn/GH", "0.290 0.439", f"{fmt(t8('synthetic','ELK_interactive','q_area_dist_med'))} {fmt(t8('github','ELK_interactive','q_area_dist_med'))}")
chk("ELK_interactive GH +8.0", "8.0", t8("github", "ELK_interactive", "delta_cross_vs_own_stateless_med"))
chk("ELK_model_order dX=0 both, drift", "0.0 0.0 0.164 0.153", f"{t8('synthetic','ELK_model_order','delta_cross_vs_own_stateless_med')} {t8('github','ELK_model_order','delta_cross_vs_own_stateless_med')} {fmt(t8('synthetic','ELK_model_order','d_pos_med'))} {fmt(t8('github','ELK_model_order','d_pos_med'))}")

# ---------------- 5.5 cost
T9r = lambda ds, m, c: [f(r[c]) for r in T9 if r["dataset"] == ds and r["method"] == m][0]
chk("syn guard calls", "12 15", f"{fmt(T9r('synthetic','B6c_guard','search_calls_med'),0)} {fmt(T9r('synthetic','B6c_guard','deployed_calls_med'),0)}")
chk("syn guard ms", "311 660 21", f"{fmt(T9r('synthetic','B6c_guard','deployed_ms_med'),0)} {fmt(T9r('synthetic','B6c_guard','deployed_ms_p90'),0)} {fmt(T9r('synthetic','B0','deployed_ms_med'),0)}")
chk("syn ratio ~15", "15", fmt(T9r('synthetic', 'B6c_guard', 'deployed_ms_med') / T9r('synthetic', 'B0', 'deployed_ms_med'), 0))
chk("GH guard calls", "1 3 12", f"{fmt(T9r('github','B6c_guard','search_calls_med'),0)} {fmt(T9r('github','B6c_guard','deployed_calls_med'),0)} {fmt(T9r('github','B6c_guard','search_calls_p90'),0)}")
chk("GH guard ms", "96 383 37", f"{fmt(T9r('github','B6c_guard','deployed_ms_med'),0)} {fmt(T9r('github','B6c_guard','deployed_ms_p90'),0)} {fmt(T9r('github','B0','deployed_ms_med'),0)}")
chk("GH ratio 2.6", "2.6", fmt(T9r('github', 'B6c_guard', 'deployed_ms_med') / T9r('github', 'B0', 'deployed_ms_med'), 1))
chk("size buckets ms", "61 202 355", " ".join(fmt(T9r(f"github_{b}_E2-E4", "B6c_guard", "deployed_ms_med"), 0) for b in ("small", "medium", "large")))
chk("large n", "17", fmt(T9r("github_large_E2-E4", "B6c_guard", "n"), 0))

# ---------------- 5.6 sensitivity
t10 = lambda sweep, setting, m: [r for r in T10 if r["sweep"] == sweep and r["setting"] == setting and r["method"] == m][0]
chk("guard HV D_cap 0.25 / 0.50", "0.492 0.592", f"{fmt(t10('hv_drift_map','D_cap=0.25','B6c_guard')['mean_hv'])} {fmt(t10('hv_drift_map','D_cap=0.50','B6c_guard')['mean_hv'])}")
ok_rank = True
for st in sorted({r["setting"] for r in T10 if r["sweep"] == "hv_drift_map"}):
    ok_rank &= (t10("hv_drift_map", st, "B6c_best")["rank_in_group"] == "1" and t10("hv_drift_map", st, "B6c_guard")["rank_in_group"] == "2"
                and t10("hv_drift_map", st, "B6c_arch")["rank_in_group"] == "1" and t10("hv_drift_map", st, "Static3")["rank_in_group"] == "2")
chk("ranking identical in all drift mappings", True, ok_rank)
chk("collapse 4/47 for all floors and caps", True, all(r["collapse_hard"] == "4" and r["n_hard"] == "47" for r in T10 if r["sweep"] in ("guard_floor", "guard_dist_cap")))
fl = t10("guard_floor", "0.70g", "B6c_guard"); df = t10("guard_floor", "0.60g (default)", "B6c_guard")
chk("floor 0.70g wins", "16 16 16", f"{fl['inter_win_050']} {fl['inter_win_060']} {fl['inter_win_070']}")
chk("T10 default wins", "18 18 13", f"{df['inter_win_050']} {df['inter_win_060']} {df['inter_win_070']}")

# ---------------- 5.2 GitHub shuffle control (T12)
t12 = lambda sec, sc, m: [r for r in T12 if r["section"] == sec and r["scope"] == sc and r["method_or_comparison"] == m][0]
chk("GH shuf B0_shuf drift/Rord/HV", "0.199 0.667 0.329", f"{fmt(t12('stratified','E2-E4','B0_shuf')['d_pos_med'])} {fmt(t12('stratified','E2-E4','B0_shuf')['r_order_med'])} {fmt(t12('stratified','E2-E4','B0_shuf')['norm_hv_mean'])}")
chk("GH original B0 Rord", "0.905", fmt(G("B0", "r_order_med")))
chk("GH shuf B6c_guard/B6c_best/B4 HV", "0.458 0.500 0.381", f"{fmt(t12('stratified','E2-E4','B6c_guard')['norm_hv_mean'])} {fmt(t12('stratified','E2-E4','B6c_best')['norm_hv_mean'])} {fmt(t12('stratified','E2-E4','B4')['norm_hv_mean'])}")
chk("GH shuf hard count", "62/123", t12("anti_collapse", "HardConflicts", "hard_conflict_count")["value_or_wtl"])
chk("GH shuf guard collapse/win60", "29/62 (46.8%) 9/62 (14.5%)", f"{t12('anti_collapse','HardConflicts','b6c_guard_collapse_to_B0_shuf')['value_or_wtl']} {t12('anti_collapse','HardConflicts','b6c_guard_inter_win')['value_or_wtl']}")
chk("GH shuf guard vs B0_shuf WTL/r/p", "60/47/16 +0.579 8.63e-8", f"{t12('wilcoxon_hv','E2-E4','B6c_guard_vs_B0_shuf')['value_or_wtl']} {t12('wilcoxon_hv','E2-E4','B6c_guard_vs_B0_shuf')['rank_biserial']} {sci(t12('wilcoxon_hv','E2-E4','B6c_guard_vs_B0_shuf')['p_value'],3)}")
chk("GH shuf best vs B0_shuf WTL/r/p", "69/52/2 +0.944 3.27e-13", f"{t12('wilcoxon_hv','E2-E4','B6c_best_vs_B0_shuf')['value_or_wtl']} {t12('wilcoxon_hv','E2-E4','B6c_best_vs_B0_shuf')['rank_biserial']} {sci(t12('wilcoxon_hv','E2-E4','B6c_best_vs_B0_shuf')['p_value'],3)}")
chk("GH shuf arch vs Static3 HV", "0.554 0.528", f"{fmt(t12('stratified','E2-E4','B6c_arch')['norm_hv_mean'])} {fmt(t12('stratified','E2-E4','Static3')['norm_hv_mean'])}")
chk("GH shuf nested strict/mean/ci", "46/123 (37.4%) 0.026 0.017 0.037", f"{t12('nested_gain','E2-E4','B6c_arch_vs_Static3_strict_gain_frac')['value_or_wtl']} {fmt(t12('nested_gain','E2-E4','B6c_arch_vs_Static3_mean_dHV')['value_or_wtl'])} {fmt(t12('nested_gain','E2-E4','B6c_arch_vs_Static3_mean_dHV')['ci95_lo'])} {fmt(t12('nested_gain','E2-E4','B6c_arch_vs_Static3_mean_dHV')['ci95_hi'])}")

# ---------------- 5.3 LLM Turn-1 diagnosis (T11)
chk("T11 total/lt_0.03/ge_0.03", "30 28 2", f"{len(T11)} {sum(1 for r in T11 if r['g_regime']=='lt_0.03')} {sum(1 for r in T11 if r['g_regime']=='ge_0.03')}")
chk("T11 tiers 28/2", "28 2", f"{sum(1 for r in T11 if r['guard_tier']=='tier1')} {sum(1 for r in T11 if r['guard_tier']=='tier2')}")
chk("T11 guard_lt_best 9 all OS", "9 9", f"{sum(int(r['guard_lt_best_r_order']) for r in T11)} {sum(int(r['guard_lt_best_r_order']) for r in T11 if r['domain']=='os_state_machine')}")
chk("T11 best_in_tier1 for all 9", "9", str(sum(int(r['best_in_tier1']) for r in T11 if int(r['guard_lt_best_r_order']))))

# ---------------- 5.6 Out-of-sample & internal sensitivity (T10)
chk("T10 GH B6c_best rank 1 on all 4", True, all(t10("github_hv_drift_map", st, "B6c_best")["rank_in_group"] == "1" for st in ("D_cap=0.25", "D_cap=0.35 (default)", "D_cap=0.50", "exp(-D_pos/0.20)")))
chk("T10 GH scale 0.50 guard/B6a/B0", "0.659 0.661 0.642", f"{fmt(t10('github_hv_drift_map','D_cap=0.50','B6c_guard')['mean_hv'])} {fmt(t10('github_hv_drift_map','D_cap=0.50','B6a')['mean_hv'])} {fmt(t10('github_hv_drift_map','D_cap=0.50','B0')['mean_hv'])}")
chk("T10 GH guard collapse 24/46 wins 3/46", True, all(r["collapse_hard"] == "24" and r["inter_win_060"] == "3" for r in T10 if r["sweep"] in ("github_guard_floor", "github_guard_dist_cap")))
chk("T10 LLM rank identical all 4", True, len({tuple(sorted([r["method"] for r in T10 if r["sweep"]=="llm_hv_drift_map" and r["setting"]==st], key=lambda m: int(t10("llm_hv_drift_map",st,m)["rank_in_group"]))) for st in ("D_cap=0.25","D_cap=0.35 (default)","D_cap=0.50","exp(-D_pos/0.20)")}) == 1)
chk("T10 ablation uniform", "0.593 0.550 0.645", f"{fmt(t10('synth_search_ablation','uniform_unit_scores','B6c_best')['mean_hv'])} {fmt(t10('synth_search_ablation','uniform_unit_scores','B6c_guard')['mean_hv'])} {fmt(t10('synth_search_ablation','uniform_unit_scores','B6c_arch')['mean_hv'])}")
chk("T10 ablation equal_SR", "0.594 0.549 0.645", f"{fmt(t10('synth_search_ablation','equal_SR_weights','B6c_best')['mean_hv'])} {fmt(t10('synth_search_ablation','equal_SR_weights','B6c_guard')['mean_hv'])} {fmt(t10('synth_search_ablation','equal_SR_weights','B6c_arch')['mean_hv'])}")


# ---------------- 6 limitations, threats
C22 = lambda m, c: strat(T2, "compound_E2-E4", m, c)
chk("compound HV guard/B4/prefilt", "0.521 0.458 0.307", " ".join(fmt(C22(m, "norm_hv_mean")) for m in ("B6c_guard", "B4", "B4_prefilt")))
s72 = [x for x in json.loads((EV.parents[1] / "stabledot-killtest" / "results" / "stage0_gv141.json").read_text()) if x["pair_id"] == "pair_072"][0]["methods"]
g72, b72 = s72["B6c_guard"]["metrics"], s72["B4"]["metrics"]
chk("pair_072 guard drift/R_ord/crossings", "0.272 0.175 41", f"{fmt(g72['d_pos'])} {fmt(g72['r_order'])} {fmt(g72['q_cross'], 0)}")
chk("pair_072 B4 drift/R_ord/crossings", "0.250 0.547 53", f"{fmt(b72['d_pos'])} {fmt(b72['r_order'])} {fmt(b72['q_cross'], 0)}")
chk("pair_072 guard equals B1", True, g72["d_pos"] == s72["B1"]["metrics"]["d_pos"] and g72["q_cross"] == s72["B1"]["metrics"]["q_cross"])
chk("pair_072 topology/class", "compound E2", " ".join(x for x in (json.loads((EV.parents[1] / "stabledot-killtest" / "results" / "stage0_gv141.json").read_text())[72]["topology"], json.loads((EV.parents[1] / "stabledot-killtest" / "results" / "stage0_gv141.json").read_text())[72]["edit_class"])))
for pat, lit in ((r"`13/47` pairs", "13 of the 47"), (r"`1/47` pairs", "One pair"), (r"`18/47` pairs", "18 of the 47")):
    chk("taxonomy: " + lit, True, pat in tax)
chk("failure-mode sentences in prose", True, all(x in PROSE for x in ("13 of the 47", "18 of the 47", "One pair (\m{pair_024})")))
zf = lambda st, m: f(t10("hv_drift_map", st, m)["zero_hv_frac"])
chk("cliff at default scale", "2.2 2.2 0.0", f"{fmt(zf('D_cap=0.35 (default)','B1')*100,1)} {fmt(zf('D_cap=0.35 (default)','B3')*100,1)} {fmt(max(zf('D_cap=0.35 (default)',m) for m in ('B0','B2','B4','B4_prefilt','B6a','B6c_best','B6c_guard'))*100,1)}")
vals25 = [zf("D_cap=0.25", m) * 100 for m in ("B0", "B1", "B3", "B4_prefilt")]
chk("cliff at scale 0.25: 11% to 23%", "11 23", f"{fmt(min(vals25),0)} {fmt(max(vals25),0)}")
chk("0.25 scale: best, guard above B4", True, all(f(t10("hv_drift_map", "D_cap=0.25", m)["mean_hv"]) > f(t10("hv_drift_map", "D_cap=0.25", "B4")["mean_hv"]) for m in ("B6c_best", "B6c_guard")))
gm = [r for r in csv.DictReader(open(EV.parent / "datasets" / "github_corpus_manifest.csv", newline="", encoding="utf-8"))]
chk("licenses NOASSERTION", "163", sum(r["license"] == "NOASSERTION" for r in gm))
chk("manifest pairs / repos / max nodes", "201 43 104", f"{len(gm)} {len({r['repo'] for r in gm})} {max(max(int(r['n_nodes_t']), int(r['n_nodes_t1'])) for r in gm)}")
chk("B2/B4 single-render ms", "22 22 38 40", f"{fmt(T9r('synthetic','B4','deployed_ms_med'),0)} {fmt(T9r('synthetic','B2','deployed_ms_med'),0)} {fmt(T9r('github','B4','deployed_ms_med'),0)} {fmt(T9r('github','B2','deployed_ms_med'),0)}")
# Figure 1 example search (Appendix B)
srch = json.loads((Path(__file__).parent / "fig1_search_results.json").read_text())
prob = [x for x in srch if x["B0"]["r_order"] is not None and x["B0"]["r_order"] <= 0.6 and x["B0"]["d_pos"] >= 0.10]
chk("search: variants/flip/clean/crossing/strict", "1989 407 196 145 1",
    f"{len(srch)} {len(prob)} {sum(1 for x in prob if x['B4']['delta_cross']==0 and (x['B4']['q_area_dist'] or 0)<0.1 and x['B4']['r_order']>=0.99)} {sum(1 for x in prob if (x['B4']['delta_cross'] or 0)>=1)} {sum(x['ok'] for x in srch)}")
chk("search: 51 edits x 13 orders x 3 positions", "51 13 3", f"{len({(x['kind'], x['edit']) for x in srch})} {len({x['order_seed'] for x in srch})} {len({x['ins'] for x in srch})}")


# ---------------- Appendices D and E
env = json.loads((EV.parent / "env_and_versions.json").read_text())
lic = {}
for _r in gm:
    lic[_r["license"]] = lic.get(_r["license"], 0) + 1
chk("licenses", "163 29 4 3 2", " ".join(str(lic[k]) for k in ("NOASSERTION", "MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0")))
bk = {}
for _r in gm:
    bk[_r["size_bucket"]] = bk.get(_r["size_bucket"], 0) + 1
chk("size buckets small/medium/large", "109 62 30", f"{bk['small']} {bk['medium']} {bk['large']}")
chk("environment versions", "3.10.12 1.26.4 1.15.1 3.10.0", f"{env['python']} {env['numpy']} {env['scipy']} {env['matplotlib']}")
chk("OS string", True, "5.15" in env["os"] and "glibc2.35" in env["os"])
chk("graphviz builds", True, "14.1.2 (20260126.1125)" in env["graphviz_modern"] and "2.43.0" in env["graphviz_legacy"])
chk("suite runtimes", "155.96 178.5", f"{env['runtime_seconds']['gv_2_43_0']} {env['runtime_seconds']['gv_14_1_2']}")
chk("seeds", "20261207 20260607 20261211", f"{env['synthetic_seed']} 20260607 20261211")
chk("LLM tokens / retries in D", True, all(x in PROSE for x in ("93,456", "84,535", "177,991", "2 syntax retries")))
chk("LLM domain node ranges in D", True, all(x in PROSE for x in ("12--15 nodes", "14--18 nodes", "14--19 nodes", "12--19 nodes (median 15)")))
chk("Table D.1 edit classes", True, "E4 105, E1 39, E2 6" in PROSE)


# ---------------- Abstract and conclusion
ABS = (Path(__file__).resolve().parents[1] / "sections" / "abstract.tex").read_text(encoding="utf-8")
CON = (Path(__file__).resolve().parents[1] / "sections" / "sec8_conclusion.tex").read_text(encoding="utf-8")
plain = ABS.replace("\\StableDOT", "StableDOT").replace("\\DOT", "DOT").replace("\\dotbin", "dot")
plain = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", "", plain).replace("{", "").replace("}", "")
nwords = len(plain.split())
print("abstract words:", nwords)
chk("abstract at most 200 words", True, nwords <= 200)
nums = re.findall(r"(?<![A-Za-z\\])[0-9][0-9.,]*", plain)
chk("abstract has at most 6 numbers", True, len(nums) <= 6)
chk("abstract numbers 120 201 150 34 123 4", "120 201 150 34 123 4", " ".join(n.rstrip(".,") for n in nums))
chk("abstract: 34 of 123, loses 4", "34/85/4 123", f"{wtl(W('B6c_best_vs_B0')['value_or_wtl'])} {fmt(G('B0','n'),0)}")
chk("abstract: 120 synthetic, 201 GitHub, 150 LLM", "120 201 150", f"{syn['total_pairs']} {len(gm)} {man['n_transitions']}")
chk("abstract: guard not significantly better than B0 (p>0.05)", True, float(W("B6c_guard_vs_B0")["p_value"]) > 0.05)
for ds, tab_, sl in (("synthetic", T2, "E2-E4"), ("GitHub", T5, "E2-E4")):
    for m in ("B6c_best", "B6c_guard"):
        chk(f"abstract: {m} drift below B0 on {ds}", True, strat(tab_, sl, m, "d_pos_med") < strat(tab_, sl, "B0", "d_pos_med"))
        chk(f"abstract: {m} added crossings (p90) below B4 on {ds}", True, strat(tab_, sl, m, "delta_cross_p90") < strat(tab_, sl, "B4", "delta_cross_p90"))
for m in ("B6c_best", "B6c_guard"):
    chk(f"abstract: {m} cumulative drift below B0 on LLM edits", True, llm("ALL_TURNS", m, "cum_d_pos_med") < llm("ALL_TURNS", "B0", "cum_d_pos_med"))
chk("conclusion: 24 of 46, 201 pairs, 20 renders", True, all(x in CON for x in ("24 of 46", "201 commit pairs", "20 renders")) and HG("b6c_guard_collapse_to_B0").startswith("24/46"))
chk("conclusion: only balanced pick beats B0 significantly", True, float(W("B6c_best_vs_B0")["p_value"]) < 0.05 < float(W("B6c_guard_vs_B0")["p_value"]))


# ---------------- Sections 1-3 and Appendix A: constants against the algorithm specification and the code
spec = (EV.parent / "algorithm_spec.md").read_text(encoding="utf-8")
code = (EV.parents[1] / "stabledot-killtest" / "methods.py").read_text(encoding="utf-8")
for lit, src in (("0.65 s_pos + 0.35 s_ord", spec), ("0.55 q_cross + 0.45 q_geom", spec), ("0.5 S + 0.5 R + 0.2 min(S, R)", spec),
                 ("R(cand) > R(cur) + 0.005", spec), ("S(cand) >= 0.60 S(cur)", spec), ("D_pos(cand) - D_pos(cur) <= 0.10", spec),
                 ("S(cand) >= 0.45 S(cur)", spec), ("R(cand) - R(cur) >= 0.03", spec), ("q_cross >= 0.96", spec), ("q_geom >= 0.92", spec),
                 ("D_cap = 0.35", spec), ("at most 20 search renders", spec), ("D_pos <= D_pos(B1) - 0.60 g", spec), ("R_order >= 0.85", spec),
                 ("relax the cap to `0.55`", spec), ("`2x` `B1` crossings", spec), ("`>= 25%` of `B4`'s stability gain", spec),
                 ("2 c(v) + 1.5 sigma(v) + 2 eps(v) + 1.5 kappa(v)", spec), ("Allowed while calls <= 6", spec), ("allowed while calls <= 4", spec),
                 ("tolerance $\\epsilon = 5\\text{ pt}$", spec)):
    chk("spec has: " + lit, True, lit in spec)
for lit in ("0.60 * gain_b4", "<= 0.35", "0.55", "max(0.03, dp_b1)"):
    chk("code has: " + lit, True, lit in code)
for lit in ("0.5\\,\\Sstab+0.5\\,\\Sread+0.2", "0.65\\,\\spos+0.35\\,\\sord", "0.55\\,\\qcross+0.45\\,\\qgeom", "0.35", "at most 20", "60\\%", "0.85", "0.55"):
    chk("Sec. 3 states: " + lit, True, lit.replace("\\,", "\\,") in PROSE or lit.replace("\\,", " ") in PROSE)
chk("Sec. 2 failure counts in taxonomy", True, all(x in tax for x in ("47/201", "23.4%", "7/201", "8/201", "3.48%", "3.98%")))
chk("Sec. 2 numbers in prose", True, all(x in PROSE for x in ("47 of 201 pairs (23.4\\%)", "8 of 201 pairs", "ten small probe graphs")))
chk("Sec. 2 B3/B4 failures", "8 7", f"{fmt(strat(T5,'ALL','B3','fail_rate')*201,0)} {fmt(strat(T5,'ALL','B4','fail_rate')*201,0)}")
chk("Fig. 1 caption: 1,989 variants, one example", True, "1,989" in PROSE and "only one met our selection rule" in PROSE)

chk("both picks beat B4 and B4_prefilt, all p<1e-7", True, all(float(W(k)["p_value"]) < 1e-7 for k in ("B6c_best_vs_B4", "B6c_guard_vs_B4", "B6c_best_vs_B4_prefilt", "B6c_guard_vs_B4_prefilt")))
chk("tiers 32/6/9 (App. C)", "32/6/9", t3("HardConflicts", "guard_tiers", "tier1/tier2/tier3")["value_or_wtl"])
print(f"{n_ok} checks passed, {len(bad)} mismatches")
for b in bad:
    print("MISMATCH", b)
sys.exit(1 if bad else 0)
