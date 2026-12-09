"""Audit references.bib: unused and missing keys, and a field-by-field check (title, year, author family names) of every
entry that has a DOI (Crossref) or an arXiv identifier (arXiv API)."""
import json
import re
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

P = Path(__file__).resolve().parents[1]
bib = (P / "references.bib").read_text(encoding="utf-8")
entries = {}
for m in re.finditer(r"@(\w+)\{([^,]+),(.*?)\n\}", bib, re.S):
    body = m.group(3)
    f = {k.lower(): v.strip() for k, v in re.findall(r"(\w+)\s*=\s*\{(.*)\},?\s*(?:\n|$)", body)}
    entries[m.group(2)] = f
text = "".join(p.read_text(encoding="utf-8") for p in list((P / "sections").glob("*.tex")) + [P / "main.tex"] + list((P / "tables").glob("*.tex")))
cited = set()
for m in re.finditer(r"\\cite[a-z]*\{([^}]*)\}", text):
    cited.update(k.strip() for k in m.group(1).split(","))
print("entries", len(entries), "cited", len(cited))
print("unused:", sorted(set(entries) - cited))
print("missing:", sorted(cited - set(entries)))


def norm(s):
    s = re.sub(r"\\[a-zA-Z]+\{?|[{}\\\"'`^~]", "", s)
    s = unicodedata.normalize("NFKD", s)
    return re.sub(r"[^a-z0-9]", "", s.lower())


def fams(authors):
    out = []
    for a in re.split(r"\s+and\s+", authors):
        a = a.strip()
        out.append(a.split(",")[0].strip() if "," in a else a.split()[-1])
    return [norm(x) for x in out]


UA = {"User-Agent": "citation-audit/1.0"}
for key, f in sorted(entries.items()):
    got = None
    if f.get("doi"):
        try:
            m = json.loads(urllib.request.urlopen(urllib.request.Request("https://api.crossref.org/works/" + urllib.parse.quote(f["doi"]), headers=UA), timeout=30).read())["message"]
            got = ("crossref", norm(m["title"][0]), str(m.get("issued", {}).get("date-parts", [[None]])[0][0]), [norm(a.get("family", "")) for a in m.get("author", [])])
        except Exception as e:  # noqa: BLE001
            print(f"{key:14s} crossref lookup failed: {str(e)[:60]}")
            continue
    elif f.get("eprint"):
        try:
            r = ET.fromstring(urllib.request.urlopen(urllib.request.Request("http://export.arxiv.org/api/query?id_list=" + f["eprint"], headers=UA), timeout=30).read())
            e = r.find("{http://www.w3.org/2005/Atom}entry")
            ns = "{http://www.w3.org/2005/Atom}"
            names = [a.find(ns + "name").text for a in e.findall(ns + "author")]
            got = ("arxiv", norm(" ".join(e.find(ns + "title").text.split())), e.find(ns + "published").text[:4], [norm(n.split()[-1]) for n in names])
        except Exception as e:  # noqa: BLE001
            print(f"{key:14s} arxiv lookup failed: {str(e)[:60]}")
            continue
    if not got:
        print(f"{key:14s} no DOI or arXiv id: not machine-checked")
        continue
    src, title, year, au = got
    bt, by, ba = norm(f.get("title", "")), f.get("year", ""), fams(f.get("author", ""))
    t_ok = bt in title or title in bt or bt[:25] == title[:25]
    a_ok = ba == au[: len(ba)] if len(ba) <= len(au) else ba[: len(au)] == au
    y_ok = abs(int(by) - int(year)) <= 1 if year and year.isdigit() and by.isdigit() else True
    flag = "ok" if (t_ok and a_ok and y_ok) else "CHECK"
    print(f"{key:14s} {src:8s} title:{'ok' if t_ok else 'DIFF'} authors:{'ok' if a_ok else 'DIFF'} year:{'ok' if y_ok else 'DIFF'} -> {flag}")
    if not a_ok:
        print("     bib:", ba[:12], "\n     src:", au[:12])
