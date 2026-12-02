"""Use the client's REAL studio photos (Drive folder "Links", 2026-12-02) for the
ceiling showers, exactly as shot: crop to the PSD's own transparency, shrink to
LONG px, nothing else. No upscaling, no recolouring, no detail boost - the client
asked that the designs not be changed.

  _hires/drive-psd/  the files as downloaded      (PSDs + the 65X45 PNGs)
  _hires/drive-png/  their flattened composites    (psd2png.py)

Drive codes: CP chrome, GG gunGrey, BV champagne (Brushed Bronze), RG roseGold,
BRG brushedRoseGold, MB matteBlack, FG French gold. The older shots C100x-1/-2/-3
are rose gold / matt black / French gold. 65X45 = 650x450: '+1水嘴' (with the
spout) is C1011, without it C1012; 镜面 chrome, 玫瑰金 rose gold, 黑色 black.

  python tools_drive_real.py [--out DIR] [CODE ...]
"""
import os, sys, glob
from PIL import Image
ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "_hires", "drive-png")
LONG, THUMB_W = 1600, 220
CODE = {"CP": "chrome", "GG": "gunGrey", "BV": "champagne", "RG": "roseGold",
        "BRG": "brushedRoseGold", "MB": "matteBlack"}
OLD = {"1": "roseGold", "2": "matteBlack"}          # -3 is French gold: not offered

def sources():
    out = {}
    for p in glob.glob(os.path.join(SRC, "*.png")):
        n = os.path.basename(p)[:-4]
        if n.startswith("ST-C1"):
            code, fin = n[:8], n[9:].replace("0000", "")
            if fin in CODE: out[(code, CODE[fin])] = p
        elif n.startswith("65X45"):
            code = "ST-C1011" if "1水嘴" in n else "ST-C1012"
            fin = "chrome" if "镜面" in n else "roseGold" if "玫瑰金" in n else "matteBlack"
            out[(code, fin)] = p
        elif n in ("C1005", "C1006"):
            out[("ST-" + n, "chrome")] = p
        elif n[:5] in ("C1001", "C1002", "C1008") and n[-1] in OLD:
            out.setdefault(("ST-" + n[:5], OLD[n[-1]]), p)
    return out

def offered():
    import re
    rows = {}
    for m in re.finditer(r'code: "(ST-[^"]+)", cat: "rain-shower".*?finishes: \[([^\]]*)\]',
                         open(os.path.join(ROOT, "assets", "catalog.js")).read()):
        rows[m.group(1)] = re.findall(r'"(\w+)"', m.group(2))
    return rows

def build(p):
    im = Image.open(p).convert("RGBA")
    im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox())
    s = LONG / max(im.size)
    if s < 1: im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    return im

def main():
    a = sys.argv[1:]; out = os.path.join(ROOT, "assets", "products")
    if "--out" in a: i = a.index("--out"); out = a[i + 1]; del a[i:i + 2]
    os.makedirs(os.path.join(out, "thumb"), exist_ok=True)
    offer = offered(); n = 0
    for (code, fin), p in sorted(sources().items()):
        if a and code not in a: continue
        if fin not in offer.get(code, []): continue
        im = build(p); base = f"{code}-{fin}"
        im.save(os.path.join(out, base + ".png"), compress_level=6)
        im.save(os.path.join(out, base + ".webp"), quality=92, method=4)
        th = im.resize((THUMB_W, max(1, round(im.height * THUMB_W / im.width))), Image.LANCZOS)
        th.save(os.path.join(out, "thumb", base + ".png"), optimize=True)
        th.save(os.path.join(out, "thumb", base + ".webp"), quality=90, method=4)
        print(f"{base:32s} <- {os.path.basename(p)}  {im.size}"); n += 1
    print(n, "photos")

if __name__ == "__main__": main()
