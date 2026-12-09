"""Contact sheet of page previews: python3 sheet.py prefix first last out.png [cols]"""
import sys
from PIL import Image
pre, a, b, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
cols = int(sys.argv[5]) if len(sys.argv) > 5 else 4
ims = [Image.open(f"{pre}_{i}.png") for i in range(a, b + 1)]
w, h = ims[0].size
rows = (len(ims) + cols - 1) // cols
sheet = Image.new("RGB", (w * cols, h * rows), "white")
for k, im in enumerate(ims):
    sheet.paste(im, ((k % cols) * w, (k // cols) * h))
sheet.save(out)
print(sheet.size)
