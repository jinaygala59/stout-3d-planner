#!/usr/bin/env python3
"""The Dancing jet's spray face, straightened from the factory photographs.

The client sent the real photos of ST-DC in chrome and rose gold (2026-12-03):
a rounded-square head with a BLACK round insert and three black cups with white
tips. The renders tools_decal.py cuts for this SKU are a washed-out chrome and a
tinted black, and it skips rose gold altogether, so the wall showed a face the
product does not have. This cuts the head's front face out of the client's own
photos and squares it up - a homography, nothing repainted.

Matte black has no photograph. It is the chrome photo with only the metal frame
darkened to the powder-coat black; the insert, cups and white tips are the
photo's own pixels.

    python3 tools_dancing_face.py
"""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageChops
from tools_deskew import coeffs

S = 768
SRC = os.path.join("_hires", "dancing")
OUT = os.path.join("assets", "products", "face")
# the head's FRONT FACE corners in each photo: top-left, top-right, bottom-right, bottom-left
QUADS = {
    "chrome":   [(881, 197), (1201, 139), (1183, 850), (864, 916)],
    "roseGold": [(913, 205), (1258, 160), (1229, 932), (897, 1010)],   # the screenshot stops at y 1006; that corner is rounded off anyway
}
RADIUS = 0.13


def cut(fid):
    im = Image.open(os.path.join(SRC, f"ST-DC-{fid}.webp")).convert("RGB")
    c = coeffs([(0, 0), (S, 0), (S, S), (0, S)], QUADS[fid])
    out = im.transform((S, S), Image.PERSPECTIVE, c, Image.BICUBIC).convert("RGBA")
    # The real head has rounded corners; the 3D head it sits on is square. Left
    # transparent, the four corners showed the modelled metal as little triangles
    # of another colour. Each is filled with the frame's own colour from just
    # inside that corner, so the face covers the whole head front.
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).rounded_rectangle([3, 3, S - 4, S - 4], radius=int(S * RADIUS), fill=255)
    m = m.filter(ImageFilter.GaussianBlur(1.2))
    fill = out.copy()
    r, k = int(S * RADIUS), int(S * 0.03)
    for cx, cy in [(0, 0), (1, 0), (1, 1), (0, 1)]:
        # a patch on the frame beside the corner: along the top/bottom edge, clear of the rounding
        px = int(S * 0.20) if cx == 0 else int(S * 0.80) - k
        py = int(S * 0.07) if cy == 0 else int(S * 0.93) - k
        col = out.crop((px, py, px + k, py + k)).resize((1, 1), Image.BOX).getpixel((0, 0))
        x0 = 0 if cx == 0 else S - r - 4; y0 = 0 if cy == 0 else S - r - 4
        fill.paste(Image.new("RGBA", (r + 4, r + 4), col[:3] + (255,)), (x0, y0))
    fill.paste(out, (0, 0), m)
    full = Image.new("L", (S, S), 255)
    fill.putalpha(full)
    return fill


def matte_black(chrome):
    """Darken the metal frame only. The frame is what lies OUTSIDE the black insert."""
    rgb = chrome.convert("RGB")
    # the insert is a disc in the squared-up face; measured on the chrome cut
    dark = Image.new("L", (S, S), 0)
    cx, cy, r = S * 0.505, S * 0.495, S * 0.408
    ImageDraw.Draw(dark).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    dark = dark.filter(ImageFilter.GaussianBlur(1.5))
    frame = rgb.point(lambda v: int(26 + v * 0.11))            # 235 -> ~52, keeps the frame's own shading
    out = Image.composite(rgb, frame, dark).convert("RGBA")
    out.putalpha(chrome.split()[3])
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    faces = {fid: cut(fid) for fid in QUADS}
    faces["matteBlack"] = matte_black(faces["chrome"])
    for fid, im in faces.items():
        base = os.path.join(OUT, f"ST-DC-{fid}")
        im.save(base + ".png"); im.save(base + ".webp", quality=92, method=6)
        print("  ", base)


if __name__ == "__main__":
    main()
