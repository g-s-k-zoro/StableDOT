#!/usr/bin/env python3
"""Build the main-text tables 2 and 3 directly from paper_evidence/tables/*.csv (no hand-typed numbers)."""
from pathlib import Path

from evidence import T2, T3, T5, T6, T7, f, strat, llm, t3, t6, fmt

OUT = Path(__file__).resolve().parents[1] / "tables"
M = lambda n: r"\m{" + n + "}"


def hv_arch(rows, scope, name, gv=None):
    for r in rows:
        if r["scope"] == scope and r["category"] == "hv_mean" and (gv is None or r["gv_version"] == gv):
            if r["comparison_or_metric"] == name or (name == "Static3" and r["comparison_or_metric"].startswith("Static3")):
                return f(r["value_or_wtl"])
    raise KeyError((scope, name))


def headline():
    meths = ["B0", "B1", "B4", "B4_prefilt", "B6c_best", "B6c_guard"]
    cells = {}
    for m in meths:
        cells[m] = [
            strat(T2, "E2-E4", m, "d_pos_med"), strat(T2, "E2-E4", m, "delta_cross_p90"), strat(T2, "E2-E4", m, "norm_hv_mean"),
            strat(T5, "E2-E4", m, "d_pos_med"), strat(T5, "E2-E4", m, "delta_cross_p90"), strat(T5, "E2-E4", m, "norm_hv_mean"),
            llm("ALL_TURNS", m, "cum_d_pos_med"), llm("ALL_TURNS", m, "cum_norm_hv_mean"),
        ]
    hv_cols = [2, 5, 7]
    best = {c: max(cells[m][c] for m in meths) for c in hv_cols}
    lines = []
    for m in meths:
        v = cells[m]
        fm = [fmt(v[0]), fmt(v[1], 1), fmt(v[2]), fmt(v[3]), fmt(v[4], 1), fmt(v[5]), fmt(v[6]), fmt(v[7])]
        for c in hv_cols:
            if abs(v[c] - best[c]) < 1e-12:
                fm[c] = r"\textbf{" + fm[c] + "}"
        lines.append(M(m) + " & " + " & ".join(fm) + r" \\")
    arch = []
    for name in ("Static3", "B6c_arch"):
        a = hv_arch(T3, "E2-E4", name, "14.1.2")
        b = hv_arch(T6, "E2-E4", name)
        arch.append(M(name) + " & \\multicolumn{2}{c}{} & " + fmt(a) + " & \\multicolumn{2}{c}{} & " + fmt(b) + " & & -- \\\\")
    tex = r"""\begin{table}[tbp]
\caption{Headline results (Graphviz 14.1.2): the synthetic suite ($n=90$) and the GitHub corpus ($n=123$), both E2--E4, and the 150 LLM transitions (cumulative from the first diagram, all turns). $\Dpos$: median drift. $\dQcr$: 90th percentile of crossings added relative to \m{B0}. HV: mean normalized hypervolume (best single layout in bold). Archives (last block) are not comparable with single layouts. \m{B4} fails to render on 5.69\% of the GitHub pairs; the other methods never fail. Extended tables: Appendix~C.}
\label{tab:headline}
\centering\footnotesize\setlength{\tabcolsep}{4.2pt}
\begin{tabular}{@{}l ccc ccc cc@{}}
\toprule
 & \multicolumn{3}{c}{Synthetic E2--E4} & \multicolumn{3}{c}{GitHub E2--E4} & \multicolumn{2}{c}{LLM, cumulative} \\
\cmidrule(lr){2-4}\cmidrule(lr){5-7}\cmidrule(lr){8-9}
Method & $\Dpos$ & $\dQcr$ & HV & $\Dpos$ & $\dQcr$ & HV & $\Dpos$ & HV \\
\midrule
""" + "\n".join(lines) + r"""
\midrule
""" + "\n".join(arch) + r"""
\bottomrule
\end{tabular}
\end{table}
"""
    (OUT / "tab_headline.tex").write_text(tex)


def pct(s):
    return s.split()[0].split("/")[0]


def hard(with_b6a: bool, fname: str):
    def row(m, key_collapse, syn_key, gh_key):
        cs = f"{pct(t3('HardConflicts', 'anti_collapse', key_collapse[0])['value_or_wtl'])}" if key_collapse[0] else "--"
        cg = f"{pct(t6('HardConflicts', 'anti_collapse', key_collapse[1])['value_or_wtl'])}" if key_collapse[1] else "--"
        s = [pct(t3("HardConflicts", "inter_win_cutoff", f"{syn_key}@{c}")["value_or_wtl"]) for c in ("0.50", "0.60", "0.70")]
        g = [pct(t6("HardConflicts", "inter_win_cutoff", f"{gh_key}@{c}")["value_or_wtl"]) for c in ("0.50", "0.60", "0.70")]
        return M(m) + f" & {cs} & " + " & ".join(s) + f" & & {cg} & " + " & ".join(g) + r" \\"
    rows = [row("B4_prefilt", (None, None), "b4_prefilt", "b4_prefilt")]
    if with_b6a:
        rows.append(row("B6a", ("b6a_collapse_to_B1", "b6a_collapse_to_B0"), "b6a", "b6a"))
    rows += [row("B6c_best", ("b6c_best_collapse_to_B1", "b6c_best_collapse_to_B0"), "b6c_best", "b6c_best"),
             row("B6c_guard", ("b6c_guard_collapse_to_B1", "b6c_guard_collapse_to_B0"), "b6c_guard", "b6c_guard"),
             row("B6c_arch", (None, None), "b6c_arch", "b6c_arch")]
    cap = (r"Hard conflicts (47 synthetic pairs, 46 GitHub pairs), counts of pairs. \emph{Collapse}: the pick falls back to the stateless baseline (\m{B1} on synthetic, \m{B0} on GitHub). "
           r"\emph{Win@$\rho$}: a genuine intermediate win at stability cutoff $\rho=50$, 60, or 70\% (Section~\ref{sec:setup}); for \m{B6c_arch}, any archive point may qualify. "
           r"The 60\% column equals the guard's own floor, so it favors \m{B6c_guard} by construction.")
    tex = (r"\begin{table}[" + ("tbp" if not with_b6a else "H") + "]\n" + r"\caption{" + cap + "}\n" + r"\label{" + ("tab:hard" if not with_b6a else "tab:hard_full") + "}\n" +
           r"\centering\footnotesize\setlength{\tabcolsep}{5pt}" + "\n" + r"\begin{tabular}{@{}lccccccccc@{}}" + "\n" + r"\toprule" + "\n" +
           r" & \multicolumn{4}{c}{Synthetic ($n=47$)} & & \multicolumn{4}{c}{GitHub ($n=46$)} \\" + "\n" +
           r"\cmidrule(lr){2-5}\cmidrule(lr){7-10}" + "\n" +
           r"Method & collapse & win@50 & win@60 & win@70 & & collapse & win@50 & win@60 & win@70 \\" + "\n" + r"\midrule" + "\n" +
           "\n".join(rows) + "\n" + r"\bottomrule" + "\n" + r"\end{tabular}" + "\n" + r"\end{table}" + "\n")
    (OUT / fname).write_text(tex)


if __name__ == "__main__":
    headline()
    hard(False, "tab_hard.tex")
    hard(True, "tab_hard_full.tex")
    print("tables written to", OUT)
