"""Float placement check: page of the first in-text mention vs page of the caption, for every numbered float of the main text."""
import re
import sys
import pymupdf

d = pymupdf.open(sys.argv[1])
pages = [p.get_text().replace("\xa0", " ") for p in d]
body_end = next(i for i, t in enumerate(pages) if re.search(r"^References\s*$", t, re.M))
worst = 0
for kind, nums in (("Figure", range(1, 6)), ("Table", range(1, 5))):
    for n in nums:
        cap = next((i for i in range(body_end + 1) if re.search(rf"^{kind} {n}:", pages[i], re.M)), None)
        ment = None
        for i in range(body_end + 1):
            txt = re.sub(rf"^{kind} {n}:.*?(?=\n\n|\Z)", "", pages[i], flags=re.M | re.S)  # drop the caption itself
            if re.search(rf"{kind}s? (?:[0-9]+ ?(?:and|[–-]) ?)?{n}\b|–{n}\b|\({kind} {n}", txt) or re.search(rf"{kind}s? {n}\b", txt):
                ment = i
                break
        dist = None if ment is None or cap is None else cap - ment
        worst = max(worst, abs(dist or 0))
        print(f"{kind} {n}: first mention p{None if ment is None else ment + 1}, caption p{None if cap is None else cap + 1}, distance {dist}")
print("max distance:", worst)
