"""ST-2F body jet in Gun Grey, Brushed Bronze and Brushed Rose Gold (2026-12-01).

STOUT's own photos of these three finishes are washed out (pale nozzles, no
depth), so they are rebuilt from the sharp ST-2F chrome master: its light, gamma
1.15, recoloured to each finish's TONE on the lit metal only (rubber nozzles and
recesses stay neutral), then calibrate()d like every other photo.

    ~/.cache/stout-upscale/.venv/bin/python tools_jet_recolor.py <preview-dir> save
"""
import sys, os
sys.path.insert(0, os.getcwd())
import numpy as np
from PIL import Image
import tools_hires as H
S = sys.argv[1]; save = len(sys.argv) > 2
src = Image.open("assets/products/ST-2F-chrome.png").convert("RGBA")
a = np.asarray(src).astype(np.float64) / 255.
lin = H.s2l(a[..., :3]); Y = lin @ np.array([.2126, .7152, .0722])
# satin, not mirror: soften the chrome's hard reflections toward a brushed sheen
m = a[..., 3] > 0.5
med = np.median(Y[m])
Ys = med * (np.maximum(Y, 1e-5) / med) ** 1.15
# the rubber nozzles and the dark recesses stay neutral grey; only lit metal takes the finish colour
w = np.clip((Y - 0.04) / 0.16, 0, 1)[..., None]
tiles = []
for f in ["gunGrey", "champagne", "brushedRoseGold"]:
    t = H.s2l(np.array(H.target(f)) if False else np.array([((H.TONE[f] >> s) & 255) / 255 for s in (16, 8, 0)]))
    tc = t / (t @ np.array([.2126, .7152, .0722]))
    out = np.clip(Ys[..., None] * (1 + (tc[None, None, :] - 1) * w) * (t @ np.array([.2126, .7152, .0722])) / med, 0, 1)
    im = Image.fromarray((np.dstack([H.l2s(out), a[..., 3]]) * 255).round().astype(np.uint8))
    im = H.calibrate(im, f)
    if save:
        H.save_set(im, H.PROD, f"ST-2F-{f}")
    th = im.copy(); th.thumbnail((380, 380)); tiles.append(th)
o = Image.new("RGB", (3 * 390, 390), (245, 245, 243))
for i, t in enumerate(tiles): o.paste(t, (i * 390 + (380 - t.width) // 2, (380 - t.height) // 2), t)
o.save(S + "/recolor.png")
