#!/usr/bin/env python3
"""Sharpen and colour-true every product photograph (2026-11-28).

The complaint was "the products in the diverter are very blur and don't have their
accurate colours". Both had one cause each:

  BLUR. The diverter renders were cut out of the July 2026 catalogue PDF, which only
  holds them at 140-500 px (ST-D5017 is 143 x 331, ST-D5015 163 x 491). Tap a
  diverter and the camera flies in until the plate fills half the screen, i.e.
  1,000-1,500 device pixels on a phone or retina laptop, so the photo was being
  stretched 3-10x. Now every master is about 2048 px on its long side:
    - where the client's Drive folder (`_hires/`) holds the SAME photograph at full
      size (checked by downscaling it onto the current cut-out: mean RGB difference
      under 8/255 in colour and alpha), that original is used;
    - otherwise the current cut-out is upscaled 4x with Real-ESRGAN (x4plus).
  The framing and aspect ratio stay the same as before, so nothing moves on the wall.

  COLOUR. The renders come out of the studio overexposed (rose gold bands #fedebc
  against the catalogue's #e3b093; French gold #fef5b4 against #e0c88e). On the wall
  `normaliseArtwork` in planner.js already re-prints each photo to its finish's
  ART_TONE, but the rail, the product cards and the PDF show the file as-is, so
  they showed pale, bleached metal. The same correction (same bands, same clamp,
  linear light) is now baked into the files, so the file, the card and the wall show
  one colour, and the runtime tint lands at about 1.0.

  Also fixed: ST-D5017 in Rose Gold came with its studio background (a white box)
  instead of a cut-out; the background is keyed out from the border inwards.

Run with the upscaler's venv (torch + spandrel + numpy + pillow):

    ~/.cache/stout-upscale/.venv/bin/python tools_hires.py                # every live product
    ~/.cache/stout-upscale/.venv/bin/python tools_hires.py ST-D5017       # one SKU
    ~/.cache/stout-upscale/.venv/bin/python tools_hires.py rain-shower    # one category

Sources are always read from git at ORIG_REV, so a re-run starts from the same small
cut-outs and never compounds. Ceiling plates (tools_vignette.CODES) also get
even_light() and the corner rebuild on the new master.

Writes assets/products/<code>-<finish>.{png,webp}, thumb/, and face/ for the
face-on plates (re-deskewed from the new master with tools_deskew). Bump
every category's ART_REV in catalog.js afterwards; the photos
are served immutable.
"""
import glob, io, math, os, re, subprocess, sys
import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.join(ROOT, "assets", "products")
WEIGHTS = os.path.expanduser("~/.cache/stout-upscale/weights/RealESRGAN_x4plus.pth")
LONG = 1600            # 2048 for diverter plates, which are inspected close up
ORIG_REV = "7b82bc3"   # the last commit with the small cut-outs
THUMB_W = 220

# ART_TONE in planner.js: what each finish must print at (sRGB)
TONE = dict(chrome=0xdfdee1, gunGrey=0x9c9c9c, brushedGold=0xb08847, champagne=0xb4a18f,
            gold=0xe0c88e, roseGold=0xe3b093, brushedRoseGold=0xf3ba99, matteBlack=0x3c3c3a)
FINISH_NAME = {"Chrome": "chrome", "Gun Grey": "gunGrey", "Brushed Bronze": "champagne",
               "French Gold": "gold", "Rose Gold": "roseGold",
               "Brushed Rose Gold": "brushedRoseGold", "Matt Black": "matteBlack"}
# Drive originals that ARE the current photograph at full size (verified, see above).
# D5004/D5009/D5010/D5017 originals are different shots or crops - not used.
KEY_WHITE = {("ST-C1005", "chrome"), ("ST-C1006", "chrome")}   # 2026-12-01: these two ceiling plates came on their studio white and sat on the ceiling as white squares
KEY_LEVEL = {"ST-C1006": 240}   # its plate edge is nearly studio white; a lower cut eats a corner
# A cut-out that arrived WITH its studio background, but is the same render as a
# sister finish: take the sister's silhouette. ST-D5017 rose gold is the chrome
# render plus white padding (its content box is exactly the chrome file's 143x331).
ALPHA_FROM = {("ST-D5017", "roseGold"): "chrome", ("ST-D5017", "gold"): "chrome"}
FACE_ON = ["ST-D5018", "ST-D5019", "ST-D5020", "ST-D5008", "ST-D5014"]   # tools_deskew.FLAT_PLATES


# ---------------------------------------------------------------- colour
def s2l(v): return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
def l2s(v): return np.where(v <= 0.0031308, v * 12.92, 1.055 * np.power(np.maximum(v, 0), 1 / 2.4) - 0.055)
def target(f):
    h = TONE[f]; return s2l(np.array([(h >> 16) & 255, (h >> 8) & 255, h & 255]) / 255.)

BANDS = [(.40, .90), (.60, .95), (.78, .98)]
def _over(r): return max(0, math.log(max(r, 1e-6) / 1.8)) + max(0, math.log(.5 / max(r, 1e-6)))
def _clamp(raw):
    s = np.cbrt(max(float(np.prod(raw)), 1e-9)); b = min(3.2, max(.4, s))
    return b * np.clip(raw / s, .8, 1.25)

def tint_for(im, f):
    """planner.js normaliseArtwork, verbatim: 96x96, opaque pixels, best of 3 bands."""
    a = np.asarray(im.convert("RGBA").resize((96, 96), Image.BILINEAR)).reshape(-1, 4) / 255.
    p = a[a[:, 3] > 250 / 255.][:, :3]
    if len(p) < 40: return np.ones(3)
    L = p @ np.array([.2126, .7152, .0722]); s = np.sort(L); t = target(f); best = None
    for lo, hi in BANDS:
        m = (L >= s[int(len(s) * lo)]) & (L <= s[int(len(s) * hi)])
        if not m.any(): continue
        raw = t / np.maximum(s2l(p[m]).mean(0), 1e-3)
        o = sum(_over(r) for r in raw)
        if best is None or o < best[0] - 1e-9: best = (o, raw)
    return _clamp(best[1])

def calibrate(im, f):
    """Bake the wall's print into the file. Two passes: the second takes up what
    clipping (matt black is lifted ~1.7x) and band re-selection leave behind."""
    a = np.asarray(im.convert("RGBA")).astype(np.float64) / 255.
    rgb = s2l(a[..., :3])
    for _ in range(2):
        cur = Image.fromarray((np.dstack([l2s(rgb), a[..., 3]]) * 255).round().clip(0, 255).astype(np.uint8))
        rgb = np.clip(rgb * tint_for(cur, f), 0, 1)
    return Image.fromarray((np.dstack([l2s(rgb), a[..., 3]]) * 255).round().clip(0, 255).astype(np.uint8))


# ---------------------------------------------------------------- ceiling plates
# The overhead plates were lit by one softbox: bright in the middle, then a dark
# ring, then (after tools_vignette's corner rebuild) lighter corners again. On the
# ceiling that ring read as a black shadow. Here the plate's broad lighting
# (a 3%-of-width blur of its luminance) is pulled 85% of the way to its median,
# and the fine detail - nozzles, grain, screws - rides on top untouched. 15% of the
# original falloff is kept so the plate still reads as metal, not plastic.
def _box(x, k, ax):
    c = np.cumsum(np.pad(x, [(k + 1, k) if i == ax else (0, 0) for i in range(2)], mode="edge"), axis=ax)
    n = x.shape[ax]
    return (np.take(c, range(2 * k + 1, 2 * k + 1 + n), axis=ax) - np.take(c, range(0, n), axis=ax)) / (2 * k + 1)
def blur(x, r):
    k = max(1, int(r * 0.9))
    for _ in range(3):
        x = _box(_box(x, k, 0), k, 1)
    return x
def even_light(img, keep=0.15, rad=0.03):
    a = np.asarray(img.convert("RGBA")).astype(np.float64) / 255.
    al = a[..., 3]; rgb = s2l(a[..., :3])
    L = rgb @ np.array([.2126, .7152, .0722])
    r = rad * max(img.size)
    w = (al > 0.5).astype(np.float64)
    low = blur(L * w, r) / np.maximum(blur(w, r), 1e-4)
    med = np.median(low[al > 0.5])
    tgt = np.power(np.maximum(low, 1e-4), keep) * med ** (1 - keep)
    g = np.clip(tgt / np.maximum(low, 1e-4), 0.5, 3.0)[..., None]
    out = np.clip(rgb * g, 0, 1)
    return Image.fromarray((np.dstack([l2s(out), al]) * 255).round().astype(np.uint8))


# ---------------------------------------------------------------- detail
# Real-ESRGAN reads low-contrast fine detail as noise and paints it out: on the
# ceiling plates the whole rain-nozzle grid, the mist rails and the jet rings
# vanished (2026-12-01, client: "every colour is merged ... the nozzles, the LED,
# nothing is properly visible"), so a 2-, 3- and 4-function shower all read as
# the same blank plate. The fix keeps the model's large-scale tone and swaps its
# fine detail for the ORIGINAL photograph's (Lanczos-enlarged high-pass, radius
# ~1.2% of the long side), lifted 1.8x so the functions read from the floor. A
# band ~1 radius inside the silhouette keeps the model's pixels, or the swap
# draws a light halo round the plate.
# Chrome needs 3.2x: its plate prints near-white (#dfdee1) and the nozzles are
# white-on-white, so at 1.8x the silver plates still read blank (client, same day).
DETAIL_GAIN = {"chrome": 3.2}
def restore_detail(master, cur, gain=1.8):
    m = np.asarray(master.convert("RGBA")).astype(np.float64)
    lz = np.asarray(cur.convert("RGBA").resize(master.size, Image.LANCZOS)).astype(np.float64)
    r = 0.012 * max(master.size)
    gb = lambda x: np.dstack([blur(x[..., c], r) for c in range(3)])
    low_m, hp = gb(m[..., :3]), lz[..., :3] - gb(lz[..., :3])
    inside = blur((m[..., 3] > 127).astype(np.float64), r * 0.8)
    w = np.clip((inside - 0.92) / 0.08, 0, 1)[..., None]
    out = m[..., :3] * (1 - w) + (low_m + gain * hp) * w
    return Image.fromarray(np.dstack([out.clip(0, 255), m[..., 3]]).round().astype(np.uint8))

# ---------------------------------------------------------------- upscale
_model = None
def esrgan(rgb_u8):
    """4x Real-ESRGAN on an HxWx3 uint8 array, tiled so a 900 px plate fits in memory."""
    global _model
    import torch
    from spandrel import ModelLoader
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    if _model is None:
        _model = ModelLoader().load_from_file(WEIGHTS).model.eval().to(dev)
    x = torch.from_numpy(rgb_u8).float().div(255).permute(2, 0, 1)[None]
    H, W = rgb_u8.shape[:2]; T, P = 192, 16
    out = torch.zeros(1, 3, H * 4, W * 4)
    with torch.no_grad():
        for y0 in range(0, H, T):
            for x0 in range(0, W, T):
                ya, xa = max(0, y0 - P), max(0, x0 - P)
                yb, xb = min(H, y0 + T + P), min(W, x0 + T + P)
                o = _model(x[:, :, ya:yb, xa:xb].to(dev)).cpu()
                oy, ox = (y0 - ya) * 4, (x0 - xa) * 4
                h, w = (min(y0 + T, H) - y0) * 4, (min(x0 + T, W) - x0) * 4
                out[:, :, y0 * 4:y0 * 4 + h, x0 * 4:x0 * 4 + w] = o[:, :, oy:oy + h, ox:ox + w]
    return (out[0].permute(1, 2, 0).clamp(0, 1).numpy() * 255).round().astype(np.uint8)

def upscale4(im):
    """RGB through the model on a neutral matte (so edge pixels are not dragged
    towards black), alpha through the model as grey so the silhouette stays crisp."""
    a = np.asarray(im.convert("RGBA"))
    al = a[..., 3:4].astype(np.float64) / 255.
    # bleed colour outwards into transparent pixels so the model sees no halo
    rgb = a[..., :3].astype(np.float64)
    base = Image.fromarray(a[..., :3])
    for r in (2, 4, 8, 16):
        blur = np.asarray(base.filter(ImageFilter.GaussianBlur(r))).astype(np.float64)
        wsum = np.asarray(Image.fromarray(a[..., 3]).filter(ImageFilter.GaussianBlur(r))).astype(np.float64)[..., None] / 255.
        prem = np.asarray(Image.fromarray((rgb * al).round().astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))).astype(np.float64)
        fill = np.where(wsum > 1e-3, prem / np.maximum(wsum, 1e-3), blur)
        rgb = np.where(al > 0.5, rgb, np.where(al > 0, rgb * al + fill * (1 - al), fill))
    up = esrgan(rgb.clip(0, 255).astype(np.uint8))
    upa = esrgan(np.repeat(a[..., 3:4], 3, axis=2)).mean(axis=2)
    return Image.fromarray(np.dstack([up, upa.round().clip(0, 255).astype(np.uint8)]))


# ---------------------------------------------------------------- sources
def key_white(im, level=225):
    """Studio background -> transparent: flood from the border through near-white,
    low-chroma pixels, then feather one pixel."""
    a = np.asarray(im.convert("RGBA")).astype(np.int32)
    rgb = a[..., :3]; mx, mn = rgb.max(2), rgb.min(2)
    bg_like = (mn > level) & (mx - mn < 18)
    H, W = bg_like.shape; seen = np.zeros_like(bg_like)
    stack = [(y, x) for y in range(H) for x in (0, W - 1)] + [(y, x) for x in range(W) for y in (0, H - 1)]
    while stack:
        y, x = stack.pop()
        if seen[y, x] or not bg_like[y, x]: continue
        seen[y, x] = True
        if y > 0: stack.append((y - 1, x))
        if y < H - 1: stack.append((y + 1, x))
        if x > 0: stack.append((y, x - 1))
        if x < W - 1: stack.append((y, x + 1))
    alpha = np.where(seen, 0, a[..., 3]).astype(np.uint8)
    # pull the edge in 2 px: the studio white bleeds into the plate's outer pixels
    alpha = Image.fromarray(alpha).filter(ImageFilter.MinFilter(5))
    alpha = np.asarray(alpha.filter(ImageFilter.GaussianBlur(0.6)))
    out = Image.fromarray(np.dstack([a[..., :3].astype(np.uint8), np.minimum(alpha, a[..., 3]).astype(np.uint8)]))
    return out.crop(out.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox())

def git_png(rel):
    """a file as committed at ORIG_REV - the small cut-outs this tool starts from"""
    r = subprocess.run(["git", "show", f"{ORIG_REV}:{rel}"], cwd=ROOT, capture_output=True)
    return Image.open(io.BytesIO(r.stdout)).convert("RGBA") if r.returncode == 0 else None

# ---------------------------------------------------------------- edges
# Why the client saw bad EDGES (2026-11-28): the cut-outs came out of the catalogue
# with two kinds of damage. (1) Their brightest highlights had been keyed out as if
# they were background: enclosed transparent holes with BLACK underneath, on the
# dial rims of D5008/D5014, whole faces of ST-BUTTON, a hand-shower handle, the
# nozzle grid of C1009 - the wall showed through the shiniest parts. (2) Their
# semi-transparent edge pixels carry the studio, not the metal: a dark rim on some
# (C1012 edge ~100 vs body 153, ST-1028 ~120 vs 216), a white fringe on others
# (D5017 chrome 249 vs 203). Both are fixed here, before upscaling, on every photo.

def _enclosed(alpha):
    """transparent pixels NOT connected to the image border = holes in the product"""
    from PIL import ImageDraw
    m = Image.fromarray(((alpha < 128) * 255).astype(np.uint8))
    m2 = Image.new("L", (m.width + 2, m.height + 2), 255); m2.paste(m, (1, 1))
    ImageDraw.floodfill(m2, (0, 0), 0)
    return np.asarray(m2)[1:-1, 1:-1] > 0

def _spread(rgb, w, radius):
    """normalised blur: the colour of the weighted pixels, carried into their surroundings"""
    # 8-bit premultiplied box blur in Pillow's C code: the numpy version took ~40 s
    # per 2048 px photo, this is well under a second, and colour is all it carries
    pm = Image.fromarray((rgb * w[..., None]).round().clip(0, 255).astype(np.uint8))
    wm = Image.fromarray((w * 255).round().clip(0, 255).astype(np.uint8))
    num = np.asarray(pm.filter(ImageFilter.BoxBlur(radius))).astype(np.float64)
    den = np.asarray(wm.filter(ImageFilter.BoxBlur(radius))).astype(np.float64)[..., None] / 255.0
    return num / np.maximum(den, 1e-6), den[..., 0]

def fill_holes(im):
    a = np.asarray(im.convert("RGBA")).astype(np.float64); al = a[..., 3]; rgb = a[..., :3]
    holes = _enclosed(al)
    solid = al >= 250
    if not holes.any() or holes.sum() > 0.15 * solid.sum(): return im
    # the render's own highlight colour (97th percentile of its solid pixels by luminance)
    L = rgb @ np.array([.2126, .7152, .0722]); s = solid & ~holes
    hi = rgb[s][L[s] >= np.percentile(L[s], 97)].mean(0)
    # grow the hole by 2 px to swallow its dark half-transparent rim
    grow = np.asarray(Image.fromarray((holes * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
    grow &= ~solid | holes
    out = rgb.copy(); out[grow] = hi
    # soften: blend 3 px into the solid surround
    near, _ = _spread(out, np.ones_like(al), 2)
    edge = (np.asarray(Image.fromarray((grow * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))) > 0) & ~grow
    out[edge] = 0.5 * out[edge] + 0.5 * near[edge]
    na = al.copy(); na[grow] = 255
    return Image.fromarray(np.dstack([out, na]).round().clip(0, 255).astype(np.uint8))

def decontaminate(im):
    """every not-quite-opaque pixel takes the colour of the solid metal beside it;
    alpha (the silhouette) is untouched"""
    a = np.asarray(im.convert("RGBA")).astype(np.float64); al = a[..., 3]; rgb = a[..., :3]
    solid = (al >= 250).astype(np.float64)
    fill = rgb.copy(); have = solid.copy()
    for r in (1, 2, 4, 8, 16):
        c, d = _spread(rgb, solid, r)
        take = (have == 0) & (d > 1e-3)
        fill[take] = c[take]; have[take] = 1
        if have.all(): break
    out = np.where((al < 250)[..., None], fill, rgb)
    return Image.fromarray(np.dstack([out, al]).round().clip(0, 255).astype(np.uint8))

def clean_edges(im):
    return decontaminate(fill_holes(im))

def alpha_from(im, sister):
    """crop the studio padding off `im` and give it the sister render's own alpha"""
    a = np.asarray(im.convert("RGBA")).astype(int); rgb = a[..., :3]
    mn, mx = rgb.min(2), rgb.max(2)
    ys, xs = np.nonzero((mn < 232) | (mx - mn > 20))
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    body = im.convert("RGBA").crop(box)
    sa = sister.crop(sister.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()).getchannel("A")
    body.putalpha(sa.resize(body.size, Image.LANCZOS))
    return body

def hires_for(code, f, cur):
    """the Drive original, but only if it IS this photograph: cropped to its alpha and
    shrunk onto the current cut-out it must agree within 8/255 in colour and alpha"""
    for p in glob.glob(os.path.join(ROOT, "_hires", "*", code + " *.png")):
        if FINISH_NAME.get(p.rsplit(" - ", 1)[1][:-4]) != f: continue
        im = Image.open(p).convert("RGBA")
        im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox())
        if max(im.size) < 2 * max(cur.size): continue          # not worth it
        A = np.asarray(im.resize(cur.size, Image.LANCZOS)).astype(float); B = np.asarray(cur).astype(float)
        m = (A[..., 3] > 200) & (B[..., 3] > 200)
        if not m.any(): continue
        if np.abs(A[..., :3] - B[..., :3])[m].mean() < 8 and np.abs(A[..., 3] - B[..., 3]).mean() < 8:
            return im
    return None

def fit_long(im, n=LONG):
    s = n / max(im.size)
    return im if s >= 1 else im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)


# ---------------------------------------------------------------- write
def save_set(im, folder, base, thumb=True):
    # last step, every file: deskewing and resizing blend the edge with transparent
    # black again, so the edge clean-up runs once more on what is actually saved
    im = decontaminate(fill_holes(im))
    im.save(os.path.join(folder, base + ".png"), compress_level=6)
    im.save(os.path.join(folder, base + ".webp"), quality=92, method=4)
    if thumb:
        th = im.resize((THUMB_W, max(1, round(im.height * THUMB_W / im.width))), Image.LANCZOS)
        th.save(os.path.join(PROD, "thumb", base + ".png"), optimize=True)
        th.save(os.path.join(PROD, "thumb", base + ".webp"), quality=90, method=4)

def offered():
    """every live product row -> (artwork code, category, finishes offered)"""
    src = open(os.path.join(ROOT, "assets", "catalog.js")).read()
    rows = {}
    for line in src.splitlines():
        if line.strip().startswith("//"): continue
        m = re.match(r'\s*\{ code: "([^"]+)", cat: "([\w-]+)"', line)
        fm = re.search(r'finishes: \[([^\]]*)\]', line)
        if not (m and fm): continue
        am = re.search(r'\bart: "([^"]+)"', line)
        key = am.group(1) if am else m.group(1)
        rows.setdefault(key, [m.group(2), set()])[1].update(re.findall(r'"(\w+)"', fm.group(1)))
    return rows

# Resume: a long run that is interrupted picks up where it stopped. The list is
# keyed to this script's own hash, so editing the script starts a fresh run.
import hashlib
DONE = os.path.expanduser("~/.cache/stout-upscale/done-" +
                          hashlib.sha1(open(os.path.abspath(__file__), "rb").read()).hexdigest()[:10] + ".txt")
FORCE = "--force" in sys.argv

def main(only):
    done = set(open(DONE).read().split()) if os.path.exists(DONE) else set()
    sys.path.insert(0, ROOT)
    import tools_deskew, tools_vignette
    for code, (cat, fins) in sorted(offered().items()):
        if only and code not in only and cat not in only: continue
        n = 2048 if cat in ("diverter", "thermostatic") else LONG
        for f in sorted(fins):
            base = f"{code}-{f}"
            if base in done and not FORCE: continue
            cur = git_png(f"assets/products/{base}.png")
            if cur is None: print("  no committed photo:", base); continue
            if (code, f) in KEY_WHITE: cur = key_white(cur, KEY_LEVEL.get(code, 225))
            cur = fill_holes(cur)        # before ALPHA_FROM: the holes are only visible in the original alpha
            if (code, f) in ALPHA_FROM: cur = alpha_from(cur, git_png(f"assets/products/{code}-{ALPHA_FROM[(code, f)]}.png"))
            cur = decontaminate(cur)
            src, how = hires_for(code, f, cur), "drive original"
            if src is not None: src = clean_edges(src)
            if src is None: src, how = upscale4(cur), "esrgan x4"
            master = fit_long(src, n)
            ar0 = cur.width / cur.height      # same framing, so nothing moves on the wall
            if abs(master.width / master.height - ar0) / ar0 > 0.005:
                master = master.resize((master.width, round(master.width / ar0)), Image.LANCZOS)
            if code in tools_vignette.CODES:  # ceiling plates: nozzles back, even light, rebuild corners
                if how == "esrgan x4": master = restore_detail(master, cur, DETAIL_GAIN.get(f, 1.8))
                r = tools_vignette.clean(even_light(master))
                if r: master = r[0]
            master = calibrate(master, f)
            save_set(master, PROD, base)
            line = f"{base:28s} {cur.size} -> {master.size}  [{how}]"
            old = git_png(f"assets/products/face/{base}.png")
            if old is not None:
                if code in FACE_ON:
                    out = tools_deskew.deskew(os.path.join(PROD, base + ".png"))[0]
                else:
                    out = fit_long(upscale4(clean_edges(old)), n)
                out = calibrate(out, f)
                save_set(out, os.path.join(PROD, "face"), base, thumb=False)
                line += f"  face {old.size} -> {out.size}"
            print(line, flush=True)
            with open(DONE, "a") as fh: fh.write(base + "\n")

if __name__ == "__main__":
    main(set(a for a in sys.argv[1:] if not a.startswith("--")))
