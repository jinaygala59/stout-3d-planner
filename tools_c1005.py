"""ST-C1005 chrome (2026-12-01): STOUT's photo sits on studio white and its nozzles are
see-through holes. Key the white, fill the holes as dark openings (not plate colour,
which turned them white), upscale, even the light, calibrate."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
import tools_hires as H, tools_vignette as V
cur = H.key_white(H.git_png("assets/products/ST-C1005-chrome.png"))
a = np.asarray(cur).copy(); enc = H._enclosed(a[..., 3])
a[enc, :3] = (58, 58, 60); a[enc, 3] = 255
cur = H.decontaminate(Image.fromarray(a))
m = H.fit_long(H.upscale4(cur), 1600)
m = H.even_light(m); r = V.clean(m); m = r[0] if r else m
m = H.calibrate(m, "chrome")
H.save_set(m, H.PROD, "ST-C1005-chrome")
if len(sys.argv) > 1:
    k = m.copy(); k.thumbnail((440, 440)); t = Image.new("RGB", (450, 450), (90, 90, 95)); t.paste(k, (5, 5), k); t.save(sys.argv[1])
