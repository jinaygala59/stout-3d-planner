"""Rebuild ceiling-shower finishes from each plate's cleanest photograph (2026-12-01).

Client: "the shower's openings are still not proper". For most ceiling plates only
ONE finish was photographed cleanly (crisp dark nozzle holes); STOUT's other
finishes are faded or, on ST-HEX1, posterised into ragged blotches round every
opening, and no amount of sharpening repairs a source that never had the detail.
So every other offered finish is re-made from the clean one: its light (gamma
1.15 about the median), coloured with the finish's TONE on the lit metal only,
dark recesses/nozzles left neutral, then calibrate()d like every photo.

    ~/.cache/stout-upscale/.venv/bin/python tools_ceiling_rebuild.py [--dry DIR]
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
import tools_hires as H

# plate -> the finish whose photo has clean, sharp openings (picked by eye, 2026-12-01)
SOURCE = {
    "ST-C1001": "roseGold", "ST-C1002": "roseGold", "ST-C1003": "chrome",
    "ST-C1004": "chrome",   "ST-C1008": "roseGold", "ST-C1010": "roseGold",
    "ST-C1019": "chrome",   "ST-C1020": "chrome",   "ST-HEX1": "chrome",
    # added 2026-12-01 after the client found C1012 Brushed Bronze still blank:
    # brushed rose gold is the one finish of these five with crisp nozzles
    "ST-C1011": "brushedRoseGold", "ST-C1012": "brushedRoseGold", "ST-C1013": "brushedRoseGold",
    "ST-C1014": "brushedRoseGold", "ST-C1015": "brushedRoseGold",
}
LUM = np.array([.2126, .7152, .0722])

def recolor(src, f):
    a = np.asarray(src.convert("RGBA")).astype(np.float64) / 255.
    Y = H.s2l(a[..., :3]) @ LUM
    m = a[..., 3] > 0.5
    med = np.median(Y[m])
    Ys = med * (np.maximum(Y, 1e-5) / med) ** 1.15
    w = np.clip((Y / med - 0.2) / 0.5, 0, 1)[..., None]   # lit metal takes the colour, holes stay neutral
    t = np.array([((H.TONE[f] >> s) & 255) / 255 for s in (16, 8, 0)]); t = H.s2l(t)
    ty = t @ LUM
    out = np.clip(Ys[..., None] * (1 + (t / ty - 1) * w) * ty / med, 0, 1)
    if f == "matteBlack":   # black holes vanish in a black plate; STOUT's own black photos show light silicone nozzles
        hole = 1 - w
        out = out * (1 - hole) + 0.22 * hole
    # A COLOURED source (brushed rose gold) has GREY silicone nozzles on an orange
    # plate: the same brightness, so a brightness-only recolour loses them. Find
    # them by their missing colour instead and print them as nozzles: dark grey
    # on a light plate, light grey on matte black.
    rgb = a[..., :3]
    sat = (rgb.max(2) - rgb.min(2)) / np.maximum(rgb.max(2), 1e-3)
    if np.median(sat[m]) > 0.25:
        low = np.clip((0.22 - sat) / 0.10, 0, 1) * (a[..., 3] > 0.5)
        # only SMALL grey features are nozzles: the waterfall blades are grey too,
        # but big; where the grey covers most of a ~1%-wide neighbourhood, leave it
        big = H.blur(low, 0.012 * max(src.size))
        nz = (low * np.clip((0.45 - big) / 0.15, 0, 1))[..., None]
        grey = 0.34 if f == "matteBlack" else 0.30 * ty   # black: a clearly lighter silicone nozzle
        out = out * (1 - nz) + grey * nz
    im = Image.fromarray((np.dstack([H.l2s(out), a[..., 3]]) * 255).round().astype(np.uint8))
    return H.calibrate(im, f)

def main(dry=None, only=None):
    rows = H.offered()
    for code, sf in SOURCE.items():
        if only and code not in only: continue
        src = Image.open(os.path.join(H.PROD, f"{code}-{sf}.png")).convert("RGBA")
        for f in sorted(rows[code][1]):
            if f == sf: continue
            im = recolor(src, f)
            if dry: im.save(os.path.join(dry, f"{code}-{f}.png"))
            else: H.save_set(im, H.PROD, f"{code}-{f}")
            print(code, f, "<-", sf, flush=True)

if __name__ == "__main__":
    dry = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--dry" else None
    main(dry, set(a for a in sys.argv[1:] if a.startswith("ST-")) or None)
