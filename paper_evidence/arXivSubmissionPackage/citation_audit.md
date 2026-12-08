# Citation audit (kept outside `arxiv_submission/`)

Method: each entry was found with live web search and checked against at least one primary or bibliographic record (publisher page, DOI landing record, DBLP, arXiv abstract page, or an institutional repository). "Relevance" states what the paper cites the work for. Date of check: 2026-12-09.

| BibTeX key | Verified record (URL / DOI) | Why it is cited |
|---|---|---|
| `sugiyama1981` | DOI 10.1109/TSMC.1981.4308636 (researchr/DBLP-style record: Sugiyama, Tagawa, Toda; IEEE Trans. SMC 11(2):109-125, 1981) | Original layered ("Sugiyama") drawing framework that `dot` and ELK Layered descend from. |
| `gansner1993` | DOI 10.1109/32.221135 (IEEE TSE 19(3):214-230, 1993; authors Gansner, Koutsofios, North, Vo) | The four-pass algorithm behind Graphviz `dot` (rank assignment, ordering, positioning, splines). |
| `ellson2002` | https://doi.org/10.1007/3-540-45848-4_57 (Springer LNCS 2265, GD 2001; Ellson, Gansner, Koutsofios, North, Woodhull) | Citation for the Graphviz toolkit itself. Page numbers not confirmed, so omitted. |
| `misue1995` | DOI 10.1006/jvlc.1995.1010 (JVLC 6(2):183-210, 1995; Misue, Eades, Lai, Sugiyama; DOI and volume confirmed via Crossref reference list in North and Woodhull, author order via Diehl et al. reference list) | Defines the mental map and layout-adjustment models. |
| `cohen1992` | https://cs.brown.edu/research/pubs/techreports/reports/CS-92-34.html and Proc. 8th Annual Symposium on Computational Geometry, 1992, pp. 261-270 (Cohen, Di Battista, Tamassia, Tollis, Bertolazzi) | Early framework for dynamic (incremental) graph drawing with smooth updates. No DOI confirmed, so none listed. The journal version (SIAM J. Comput. 24(5), 1995) has four authors and is not cited. |
| `diehl2001` | DOI 10.2312/VisSym/VisSym01/175-184 (Eurographics DL and DBLP `conf/vissym/DiehlGK01`) | Foresighted layout: wraps a static layouter (including Sugiyama-style) to keep the mental map across a graph sequence. |
| `north2002` | DOI 10.1007/3-540-45848-4_19 (LNCS 2265, pp. 232-246; North and Woodhull) | DynaDAG / Dynagraph: online interpretation of the Sugiyama heuristic. Contrast: it needs engine internals, we do not. |
| `archambault2013` | DOI 10.1016/j.ijhcs.2013.08.004 (IJHCS 71(11):1044-1055, 2013; Archambault and Purchase) | Abstract states that no experiment found conclusive evidence that mental-map preservation helps comprehension of dynamic graph series. Used for the construct-validity limit. |
| `beck2014` | DOI 10.2312/eurovisstar.20141174 (EuroVis STAR 2014, pp. 83-103) | Survey of dynamic graph visualization. |
| `schulze2014` | DOI 10.1016/j.jvlc.2013.11.005 (JVLC 2014; Schulze, Sp\"onemann, von Hanxleden) | KLay Layered, the ancestor of ELK Layered; layered drawing with port constraints. Volume and pages not confirmed, so omitted. |
| `domros2022` | DOI 10.5220/0010833800003124 (IVAPP 2022, pp. 156-163; Crossref and SciTePress) | Model-order crossing minimization: preserves the input order in Sugiyama layouts. |
| `domros2023` | DOI 10.5220/0011656700003417 (IVAPP 2023, pp. 77-88; Domr\"os, Riepe, von Hanxleden) | Extends model order to cycle breaking, layering and crossing minimization; basis of ELK `considerModelOrder`. |
| `domros2024` | DOI 10.1007/978-3-031-71291-3_6 and arXiv:2406.11393 (Diagrams 2024, LNCS, pp. 76-83) | Diagram control through model order for Sugiyama layouts (mentions elkjs). |
| `domros2023elk` | arXiv:2311.00533 (abstract page checked) | Technical description of ELK and ELK Layered. |
| `zala2023` | arXiv:2310.12128 (abstract page; authors Zala, Lin, Cho, Bansal) | LLM-planned diagram generation with bounding-box layouts. Contrast: layouts come from the LLM; ours come from a solver. |
| `wei2025` | CVPR 2025 open-access page, pp. 13315-13325; arXiv:2411.11916 | DiagramAgent and DiagramGenBenchmark: LLM text-to-diagram generation and editing in structured code. Reports accuracy, structure and modifiability, not layout continuity. |
| `su2026` | arXiv:2605.15677 (submitted 15 May 2026) and PMLR v306 | VCG-Bench: diagram-as-code (mxGraph XML) generation and editing benchmark. Author "Gai Yuhang" is written as listed by PMLR. |
| `shbita2025` | arXiv:2511.14967 (submitted 18 Nov 2025; cs.SE) | MermaidSeqBench: evaluates LLM-generated Mermaid sequence diagrams (syntax, activation handling, etc.). |
| `zitzler1999` | DOI 10.1109/4235.797969 (IEEE TEVC 3(4):257-271) | Hypervolume (size of the space covered) as a set-quality measure for nondominated sets. |
| `wilcoxon1945` | Biometrics Bulletin 1(6):80-83 (multiple bibliographic records; DOI not available) | Signed-rank test. |
| `kerby2014` | DOI 10.2466/11.IT.3.1 (Comprehensive Psychology 3(1)) | Matched-pairs rank-biserial effect size ("simple difference formula"). |
| `graphviznewrank` | https://graphviz.org/docs/attrs/newrank/ | Official definition of `newrank` (single global ranking that ignores clusters). |

Dropped / not used: Schulze et al. volume and pages; Frishman and Tal (online dynamic graph drawing) was seen only inside another paper's reference list and was not opened, so it is not cited. The ELK Layered technical description by Kasperowski et al. (a 2024 GD poster) was seen but not needed.

Reference-paper note: arXiv 2408.08794 was opened only to calibrate layout and tone (abstract, section structure, table and figure caption style). Its content is not used and it is not cited.
