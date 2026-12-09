"""Print the page on which each numbered section / appendix starts in the preview PDF (page-budget helper)."""
import re
import sys
import pymupdf

d = pymupdf.open(sys.argv[1])
heads = re.compile(r"^(\d+|[A-C])\s+(Introduction|Background|StableDOT|Experimental Setup|Results|Failure|Related|Conclusion|Method Details|Extended Results)", re.M)
for i, page in enumerate(d):
    t = page.get_text()
    for m in heads.finditer(t):
        print(f"p{i+1}: {m.group(0)}")
    if "References" in t.split("\n")[:6] or t.strip().startswith("References"):
        print(f"p{i+1}: References")
print("total pages", len(d))
for i, page in enumerate(d):
    for b in page.get_text("blocks"):
        if b[4].strip() == "References":
            h = page.rect.height
            print(f"main text = {i + (b[1] - 72) / (h - 144):.2f} pages (References heading on page {i+1})")
