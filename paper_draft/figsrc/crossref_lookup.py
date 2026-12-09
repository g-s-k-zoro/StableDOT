"""Citation check helper: look up titles in Crossref and print exact metadata (title, authors, venue, year, pages, DOI)."""
import json, urllib.parse, urllib.request

UA = {"User-Agent": "citation-check/1.0"}
QUERIES = [
    "Incremental layout in DynaDAG North",
    "How important is the mental map empirical investigation of a dynamic graph layout algorithm Purchase Hoggan Gorg",
    "Online dynamic graph drawing Frishman Tal",
    "A Bayesian paradigm for dynamic graph layout Brandes Wagner",
    "VGBench Evaluating Large Language Models on Vector Graphics Understanding and Generation",
    "The effect of animation dual view difference layers and relative re-layout in hierarchical diagram differencing",
    "Difference metrics for interactive orthogonal graph drawing algorithms Bridgeman Tamassia",
    "From Words to Structured Visuals: A Benchmark and Framework for Text-to-Diagram Generation and Editing",
    "DiagrammerGPT Generating open-domain open-platform diagrams via LLM planning",
]
for q in QUERIES:
    u = "https://api.crossref.org/works?rows=3&select=title,author,container-title,issued,page,DOI,type,volume&query.bibliographic=" + urllib.parse.quote(q)
    items = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read())["message"]["items"]
    print("\nQ:", q[:70])
    for m in items:
        au = "; ".join(a.get("family", "?") for a in m.get("author", [])[:5])
        print("  -", (m.get("title") or ["?"])[0][:90], "|", au, "|", (m.get("container-title") or [""])[0][:55],
              "|", (m.get("issued", {}).get("date-parts", [[None]])[0][0]), "|", m.get("page"), "|", m["DOI"])
