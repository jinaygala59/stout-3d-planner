"""Even out the corners of the ceiling-shower photographs.

The overhead plates were shot under one softbox that was not centred, so the
photos go dark toward their corner tips, and on several plates one corner also
carries a grey reflection streak (ST-C1012 Rose Gold: the top-left corner falls
to 22 % of the centre's brightness, grey, while the other three hold ~70 %, pink).
The planner prints the photo flat on the ceiling plate, so those corners showed
as black shadows in the room (reported 2026-11-20: "why do the showers have a
black shadow on the corners").

Only the corner wedges are touched — the part of the plate beyond its own sides
(normalised radius > 1). There each pixel is rebuilt as the colour of the plate's
nearest sides (the median of a band just inside them, measured per corner)
times the photo's own fine detail (the pixel over its local average), so the
brush grain and the corner screw survive while the falloff and the streak do not.
It blends in from r 0.95, so there is no edge. The middle of the photo, including
the softbox's highlight on the brushed metal, is left exactly as shot: flattening
that makes the plate look like plastic.

Each file — the PNG master, the shipped WebP and the card thumbnail — is cleaned
from its own pixels, so every size gets the same result.

    python3 tools_vignette.py              # all ceiling showers, in place
    python3 tools_vignette.py --dry OUTDIR # write before/after previews only
"""
import glob, os, sys
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.join(ROOT, "assets", "products")
CODES = [f"ST-C{n}" for n in range(1001, 1021)] + ["ST-HEX1"]
R_IN, R_FULL = 0.95, 1.08      # the rebuild blends in over this band of radius
QUADS = [(-1, -1), (1, -1), (-1, 1), (1, 1)]


def plate_coords(alpha):
    """normalised x, y per pixel: +-1 at the plate's sides, so radius ~1.41 in a corner"""
    ys, xs = np.nonzero(alpha > 0.5)
    cy, cx = (ys.min() + ys.max()) / 2, (xs.min() + xs.max()) / 2
    hy, hx = max(1, (ys.max() - ys.min()) / 2), max(1, (xs.max() - xs.min()) / 2)
    yy, xx = np.mgrid[: alpha.shape[0], : alpha.shape[1]]
    return (xx - cx) / hx, (yy - cy) / hy


def plate_radius(alpha):
    nx, ny = plate_coords(alpha); return np.sqrt(nx ** 2 + ny ** 2)


def luma(rgb):
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)


def box_blur(x, k):
    """separable box blur by cumulative sums (no scipy here)"""
    for ax in (0, 1):
        c = np.cumsum(np.pad(x, [(k + 1, k) if i == ax else (0, 0) for i in range(2)], mode="edge"), axis=ax)
        x = (np.take(c, range(2 * k + 1, c.shape[ax]), axis=ax) - np.take(c, range(0, c.shape[ax] - 2 * k - 1), axis=ax)) / (2 * k + 1)
    return x


def clean(img):
    """-> (cleaned image, how much the corners moved), or None for a non-plate"""
    im = np.asarray(img.convert("RGBA")).astype(np.float32) / 255
    a = im[..., 3] > 0.5
    if a.sum() < 300: return None
    nx, ny = plate_coords(im[..., 3]); rr = np.sqrt(nx ** 2 + ny ** 2)
    rgb = im[..., :3]; Y = luma(rgb)
    # the photo's fine detail: each pixel over its local average (masked, so the
    # transparent surround does not drag the edge down)
    k = max(2, round(im.shape[1] * 0.012))
    m = a.astype(np.float32)
    local = box_blur(Y * m, k) / np.maximum(box_blur(m, k), 1e-3)
    detail = np.clip(Y / np.maximum(local, 1e-3), 0.35, 1.8)
    # each corner's target colour: the plate just inside its two sides
    refs = {}
    for sx, sy in QUADS:
        q = a & (np.sign(nx) == sx) & (np.sign(ny) == sy) & (rr > 0.82) & (rr < 0.96)
        refs[(sx, sy)] = np.median(rgb[q], axis=0) if q.sum() > 20 else np.median(rgb[a], axis=0)
    wx, wy = smoothstep(-0.2, 0.2, nx), smoothstep(-0.2, 0.2, ny)
    wts = {(-1, -1): (1 - wx) * (1 - wy), (1, -1): wx * (1 - wy), (-1, 1): (1 - wx) * wy, (1, 1): wx * wy}
    ref = sum(wts[q][..., None] * refs[q][None, None, :] for q in QUADS)
    want = ref * detail[..., None]
    w = (smoothstep(R_IN, R_FULL, rr) * a)[..., None]
    out = rgb * (1 - w) + want * w
    moved = float(np.abs(luma(out) - Y)[(rr > 1.1) & a].mean()) if ((rr > 1.1) & a).any() else 0.0
    im[..., :3] = np.clip(out, 0, 1)
    return Image.fromarray((im * 255).round().astype(np.uint8)), moved


def save(img, path):
    if path.endswith(".webp"):
        img.save(path, "WEBP", quality=90, method=6, alpha_quality=100)
    else:
        img.save(path, "PNG", optimize=True)


def main():
    dry = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--dry" else None
    if dry: os.makedirs(dry, exist_ok=True)
    done = 0
    for code in CODES:
        for png in sorted(glob.glob(os.path.join(PROD, f"{code}-*.png"))):
            base = os.path.basename(png)[:-4]
            targets = [png, os.path.join(PROD, base + ".webp"), os.path.join(PROD, "thumb", base + ".webp")]
            report = None
            for t in targets:
                if not os.path.exists(t): continue
                src = Image.open(t); res = clean(src)
                if res is None: continue
                out, moved = res
                if t == targets[0]: report = moved
                if dry:
                    if t == targets[1]:
                        wd = src.width; pair = Image.new("RGBA", (wd * 2 + 10, src.height), (255, 255, 255, 255))
                        pair.alpha_composite(src.convert("RGBA"), (0, 0)); pair.alpha_composite(out, (wd + 10, 0))
                        pair.convert("RGB").save(os.path.join(dry, base + ".jpg"), quality=88)
                else:
                    save(out, t)
            if report is not None:
                done += 1
                print(f"{base:30s} corner change {report * 100:5.1f} % of full brightness")
    print(done, "photos", "previewed" if dry else "cleaned")


if __name__ == "__main__":
    main()
