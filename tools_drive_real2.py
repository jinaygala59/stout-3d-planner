"""Real Drive studio photos for diverters and spouts (2026-12-02), same rule as
tools_drive_real.py: crop to the PSD's own transparency and resize, nothing else.
The three wide thermostatic plates (tools_deskew.FLAT_PLATES) also get their
face-on copy in products/face/ by the same perspective straighten the live ones
use - geometry only, so the plate sits flat on the wall.

  _hires/drive-psd2/  downloaded PSDs      _hires/drive-png2/  composites

  python tools_drive_real2.py [--out DIR]
"""
import os, sys, glob
from PIL import Image
import tools_deskew
from tools_drive_real import CODE, offered as _ceil, ROOT, THUMB_W
SRC = os.path.join(ROOT, "_hires", "drive-png2")
PREFIX = {"BUTTON SPOUT": "ST-BUTTON", "PLAIN SPOUT": "ST-PLAIN", "SHOWER ARM": "ST-SARM"}
# ST-D5017: the Drive holds only its brushed rose gold, on a narrower plate than the
# other five finishes, so it would read as a different product. Kept on its old art.
# The spouts (ST-PLAIN, ST-BUTTON, ST-SARM) went live with these photos on 2026-12-02
# and the client had them put back as they were the same day.
SKIP = {"ST-D5017", "ST-PLAIN", "ST-BUTTON", "ST-SARM"}
LONG = {"diverter": 2048, "thermostatic": 2048, "bath-spout": 1600}

def offered():
    import re
    rows = {}
    for m in re.finditer(r'\{ code: "(ST-[^"]+)",\s*cat: "(diverter|thermostatic|bath-spout)".*?finishes: \[([^\]]*)\]',
                         open(os.path.join(ROOT, "assets", "catalog.js")).read()):
        rows[m.group(1)] = (m.group(2), re.findall(r'"(\w+)"', m.group(3)))
    return rows

def sources():
    out = {}
    for p in glob.glob(os.path.join(SRC, "*.png")):
        n = os.path.basename(p)[:-4]
        if n in ("D5002", "D5003"): out[("ST-" + n, "chrome")] = p; continue
        if "-" not in n: continue
        stem, fin = n.rsplit("-", 1); fin = fin.replace("0000", "")
        code = PREFIX.get(stem, stem)
        if fin in CODE: out[(code, CODE[fin])] = p
    return out

def build(p, n):
    im = Image.open(p).convert("RGBA")
    im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox())
    s = n / max(im.size)
    if s < 1: im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    return im

def save(im, folder, base, thumb):
    os.makedirs(folder, exist_ok=True)
    im.save(os.path.join(folder, base + ".png"), compress_level=6)
    im.save(os.path.join(folder, base + ".webp"), quality=92, method=4)
    if thumb:
        th = im.resize((THUMB_W, max(1, round(im.height * THUMB_W / im.width))), Image.LANCZOS)
        os.makedirs(os.path.join(folder, "thumb"), exist_ok=True)
        th.save(os.path.join(folder, "thumb", base + ".png"), optimize=True)
        th.save(os.path.join(folder, "thumb", base + ".webp"), quality=90, method=4)

def main():
    a = sys.argv[1:]; out = os.path.join(ROOT, "assets", "products")
    if "--out" in a: out = a[a.index("--out") + 1]
    rows = offered(); n = 0
    for (code, fin), p in sorted(sources().items()):
        if code in SKIP or code not in rows or fin not in rows[code][1]: continue
        im = build(p, LONG[rows[code][0]]); base = f"{code}-{fin}"
        save(im, out, base, True); extra = ""
        if code in tools_deskew.FLAT_PLATES:
            face = tools_deskew.deskew(os.path.join(out, base + ".png"))[0]
            save(face, os.path.join(out, "face"), base, False); extra = f" face {face.size}"
        print(f"{base:30s} <- {os.path.basename(p)}  {im.size}{extra}"); n += 1
    print(n, "photos")

if __name__ == "__main__": main()
