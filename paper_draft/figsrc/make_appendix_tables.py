#!/usr/bin/env python3
"""Build the Appendix C tables (C.2-C.9) from paper_evidence/tables/*.csv. Values keep the precision of the CSV files;
nothing is typed by hand."""
import re
from pathlib import Path

from evidence import T2, T3, T4, T5, T6, T7, T8, T9, T10, T11, T12, fmt, f

OUT = Path(__file__).resolve().parents[1] / "tables"
M = lambda n: r"\m{" + n + "}"
DASH = "--"


def raw(rows, **kw):
    r = [x for x in rows if all(x.get(k) == v for k, v in kw.items())]
    assert len(r) == 1, (kw, len(r))
    return r[0]


def val(x):
    return x if x not in ("", None) else DASH


def pval(p):
    m = re.fullmatch(r"([0-9.]+)e-0*([0-9]+)", p)
    return (m.group(1) + r"{\times}10^{-" + m.group(2) + "}") if m else p


def signed(s):
    return {"+": r"$+$", "-": r"$-$"}.get(s[0], "") + s.lstrip("+-")


def write(name, body):
    (OUT / name).write_text(body)


def tab(caption, label, cols, head, rows, foot="", extra=""):
    t = [r"\begin{table}[H]", r"\caption{" + caption + "}", r"\label{" + label + "}", r"\centering\footnotesize\setlength{\tabcolsep}{3.5pt}",
         r"\begin{tabular}{@{}" + cols + "@{}}", r"\toprule", head, r"\midrule"] + rows + [r"\bottomrule", r"\end{tabular}"]
    if foot:
        t.append(r"\par\smallskip\footnotesize " + foot)
    t.append(extra)
    t.append(r"\end{table}")
    return "\n".join(t) + "\n"


# ---------------------------------------------------------------- C.2 synthetic
def synth():
    singles = ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6b", "B6c_best", "B6c_guard"]
    hv_hc = {r["comparison_or_metric"]: r["value_or_wtl"] for r in T3 if r["gv_version"] == "14.1.2" and r["scope"] == "HardConflicts" and r["category"] == "hv_mean"}
    hv_all = {r["comparison_or_metric"]: r["value_or_wtl"] for r in T3 if r["gv_version"] == "14.1.2" and r["scope"] == "E2-E4" and r["category"] == "hv_mean"}
    rows = []
    for m in singles:
        r = raw(T2, slice="E2-E4", method=m)
        rows.append(" & ".join([M(m), r["d_pos_med"], r["r_rank_med"], r["r_order_med"], r["delta_cross_med"], r["q_area_dist_med"], r["dot_calls_med"], r["norm_hv_mean"], val(hv_hc.get(m, ""))]) + r" \\")
    rows.append(r"\midrule")
    for key, label in (("Static3_{B1,B4,PF}", "Static3"), ("B6a_arch", "B6a_arch"), ("B6c_arch", "B6c_arch")):
        rows.append(" & ".join([M(label), DASH, DASH, DASH, DASH, DASH, DASH if label == "Static3" else raw(T2, slice="E2-E4", method=label)["dot_calls_med"], hv_all[key], hv_hc[key]]) + r" \\")
    cap = (r"Synthetic suite, edit classes E2--E4 ($n=90$, Graphviz 14.1.2; data: T2 and T3). Upper block: single layouts, medians over pairs. Lower block: nondominated archives. "
           r"HV is the mean normalized hypervolume over the 90 pairs and HV$_{\mathrm{hc}}$ over the 47 hard conflicts; ``--'' means not computed.")
    foot = (r"$\Rrank$: rank retention; $\Rord$: order retention. $\dQcr$: extra visible crossings relative to \m{B0}. $\Qad=|\log_2\Qarea|$. Calls: median \dotbin renders of the search; for \m{B6a} the count includes its seed \m{B4} render, which Table~\ref{tab:runtime} does not count, so it is one higher there. "
            r"\m{Static3} is the archive of \m{B1}, \m{B4}, and \m{B4_prefilt}.")
    write("tab_synth.tex", tab(cap, "tab:synth", "lrrrrrrrr", r"Method & $\Dpos$ & $\Rrank$ & $\Rord$ & $\dQcr$ & $\Qad$ & calls & HV & HV$_{\mathrm{hc}}$ \\", rows, foot))


# ---------------------------------------------------------------- C.3 cross-version
def xver():
    rows = []
    def mean(gv, key):
        r = [x for x in T3 if x["gv_version"] == gv and x["scope"] == "E2-E4" and x["category"] == "hv_mean" and x["comparison_or_metric"] == key]
        return r[0]["value_or_wtl"] if r else DASH
    for m in ["B1", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard"]:
        r = raw(T4, scope="E2-E4", method=m)
        m141 = mean("14.1.2", m)
        if m == "B6a" and m141 == DASH:
            m141 = raw(T2, slice="E2-E4", method="B6a")["norm_hv_mean"]  # same value as Table C.2.1
        rows.append(" & ".join([M(m), r["gv243_d_pos_med"], r["gv141_d_pos_med"], r["gv243_hv_med"], r["gv141_hv_med"], mean("2.43.0", m), m141]) + r" \\")
    rows.append(r"\midrule")
    for m in ["B6a_arch", "B6c_arch"]:
        r = raw(T4, scope="E2-E4", method=m)
        rows.append(" & ".join([M(m), DASH, DASH, r["gv243_hv_med"], r["gv141_hv_med"], mean("2.43.0", m), mean("14.1.2", m)]) + r" \\")
    cap = (r"Cross-version check on the synthetic suite, E2--E4 ($n=90$; data: T3 and T4). Medians over pairs of drift and of HV, and mean HV; "
           r"for archives, the HV of the archive. The ranking of methods by mean HV is the same on both Graphviz versions, except that the mean HV of single \m{B6a} was only computed on 14.1.2 (``--'': not computed).")
    head = (r" & \multicolumn{2}{c}{$\Dpos$ (median)} & \multicolumn{2}{c}{HV (median)} & \multicolumn{2}{c}{HV (mean)} \\" "\n"
            r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(lr){6-7}" "\n" r"Method & 2.43.0 & 14.1.2 & 2.43.0 & 14.1.2 & 2.43.0 & 14.1.2 \\")
    write("tab_xver.tex", tab(cap, "tab:xver", "lcccccc", head, rows))


# ---------------------------------------------------------------- C.4 GitHub
def github():
    hv_hc = {r["comparison_or_metric"]: r["value_or_wtl"] for r in T6 if r["scope"] == "HardConflicts" and r["category"] == "hv_mean"}
    hv_all = {r["comparison_or_metric"]: r["value_or_wtl"] for r in T6 if r["scope"] == "E2-E4" and r["category"] == "hv_mean"}
    rows = []
    for m in ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard"]:
        r = raw(T5, slice="E2-E4", method=m)
        rows.append(" & ".join([M(m), r["fail_rate"], r["d_pos_med"], r["r_rank_med"], r["r_order_med"], r["delta_cross_p90"], r["q_area_dist_med"], r["dot_calls_med"], r["norm_hv_mean"], val(hv_hc.get(m, ""))]) + r" \\")
    rows.append(r"\midrule")
    for key, label in (("Static3_{B0,B4,PF}", "Static3"), ("B6a_arch", "B6a_arch"), ("B6c_arch", "B6c_arch")):
        rows.append(" & ".join([M(label), DASH, DASH, DASH, DASH, DASH, DASH, DASH if label == "Static3" else raw(T5, slice="E2-E4", method=label)["dot_calls_med"], hv_all[key], hv_hc[key]]) + r" \\")
    cap = (r"GitHub corpus, edit classes E2--E4 ($n=123$, of which 46 hard conflicts; Graphviz 14.1.2; data: T5 and T6). Constrained methods are applied to the developer's own \DOT. "
           r"Medians over pairs, except HV, which is a mean (HV$_{\mathrm{hc}}$ over the 46 hard conflicts). Lower block: nondominated archives.")
    foot = (r"fail: fraction of pairs where \dotbin exited with an error. $\dQcr$ is the 90th percentile (the median is 0 for every method). Calls: median \dotbin renders of the search; for \m{B6a} the count includes its seed \m{B4} render, which Table~\ref{tab:runtime} does not count, so it is one higher there. "
            r"\m{Static3} is the archive of \m{B0}, \m{B4}, and \m{B4_prefilt}.")
    head = r"Method & fail & $\Dpos$ & $\Rrank$ & $\Rord$ & $\dQcr$ (p90) & $\Qad$ & calls & HV & HV$_{\mathrm{hc}}$ \\"
    write("tab_github.tex", tab(cap, "tab:github", "lrrrrrrrrr", head, rows, foot))


def github_shuf():
    t12 = lambda sec, sc, m: raw(T12, section=sec, scope=sc, method_or_comparison=m)
    rows = []
    for m in ["B0_shuf", "B1", "B1_vs_raw_Lt", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard"]:
        r = t12("stratified", "E2-E4", m)
        rh = t12("stratified", "HardConflicts", m)
        rows.append(" & ".join([M(m), r["fail_rate"], r["d_pos_med"], r["r_order_med"], r["q_cross_abs_med"], r["delta_cross_p90"], r["q_area_dist_med"], r["norm_hv_mean"], rh["norm_hv_mean"]]) + r" \\")
    rows.append(r"\midrule")
    for m in ["Static3", "B6a_arch", "B6c_arch"]:
        r = t12("stratified", "E2-E4", m)
        rh = t12("stratified", "HardConflicts", m)
        rows.append(" & ".join([M(m), DASH, DASH, DASH, DASH, DASH, DASH, r["norm_hv_mean"], rh["norm_hv_mean"]]) + r" \\")
    cap = (r"GitHub declaration-order shuffle control, edit classes E2--E4 ($n=123$, of which 62 hard conflicts anchored on \m{B0_shuf}; seed 20261211, Graphviz 14.1.2; data: T12). "
           r"$G_t$ and $L_t$ are unchanged; top-level nodes, edges, and intra-cluster statements of $G_{t+1}$ are shuffled, except that blocks that set \m{node} defaults stay in place; the shuffled file is checked to have the same nodes, edges, clusters, and attributes as the original. "
           r"\m{B1} compares canonical $G_{t+1}$ against canonical $L_t$ (as in Table~\ref{tab:github}); \m{B1_vs_raw_Lt} compares it against the unchanged developer $L_t$.")
    num = lambda s_: s_.split("/")[0]
    pct = lambda s_: s_[s_.index("(") + 1:s_.index(")")].replace("%", r"\%")
    cut = lambda m, c: num(t12("inter_win_cutoff", "HardConflicts", f"{m}@{c}")["value_or_wtl"])
    col = lambda m: t12("anti_collapse", "HardConflicts", f"{m}_collapse_to_B0_shuf")["value_or_wtl"]
    wx = lambda k: t12("wilcoxon_hv", "E2-E4", k)
    ng = lambda k: t12("nested_gain", "E2-E4", f"B6c_arch_vs_Static3_{k}")
    foot = (rf"On the 62 hard conflicts, \m{{B6c_guard}} collapses to \m{{B0_shuf}} on {num(col('b6c_guard'))} ({pct(col('b6c_guard'))}) vs.\ {num(col('b6c_best'))} ({pct(col('b6c_best'))}) for \m{{B6c_best}}, "
            rf"and wins at the 50/60/70\% cutoffs on {cut('b6c_guard','0.50')} / {cut('b6c_guard','0.60')} / {cut('b6c_guard','0.70')} pairs "
            rf"(vs.\ {cut('b6c_best','0.50')} / {cut('b6c_best','0.60')} / {cut('b6c_best','0.70')} for \m{{B6c_best}} and {cut('b6c_arch','0.50')} / {cut('b6c_arch','0.60')} / {cut('b6c_arch','0.70')} for \m{{B6c_arch}}). "
            rf"Wilcoxon on all 123 pairs: \m{{B6c_best}} vs.\ \m{{B0_shuf}} {wx('B6c_best_vs_B0_shuf')['value_or_wtl']} ($r_{{\mathrm{{rb}}}}={wx('B6c_best_vs_B0_shuf')['rank_biserial']}$, $p={pval(wx('B6c_best_vs_B0_shuf')['p_value'])}$), "
            rf"\m{{B6c_guard}} vs.\ \m{{B0_shuf}} {wx('B6c_guard_vs_B0_shuf')['value_or_wtl']} ($r_{{\mathrm{{rb}}}}={wx('B6c_guard_vs_B0_shuf')['rank_biserial']}$, $p={pval(wx('B6c_guard_vs_B0_shuf')['p_value'])}$). "
            rf"\m{{B6c_arch}} beats \m{{Static3}} on {ng('strict_gain_frac')['value_or_wtl'].replace('%)', chr(92) + '%)')} pairs (mean $\Delta\mathrm{{HV}}={ng('mean_dHV')['value_or_wtl']}$, 95\% CI [{ng('mean_dHV')['ci95_lo']}, {ng('mean_dHV')['ci95_hi']}]).")
    head = r"Method & fail & $\Dpos$ & $\Rord$ & $\Qcr$ & $\dQcr$ (p90) & $\Qad$ & HV & HV$_{\mathrm{hc}}$ \\"
    write("tab_github_shuf.tex", tab(cap, "tab:github_shuf", "lrrrrrrrr", head, rows, foot))

def llm_turn1():
    import statistics as st
    doms = [("cloud_microservices", "Cloud microservices"), ("ml_data_pipeline", "ML data pipelines"), ("os_state_machine", "OS state machines"), (None, "All")]
    rows = []
    for key, lab in doms:
        R = [r for r in T11 if key is None or r["domain"] == key]
        med = lambda c: f"{st.median(float(r[c]) for r in R):.2f}"
        rows.append(" & ".join([lab, str(len(R)), str(sum(float(r["g"]) < 0.03 for r in R)), str(sum(float(r["g"]) < 0 for r in R)),
                                f"{sum(r['guard_tier'] == 'tier1' for r in R)} / {sum(r['guard_tier'] == 'tier2' for r in R)}",
                                med("b1_r_order"), med("best_r_order"), med("guard_r_order"),
                                str(sum(r["guard_lt_best_r_order"] == "1" for r in R))]) + r" \\")
        if key == "os_state_machine":
            rows.append(r"\midrule")
    n_dx = sum(r["guard_lt_best_r_order"] == "1" and "lower_delta_cross" in r["guard_reason"] for r in T11)
    n_dl = sum(r["guard_lt_best_r_order"] == "1" and "lower_dist_plus_len" in r["guard_reason"] for r in T11)
    cap = (r"Turn-1 diagnosis of the guard's order loss on the LLM benchmark (30 scenarios, saved turn-1 outputs re-scored on Graphviz 14.1.2; data: T11). "
           r"$g=\Dpos(\m{B1})-\Dpos(\m{B4})$; tier: the guard's selection tier; $\Rord$: median step-wise order retention of the baseline \m{B1} and of the two picks; "
           r"guard $<$ best: scenarios where the guard's pick has lower $\Rord$ than \m{B6c_best}'s.")
    foot = (rf"All {n_dx + n_dl} such cases are OS state machines, and \m{{B6c_best}} lies in the guard's first tier with $\Rord=1.0$ in each. "
            rf"The guard prefers a lower $\dQcr$ in {n_dx} of them and, at equal crossings, lower area distortion plus length excess in {n_dl}. "
            r"The 30 scenarios start from only 20 distinct seed diagrams (Appendix~D.1), and these cases come from 5 of them.")
    head = r"Domain & $n$ & $g<0.03$ & $g<0$ & tier 1 / 2 & \m{B1} & \m{B6c_best} & \m{B6c_guard} & guard $<$ best \\"
    write("tab_turn1.tex", tab(cap, "tab:turn1", "lrrrcrrrr", head, rows, foot))


# ---------------------------------------------------------------- C.5 paired statistics
def wil_row(scope_rows, scope, key, gv=None):
    kw = dict(scope=scope, category="wilcoxon_hv", comparison_or_metric=key)
    if gv:
        kw["gv_version"] = gv
    r = raw(scope_rows, **kw)
    return [r["value_or_wtl"], signed(r["rank_biserial"]), "$" + pval(r["p_value"]) + "$" if "e-" in r["p_value"] else r["p_value"]]


def wilcoxon():
    names = {"B6c_best_vs_B4": r"\m{B6c_best} vs.\ \m{B4}", "B6c_best_vs_B4_prefilt": r"\m{B6c_best} vs.\ \m{B4_prefilt}",
             "B6c_guard_vs_B4": r"\m{B6c_guard} vs.\ \m{B4}", "B6c_guard_vs_B4_prefilt": r"\m{B6c_guard} vs.\ \m{B4_prefilt}",
             "B6c_guard_vs_B6c_best": r"\m{B6c_guard} vs.\ \m{B6c_best}", "B6c_arch_vs_B6a_arch": r"\m{B6c_arch} vs.\ \m{B6a_arch}",
             "B4_prefilt_vs_B4": r"\m{B4_prefilt} vs.\ \m{B4}", "B6c_best_vs_B0": r"\m{B6c_best} vs.\ \m{B0}", "B6c_guard_vs_B0": r"\m{B6c_guard} vs.\ \m{B0}"}
    common = ["B6c_best_vs_B4", "B6c_best_vs_B4_prefilt", "B6c_guard_vs_B4", "B6c_guard_vs_B4_prefilt", "B6c_guard_vs_B6c_best", "B6c_arch_vs_B6a_arch", "B4_prefilt_vs_B4"]
    rows = []
    for i, k in enumerate(common):
        a = wil_row(T3, "E2-E4", k, "14.1.2")
        b = wil_row(T3, "HardConflicts", k, "14.1.2")
        rows.append((r"\multirow{7}{*}{Synthetic}" if i == 0 else "") + " & " + names[k] + " & " + " & ".join(a + b) + r" \\")
    rows.append(r"\midrule")
    for i, k in enumerate(["B6c_best_vs_B0", "B6c_guard_vs_B0"] + common):
        a = wil_row(T6, "E2-E4", k)
        b = wil_row(T6, "HardConflicts", k)
        rows.append((r"\multirow{9}{*}{GitHub}" if i == 0 else "") + " & " + names[k] + " & " + " & ".join(a + b) + r" \\")
    head = (r"Data & Comparison & \multicolumn{3}{c}{E2--E4} & \multicolumn{3}{c}{Hard conflicts} \\" "\n" r"\cmidrule(lr){3-5}\cmidrule(lr){6-8}" "\n"
            r" & & W/T/L & $r_{\mathrm{rb}}$ & $p$ & W/T/L & $r_{\mathrm{rb}}$ & $p$ \\")
    cap1 = (r"Paired comparisons on normalized hypervolume (data: T3 and T6). Methods that do not contain one another are compared with a paired two-sided Wilcoxon signed-rank test. "
            r"W/T/L counts pairs where the first-named method has higher, equal, or lower HV; $r_{\mathrm{rb}}=(W-L)/(W+L)$. No correction for multiple comparisons.")
    t1 = tab(cap1, "tab:wilcoxon", "llccrccr".replace("ccr", "lcl", 1)[:0] + "llrrlrrl", head, rows)
    # second table: nested gain
    nested = []
    for ds, rows_, scope, label, n in (("Synthetic", T3, "E2-E4", "E2--E4", 90), ("Synthetic", T3, "HardConflicts", "Hard conflicts", 47), ("GitHub", T6, "E2-E4", "E2--E4", 123), ("GitHub", T6, "HardConflicts", "Hard conflicts", 46)):
        g = lambda name: raw(rows_, **({"gv_version": "14.1.2"} if rows_ is T3 else {}), scope=scope, category="nested_gain", comparison_or_metric="B6c_arch_vs_Static3_" + name)
        sg, g1, g5 = g("strict_gain_frac")["value_or_wtl"], g("gain_ge_0.01")["value_or_wtl"], g("gain_ge_0.05")["value_or_wtl"]
        mn, md = g("mean_dHV"), g("median_dHV")
        neg = g("negative_diffs")["value_or_wtl"]
        pct = lambda s: s.replace(" (", r" (").replace("%)", r"\%)")
        nested.append(" & ".join([ds, f"{label} ({n})", pct(sg), pct(g1), pct(g5), f"{mn['value_or_wtl']} [{mn['ci95_lo']}, {mn['ci95_hi']}]", f"{md['value_or_wtl']} [{md['ci95_lo']}, {md['ci95_hi']}]", neg]) + r" \\")
    cap2 = (r"Gain of the archive \m{B6c_arch} over \m{Static3} (data: T3 and T6). Strict gain means $\Delta\mathrm{HV}>10^{-6}$. Intervals are 95\% percentile bootstrap intervals "
            r"(10,000 resamples of pairs). The archive contains the points of \m{Static3}, so no difference is negative (last column).")
    t2 = tab(cap2, "tab:nested", "llrrrllr", r"Data & Scope ($n$) & strict gain & gain $\ge0.01$ & gain $\ge0.05$ & mean $\Delta$HV [CI] & median $\Delta$HV [CI] & negative \\", nested)
    # third table: per-measure comparisons against B0 on GitHub
    meas = {"d_pos": r"$\Dpos$", "delta_cross": r"$\dQcr$", "q_area_dist": r"$\Qad$", "q_len": r"$\Qlen$"}
    rows3 = []
    for m in ("B6c_best", "B6c_guard"):
        for j, (k, lab) in enumerate(meas.items()):
            r = raw(T6, scope="E2-E4", category=f"wilcoxon_{m}_vs_B0", comparison_or_metric=k)
            rows3.append(((r"\multirow{4}{*}{" + M(m) + "}") if j == 0 else "") + " & " + lab + " & " + " & ".join([r["value_or_wtl"], signed(r["rank_biserial"]), ("$" + pval(r["p_value"]) + "$") if "e-" in r["p_value"] else r["p_value"]]) + r" \\")
        rows3.append(r"\midrule" if m == "B6c_best" else "")
    cap3 = (r"Measure-by-measure comparison against \m{B0} on GitHub E2--E4 ($n=123$; data: T6). W/T/L counts pairs where the pick is better, equal, or worse on the measure "
            r"(lower is better for all four). Paired two-sided Wilcoxon signed-rank test.")
    t3 = tab(cap3, "tab:measures", "llcrl", r"Pick & Measure & W/T/L & $r_{\mathrm{rb}}$ & $p$ \\", [r for r in rows3 if r != ""])
    write("tab_wilcoxon.tex", t1 + "\n" + t2 + "\n" + t3)


# ---------------------------------------------------------------- C.6 LLM
def llm_tabs():
    L = lambda scope, m: raw(T7, turn_scope=scope, method=m)
    rows = []
    for m in ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard"]:
        r = L("ALL_TURNS", m)
        rows.append(" & ".join([M(m), r["step_d_pos_med"], r["step_q_area_dist_med"], r["cum_d_pos_med"], r["cum_d_pos_p90"], r["cum_r_order_med"], r["cum_norm_hv_mean"], r["active_c_med"]]) + r" \\")
    cap = (r"Multi-turn LLM benchmark, all 150 transitions (30 scenarios $\times$ 5 turns; data: T7). Step: change from turn $t-1$ to $t$. Cumulative: change from the first diagram to turn $t$. "
           r"Medians, except HV, which is a mean; active: median number of active constraints in the final layout.")
    head = (r" & \multicolumn{2}{c}{Step} & \multicolumn{4}{c}{Cumulative} & \\" "\n" r"\cmidrule(lr){2-3}\cmidrule(lr){4-7}" "\n"
            r"Method & $\Dpos$ & $\Qad$ & $\Dpos$ & $\Dpos$ p90 & $\Rord$ & HV & active \\")
    t1 = tab(cap, "tab:llm", "lrrrrrrr", head, rows)
    rows2 = []
    for m in ["B0", "B1", "B4", "B6c_best", "B6c_guard"]:
        cells = []
        for t in range(1, 6):
            r = L(f"T{t}", m)
            cells += [r["cum_d_pos_med"], r["cum_r_order_med"]]
        rows2.append(" & ".join([M(m)] + cells) + r" \\")
    head2 = (r" & \multicolumn{2}{c}{$t=1$} & \multicolumn{2}{c}{$t=2$} & \multicolumn{2}{c}{$t=3$} & \multicolumn{2}{c}{$t=4$} & \multicolumn{2}{c}{$t=5$} \\" "\n"
             r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}\cmidrule(lr){6-7}\cmidrule(lr){8-9}\cmidrule(lr){10-11}" "\n" r"Method" + r" & $\Dpos$ & $\Rord$" * 5 + r" \\")
    cap2 = r"Cumulative drift and order retention from the first diagram, by turn (medians over the 30 scenarios; data: T7). These are the values plotted in Figure~\ref{fig:llm}."
    t2 = tab(cap2, "tab:llmturns", "l" + "rr" * 5, head2, rows2)
    rows3 = []
    for m in ["B0", "B2", "B4", "B4_prefilt", "B6c_best", "B6c_guard"]:
        rows3.append(" & ".join([M(m)] + [L(f"T{t}", m)["step_r_order_med"] for t in range(1, 6)]) + r" \\")
    cap3 = r"Step-wise order retention $\Rord$ ($t-1\to t$), median over the 30 scenarios, by turn (data: T7)."
    t3 = tab(cap3, "tab:llmsteps", "lrrrrr", r"Method & $t=1$ & $t=2$ & $t=3$ & $t=4$ & $t=5$ \\", rows3)
    write("tab_llm.tex", t1 + "\n" + t2 + "\n" + t3)


# ---------------------------------------------------------------- C.7 ELK
def elk():
    rows = []
    for ds, label, n in (("synthetic", "Synthetic", 90), ("github", "GitHub", 123)):
        rows.append(r"\multicolumn{7}{@{}l}{\emph{" + f"{label} ($n={n}$)" + r"}} \\")
        for m in ["B0", "B4", "B6c_best", "B6c_guard", "ELK_stateless", "ELK_model_order", "ELK_interactive"]:
            r = [x for x in T8 if x["dataset"] == ds and x["scope"] == "E2-E4" and x["method"] == m]
            assert len(r) == 1
            r = r[0]
            rows.append(" & ".join([M(m), r["d_pos_med"], r["r_order_med"], r["q_cross_abs_med"], r["delta_cross_vs_own_stateless_med"], r["q_area_dist_med"], r["norm_hv_mean"]]) + r" \\")
        if ds == "synthetic":
            rows.append(r"\midrule")
    cap = (r"Black-box Graphviz 14.1.2 against white-box \m{elkjs} 0.12.2, E2--E4 (data: T8; medians, HV is a mean). $\Qcr$ is the absolute number of visible crossings. "
           r"$\dQcr$ and $\Qad$ are relative to each engine's own stateless run (\m{B0} or \m{ELK_stateless}), as is the drift to each engine's own previous layout. "
           r"ELK runs without the \DOT constraint attributes (Appendix~E).")
    write("tab_elk.tex", tab(cap, "tab:elk", "lrrrrrr", r"Method & $\Dpos$ & $\Rord$ & $\Qcr$ & $\dQcr$ & $\Qad$ & HV \\", rows))


# ---------------------------------------------------------------- C.8 runtime
def runtime():
    sl = [("synthetic", "Synthetic E2--E4"), ("github", "GitHub E2--E4"), ("github_small_E2-E4", r"\quad small ($\le20$ nodes)"), ("github_medium_E2-E4", r"\quad medium (21--50)"), ("github_large_E2-E4", r"\quad large ($>50$)")]
    rows = []
    for ds, lab in sl:
        g = lambda m: raw(T9, dataset=ds, method=m)
        ms = lambda r: f"{fmt(r['deployed_ms_med'], 1)} / {fmt(r['deployed_ms_p90'], 1)}"
        calls = lambda r: f"{fmt(r['search_calls_med'], 1)} / {fmt(r['deployed_calls_med'], 1)}"
        rows.append(" & ".join([lab, g("B0")["n"], ms(g("B0")), ms(g("B4")), calls(g("B6a")), ms(g("B6a")), calls(g("B6c_guard")), ms(g("B6c_guard"))]) + r" \\")
    cap = (r"Uniform re-timing (Graphviz 14.1.2, median of three runs per pair; data: T9). Every timed block parses both graphs, emits \DOT, renders, and computes the measures. "
           r"Times are median / 90th percentile in ms for the deployed block, which includes the renders a standalone tool needs for the starting points. "
           r"Calls are medians of search renders / deployed renders; the search count is the number of \dotbin invocations inside the search, so it excludes the seed \m{B4} render that Tables~\ref{tab:synth} and~\ref{tab:github} count for \m{B6a}. \m{B6c_best} shares its measurement with \m{B6c_guard}.")
    head = (r" & & \m{B0} & \m{B4} & \multicolumn{2}{c}{\m{B6a}} & \multicolumn{2}{c}{\m{B6c_guard}} \\" "\n" r"\cmidrule(lr){3-3}\cmidrule(lr){4-4}\cmidrule(lr){5-6}\cmidrule(lr){7-8}" "\n"
            r"Slice & $n$ & ms & ms & calls & ms & calls & ms \\")
    write("tab_runtime.tex", tab(cap, "tab:runtime", "lrcccccc", head, rows))


# ---------------------------------------------------------------- C.9 sensitivity
def sens():
    t10 = lambda sweep, setting, m: raw(T10, sweep=sweep, setting=setting, method=m)
    settings = [("D_cap=0.25", "scale 0.25"), ("D_cap=0.35 (default)", "scale 0.35 (default)"), ("D_cap=0.50", "scale 0.50"), ("exp(-D_pos/0.20)", r"$\exp(-\Dpos/0.20)$")]
    meths = ["B1", "B4", "B6c_best", "B6c_guard", "Static3", "B6c_arch"]
    rows = [" & ".join([lab] + [t10("hv_drift_map", st, m)["mean_hv"] for m in meths]) + r" \\" for st, lab in settings]
    cap1 = (r"Sensitivity of the synthetic E2--E4 results ($n=90$) to the drift mapping, by deterministic re-scoring of the saved archives (data: T10). Mean HV under four mappings; "
            r"archive values are lower bounds under non-default mappings.")
    t1 = tab(cap1, "tab:sens", "lrrrrrr", r"Drift mapping & " + " & ".join(M(m) for m in meths) + r" \\", rows)
    rows2 = []
    for sweep, st, lab in (("guard_floor", "0.50g", r"floor $0.50\,g$"), ("guard_floor", "0.60g (default)", r"floor $0.60\,g$ (default)"), ("guard_floor", "0.70g", r"floor $0.70\,g$"),
                           ("guard_dist_cap", "0.25", "limit 0.25"), ("guard_dist_cap", "0.35 (default)", "limit 0.35 (default)"), ("guard_dist_cap", "0.45", "limit 0.45")):
        r = t10(sweep, st, "B6c_guard")
        rows2.append(" & ".join([lab, r["mean_hv"], f"{r['collapse_hard']}/{r['n_hard']}", f"{r['inter_win_050']} / {r['inter_win_060']} / {r['inter_win_070']}"]) + r" \\")
    cap2 = r"Sensitivity of \m{B6c_guard} to its stability floor and distortion limit on the 47 synthetic hard conflicts (data: T10). Collapse: pairs where the pick falls back to \m{B1}. Wins@50/60/70: genuine intermediate wins at the three cutoffs."
    t2 = tab(cap2, "tab:sens2", "lccc", r"Setting & mean HV (all 90) & collapse & wins@50/60/70 \\", rows2)
    ms = ["B0", "B1", "B2", "B3", "B4", "B4_prefilt", "B6a", "B6c_best", "B6c_guard"]
    rows3 = [" & ".join([lab] + [fmt(f(t10("hv_drift_map", st, m)["zero_hv_frac"]) * 100, 1) for m in ms]) + r" \\" for st, lab in settings[:3]]
    cap3 = r"Percentage of the 90 synthetic E2--E4 pairs on which a method's hypervolume is zero, because $\spos=0$ (drift at or above the scale), by drift scale (data: T10)."
    t3 = tab(cap3, "tab:cliff", "l" + "r" * 9, "Scale & " + " & ".join(M(m) for m in ms) + r" \\", rows3)

    # GitHub out-of-sample drift mapping (n=123)
    gh_meths = ["B0", "B1", "B4", "B4_prefilt", "B6c_best", "B6c_guard", "Static3", "B6c_arch"]
    gh_rows = [" & ".join([lab] + [t10("github_hv_drift_map", st, m)["mean_hv"] for m in gh_meths]) + r" \\" for st, lab in settings]
    cap_gh1 = (r"Out-of-sample sensitivity on GitHub E2--E4 ($n=123$) to the drift mapping, by deterministic re-scoring of the saved archives (data: T10). "
               r"\m{B6c_best} ranks first and \m{B6c_guard} beats \m{B0} and \m{B4} across all four mappings.")
    t_gh1 = tab(cap_gh1, "tab:sens_gh", "lrrrrrrrr", r"Drift mapping & " + " & ".join(M(m) for m in gh_meths) + r" \\", gh_rows)

    # GitHub guard threshold sensitivity (n=123, 46 hard conflicts)
    gh_grows = []
    for sweep, st, lab in (("github_guard_floor", "0.50g", r"floor $0.50\,g$"), ("github_guard_floor", "0.60g (default)", r"floor $0.60\,g$ (default)"), ("github_guard_floor", "0.70g", r"floor $0.70\,g$"),
                           ("github_guard_dist_cap", "0.25", "limit 0.25"), ("github_guard_dist_cap", "0.35 (default)", "limit 0.35 (default)"), ("github_guard_dist_cap", "0.45", "limit 0.45")):
        r = t10(sweep, st, "B6c_guard")
        gh_grows.append(" & ".join([lab, r["mean_hv"], r["mean_hv_hard"], f"{r['collapse_hard']}/{r['n_hard']}", f"{r['inter_win_050']} / {r['inter_win_060']} / {r['inter_win_070']}"]) + r" \\")
    cap_gh2 = r"Out-of-sample sensitivity of \m{B6c_guard} to its stability floor and distortion limit on GitHub E2--E4 ($n=123$, 46 hard conflicts; data: T10). Collapse: fallbacks to \m{B0}."
    t_gh2 = tab(cap_gh2, "tab:sens_gh2", "lrrcc", r"Setting & mean HV (123) & mean HV$_{\mathrm{hc}}$ (46) & collapse & wins@50/60/70 \\", gh_grows)

    # LLM fixed-trajectory drift mapping (n=150 transitions)
    llm_meths = ["B0", "B1", "B2", "B4", "B4_prefilt", "B6c_best", "B6c_guard"]
    llm_rows = [" & ".join([lab] + [t10("llm_hv_drift_map", st, m)["mean_hv"] for m in llm_meths]) + r" \\" for st, lab in settings]
    cap_llm = (r"Out-of-sample sensitivity on the LLM multi-turn benchmark ($n=150$ transitions; data: T10). "
               r"Multi-turn trajectories are fixed from the saved run and only cumulative HV scoring is varied, rather than re-branching trajectories. "
               r"The ranking of all nine evaluated methods is identical across all four mappings.")
    t_llm = tab(cap_llm, "tab:sens_llm", "lrrrrrrr", r"Drift mapping & " + " & ".join(M(m) for m in llm_meths) + r" \\", llm_rows)

    # Internal B6c search weight & gate ablation (Synthetic E2-E4, n=90)
    abl_cfgs = [
        ("default", r"default"),
        ("uniform_unit_scores", r"uniform unit weights $(1,1,1,1)$"),
        ("equal_SR_weights", r"equal $\Sstab/\Sread$ weights $(0.50,0.50)$"),
        ("gate_looser_0.50", r"looser gate $\Sstab \ge 0.50$"),
        ("gate_tighter_0.70", r"tighter gate $\Sstab \ge 0.70$"),
    ]
    abl_rows = []
    for st, lab in abl_cfgs:
        rb = t10("synth_search_ablation", st, "B6c_best")
        rg = t10("synth_search_ablation", st, "B6c_guard")
        ra = t10("synth_search_ablation", st, "B6c_arch")
        abl_rows.append(" & ".join([
            lab, rb["mean_hv"], rg["mean_hv"], ra["mean_hv"],
            f"{rg['collapse_hard']}/{rg['n_hard']}",
            f"{rg['inter_win_050']} / {rg['inter_win_060']} / {rg['inter_win_070']}",
            rg["dot_calls_med"],
        ]) + r" \\")
    cap_abl = (r"Isolated single-factor ablation of internal \m{B6c} search constants on synthetic E2--E4 ($n=90$, Graphviz 14.1.2; data: T10). "
               r"Collapse and wins@50/60/70 are reported for \m{B6c_guard} on the 47 hard conflicts; calls are median \dotbin search renders.")
    t_abl = tab(cap_abl, "tab:sens_abl", "lrrrccc", r"Search variant & \m{B6c_best} HV & \m{B6c_guard} HV & \m{B6c_arch} HV & collapse & wins@50/60/70 & calls \\", abl_rows)

    write("tab_sens.tex", t1 + "\n" + t2 + "\n" + t3 + "\n" + t_gh1 + "\n" + t_gh2 + "\n" + t_llm + "\n" + t_abl)


if __name__ == "__main__":
    synth(); xver(); github(); github_shuf(); wilcoxon(); llm_tabs(); llm_turn1(); elk(); runtime(); sens()
    print("appendix tables written")
