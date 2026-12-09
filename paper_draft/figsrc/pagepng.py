"""Preview helper: python3 pagepng.py in.pdf outprefix first last [dpi] -> outprefix_<n>.png"""
import sys, pymupdf
src, pre, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
dpi = int(sys.argv[5]) if len(sys.argv) > 5 else 80
d = pymupdf.open(src)
for i in range(a - 1, b):
    d[i].get_pixmap(dpi=dpi).save(f"{pre}_{i+1}.png")
print("pages", len(d))
