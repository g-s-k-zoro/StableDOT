"""Preview helper: python3 pdf2png.py in.pdf out.png [dpi]  (uses PyMuPDF; preview only, not part of the paper build)."""
import sys
import pymupdf

src, dst = sys.argv[1], sys.argv[2]
dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 220
doc = pymupdf.open(src)
doc[0].get_pixmap(dpi=dpi).save(dst)
print("wrote", dst, doc[0].rect)
