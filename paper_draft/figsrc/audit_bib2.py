import json, re, urllib.parse, urllib.request, xml.etree.ElementTree as ET
UA = {"User-Agent": "citation-audit/1.0"}
def cr(q):
    u = "https://api.crossref.org/works?rows=2&select=title,author,container-title,issued,page,DOI&query.bibliographic=" + urllib.parse.quote(q)
    for m in json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read())["message"]["items"]:
        print("  CR:", (m.get("title") or ["?"])[0][:70], "|", "; ".join(a.get("family", "?") for a in m.get("author", [])[:6]), "|", (m.get("container-title") or [""])[0][:50], "|", m.get("issued", {}).get("date-parts", [[None]])[0][0], "|", m.get("page"), "|", m["DOI"])
print("cohen1992"); cr("A framework for dynamic graph drawing Cohen Di Battista Tamassia Tollis Bertolazzi")
print("wilcoxon1945"); cr("Individual comparisons by ranking methods Wilcoxon Biometrics Bulletin")
ns = "{http://www.w3.org/2005/Atom}"
r = ET.fromstring(urllib.request.urlopen(urllib.request.Request("http://export.arxiv.org/api/query?id_list=2605.15677,2310.12128", headers=UA), timeout=30).read())
for e in r.findall(ns + "entry"):
    print("arXiv", e.find(ns + "id").text.split("/abs/")[-1], "|", " ".join(e.find(ns + "title").text.split()), "|", ", ".join(a.find(ns + "name").text for a in e.findall(ns + "author")), "|", e.find(ns + "published").text[:10])
bib = open(__file__.replace("audit_bib2.py", "../references.bib"), encoding="utf-8").read()
for k in ("su2026", "zala2023", "cohen1992", "wilcoxon1945"):
    m = re.search(r"@\w+\{" + k + r",(.*?)\n\}", bib, re.S)
    print(k, re.findall(r"(author|title|year|booktitle|journal|pages)\s*=\s*\{(.*?)\},?\n", m.group(1)))
