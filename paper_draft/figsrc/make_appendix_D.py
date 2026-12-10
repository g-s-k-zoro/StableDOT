#!/usr/bin/env python3
"""Write sections/appD_llm.tex (Appendix D: LLM benchmark). Static facts come from the frozen manifest and the raw run
files; the three example transcripts are chosen by fixed rules and their numbers are read from llm_eval_results.json."""
import difflib
import json
import statistics
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RAW = ROOT / "runs" / "llm_raw" / "gemini-3.5-flash-lite"
MAN = json.loads((ROOT / "paper_evidence" / "datasets" / "llm_scenarios_manifest.json").read_text(encoding="utf-8"))
RES = json.loads((RAW / "llm_eval_results.json").read_text(encoding="utf-8"))
SC = {f"llm_seq_{i:02d}": json.loads((RAW / f"llm_seq_{i:02d}.json").read_text(encoding="utf-8")) for i in range(30)}
fm = lambda x, n=3: f"{x:.{n}f}"
BEST = "B6c"  # the raw records store B6c_best under "B6c"

# ---------------------------------------------------------------- facts
seed_nodes = [s["seed_nodes"] for s in MAN["scenarios"]]
by_dom = {}
for s in MAN["scenarios"]:
    by_dom.setdefault(s["domain"], []).append(s["seed_nodes"])
turn_prompts = {}
for sid in ("llm_seq_00", "llm_seq_10", "llm_seq_20"):
    turn_prompts[SC[sid]["domain"]] = [t["prompt"] for t in SC[sid]["turns"]]
doms = list(turn_prompts)
types = [t["type"] for t in SC["llm_seq_00"]["turns"]]
ec = MAN["edit_class_counts"]
us = MAN["usage_totals"]


def tt(s):  # escape for \texttt inside a table cell
    return s.replace("\\", r"\textbackslash{}").replace("_", r"\_").replace("&", r"\&").replace("#", r"\#").replace("%", r"\%")


# ---------------------------------------------------------------- example selection
def step(sid_i, t, m, key="step_metrics", k="d_pos"):
    return RES[sid_i]["turns"][t]["methods"][m][key][k]


idx = {r["scenario_id"]: i for i, r in enumerate(RES)}
ex1 = max(range(30), key=lambda i: step(i, 1, "B0"))                      # turn 2 (refactor): largest raw step drift
cloud = [i for i in range(30) if RES[i]["domain"] == "cloud_microservices"]
ex2 = max(cloud, key=lambda i: step(i, 1, "B0", "cum_metrics") - step(i, 2, "B0", "cum_metrics"))  # largest B0 cumulative drop at turn 3
cands = [i for i in range(30) if step(i, 0, "B6c_guard", "step_metrics", "r_order") is not None and step(i, 0, "B6c_guard", "step_metrics", "r_order") < 1.0
         and step(i, 0, BEST, "step_metrics", "r_order") == 1.0]
ex3 = max(cands, key=lambda i: (step(i, 0, "B6c_guard", "step_metrics", "order_pairs"), -i))  # guard loses order at turn 1, best keeps it


def diff_lines(i, t, limit=8):
    prev = SC[RES[i]["scenario_id"]]["seed_dot"] if t == 0 else SC[RES[i]["scenario_id"]]["turns"][t - 1]["dot_src"]
    new = SC[RES[i]["scenario_id"]]["turns"][t]["dot_src"]
    a = [l.rstrip() for l in prev.strip().splitlines()]
    b = [l.rstrip() for l in new.strip().splitlines()]
    d = [l for l in difflib.unified_diff(a, b, lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
    return d[:limit], len(d)


def example(i, t, title, note, methods=("B0", "B1", "B4", BEST, "B6c_guard")):
    sc = SC[RES[i]["scenario_id"]]
    d, n = diff_lines(i, t)
    verb = "\n".join(x[:100] for x in d)
    rows = []
    for m in methods:
        name = {"B6c": "B6c_best"}.get(m, m)
        r = RES[i]["turns"][t]["methods"][m]
        rows.append(r"\m{" + name + "} & " + " & ".join([fm(r["step_metrics"]["d_pos"]), fm(r["step_metrics"]["r_order"]) if r["step_metrics"]["r_order"] is not None else "--",
                                                            fm(r["cum_metrics"]["d_pos"]), fm(r["cum_metrics"]["r_order"]) if r["cum_metrics"]["r_order"] is not None else "--"]) + r" \\")
    return (r"\paragraph{" + title + r"}" + f" Scenario \\m{{{RES[i]['scenario_id']}}} ({RES[i]['domain'].replace('_', ' ')}), turn {t + 1} (\\m{{{sc['turns'][t]['type']}}}). "
            r"The instruction was: ``" + tt(sc["turns"][t]["prompt"].rstrip().rstrip(".")) + ".'' " + note + f" The model's output differs from its input in {n} line" + ("" if n == 1 else "s")
            + (f"; the first {len(d)} are:" if n > len(d) else ":") + "\n"
            r"{\footnotesize\begin{verbatim}" + "\n" + verb + "\n" + r"\end{verbatim}}" + "\n"
            r"\begin{center}\footnotesize\setlength{\tabcolsep}{5pt}\begin{tabular}{@{}lrrrr@{}}\toprule" "\n"
            r" & step $\Dpos$ & step $\Rord$ & cumulative $\Dpos$ & cumulative $\Rord$ \\\midrule" "\n" + "\n".join(rows) + "\n" + r"\bottomrule\end{tabular}\end{center}" + "\n")


tex = r"""\section{LLM Benchmark Details}
\label{app:llm}
\numberwithin{table}{subsection}

\subsection{Scenarios}
There are 30 scenarios in three domains, ten per domain, and each runs five edit turns, which gives 150 transitions. The seed graphs have """ + f"{min(seed_nodes)}--{max(seed_nodes)} nodes (median {int(statistics.median(seed_nodes))}). " + r"""The ten seeds of a domain differ in a few optional nodes.
\begin{itemize}[leftmargin=1.6em,itemsep=1pt,topsep=3pt]
\item \emph{Cloud microservices} (""" + f"{min(by_dom['cloud_microservices'])}--{max(by_dom['cloud_microservices'])}" + r""" nodes): three clusters (edge and auth, core services, data and messaging) with an API gateway, an order service, databases, a cache, and a message bus.
\item \emph{ML data pipelines} (""" + f"{min(by_dom['ml_data_pipeline'])}--{max(by_dom['ml_data_pipeline'])}" + r""" nodes): three clusters (ingestion, training, serving) from raw events to a serving API and a drift monitor.
\item \emph{OS state machines} (""" + f"{min(by_dom['os_state_machine'])}--{max(by_dom['os_state_machine'])}" + r""" nodes): a process-state graph with cycles and no clusters, plus a varying number of interrupt states.
\end{itemize}

\subsection{Model and prompts}
The model is \m{gemini-3.5-flash-lite} at temperature """ + f"{MAN['temperature']:g}" + r""" with thinking level \m{LOW}. The whole run used """ + f"{us['prompt_tokens']:,}" + r""" prompt tokens and """ + f"{us['candidates_tokens']:,}" + r""" output tokens (""" + f"{us['total_tokens']:,}" + r""" in total), and """ + f"{MAN['total_syntax_retries']}" + r""" syntax retries were needed in the whole run, over the 150 calls. The system prompt is
{\footnotesize\begin{verbatim}
""" + "\n".join(textwrap.wrap(MAN["system_prompt"], 100)) + r"""
\end{verbatim}}
In every turn the model receives its own previous output (the seed in turn 1) and the instruction in the form
{\footnotesize\begin{verbatim}
Current Graphviz DOT file:
```dot
<current DOT>
```

Requested edit:
<instruction>
\end{verbatim}}
If the answer has no \DOT block, does not parse, or does not render, the same message is sent again with a note that gives the error and asks for a fix, at most twice. The model's chain of outputs is shared by all methods: each method reads constraints off its own previous layout and applies them to the new graph, and \m{B0} is the model's output as written.

\subsection{Turn types and instructions}
\begin{table}[H]
\caption{The five turn types and their instructions. Placeholders are filled per domain as shown. Edit classes over the 150 transitions: """ + f"E4 {ec['E4']}, E1 {ec['E1']}, E2 {ec['E2']}" + r""".}
\label{tab:llmprompts}
\centering\footnotesize\setlength{\tabcolsep}{3pt}\renewcommand{\arraystretch}{1.1}
\newcommand{\pc}[1]{\raggedright\arraybackslash #1}
\begin{tabular}{@{}>{\pc}p{0.1\linewidth} >{\pc}p{0.27\linewidth} >{\pc}p{0.27\linewidth} >{\pc}p{0.27\linewidth}@{}}
\toprule
Turn & Cloud microservices & ML data pipelines & OS state machines \\
\midrule
""" + "\n".join(f"{i + 1} " + "& " + " & ".join(tt(turn_prompts[d][i]) for d in doms) + r" \\" for i in range(5)) + r"""
\bottomrule
\end{tabular}
\end{table}
The turn types are, in order, \m{""" + "}, \\m{".join(t.replace("_", "\\_") if False else t for t in types) + r"""}. Turn 2 asks for formatting only, so the graph stays isomorphic (E1), and turn 3 is the first to add a labelled edge.

\subsection{Example transcripts}
We chose three examples by fixed rules. Each shows the instruction, the lines the model changed, and the measures of five methods for that turn (step: from the previous turn; cumulative: from the first diagram).
""" + example(ex1, 1, "A formatting request that moves the raw layout.", "Rule: the formatting turn with the largest step drift of \\m{B0}. The nodes and edges are unchanged (edit class E1), but the model rewrote the node lines and dropped the default node attributes, as the first lines of the diff show. \\m{B1} renders a canonical ordering of the same nodes and edges, so its drift here comes from the changed attributes and not from the topology. No method keeps the layout in this turn.") \
    + example(ex2, 2, "The label effect at turn 3.", "Rule: the cloud scenario in which the cumulative drift of \\m{B0} falls most from turn 2 to turn 3. The new edge carries a label, which switches Graphviz to a different layout mode (Section~\\ref{sec:llm}).") \
    + example(ex3, 0, "The guard's order loss at turn 1.", "Rule: among the scenarios where \\m{B6c_guard} keeps less than all order at turn 1 and \\m{B6c_best} keeps all of it, the one with the most same-rank pairs.")
Path(HERE.parent / "sections" / "appD_llm.tex").write_text(tex)
print("examples:", RES[ex1]["scenario_id"], RES[ex2]["scenario_id"], RES[ex3]["scenario_id"])
