# StableDOT paper upgrade: Revision Blueprint (Step 0)

Status: **approved with author decisions of 2026-12-10, applied below**: single-column layout (Sec. 2.5), float and caption style of arXiv:2402.04347 (J3), Graphviz 14.1.2 only (Sec. 7.1). Step 1 is in progress. Nothing in `main.tex`, `sections/`, `tables/`, `figures/`, `references.bib`, or `paper_evidence/` was changed in Step 0. This file is the only new artifact.

Contents: 0 Audit snapshot, 1 Notation lock, 2 Main text vs. appendix map, 3 Figure storyboard, 4 Introduction skeleton, 5 Literature candidates and verification checklist, 6 Open judgment calls, 7 Open items and risks.

---

## 0. Audit snapshot (what the current draft is)

| Item | Current state |
|---|---|
| Layout | `article`, 10 pt, two columns, 0.7 in side margins, IEEE-like captions ("Fig.", "TABLE I"). |
| Length | **16 pages**; references start on p. 15, so the main text is about **14.3 pages**. Target is 8-9. Needed cut: about 40%. |
| Word count (markup stripped, approx.) | Abstract 355, Intro 591, Background 432, Method 2195, Setup 1173, Results 3065, Limits 1123, Related 316, Conclusion 310. Total about 9,560. |
| Floats | 8 figures (all 8 are full-width `figure*`), 11 tables (I-XI), 1 algorithm. |
| Intro problems | Opens with "Teams ... Large language models now edit..." and never defines DOT. Jumps to $D_{\mathrm{pos}}$, $R_{\mathrm{ord}}$ and a 30-node, 5-panel figure on the first page. Has no literature paragraph (related work is deferred to Sec. 7). |
| Evidence check | Spot-checked 25+ headline numbers against `T2, T3, T6, T9` (e.g. 34/85/4, $p=2.951\times10^{-7}$; 0.6625 vs 0.6724; 52.2%; 311.4/659.8 ms; 4/47, 18/47). **All matched.** A full cross-check is Step 9. |
| Build tools | Not on the Windows PATH. **WSL Ubuntu-22.04 has `pdflatex`, `bibtex`, `python3`, TikZ, and `dot` 2.43.0.** Graphviz 14.1.2 (the paper's primary version) is **not** found on this machine (see Sec. 7). |
| Untracked files | `paper_draft/*.aux/.log/.blg/.out`, `build*.log`: build leftovers. I have not touched them. I suggest a `.gitignore`, not deletion. |

Problems found in the audit that the lock table below fixes:

1. **Two spellings for one quantity.** Area distortion appears as `$Q_{\mathrm{area\_dist}}$` (macro `\Qad`) in Sec. 3 and as `$Q_{\mathrm{area}}^{\mathrm{d}}$` in Sec. 4 and the tables. The same split exists for aspect distortion.
2. **Symbol clashes.** `R` is both the readability score (`R = 0.55 q_cr + 0.45 q_geom`) and the prefix of $R_{\mathrm{ord}}$ and $R_{\mathrm{rank}}$. `S` is the stability score. `ε` is both the 5 pt rank tolerance and the edit-neighborhood indicator $\epsilon(v)$.
3. **Score names that do not match the quantity names.** Scores are `q_cr` while the quantity is $Q_{\mathrm{cross}}$.
4. **`B6c` naming.** `StableDOT` is used for the whole system, but the abstract and intro sometimes write `B6c_guard` where they mean the system.
5. **DOT / `dot`.** The draft uses `\texttt{dot}` for the engine (14 places) and plain "DOT" for the language (32 places). That is the right split, but it is not enforced by a macro, and some bare "dot" tokens remain. Step 9 greps for them.
6. **Prose.** Several stiff or formulaic phrases (list in Sec. 1.7).

---

## 1. Notation and terminology lock table

### 1.1 Language, engine, and typography

| Concept | Spelling in text | LaTeX macro (new) | Rule |
|---|---|---|---|
| Graph description language | DOT (upright caps) | `\DOT` | Always caps. "DOT file", "DOT text", "DOT source". Never "dot language". |
| Graphviz layered layout engine / binary | `dot` (monospace) | `\dotbin` -> `\texttt{dot}` | Always monospace, lowercase. "a `dot` call", "`dot -Tjson`". Never plain "dot", never "Dot". |
| File extensions | `.dot`, `.gv` (monospace) | `\texttt{}` | |
| Graphviz | Graphviz (upright) | none | Version always written "Graphviz 2.43.0" / "Graphviz 14.1.2" (no "v"). |
| ELK | ELK, `elkjs` 0.12.2 (monospace for the package) | none | |
| The system / tool | StableDOT | `\StableDOT` | Names the whole approach: constraint extraction + `B6c` search + selectors. Not an algorithm name. |
| Attributes and keywords | `rank=same`, `minlen=0`, `newrank=true`, `constraint=false`, `shape=record` (monospace) | `\texttt{}` | Written exactly as in DOT syntax. |
| Edit classes | E1, E2, E3, E4 (upright, not monospace) | none | "E2--E4" with en-dash. |
| Probes | P1, P2, P3, P4a-d, P5a-c (upright) | none | |
| Pair identifiers | `pair_052`, `gh_0051` (monospace) | `\m{}` | |
| Evidence files | `T1_graphviz_semantics.csv` (monospace) | `\texttt{}` | Only in appendices. |
| Float labels | Figure 1, Table 1, Algorithm 1; appendix floats Figure B.1, Table C.1 | | Decided (J3): style of arXiv:2402.04347, drop the IEEE "TABLE I" look. |

### 1.2 Method names (monospace via the existing `\m{}` macro; plots must print the *same* string)

| Name | Meaning | Where it appears |
|---|---|---|
| `B0` | Stateless: render $G_{t+1}$ as written | Main |
| `B1` | Stateless on the canonical form (alphabetical node/edge order) | Main |
| `B2` | Order constraints only (all pinned) | Appendix C |
| `B3` | Rank constraints only (all pinned) | Appendix C, failure statistics |
| `B4` | Full static pinning (rank + order) | Main |
| `B4_prefilt` | `B4` after the one-call structural pre-filter | Main |
| `B6a`, `B6a_arch` | Earlier backward-release search (and its archive) | Appendix A / C only |
| `B6b` | Earlier forward-selection search (negative result) | Main (one sentence + number), detail Appendix A |
| `B6c` | The coupled-unit relaxation search (algorithm) | Main |
| `B6c_arch` | The nondominated archive `B6c` returns | Main |
| `B6c_best` | Selector 1: balanced utility pick from the archive | Main |
| `B6c_guard` | Selector 2: three-tier anti-collapse pick from the archive | Main |
| `Static3` | Archive of the three static points ({`B1` or `B0`}, `B4`, `B4_prefilt`) | Main (nested comparison) |
| `ELK_stateless`, `ELK_model_order`, `ELK_interactive` | The three `elkjs` modes | Main (Fig. 6), Appendix C |

Rules: never write "B6c-best", "B6c best", "StableDOT-best", or "B6c (guard)". The word "archive" always means a nondominated set; "operating point" or "pick" means one layout chosen from it. Subscript-free names only (no `B_{6c}`).

### 1.3 Mathematical symbols (macros in `main.tex`; **bold = change from current draft**)

| Quantity | Symbol | Macro | Status |
|---|---|---|---|
| Position drift | $D_{\mathrm{pos}}$ | `\Dpos` | unchanged |
| Rank retention | $R_{\mathrm{rank}}$ | `\Rrank` | unchanged |
| Order retention | $R_{\mathrm{ord}}$ | `\Rord` | unchanged |
| Visible crossings | $Q_{\mathrm{cross}}$ | `\Qcr` | unchanged |
| Extra crossings vs. `B0` | $\Delta Q_{\mathrm{cross}}$ | `\dQcr` | unchanged |
| Area ratio (candidate / `B0`) | $Q_{\mathrm{area}}$ | `\Qarea` | **new macro** (currently inline `Q_{\mathrm{area}}`) |
| Aspect-ratio ratio | $Q_{\mathrm{ar}}$ | `\Qar` | **new macro** |
| Edge-length ratio | $Q_{\mathrm{len}}$ | `\Qlen` | unchanged |
| Area distortion $=\lvert\log_2 Q_{\mathrm{area}}\rvert$ | **$Q^{\mathrm{d}}_{\mathrm{area}}$** | `\Qad` | **one spelling only** (drop `Q_{\mathrm{area\_dist}}`) |
| Aspect distortion $=\lvert\log_2 Q_{\mathrm{ar}}\rvert$ | **$Q^{\mathrm{d}}_{\mathrm{ar}}$** | `\Qrd` | **one spelling only** |
| Four hypervolume scores | $s_{\mathrm{pos}},\ s_{\mathrm{ord}},\ \boldsymbol{q_{\mathrm{cross}}},\ q_{\mathrm{geom}}$ | `\spos` etc. | **`q_cr` -> `q_cross`** (matches $Q_{\mathrm{cross}}$) |
| Stability score | **$S_{\mathrm{stab}}=0.65\,s_{\mathrm{pos}}+0.35\,s_{\mathrm{ord}}$** | `\Sstab` | **was `S`** |
| Readability score | **$S_{\mathrm{read}}=0.55\,q_{\mathrm{cross}}+0.45\,q_{\mathrm{geom}}$** | `\Sread` | **was `R`; clashed with $R_{\mathrm{ord}}$** |
| Edit-neighborhood indicator | **$\eta(v)$** | | **was $\epsilon(v)$; clashed with $\epsilon=5$ pt** |
| Node score terms | $c(v),\ \sigma(v),\ \eta(v),\ \kappa(v)$ | | `c, sigma, kappa` unchanged |
| Hypervolume | HV (upright, no math) | | "normalized HV" |
| Stability gain of full pinning | $g=D_{\mathrm{pos}}(\texttt{B1})-D_{\mathrm{pos}}(\texttt{B4})$ ($\texttt{B0}$ on GitHub) | | unchanged |
| Retention cutoff | $\rho\in\{0.50,0.60,0.70\}$ | | unchanged |
| Rank tolerance | $\epsilon=5$ pt | | unchanged |
| Graph objects | $G_t,\ G_{t+1},\ L_t,\ L_{t+1},\ L^{0}_{t+1},\ V_s,\ \Delta G,\ N_1(\Delta G)$ | | unchanged |
| Coupled units | $U_{\mathrm{rank}},U_{\mathrm{node}},U_{\mathrm{cross}},U_{\mathrm{order}},U_{\mathrm{edit}}$ | | unchanged |
| Effect size | $r_{\mathrm{rb}}$, W/T/L | | unchanged |

Rule: every symbol is defined once, in one place, before first use (main text for the four headline metrics, Appendix A for the rest). Tables use the same symbols in their column heads. Plots use words, not symbols, on axes ("Drift $D_{\mathrm{pos}}$"), with the symbol in parentheses.

### 1.4 Terms of the protocol (define once, then reuse verbatim)

| Term | One-sentence definition | Notes |
|---|---|---|
| mental map | The reader's memory of where things are in the previous drawing. | Italic on first use only. |
| hard conflict | An E2-E4 pair where the stateless layout is unstable *and* full pinning fails on readability (or does not render). | Counts: 47 synthetic, 46 GitHub. |
| collapse | The pick falls back to the stateless layout ($D_{\mathrm{pos}}$ within 0.01 and crossings within 1). | Plain gloss: "falls back to the default layout". |
| genuine intermediate win | A non-collapsed layout that keeps stability and recovers readability. | Reported at $\rho=0.50,0.60,0.70$. Candidate rename for readers: "intermediate win" (J7). |
| operating point | One layout picked from the archive. | Introduce as "two ways to pick one layout from the search results". |
| archive | The nondominated set of layouts found by one search. | Never compared with single points. |

### 1.5 Dataset names

"synthetic suite" (120 pairs, 90 E2-E4), "GitHub corpus" (201 pairs, 43 repositories, 123 E2-E4), "LLM benchmark" (30 scenarios x 5 turns = 150 transitions). Graphviz 14.1.2 is the primary version; 2.43.0 appears only in the cross-version check.

### 1.6 Plot and table labelling rule

Method labels in figures are the exact strings of 1.2 in a monospace font. One color and one marker per method across **all** figures (fixed in a single `style.py`). Axis labels use plain words plus the symbol. No legends that need a lookup if a direct label fits.

### 1.7 Prose style rules and scrub list

Target voice: a clear engineer explaining a sharp idea to a colleague.

Rules: short declarative sentences; one claim per sentence; say what we measured, then what we saw; no "robust/comprehensive/novel/seamless/crisp/delve"; no staged drama ("The limits are clear."); no heading that editorializes ("Honest limits"); numbers go in tables and figures, not in strings of parentheses; avoid "not X but Y" constructions unless the contrast is the point; hedge only where the data forces it, and then once.

Concrete scrub items already found in the draft:

| Where | Current | Direction |
|---|---|---|
| Intro, contributions | "**Honest limits.**" | "Limits." and one plain sentence. |
| Sec. 3 | "A plausible cause, which we did not isolate, is that..." | "We did not isolate the cause. One possibility is..." |
| Sec. 3 | "In our data this succeeds where the other two did not." | "On our data it beats both." |
| Sec. 5.2 | "We report this gap as an empirical finding and do not attribute it to a single cause." | "We do not know why. Two things differ between the datasets: ..." |
| Sec. 5.2 | "...a selector that must stay near `B0` has little to gain, and the 52.2% collapses are a correct answer for many pairs." | Keep the content; shorten. |
| Conclusion | "The limits are clear." | Delete. |
| Abstract | 355 words, 20+ numbers | Target at most 200 words, at most 6 numbers (Step 8). |
| Throughout | "operating point", "genuine intermediate win", "collapse" stacked in one sentence | Define once; then use plain words in running text. |

**LLM framing rule (feedback 3):** LLM multi-turn editing becomes one motivating source of edits next to hand edits in Git and generated diagrams in CI. The Intro gives it one sentence. The multi-turn benchmark stays as evidence (Sec. 5.3) but is not the headline.

---

## 2. Main text vs. appendix map

### 2.1 Target section structure and page budget (**single column**, 11 pt, 1 in margins; about 10.5 pages before references; the earlier two-column estimate was 8.75)

| Sec. | Title (proposed) | Pages | Contains | Moves out |
|---|---|---|---|---|
| Abstract | | 0.4 | at most 200 words | |
| 1 | Introduction | 1.7 | DOT in plain words + diff snippet; why re-rendering hurts (Fig. 1); black-box setting; literature paragraph; contributions | |
| 2 | Background: DOT, `dot`, and what constraints can do | 0.6 | Sugiyama pipeline in 4 sentences; compact probe table; the two hard failures; emission rules | probe stderr text -> App. C |
| 3 | StableDOT: problem and method | 1.6 | Fig. 2; problem; the 4 headline metrics (words + one formula each); extraction; pre-filter; `B6c` in plain words; two selectors; HV in one paragraph | Algorithm 1, scoring formulas, caps, tie-breaks, `B6a`/`B6b` detail, full HV definitions -> App. A |
| 4 | Experimental setup | 0.6 | three workloads + ELK in one paragraph each; hard-conflict and collapse definitions; statistics in 5 sentences | environment, ELK attribute mapping, bootstrap detail -> App. E / C |
| 5 | Results | 2.8 | 5.1 synthetic (Fig. 3, Table 1 headline, Table 2 hard conflicts); 5.2 GitHub (Fig. 4); 5.3 multi-turn (Fig. 5); 5.4 ELK (Fig. 6); 5.5 cost and sensitivity (3 sentences) | all stratified, Wilcoxon, cross-version, runtime, sensitivity tables -> App. C |
| 6 | Limitations, practical guidance, related work | 0.8 | failure modes (6 bullets, one line each, pointer to App. B.4); 5-row guidance table; threats to validity (short); related work that does **not** repeat the Intro (layered-engine and evaluation details) | full threats text -> App. C.8 if needed |
| 7 | Conclusion | 0.25 | 5-7 sentences | |
| | **Total, two-column estimate (superseded)** | 8.75 | | |
| | **Single-column budget (in force):** Abstract 0.4, Intro 2.0, Background 0.8, Method 2.0, Setup 0.8, Results 3.2, Limits/guidance/related 1.0, Conclusion 0.3 | **10.5** (target 9-11) | about 5,000 words of prose plus 6 figures and 3-4 tables | |

Appendices (after References, no page limit; aim for about 8-10 pages): A method details, B visual case studies, C extended tables, D LLM scenario specs and transcripts, E GitHub provenance and reproducibility.

### 2.2 Table mapping (current -> target)

| Current | Content | Target |
|---|---|---|
| Table I `tab_probes` | Graphviz probes P1-P5c | **Main, Table 1**, shortened to idiom + outcome on both versions (full stderr in C.1) |
| Table II `tab_synth` | Synthetic E2-E4 results | App. C.2; main gets a **new compact headline table** (below) |
| Table III `tab_hard` | Hard-conflict scorecard, 3 cutoffs | **Main, Table 3** (it carries headline claims) |
| Table IV `tab_xver` | Graphviz 2.43.0 vs 14.1.2 | App. C.3; one sentence in main |
| Table V `tab_github` | GitHub E2-E4 | App. C.4 |
| Table VI `tab_wilcoxon` | Wilcoxon, W/T/L, nested bootstrap | App. C.5; key $p$-values quoted in text |
| Table VII `tab_llm` | Multi-turn step/cumulative | App. C.6 (+ D) |
| Table VIII `tab_elk` | `B*` vs ELK | App. C.7 |
| Table IX `tab_runtime` | Timing, search vs. deployed calls | App. C.8; main quotes 2-3 numbers |
| Table X `tab_sens` | Sensitivity of thresholds | App. C.9; main quotes the ranking result |
| Table XI (decision matrix, in `sec6_limits`) | Practitioner guidance | **Main, Table 4**, cut to 5 rows; full version App. C.10 |
| (new) Headline table | Rows: `B0`, `B4`, `B4_prefilt`, `B6c_best`, `B6c_guard`; blocks: synthetic E2-E4, GitHub E2-E4, LLM cumulative (HV mean, drift median, extra crossings median, fail rate); lower line: `B6c_arch` vs `Static3` | **Main, Table 2.** Built only from `T2, T3, T5, T6, T7`; numbers checked row by row in Step 5. |
| Algorithm 1 | `B6c` pseudocode | **App. A** |

### 2.3 Figure mapping (current -> target)

| Current | Content | Target |
|---|---|---|
| Fig. 1 `case052.pdf` | 30-node `pair_052`, 5 panels | **App. B.1** (replaced in main by new Fig. 1) |
| Fig. 2 `fig1_pareto_synthetic` | Synthetic Pareto + HV | **Main Fig. 3** (redrawn, fewer methods) |
| Fig. 3 `case102.pdf` | `pair_102` non-collapse win | App. B.2 |
| Fig. 4 `case024.pdf` | `pair_024` rank-release un-pancaking | App. B.3 |
| Fig. 5 `fig6_github_pareto` | GitHub Pareto + HV | **Main Fig. 4** (redrawn) |
| Fig. 6 `fig7_llm_drift_curve` | LLM cumulative drift/order | **Main Fig. 5** (redrawn, turn-3 artifact annotated in the plot) |
| Fig. 7 `fig8_elk_vs_stabledot` | ELK comparison | **Main Fig. 6** (redrawn) |
| Fig. 8 `case072.pdf` | Cluster-order failure | App. B.4, pointed to from Sec. 6 |
| (new) | 6-8 node illustration | **Main Fig. 1** |
| (new) | Pipeline overview | **Main Fig. 2** |

### 2.4 Appendix plan

| App. | Content | Source material | Notes |
|---|---|---|---|
| **A** Method details | A.1 metric definitions (alignment, ranks, crossing sampling, geometry); A.2 HV scores and exact-archive HV; A.3 safe constraint extraction; A.4 pre-filter rules (i)-(iv); A.5 `B6c` units, node/rank scores, caps, eligibility/fallback, stopping; Algorithm 1; A.6 selectors with all tiers and constants; A.7 `B6a`/`B6b` | `sec3_method.tex`, `algorithm_spec.md` | Plain text move, light edit. |
| **B** Case studies | B.1 `pair_052`, B.2 `pair_102`, B.3 `pair_024`, B.4 `pair_072` (failure) | existing PDFs + `evidence/figures/*.svg` | Panels unchanged; captions rewritten. |
| **C** Extended tables | C.1 full probe table with stderr; C.2 synthetic stratified; C.3 cross-version; C.4 GitHub stratified; C.5 Wilcoxon + nested bootstrap + cutoffs; C.6 LLM step/cumulative; C.7 ELK; C.8 runtime; C.9 sensitivity (`T10`); C.10 full decision matrix | `tables/*.tex`, `T1-T10` | Every number re-verified in Step 7. |
| **D** LLM benchmark | D.1 scenario domains and turn types (T1-T5); D.2 system prompt and turn templates; D.3 two or three example edit transcripts (prompt, model DOT, per-method drift); D.4 token and retry totals | `llm_scenarios_manifest.json` (system prompt, totals); **turn templates are in `src/eval_llm_evolution.py` (`TURN_TEMPLATES`)**; raw outputs in `runs/llm_raw/gemini-3.5-flash-lite/` | Need to pick representative transcripts: a clean win, the turn-3 label artifact, the guard's turn-1 0.80 order drop. |
| **E** Provenance and reproducibility | E.1 GitHub mining protocol and licenses (NOASSERTION 163, MIT 29, BSD-2 4, BSD-3 3, Apache-2.0 2); E.2 manifest columns and fetch script; E.3 environment (OS, Python, NumPy, SciPy, Graphviz, `elkjs`), seeds (20261207; 20260607); E.4 what is and is not redistributed; E.5 artifact URL | `github_corpus_manifest.csv`, `env_and_versions.json`, `EVIDENCE_MANIFEST.md` | |

---

### 2.5 Single-column layout spec (decided; implemented when `main.tex` is touched, Step 2 onward)

Modeled on arXiv:2402.04347 (visual check of pages 1-2) and the author's preprint suggestion.

- `article`, 11 pt, `geometry` margins 1 in (1.1 in left/right if lines run past about 85 characters); serif body (`mathptmx`, as now; `newtxtext/newtxmath` only if installed); `microtype`, `booktabs`, `placeins` (`\FloatBarrier` before references and before each appendix), `hyperref` with blue links.
- **Title block:** centered title (regular weight, large), centered author line with e-mail only (no affiliation), thin rules above and below the title, centered "Abstract" label over an indented abstract block. No conference footer.
- **Headings:** bold, numbered with arabic numerals ("1 Introduction", "3.2 ..."), left aligned, normal case. Appendices "A", "A.1".
- **Captions:** "Figure 1:" and "Table 1:" (bold label, smaller text), table captions above the table, figure captions below; appendix floats "Figure B.1", "Table C.1". `\sloppy`-free; no float drift (`\FloatBarrier`).
- **Figures:** full text width (about 6.5 in). Fig. 1 and Fig. 2 are text-width, so at 4 panels each panel is about 1.55 in; results figures use 2 panels at about 3.1 in each.
- **Bibliography:** numbered, `natbib` numbers+sort&compress as now.

## 3. Figure storyboard

Test for the whole set: someone who reads only Figures 1-6 and their captions should be able to say the paper's story back.

### 3.1 Main-text figures

| Fig. | Role | One-sentence takeaway (caption lead) |
|---|---|---|
| **1** | Problem and fix, 8 nodes | "One added edge makes default `dot` swap the left-to-right order of the services and move a subtree; StableDOT keeps the old order without adding crossings." |
| **2** | System overview | "StableDOT writes only DOT text: it reads the previous layout, drops constraints the edit breaks, tries at most 20 relaxed variants through unchanged `dot`, and picks one layout from the results." |
| **3** | Synthetic suite (90 E2-E4 pairs) | "Pinning everything (`B4`) buys stability at the price of extra crossings; the `B6c` picks keep drift low with no extra crossings at the median, and the archive adds more." |
| **4** | GitHub (123 E2-E4 commit pairs) | "On real commits default `dot` is already close to the old layout, so gains are small; `B6c_best` beats `B0` on hypervolume and the guard does not." |
| **5** | Multi-turn LLM edits (150 transitions) | "Over five edits static pinning degrades while the `B6c` picks stay close to the first diagram; the dip in the raw curve at turn 3 is a Graphviz label-mode effect." |
| **6** | White-box reference | "With engine access, ELK's interactive mode reaches similar stability but adds crossings; the black-box DOT route reaches a different trade-off, not a worse one." |

Numbers to be quoted in captions are checked against the tables in Step 5; the blueprint repeats none of them.

### 3.2 New Figure 1: 6-8 node illustration (design spec)

- **Content.** A small web/service pipeline with readable labels, 8 nodes at most, for example `web`, `api`, `auth`, `orders`, `search`, `db`, `cache`, `queue`. Layout is top-to-bottom (`rankdir=TB`).
- **Edit.** A single added edge (or one added node plus its edge), drawn **red** (vermilion `#D55E00`, thick). The edit is found by a script, not by hand: enumerate one-line edits on 3-4 hand-designed base graphs; keep a case where, under real `dot`, the default re-render (`B0`) reverses at least one sibling pair and shifts a subtree, full pinning (`B4`) adds at least one crossing, and `B6c_guard` keeps the order with zero extra crossings. Selection thresholds are written into the script so the choice is reproducible.
- **Panels (one row, `figure*`, each about 1.6 in wide):** (a) previous layout $L_t$; (b) default re-render (`B0`), flipped pair and moved subtree marked; (c) pin everything (`B4`), the extra crossing circled; (d) StableDOT (`B6c_guard`), computed by the repo's own method code, not drawn by hand. If no 8-node example produces the `B4` crossing, panel (c) is dropped and the figure has three panels. I will report which case happened.
- **Color.** Node fill encodes left-to-right position in $L_t$ as an ordered, colorblind-safe sequential ramp (light tints so black labels stay legible), so a swapped pair is visible as a reversed ramp. New nodes are white with a dashed outline. The red edit highlight is not used for any node fill.
- **Annotations in plain words.** Under each panel, two short counts, for example "left-right order kept: 3 of 6 pairs; crossings: 1". The symbols $R_{\mathrm{ord}}$ and $Q_{\mathrm{cross}}$ appear in the caption only, after the Intro text has introduced the idea.
- **Build.** `dot -Tpdf` per panel (vector, real fonts), assembled in LaTeX with `\includegraphics`; the script and the chosen DOT sources are saved under `paper_draft/figures/fig1/` so the figure regenerates. The caption states the Graphviz version used.
- **Matching code snippet.** The Intro's 4-line DOT/diff snippet uses the same graph and the same added line.

### 3.3 New Figure 2: pipeline overview (design spec)

- **Format.** TikZ (vector, matches paper fonts, editable in `.tex`); TikZ is installed in WSL TeX Live. One `figure*`, left-to-right, about 0.28 page tall.
- **Blocks, in order.**
  1. *Inputs:* previous DOT $G_t$; its layout $L_t$ (from `dot -Tjson`); edited DOT $G_{t+1}$.
  2. *Extract constraints:* `rank=same` groups and invisible `minlen=0` order chains, with the safe-emission rules (no chains on record nodes, scope to clusters, `newrank=true`).
  3. *Pre-filter (`B4_prefilt`):* drop constraints on nodes the edit affects; one render.
  4. *Relax coupled units (`B6c`):* at most 20 renders; a loop arrow to a grey **`dot` (black box)** block labelled "render and measure".
  5. *Archive:* nondominated layouts over the four scores; small Pareto sketch as the icon.
  6. *Two selectors:* `B6c_best` (balanced) and `B6c_guard` (three-tier, anti-collapse), each emitting "DOT with constraints + layout".
- **Visual rules.** Our components in one blue, the black-box `dot` in grey, one thin caption strip: "Only control channel: DOT text". At most 6 labelled boxes, at most 4 words in each title, all detail in the caption. Same method-name strings as 1.2.

### 3.4 Results plots (Figs. 3-6): redesign rules

- Regenerate from `paper_evidence/tables/*.csv` via `src/make_figures.py` (extended or forked), not by editing the SVGs. Output vector PDF.
- **Fewer series in the main text.** Main plots show `B0`, `B1`, `B4`, `B4_prefilt`, `B6c_best`, `B6c_guard`; `B2`, `B3`, `B6a`, `B6b` move to Appendix C. Archive bars (`B6c_arch`, `Static3`) are shown in a separate panel with a divider (as now), never mixed with single points.
- Okabe-Ito or equivalent colorblind-safe palette, one color and marker per method across all figures; direct labels rather than long legends; text at least 7 pt at print size; no hatching that fights with color.
- Fig. 5: two small panels (cumulative drift, cumulative order retention) over turns T1-T5, with the turn-3 label-mode artifact annotated inside the plot rather than only in the text.
- Fig. 6: two panels (synthetic, GitHub), median $D_{\mathrm{pos}}$ vs. median absolute crossings, ELK points in a visibly different marker family.

### 3.5 Appendix figures
B.1-B.4 keep their five-panel format (previous layout, `B1`, `B4`, `B4_prefilt`, `B6c_guard`), with the same sequential color ramp for node position as new Fig. 1 so the visual language is shared. Captions rewritten to state the takeaway first.

---

## 4. Introduction skeleton (for Step 2; not prose yet)

1. **What DOT is.** DOT is a plain-text format for describing graphs; people write `a -> b;` and a renderer draws it. A 4-line snippet (the diff hunk of Fig. 1's edit). Diagram-as-code: DOT, Mermaid, PlantUML.
2. **Where such diagrams live.** Architecture and dependency diagrams in repositories and generated by CI; edited by hand, by scripts, and, more recently, by language models over several turns. LLMs are one source of edits here, in one sentence.
3. **The problem (the exact intuition from the feedback).** One-line edits are easy to read in a DOT text diff, but re-rendering the file makes the picture hard to read against the old one. Minor edits can trigger major node reordering and subtree shifts, and the reader loses the spatial context built from the earlier version (the *mental map*). Point to Fig. 1. One sentence on why: `dot` is stateless and only sees the new graph.
4. **The setting.** The renderer is whatever binary is installed. The only control is DOT itself. Say what that means in two short sentences (`rank=same`, invisible `minlen=0` edges, clusters).
5. **Prior work in one paragraph** (about 180-220 words, bold run-in head "Prior work."): (i) dynamic and mental-map graph drawing, including hierarchical/incremental layouts (Misue et al.; North's DynaDAG; Brandes and Wagner; Frishman and Tal; Bridgeman and Tamassia for difference metrics; Purchase et al. and Archambault and Purchase on whether it matters to readers; Beck et al. survey); (ii) white-box layered engines with model-order and interactive modes (ELK; Domrös et al.; Schulze et al.); (iii) diagram diffing and LLM diagram work (Zaman et al.; Zala et al.; Wei et al.; benchmarks). **Gap sentence:** these approaches either change the layout algorithm or evaluate the correctness of the generated diagram; to our knowledge none evaluates how far a black-box `dot` layout moves under constraint-only control across edits. (Wording hedged: see the search note in Sec. 5.4.)
6. **What we do.** StableDOT in four sentences and the research question, rewritten to start from the question, not the method name.
7. **Contributions.** Three bullets (semantics and two hard failures; StableDOT method and its two picks; evidence on three workloads plus ELK with honest limits). Last line: geometric proxies only, no user study; artifact URL.

---

## 5. Literature candidates and verification checklist

**How I verified.** Metadata for the new candidates came from web search results and publisher or repository pages (abstract level). For arXiv items and DOI items I also queried the arXiv API and Crossref directly (exact title, authors, year). **I did not open every PDF**; the "Ctrl+F" column tells you what to look for when you do. Claims are limited to what an abstract or metadata supports.

### 5.1 New candidates for the Introduction paragraph

| # | Reference (as verified) | Link | Claim it can support | Suggested Ctrl+F |
|---|---|---|---|---|
| N1 | Stephen C. North, "Incremental Layout in DynaDAG," Graph Drawing (GD 1995), LNCS 1027, pp. 409-418. | https://link.springer.com/doi/10.1007/BFb0021824 (DOI 10.1007/BFb0021824) | Early incremental heuristic for layered (DAG) drawings of changing graphs; closest classic precedent for stability in a layered engine, achieved by changing the engine. | "incremental", "DynaDAG", "stable" |
| N2 | Ulrik Brandes and Dorothea Wagner, "A Bayesian Paradigm for Dynamic Graph Layout," GD 1997, LNCS 1353, pp. 236-247. | https://kops.uni-konstanz.de/entities/publication/79187aab-e9d3-42ad-9f11-ec583f21ffd5/full | Dynamic layout framed as Bayesian decision theory; stability vs. layout quality trade-off. *Optional; one search source dated a related survey entry as 1998, so confirm the 1997 date on the Springer page before citing.* | "Bayesian", "dynamic", "stability" |
| N3 | Helen C. Purchase, Eve Hoggan, Carsten Görg, "How Important Is the 'Mental Map'? An Empirical Investigation of a Dynamic Graph Layout Algorithm," GD 2006, LNCS 4372, pp. 184-195. | https://eprints.gla.ac.uk/35828 | First empirical study of a dynamic layout algorithm; mental-map preservation helped some task categories. *Year: conference 2006, volume dated 2007; choose one convention.* | "mental map", "empirical", "tasks" |
| N4 | Yaniv Frishman and Ayellet Tal, "Online Dynamic Graph Drawing," IEEE TVCG 14(4):727-740, 2008. DOI 10.1109/TVCG.2008.11 | https://www.ee.technion.ac.il/~ayellet/Ps/tvcg08_FrishmanTal.pdf | Online layout of graph sequences with mental-map preservation and arbitrary changes between steps. | "online", "mental map", "arbitrary" |
| N5 | Stina Bridgeman and Roberto Tamassia, "Difference Metrics for Interactive Orthogonal Graph Drawing Algorithms," JGAA 4(3):47-74, 2000. DOI 10.7155/jgaa.00025 | https://jgaa.info/index.php/jgaa/article/view/paper25 | Defines metric families for how different two drawings of one graph are (distance, proximity, orthogonal ordering, shape, topology); supports our drift and order-retention metrics. | "distance", "orthogonal ordering", "proximity" |
| N6 | Loutfouz Zaman, Ashish Kalra, Wolfgang Stürzlinger, "The Effect of Animation, Dual View, Difference Layers, and Relative Re-Layout in Hierarchical Diagram Differencing," Graphics Interface 2011, pp. 183-190. (Companion: "DARLS," CHI EA 2011.) | https://graphicsinterface.org/proceedings/gi2011/gi2011-24 and https://vvise.iat.sfu.ca/pubs/zaman2011effect | Diagram versions compared with hierarchical layouts and relative re-layout; shows the diffing use case where layout stability matters. *Confirm title/pages on the GI page; search summaries mixed the two Zaman papers.* | "relative re-layout", "difference layer", "mental map" |
| N7 | Bocheng Zou, Mu Cai, Jianrui Zhang, Yong Jae Lee, "VGBench: Evaluating Large Language Models on Vector Graphics Understanding and Generation," arXiv:2407.10972 | https://arxiv.org/abs/2407.10972 | Benchmark covering SVG, TikZ, and Graphviz; LLMs handle Graphviz and TikZ better than SVG. *Venue not verified; cite as arXiv unless you confirm it.* | "Graphviz", "TikZ" |
| N8 | Shivank Garg, Sankalp Mittal, Manish Gupta, "Text2Arch: A Dataset for Generating Scientific Architecture Diagrams from Natural Language Descriptions," arXiv:2604.14941 (16 Apr 2026) | https://arxiv.org/abs/2604.14941 | LLM architecture-diagram generation that targets DOT output. *Check how DOT is used.* | "DOT", "architecture" |
| N9 | (Optional) Eri Onami et al., "LegalViz," arXiv:2502.06147; Chumeng Liang, Jiaxuan You, "DiagramEval," arXiv:2510.25761 | https://arxiv.org/abs/2502.06147, https://arxiv.org/abs/2510.25761 | LegalViz: LLMs produce valid DOT for legal text. DiagramEval: graph-based evaluation of LLM diagrams (SVG-based, not DOT). Use only if space allows. | "DOT"; "graph" |

Not to cite: the yWorks blog post on keeping AI-generated diagram layouts consistent across edits (vendor material, no peer review). It is a useful industry signal, so I mention it only here.

**Gap-claim search (for the "to our knowledge" sentence).** I searched for papers that measure layout/mental-map preservation for LLM-driven diagram edits and found none (queries: LLM iterative diagram editing layout consistency; LLM generate Graphviz DOT benchmark; visual diff of diagrams under version control). Absence in three searches is weak evidence. The Intro will say "to our knowledge", and you may want to run one more query of your own.

### 5.2 Entries already in `references.bib` (re-checked this session)

| Key | Check done | Result |
|---|---|---|
| `sugiyama1981` | Crossref, DOI 10.1109/TSMC.1981.4308636 | Title, year, journal match (authors Sugiyama, Tagawa, Toda) |
| `gansner1993` | Crossref, DOI 10.1109/32.221135 | match (Gansner, Koutsofios, North, Vo; IEEE TSE) |
| `misue1995` | Crossref, DOI 10.1006/jvlc.1995.1010 | match (Misue, Eades, Lai, Sugiyama; JVLC) |
| `zitzler1999` | Crossref, DOI 10.1109/4235.797969 | match (Zitzler, Thiele; IEEE TEVC) |
| `kerby2014` | Crossref, DOI 10.2466/11.IT.3.1 | match (Kerby; Comprehensive Psychology) |
| `archambault2013` | Crossref, DOI 10.1016/j.ijhcs.2013.08.004 | match (Archambault, Purchase; IJHCS) |
| `north2002` | Crossref, DOI 10.1007/3-540-45848-4_19 | match (North, Woodhull; LNCS) |
| `ellson2002` | Crossref, DOI 10.1007/3-540-45848-4_57 | match (Ellson et al.; LNCS) |
| `schulze2014` | Crossref, DOI 10.1016/j.jvlc.2013.11.005 | match (Schulze, Spönemann, von Hanxleden; JVLC) |
| `domros2022`, `domros2023`, `domros2024` | Crossref, DOIs 10.5220/0010833800003124, 10.5220/0011656700003417, 10.1007/978-3-031-71291-3_6 | titles and venues match |
| `diehl2001` | Crossref returns 404 (Eurographics DOIs often missing there); Eurographics Digital Library page found | match: Diehl, Görg, Kerren, VisSym 2001, pp. 175-184, DOI 10.2312/VisSym/VisSym01/175-184 |
| `beck2014` | Same | match: Beck, Burch, Diehl, Weiskopf, EuroVis STARs 2014, pp. 83-103, DOI 10.2312/eurovisstar.20141174 |
| `domros2023elk` | arXiv API | 2311.00533, "The Eclipse Layout Kernel", Domrös, von Hanxleden, Spönemann, Rüegg, Schulze; 1 Nov 2023 |
| `zala2023` | arXiv API | 2310.12128, DiagrammerGPT, Zala, Lin, Cho, Bansal (v1 18 Oct 2023). COLM 2024 venue is from the earlier audit, not re-checked now |
| `wei2025` | arXiv API + CVPR 2025 open-access page found | arXiv 2411.11916, "From Words to Structured Visuals...", Wei et al.; CVPR 2025 consistent |
| `shbita2025` | arXiv API | 2511.14967, MermaidSeqBench (current title "NL-to-Mermaid", v3) |
| `su2026` | arXiv API | 2605.15677, VCG-Bench, 15 May 2026; ICML 2026 from the earlier audit |
| `cohen1992`, `wilcoxon1945`, `graphviznewrank` | **not re-verified this session** | `cohen1992` and `wilcoxon1945` are classic and have no DOI in the bib; Step 2/6 will check them when touched |

Scope note: this pass compared titles, years, venues, and first authors against the bib. A field-by-field diff of every bib author list is done when each entry is touched (Steps 2 and 6) and again in Step 9.

### 5.3 Style references named in the brief (structure cues only)

| ID | Verified identity | Note |
|---|---|---|
| arXiv:2411.07902 | "Bayes2IMC: In-Memory Computing for Bayesian Binary Neural Networks," Prabodh Katti et al. (cs.ET/cs.AR; accepted to IEEE TCAS-I) | A different author with the same surname; used only as an introduction-structure model. |
| arXiv:2402.04347 | "The Hedgehog & the Porcupine: Expressive Linear Attentions with Softmax Mimicry," Zhang, Bhatia, Kumbong, Ré (Feb 2024) | Structure model for main text + appendix. |
| arXiv:2610.42112 | "Subquadratic Attention with a Hierarchical Tree-Structured Indexer," Lufkin et al. (30 Oct 2026) | Same. |

I checked identity and metadata only; I have not read their layouts in detail. I will skim intro and appendix structure of these three when I draft Step 2.

---

## 6. Open judgment calls (my recommendation first)

| # | Question | Recommendation |
|---|---|---|
| J1 | Distortion symbol: keep $Q^{\mathrm{d}}_{\mathrm{area}}$ / $Q^{\mathrm{d}}_{\mathrm{ar}}$ (my choice) or introduce new letters? | Keep $Q^{\mathrm{d}}$ notation; it ties distortion to the ratio it is derived from. |
| J2 | Rename score letters ($S\to S_{\mathrm{stab}}$, $R\to S_{\mathrm{read}}$, $\epsilon(v)\to\eta(v)$, $q_{\mathrm{cr}}\to q_{\mathrm{cross}}$)? | Yes. It removes real clashes and costs only a macro edit. |
| J3 | **RESOLVED (author): follow arXiv:2402.04347**: "Figure 1:" / "Table 1:" captions, arabic numbering, bold numbered section heads, appendix floats "Figure B.1" / "Table C.1". Original question: keep IEEE-like "Fig." / "TABLE I" small caps, or plain "Figure 1" / "Table 1" with appendix numbering "Table C.1"? | Plain "Figure/Table" with arabic numbers; the IEEE look is awkward with appendix numbering and not what the model papers use. |
| J4 | **RESOLVED (author): single column**, 9-11 main pages, layout in Sec. 2.5. Original question: keep two-column 10 pt (8-9 pages means about 5,200 words of main text, a 45% cut), or go single-column? | (superseded) Keep two-column; it already matches the draft and arXiv norms for cs.SE. If you want a more spacious look, single-column makes 8-9 pages about 4,500 words. Your call. |
| J5 | Move the full guidance table (Table XI) out of the main text? | Keep a 5-row version in main Sec. 6, full table in App. C.10. |
| J6 | Where does the "limitations" failure case (cluster swap, `pair_072`) live? | Appendix B.4, with a one-line pointer and the key number in Sec. 6, so the negative result stays visible in the main text. |
| J7 | Rename "genuine intermediate win" to "intermediate win" in running text? | Yes after first full definition; keep "genuine" in the definition sentence only. |
| J8 | Fig. 1 panel (c) (`B4` crossing) is kept only if a real 8-node example produces it. | Keep conditional, as specified in 3.2. |

---

## 7. Open items and risks

1. **RESOLVED: Graphviz 14.1.2 build 20260126.1125 (the exact build behind `env_and_versions.json`) is at `/home/avalopizzaro/.local/gv12/bin/dot` in WSL**; my first search missed it. All new figures call it explicitly (`STABLEDOT_DOT_BIN`), and scripts assert `dot -V` contains "14.1.2". `sudo` needs a password in WSL, so I did not touch the system `dot` 2.43.0 (still needed only for the cross-version appendix). I briefly unpacked an official 14.1.2 package (build 20260124.0452) into the home directory before finding this, then deleted it. Original text: **Graphviz 14.1.2 is not installed on this machine** (WSL Ubuntu-22.04 has 2.43.0; no Windows build found). Fig. 1 and the redrawn figures need versions consistent with the paper text. Options: (a) obtain a 14.1.2 build (needs a download, which I will not do without your yes: please tell me the source you want, or a path if you have one in another WSL distro such as the old `avalopizzaro` home); (b) render Fig. 1 on 2.43.0 and verify the example also reproduces under 14.1.2 from `T4`-style checks, with the caption naming the version. I recommend (a).
2. **Appendix D needs raw transcripts.** The turn templates are in `src/eval_llm_evolution.py`; raw model outputs are in `runs/llm_raw/gemini-3.5-flash-lite/`. I will pick three transcripts in Step 7 and tell you which.
3. **LaTeX build.** `pdflatex` and `bibtex` run only in WSL. `paper_draft/*.aux/.log/...` are untracked build output; `arxiv_submission/` will be refreshed only in Step 9.
4. **Number integrity.** Spot-checks passed. During rewrites I will not retype numbers by hand where a table exists: the headline Table 2 and all appendix tables are regenerated from the CSVs by script, and Step 9 diffs every quoted number against `paper_evidence/`.
5. **Notation migration is mechanical but wide** (about 400 `\m{}` method-name uses and about 90 math-symbol uses). I will do it with a script plus a review of the diff, in the step where each section is rewritten, and run a final grep for the old spellings (`Q_{\mathrm{area\_dist}}`, `q_{\mathrm{cr}}`, bare "dot") in Step 9.
6. **Wilcoxon / nested-comparison honesty.** Keep the nested `B6c_arch` vs `Static3` treatment (bootstrap only, no Wilcoxon), and keep the caveat that `B6c_best`'s utility shares its four scores with HV. Both survive the page cut as one sentence each.
7. **No new claims in the intro.** The Intro's literature paragraph describes prior art only; numbers from our experiments stay in Sec. 5 and the abstract.

---

## 8. Step 1 outcome (figures; added 2026-12-10)

Files: `figures/fig1_illustration.pdf` (+ `.png` preview, plus the exact DOT sources `fig1_illustration_gt.dot` and `_gt1.dot`), `figures/fig2_pipeline.pdf` (+ `.png`). Sources and build scripts are in `figsrc/` (`fig1_search.py`, `fig1_render.py`, `run_search.sh`, `render_final.sh`, `fig2_pipeline.tex`, `build_fig2.sh`, `pdf2png.py` for previews only).

- **Fig. 1 (superseded in Step 2, see Sec. 9).** 8-node service graph; the edit is the single added line `queue -> cache;`. Every panel is computed with Graphviz 14.1.2 (build 20260126.1125) and the repository's own `B0`, `B4`, `B6c_guard` code (`preserve_raw_order=True`, i.e. the developer-file regime). The edit was chosen by `fig1_search.py`: 459 (edit, declaration-order) variants, 9 met the preset thresholds (default order kept in at most 60% of pairs with drift at least 0.10; `B4` adds at least one crossing; `B6c_guard` keeps all pairs and adds none). This is an illustration picked from a search, and the caption says so. In this example `B6c_guard` selected the pre-filtered layout (1 render), so the 20-render search was not needed. Numbers shown: `B0` keeps 2 of 6 same-row pairs in order, 0 crossings; `B4` keeps 4 of 6, 3 crossings (+3); `B6c_guard` keeps 6 of 6, 0 crossings.
- **Fig. 2.** TikZ, natural width 6.5 in (no scaling), five numbered blocks plus the grey black-box `dot`; our steps in blue, output in green, inputs in amber.
- **Not yet done:** captions in LaTeX, placement in `main.tex`, the redrawn results plots (Figs. 3-6). Those come after prose rewrites; the plots use the same method colors and style module.

---

## 9. Step 2 outcome (Introduction; added 2026-12-10)

- **Fig. 1 was regenerated, and the example changed.** While preparing the Introduction's diff snippet I found that the Step-1 search shuffled the whole edge list separately for the "before" and "after" files, so the two files differed in declaration order and the edit was not a true one-line diff. The search now builds the "after" file from the "before" file with exactly one inserted line (end, start, or middle). Of 1,989 variants, 1 met the selection rule: the added line `cache -> auth;` (before-file order from shuffle seed 10, line inserted first). Among the 407 variants where default `dot` flipped the order and moved nodes (R_ord at most 0.6, D_pos at least 0.10), static pinning (`B4`) fixed it cleanly in 196 and added at least one crossing in 145, so the figure shows a rare case. The caption says so; Appendix B should carry these three numbers. Source files: `figures/fig1_illustration_gt.dot` and `_gt1.dot` (`diff` shows the single added line); scripts `figsrc/fig1_search.py`, `fig1_render.py`, `render_final.sh`, `stats.py`.
- **`main.tex` now uses the single-column layout (Sec. 2.5)**, the new terminology macros (`\DOT`, `\dotbin`, `\StableDOT`, `\m`) and caption style "Figure 1:". Old notation macros stay until each section is rewritten. The "Abstract:" label was removed from `sections/abstract.tex`; the abstract text itself is unchanged until Step 8. Sections 2-8 are untouched, so the full document is temporarily 23 pages.
- **New file:** `sections/sec1_intro.tex` (about 880 words of prose plus the 190-word figure caption; about 2 pages, budget 2.0).
- **Bib:** 7 entries added (`north1996, purchase2007, frishman2008, bridgeman2000, zaman2011, zou2024, garg2026`); DOI added to `wei2025`. `bridgeman2000` is cited in the Introduction. All metadata were checked against Crossref (DOIs, pages, years) or DBLP/publisher pages.
- **Build helper:** `figsrc/build_paper.sh` builds in a scratch copy under `/tmp` inside WSL so no `.aux/.log` files land in the repository.

---

## 10. Step 3 outcome (Section 2; added 2026-12-10)

- `sections/sec2_background.tex` rewritten (about 520 words plus Table 1; about 1.0 page against a 0.8 budget). Order: layered layout in four steps, the three DOT controls in plain words (`rank=same`, invisible `minlen=0` edge, clusters with `newrank=true`), the ten probes (Table 1), three findings, emission rules.
- `tables/tab_probes.tex` rebuilt from `T1_graphviz_semantics.csv`: plain-language outcomes, failures in bold, one entry spanning both versions where they agree. Raw stderr text moves to Appendix C.1 (referenced as "Appendix C.1" in plain text until Step 7).
- Two statements that were stronger in the old draft were softened to match the evidence: the empty-cluster rule is presented as a precaution (`failure_taxonomy.md`: "we did not find a pair where they alone cause a failure"), and the claim that the Graphviz documentation is "loose" became "poorly documented as far as we can tell".
- Numbers carried over unchanged and checked against `T1` / `failure_taxonomy.md`: 10 probes; the two versions differ only on P4a and P4c; `B3` fails on 8 of 201 and `B4` on 7 (static pinning, record rule on); `B4` with the record rule off fails on 47 of 201 (23.4%), all with the P5a message.
- `main.tex` now loads `array`.

---

## 11. Step 4 outcome (Section 3 and Appendix A staging; added 2026-12-10)

- `sections/sec3_method.tex` rewritten: Fig. 2 (pipeline), 3.1 problem, 3.2 measures and hypervolume (four measures in words, the four score formulas, HV in one paragraph), 3.3 constraints and baselines, 3.4 the `B6c` search (pre-filter, coupled units, archive, `Static3`), 3.5 the two selectors. About 1.9 pages including Fig. 2 and the equations (budget 2.0).
- **Appendix A staged now** (`sections/appA_method.tex`, included after the bibliography via `\appendix` in `main.tex`) so that nothing moved out of the main text is lost and the cross-references resolve: A.1 measures, A.2 hypervolume, A.3 safe extraction, A.4 pre-filter rules, A.5 `B6c` (units, ranking, acceptance, Algorithm 1), A.6 selectors, A.7 `B6a`/`B6b`. Step 7 will review it and add Appendices B-E.
- **Notation renames applied** (macros in `main.tex`, so old sections update automatically): area/aspect distortion are now $Q^{\mathrm d}_{\mathrm{area}}$, $Q^{\mathrm d}_{\mathrm{ar}}$ (`\Qad`, `\Qrd`); scores `\spos \sord \qcross \qgeom`; stability and readability scores `\Sstab`, `\Sread` (were `S`, `R`); edit-neighborhood indicator $\eta(v)$ (was $\epsilon(v)$); utility named $\Phi$. `q_{\mathrm{cr}}` in `sec5_results.tex` changed to `q_{\mathrm{cross}}`. Sections 4-7 still need prose rewrites; their symbols already follow the lock table, apart from any found in Step 9's grep.
- **Checked against code and spec:** pre-filter rules (against `_build_prefilt_config`, which handles the head of an intra-rank edge and both ends when the edge is new or crosses predicted ranks; the appendix states this), guard tiers and constants (`select_b6c_guard`), utility and acceptance constants (`algorithm_spec.md`), 20-render cap, escape moves in the first 4 calls and `U_edit` in the first 6.
- Removed from the main text and now only in Appendix A: the "Why forward selection fails" paragraph. Its numbers (0.4082 vs 0.4671 vs 0.4339, median 12 calls) belong to Section 5.1, where they appear already; Step 5 keeps them there.
- Also done in this step: the documentation claim was removed from Section 2.

---

## 12. Step 5 outcome (Sections 4-5; added 2026-12-10)

- **Sec. 3.4 now lists the four pre-filter rules** (author request); Appendix A.4 keeps only the tie-breaking details.
- **`sections/sec4_setup.tex` and `sections/sec5_results.tex` rewritten.** Section 5 is now 5.1 synthetic, 5.2 GitHub, 5.3 multi-turn LLM, 5.4 ELK, 5.5 Cost (`sec:runtime`), 5.6 Sensitivity (`sec:sens`). Main-text floats: Table 2 (headline, generated), Table 3 (hard conflicts, generated), Figs. 3-6 (regenerated).
- **Everything numeric is script-checked.** `figsrc/check_numbers.py` reads `paper_evidence/tables`, formats with half-up rounding, and asserts that each quoted number (and that its literal appears in the prose): 132 checks, 0 mismatches. Tables 2 and 3 and the appendix `tab_hard_full` are written by `figsrc/make_tables.py` straight from the CSVs. Run order: `make_tables.py`, `make_results_figs.py`, `check_numbers.py`.
- **Error in the old draft found and fixed:** the ELK paragraph said "59.0 crossings against 40.5 for stateless ELK (+18.5)". In `T8`, stateless ELK has a median of 38.5 crossings; 40.5 is the Graphviz `B0` median, and 18.5 is the median per-pair difference. The text now says 59.0 against 38.5, 18.5 more per pair at the median.
- **Rounding convention:** 3 decimals half-up in the main text and Tables 2-3 (so `Static3` on GitHub is 0.663 and `B6c_arch` on synthetic is 0.645); 4 decimals for the small nested gains; appendix tables keep their 4-decimal values.
- **Moved to Appendix C (staged in `sections/appC_tables.tex`, tables re-captioned in Step 7):** all old tables (synthetic, `tab_hard_full` with `B6a`, cross-version, GitHub, Wilcoxon, LLM, ELK, runtime, sensitivity), probe stderr text, render-failure causes (`gh_0051` etc.), guard-tier counts. `B2`, `B3`, `B6a` leave the main plots and tables.
- **Figures:** drift is now plotted directly (lower is better) with a "better" arrow; one colour and marker per method in all four figures; IQR bands removed from the LLM figure (medians only); ELK drawn as hollow markers.
- **Not yet written:** Appendices B, D, E (referenced in plain text as "Appendix B/D/E"), the decision matrix and failure taxonomy (Step 6).
- **Page budget (single column, 11 pt):** Sections 1-5 now end on page 13 (title and abstract included); the budget was 10.5 for the whole main text. Projected total after Steps 6 and 8: about 13. Options: 10 pt body (about -1.2 pp), move 5.4 and Fig. 6 to Appendix C (-0.8), shrink Sec. 3.2 metrics (-0.4).

---

## 13. Layout and rounding update (added 2026-12-10, after Step 5)

- **Body set to 10 pt** (`\documentclass[10pt]{article}`, 1 in margins, line length about 100 characters; 1.1 in side margins would give about 85 characters and cost about 0.6 pages). Sections 1-5 now end on page 11; with the old Sections 6-8 still in place the References start on page 14, and the full document is 21 pages. Projection after the Section 6 and conclusion rewrites: main text about 11.5 pages against the 9-11 target.
- **Rounding (author decision):** every number in the main text has at most 3 decimals, half-up. The small nested gains became 0.047 (0.034 to 0.060) and 0.027 (0.005 to 0.040) on synthetic, 0.010 (0.005 to 0.016) with median 0.000 on GitHub, and 0.023 (0.011 to 0.038) on the GitHub hard conflicts; the ELK drift 0.0645 became 0.065. Appendix tables keep the evidence precision. `check_numbers.py` was updated and passes 132 checks.

---

## 14. Step 6 outcome (Section 6 and Appendix B staging; added 2026-12-10)

- `sections/sec6_limits.tex` rewritten as "Limitations, Guidance, and Related Work": 6.1 where StableDOT fails (six items, one to three lines each), 6.2 practical guidance (Table 4, five rows; the two extra cases are in Appendix C "Further guidance"), 6.3 threats to validity (construct, internal, external), 6.4 related work not covered in the Introduction (Cohen et al., Diehl et al., North and Woodhull, Schulze et al., Domr�s and von Hanxleden; no overlap with Sec. 1). `sections/sec7_related.tex` was merged into it and deleted; the conclusion is now Section 7.
- Numbers: 19 new checks (151 in total, 0 mismatches). `pair_072` figures come from `stabledot-killtest/results/stage0_gv141.json` (the source of the bundle's `fig5_failure_compound.svg`); the 13/47, 1/47 and 18/47 failure counts are matched against `failure_taxonomy.md`. The compound-pair guard HV (0.521 against 0.458 for `B4`) is new text, added so that the cluster failure is not read as a general result.
- **Appendix B staged** (`sections/appB_cases.tex`): the four case figures B.1-B.4 and B.5, the description of the search behind Figure 1 (51 edits x 13 declaration orders x 3 insert positions = 1,989 variants; 407 flips; pinning fixed 196 cleanly and added crossings in 145; 1 variant met the rule), checked against `figsrc/fig1_search_results.json`. **The four case PDFs are still the old ones** (old metric labels such as `Q_area_dist`, viridis ramp). Step 7 regenerates them with the new notation and the same sequential ramp as Figure 1.
- Layout: Sections 1-7 now end on page 13 (References on pages 13-14, 23 pages in total). Projection after the conclusion rewrite: main text about 12 pages. Options left: move 5.4 and Fig. 6 to Appendix C (-0.8), shrink Sec. 3.2 (-0.4).

---

## 15. Step 7 outcome (Appendices A-E; added 2026-12-10)

- **Appendix A** (method details) reviewed after the Sec. 3 changes; unchanged apart from A.4 (details only; the four rules are in Sec. 3.4).
- **Appendix B** (`appB_cases.tex`): the four case figures were **regenerated** (`figsrc/make_case_figs.py`) with the paper's notation, monospace method names, and the same lightened sequential ramp as Figure 1. Each panel is re-run through the repository's method code on Graphviz 14.1.2 and asserted equal to the stored stage-0 results, and nothing was written to `paper_evidence/` (confirmed with `git status`). B.5 documents the Figure 1 search. The regenerated metrics reproduce the numbers quoted in the old Introduction for `pair_052`.
- **Appendix C** (`appC_tables.tex`): every table is now generated from the CSVs (`figsrc/make_appendix_tables.py`; no hand-typed numbers). Audit of the earlier hand-made tables: **every number in them is reproduced exactly by the regenerated tables**, so no earlier value changed. Additions: rank retention column in the synthetic and GitHub tables (cited from Sec. 3.2), mean HV by Graphviz version in the cross-version table, the measure-by-measure tests against `B0` quoted in Sec. 5.2, per-turn LLM tables behind Figure 5, step-wise order retention by turn (the 0.80 plateau), and a table of how often the hypervolume cliff makes a method's HV zero.
- **Appendix D** (`appD_llm.tex`, generated by `figsrc/make_appendix_D.py` from the manifest and the raw runs): scenarios, model and decoding, system prompt and message format verbatim, the five instruction templates per domain, and three example transcripts chosen by fixed rules (the formatting turn with the largest raw drift; the cloud scenario with the largest drop of `B0` drift at turn 3; the scenario with the largest guard order loss at turn 1 where `B6c_best` keeps all order).
- **Appendix E** (`appE_provenance.tex`): mining procedure (the eight search queries, the 60,000 KB size cut, 10 pairs per repository and 4 per file, hash de-duplication), edit-class rules, licenses, manifest columns, environment and seeds, timing protocol, ELK configuration, artifact.
- **Wording changed to match what I could verify:** Sec. 4 no longer says the artifact ships "a script that fetches them" (no such script is in the workspace; `src/github_miner.py` is the miner). Appendix E says only that code and the corpus manifest are at the repository URL.
- **Checks:** 161 number checks pass (10 new for Appendices D and E). Full document: 27 pages, no warnings or unresolved references; main text ends on page 13, the appendices take 14 pages.

---

## 16. Step 8 outcome (title, abstract, conclusion; added 2026-12-10)

- **Title** (changed): "StableDOT: Keeping Graphviz Layouts Stable Across Edits Using Only DOT Constraints" (was "StableDOT: Layout Continuity for Diagram-as-Code Under Restricted Control of a Black-Box Layered Engine"). Alternatives: "Stable Layouts for Diagrams as Code: Steering a Black-Box Graphviz Engine with DOT Constraints"; or the old title. `pdftitle` updated.
- **Abstract:** 196 words (was 355), six numbers (120, 201, 150, 34, 123, 4), no `B*` names; LLM edits appear as one of three sources of edits. The "Index Terms" line was dropped. Claims checked by script: the balanced pick's 34/85/4 against `B0` on 123 structural commits; the guard's p = 0.10; both picks have lower median drift than `B0` and lower 90th-percentile added crossings than `B4` on synthetic and GitHub E2-E4, and lower cumulative drift than `B0` on the LLM edits. "Fewer added crossings than pinning every position" is **not** claimed for the LLM workload (no crossing statement was verified there).
- **Conclusion:** 8 sentences (was about 12); the numbers kept are 20 renders, 24 of 46, and 201 commit pairs.
- 179 number checks pass. Main text ends at the bottom of page 12 (about 11.9 pages); References on page 13; 27 pages in total.

---

## 17. Step 9 outcome (global audit; added 2026-12-10)

- **Page cuts (author-approved):** the ELK subsection is now one paragraph in Sec. 5.4, with the figure and the fuller text in Appendix C (Figure C.1); Sec. 3.2 describes the measures in one paragraph. Further small trims (about 150 words) in Secs. 3-6 and the removal of the "Environment" paragraph of Sec. 4 (Appendix E has it). Float spacing tightened, `\flushbottom` set, figure heights reduced. Result: **main text 11.15 pages** (title block and abstract included), References on page 12, 26 pages in total.
- **Notation:** grep finds no old spellings (`Q_area_dist`, `q_cr`, `\epsilon(v)`, `R_order`), no raw `\texttt{B...}` method names, no `B6c-best`-style variants, no bare "dot" outside quoted LLM prompts, and no "Fig."/"Sec."; all 17 method names in use match the lock table; the unused `\todo` macro was removed.
- **Phrasing scrub:** no hits for the flagged words (robust, novel, comprehensive, honest, plausible, clearly, notably, leverage, and similar) in the main text or appendices.
- **Numbers:** `figsrc/check_numbers.py` now makes 216 checks over Sections 1-7, Appendices B-E, the abstract, and the conclusion, all against `paper_evidence/` (and, for the `pair_072` figures, the stage-0 results file that the bundle's figure 5 comes from), with 0 mismatches. It also confirms that each quoted literal appears in the text and that the Sec. 3 constants appear in `algorithm_spec.md` and the selector code.
- **Citations:** all 29 entries are cited and none is missing. `figsrc/audit_bib.py` checks title, year, and author family names of every entry with a DOI against Crossref and of arXiv entries against the arXiv API (one false alarm, "von Hanxleden" against "Hanxleden"). DOIs were added to `cohen1992` (10.1145/142675.142728) and `wilcoxon1945` (10.2307/3001968). `beck2014` and `diehl2001` are not in Crossref and were checked against the Eurographics Digital Library; `zaman2011` against DBLP and the Graphics Interface page; `su2026` and `zala2023` against the arXiv API. `graphviznewrank` is a documentation URL and was not machine-checked.
- **Floats:** inspected on page previews; every figure and table sits on the page of its first reference or the next one (no float drifts further).
- **arXiv package:** `arxiv_submission/` now holds a single-file `main.tex` (all `\input` files inlined by `figsrc/make_arxiv.py`), `main.bbl` from the final build, and the ten vector PDFs the paper uses (the four obsolete figure PDFs were removed). A clean test compile of the package in an empty directory gives 26 pages, 0 errors, 0 warnings, and no undefined references. `paper_draft/main.pdf` is the final build. The same four obsolete PDFs were deleted from `paper_draft/figures/`.
- **Rebuild everything:** `bash paper_draft/figsrc/run_final.sh` (regenerates tables, checks every number, builds the paper, rebuilds and test-compiles the arXiv package). Figure scripts: `make_results_figs.py`, `make_case_figs.py`, `fig1_render.py`, `build_fig2.sh`.
- Nothing is committed. The evidence bundle's own SVG figures (`paper_evidence/figures/`) are the old versions of the figures and were not touched.

## 18. Post-Step-9 fixes (appendix layout, Sec. 6.2, algorithm style)

- **Appendix float placement:** appendix tables, case figures, the ELK figure, Appendix D's prompt table and Algorithm 1 are now pinned with `[H]` (generators `make_appendix_tables.py`, `make_appendix_D.py`, `make_tables.py` for `tab_hard_full`), so every subsection heading sits directly above its table. Main-text floats stay `[tbp]`.
- **Sec. 6.2 "Practical guidance" removed** together with `tables/tab_decision.tex` (and App. C.12 "Further guidance", which depended on it). Section 6 is now "Limitations and Related Work" (6.1 failures, 6.2 threats, 6.3 further related work). The E1 and decision-row checks in `check_numbers.py` were dropped with it (213 checks, 0 mismatches). The E1 result (HV 0.963 / 0.753 / 0.964) is no longer claimed in the paper.
- **App. C.6 "Guard tiers"** (one sentence) merged into C.2; C subsections now C.1-C.10.
- **Algorithm 1** uses the `ruled` float style, bold Input/Output/keywords, numbered lines `n:` with indentation per nesting level, 13 lines instead of 11 dense ones.
- **Appendix float numbering (follow-up):** tables and figures in Appendices C and D are numbered within their subsection (`\numberwithin`), e.g. Table C.8.1 sits in C.8, Table D.3.1 in D.3; no table number can now be mistaken for a section number. All references use `\ref`, so none needed editing. Appendix B figures stay B.1-B.4 (one per subsection).

## 19. Audit fixes (external audit report)

Validated against the sources, data and rendered PDF; fixed where the finding held.
- **Bibliography:** added Ellson pages 483--484, Schulze 25(2):89--106 (Crossref), LNCS volume 14981 for Domros and von Hanxleden 2024; protected "Eclipse Layout Kernel", "Sugiyama" (3 entries) and "VCG-Bench" from BibTeX lowercasing; removed the informal "v1 title" note from the MermaidSeqBench entry.
- **Cross-references:** App. A.2 now points to Sec. 6.2 and Table C.10.3 (not Sec. 5.6); A.4 now states the tie-break for rule (iii)'s mode (first predicted rank in the sorted order of R_r, as in `methods.py`); Sec. 4 points to Appendix E.4 for the dropped ELK attributes; Figures B.1--B.3 are cited from Sec. 5.1.
- **B6a call counts (C.2.1/C.4.1 vs C.9.1):** not a data error. T2 `dot_calls` for `B6a` starts at 1 for the seed `B4` render; T9 counts real `dot` invocations inside the search block. The captions of C.2.1, C.4.1 and C.9.1 now say so.
- **Table C.3.1:** `B6a` mean HV on 14.1.2 filled from T2 (0.5334, same as C.2.1); the 2.43.0 mean was never computed (not in the evidence), so it stays a dash, explained in the caption.
- **Sec. 1 / Fig. 1(c):** the prose said pinning keeps the order only partly; the figure and caption say 6 of 6 pairs are kept. Prose now matches the figure.
- **Sec. 2:** "every time with the P5a message" replaced by the record-shape message shared by P5a and P5c (the evidence does not tell the two apart).
- **Appendix D:** `upquote` so the ```dot fences print as straight backticks; "1 line" singular; doubled periods after quoted instructions removed.
- **Not reproduced:** clipped text in Fig. 1(d) and clipped header in Fig. 2 (both render completely in the PDF); "turn 2" in Sec. 5.3 is present in the source and in the PDF.
