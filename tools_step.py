#!/usr/bin/env python3
"""Turn the factory's STEP assemblies into light web OBJ models (2026-11-30).

Why: every diverter in the planner was a PHOTO laid on the wall - "the diverter
feels like an image, it doesn't feel 3D". The factory's own CAD files are in
~/stout-3d-models/"Stout Product 3D files" (DIVERTOR/, IMP DIV/, ...). This reads
one assembly, keeps only what is visible in front of the wall, meshes it, and
writes an OBJ with one named object per kind of part, so the planner can give
the faceplate its photographed print and the dial and buttons real relief.

  ~/.cache/stout-upscale/.venv/bin/python tools_step.py d5018

Normals come from the CAD surfaces themselves (gmsh.model.getNormal), with each
CAD face keeping its own vertices: curved faces are perfectly smooth, edges
between faces stay sharp, no crease-angle guessing. Units are millimetres in;
the OBJ is written in metres, axes as the planner's models use them:
+x right, +y up, +z out of the wall.
"""
import os, sys
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.expanduser("~/stout-3d-models/Stout Product 3D files")
OUT = os.path.join(ROOT, "assets", "models")

# name -> (source, axis map, classifier). In these assemblies x is the plate's
# width, z its height and +y points into the room; the wall face of the plate's
# back sits at y = 12 mm (the valve body behind it is dropped).
JOBS = {
    # keep_front: the plate's back face (mm). min_front: a part must reach at least
    # this far into the room to be seen (the plate's face is at 27; button caps sit
    # 1 mm inside their holes at 26). drop: parts that pass that test but are
    # covered anyway (the dial's stem and its pins sit behind the dial).
    # AXES ARE A TRUE ROTATION of the CAD, never a mirror: seen from the room
    # (+y), right is -x. The first exports used right = +x, up = +z - a mirror
    # image that hid itself because the panels are nearly symmetric, but put
    # D5018's dial tab at the bottom where STOUT's photo has the pin on top.
    # Turned 180 deg instead: right = +x, up = -z.
    "d5018": dict(src="DIVERTOR/yd-at1-6f_asm.stp", keep_front=12.0, min_front=24.0, axes=(("x", 1), ("z", -1), ("y", 1)),
                  drop=("FX-CS", "S1S01", "AG-F3", "TL-AG")),   # TL-AG: button internals, hidden by the caps
    # the same AXORA family, 4 and 3 outlets (620 / 460 / 380 mm plates)
    "d5019": dict(src="DIVERTOR/yd-at1-4f_asm.stp", keep_front=12.0, min_front=24.0, axes=(("x", 1), ("z", -1), ("y", 1)),
                  drop=("FX-CS", "S1S01", "AG-F3", "TL-AG")),
    "d5020": dict(src="DIVERTOR/yd-at1-3f_asm.stp", keep_front=12.0, min_front=24.0, axes=(("x", 1), ("z", -1), ("y", 1)),
                  drop=("FX-CS", "S1S01", "AG-F3", "TL-AG")),
    # VELTRO (D5021 6 outlets / D5022 4): drawn standing up (130 x 260), mounted
    # landscape - matched against the photo, the dial's pin is at the top when the
    # CAD is turned 90 deg clockwise. Faceplate MB1-*, flush push pads AJ-*, the
    # rest in front of the plate is the dial stack. Plate face at y = 100.
    "d5021": dict(src="IMP DIV/cf1-6_asm.stp", keep_front=86.0, min_front=97.0,
                  axes=(("z", -1), ("x", -1), ("y", 1)), plate=("MB",), button=("AJ",), dial=None, drop=("FX-CS",),
                  face=("SL-TY60",)),
    "d5022": dict(src="IMP DIV/cf1-4_asm.stp", keep_front=86.0, min_front=97.0,
                  axes=(("z", -1), ("x", -1), ("y", 1)), plate=("MB",), button=("AJ",), dial=None, drop=("FX-CS",),
                  face=("SL-TY60",)),
    # TWIN DIAL (D5011 4 outlets = IMP DIV/cf-y4, D5012 6 = df-6): 200 x 160 plate,
    # face at y = 77; two 46 mm knobs 39 mm proud whose thin front discs (BL-SL and
    # an unnamed twin, < 4 mm deep, in front of y = 110) carry the photo's knob face;
    # round push buttons flush with the plate (010108CP). Turned 180 deg like AXORA.
    "d5011": dict(src="IMP DIV/cf-y4_asm.stp", keep_front=62.0, min_front=76.5, axes=(("x", 1), ("z", -1), ("y", 1)),
                  plate=("MB-Y4",), button=("010108",), dial=None, face_geom=(110.0, 4.0), through=True, curv=14, minsize=1.6),
    "d5012": dict(src="IMP DIV/df-6_asm.stp", keep_front=62.0, min_front=76.5, axes=(("x", 1), ("z", -1), ("y", 1)),
                  plate=("MB-6",), button=("010108",), dial=None, face_geom=(110.0, 4.0), through=True, curv=14, minsize=1.6),
    # MANFRA (D5015 3 outlets = IMP DIV/snxa-yd3, D5016 4 = snxa-yd4): a 104 x 260 mm
    # cover plate (SMB-YD3/4, front at z = 91), the push-button cluster on top
    # (XAFK / FSFXT), the single lever hanging below the plate (2511-2). Seen from
    # +z the CAD needs no turning: right = x, up = y, out = z.
    "d5015": dict(src="IMP DIV/snxa-yd3_asm.stp", keep_front=88.0, min_front=89.5, axes=(("x", 1), ("y", 1), ("z", 1)),
                  plate=("SMB",), button=("XAFK", "FSFXT"), dial=None, curv=16),
    "d5016": dict(src="IMP DIV/snxa-yd4_asm.stp", keep_front=88.0, min_front=89.5, axes=(("x", 1), ("y", 1), ("z", 1)),
                  plate=("SMB",), button=("XAFK", "FSFXT"), dial=None, curv=16),
}
AX = {"x": 0, "y": 1, "z": 2}

def classify_rules(job, name, bb=None):
    """per-job prefixes: plate / button; everything else kept is the dial stack"""
    n = (name or "").upper()
    if job.get("face_geom") and bb is not None:
        oa = AX[job["axes"][2][0]]; front, deep = job["face_geom"]
        if bb[3 + oa] > front and bb[3 + oa] - bb[oa] < deep: return "dialface"
    if job.get("face") and n.startswith(job["face"]): return "dialface"   # the dial's front: gets the photo's brushed face
    if n.startswith(job["plate"]): return "plate"
    if n.startswith(job["button"]): return "button"
    return "dial"

def classify(name, bb):
    """plate / dial / button, from the part name and where it sits. In the D-series
    assemblies the visible caps are UNNAMED solids: the one centred on the plate's
    left cell is the thermostat dial, the rest are the push-button caps and rings."""
    n = (name or "").upper()
    x0, y0, z0, x1, y1, z1 = bb
    if n.startswith("MBT"): return "plate"
    if n.startswith("FXT"): return "dial"
    if not n: return "dial" if abs((x0 + x1) / 2) < 40 else "button"
    return "trim"

def export(key):
    import gmsh
    job = JOBS[key]
    gmsh.initialize(); gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.occ.importShapes(os.path.join(SRC, job["src"]))
    gmsh.model.occ.synchronize()
    # drop everything that lives behind the faceplate (the concealed valve body)
    keep, drop = {}, []
    for d, t in gmsh.model.getEntities(3):
        bb = gmsh.model.getBoundingBox(d, t)
        nm = gmsh.model.getEntityName(d, t).split("/")[-1]
        out_ax = AX[job.get("axes", (None, None, ("y", 1)))[2][0]]
        if bb[3 + out_ax] <= job["min_front"] or (job.get("drop") and nm.upper().startswith(job["drop"])):
            drop.append((d, t)); continue
        # `through`: a part that reaches back past the plate is a stem inside a knob
        if job.get("through") and bb[out_ax] < job["keep_front"] - 6 and not nm.upper().startswith(job["plate"]):
            drop.append((d, t)); continue
        keep[t] = classify_rules(job, nm, bb) if "plate" in job else classify(nm, bb)
    gmsh.model.occ.remove(drop, recursive=True)
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", job.get("curv", 10))   # segments per full turn
    gmsh.option.setNumber("Mesh.MeshSizeMax", 20.0)          # flat plate faces stay coarse
    gmsh.option.setNumber("Mesh.MeshSizeMin", job.get("minsize", 0.8))   # coarser floor for fine knurling
    gmsh.option.setNumber("Mesh.Algorithm", 6)
    gmsh.model.mesh.generate(2)

    groups = {}
    for vt, kind in keep.items():
        for _, st in gmsh.model.getBoundary([(3, vt)], oriented=False, recursive=False):
            tags, xyz, par = gmsh.model.mesh.getNodes(2, abs(st), includeBoundary=True, returnParametricCoord=True)
            if len(tags) == 0: continue
            xyz = xyz.reshape(-1, 3)
            nrm = np.array(gmsh.model.getNormal(abs(st), par)).reshape(-1, 3)
            idx = {int(t): i for i, t in enumerate(tags)}
            et, _, en = gmsh.model.mesh.getElements(2, abs(st))
            tris = []
            for typ, conn in zip(et, en):
                if typ != 2: continue
                c = conn.reshape(-1, 3)
                tris.append(np.vectorize(idx.get)(c))
            if not tris: continue
            tris = np.concatenate(tris)
            # wind every triangle to agree with the CAD normal
            fa = np.cross(xyz[tris[:, 1]] - xyz[tris[:, 0]], xyz[tris[:, 2]] - xyz[tris[:, 0]])
            agree = (fa * nrm[tris].mean(1)).sum(1) >= 0
            tris[~agree] = tris[~agree][:, [0, 2, 1]]
            gk = f"dialface@{vt}" if kind == "dialface" else kind
            g = groups.setdefault(gk, [[], [], [], 0])
            g[0].append(xyz); g[1].append(nrm); g[2].append(tris + g[3]); g[3] += len(xyz)
    gmsh.finalize()

    # mm, file axes -> m, (right, up, out of the wall); centred on the kept parts,
    # the plate's back at 0. AXORA files: right = x, up = z, out = y.
    lines = [f"# {key} - from the factory STEP ({job['src']}) by tools_step.py"]
    axes = job.get("axes", (("x", 1), ("z", 1), ("y", 1)))
    allv = np.concatenate([np.concatenate(g[0]) for g in groups.values()])
    def remap(a3, centre=True):
        cols = []
        for k, (ax, sg) in enumerate(axes):
            c = a3[:, AX[ax]] * sg
            if centre and k < 2:
                ref = allv[:, AX[ax]] * sg; c = c - (ref.min() + ref.max()) / 2
            if centre and k == 2: c = c - job["keep_front"] * sg
            cols.append(c)
        return np.stack(cols, 1)
    flip = np.linalg.det(np.array([[sg if AX[ax] == j else 0 for j in range(3)] for ax, sg in axes])) > 0
    vb = 1
    # several dial faces: one object each, named dialface, dialface2, ... in reading
    # order (top to bottom, then left to right) of the mounted panel
    faces = [k for k in groups if k.startswith("dialface@")]
    def fpos(k):
        c = remap(np.concatenate(groups[k][0])).mean(0); return (-round(c[1] / 20), c[0])
    for i, k in enumerate(sorted(faces, key=fpos)):
        groups["dialface" + (str(i + 1) if i else "")] = groups.pop(k)
    order = ["plate", "dial"] + sorted(k for k in groups if k.startswith("dialface")) + ["button", "trim"]
    for kind in order:
        if kind not in groups: continue
        v = np.concatenate(groups[kind][0]); n = np.concatenate(groups[kind][1]); t = np.concatenate(groups[kind][2])
        V = remap(v) / 1000.0
        N = remap(n, centre=False)
        N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
        # a mirroring axis map reverses handedness: flip winding back
        if not flip: t = t[:, [0, 2, 1]]
        lines.append(f"o {kind}")
        lines += [f"v {a:.4f} {b:.4f} {c:.4f}" for a, b, c in V]
        lines += [f"vn {a:.2f} {b:.2f} {c:.2f}" for a, b, c in N]
        lines += [f"f {a+vb}//{a+vb} {b+vb}//{b+vb} {c+vb}//{c+vb}" for a, b, c in t]
        print(f"  {kind:7s} {len(V):7d} verts {len(t):7d} tris")
        vb += len(V)
    out = os.path.join(OUT, f"{key}.obj")
    open(out, "w").write("\n".join(lines) + "\n")
    print(f"{key}: {os.path.getsize(out)/1e6:.2f} MB -> {out}")

# ---------------------------------------------------------------- the face print
# The 3D model carries the plate's shape and metal; what it cannot carry is the
# PRINT - the outlet icons, the red/blue temperature line, "38", the STOUT mark.
# Those are lifted out of the SKU's own straightened face photo (assets/products/
# face/) as a transparent overlay (assets/products/print/), and the planner lays it
# on the plate with the existing decal mechanism. Only clear marks are taken: pixels
# that contrast with the plate (dark on light finishes, light on matt black) or are
# strongly coloured, inside tight zones around each marking - the photo also draws
# the dial and knobs in three-quarter view, and none of that may come across.
# which model each SKU's print is laid out from
PRINTS = {"ST-D5018": "d5018", "ST-D5019": "d5019", "ST-D5020": "d5020",
          "ST-D5021": "d5021", "ST-D5022": "d5022"}
# designs whose photo is already square-on and IS the plate: zones as photo
# fractions (x0, x1, y0, y1). VELTRO: an icon in the middle of each push pad, the
# red/blue line and temperature above the dial, the eco-stop arc to its lower right.
VELTRO = dict(z=[(0.04, 0.33, 0.10, 0.90), (0.67, 0.96, 0.10, 0.90), (0.33, 0.67, 0.10, 0.19),
                 (0.55, 0.67, 0.55, 0.86)],
              knob=(0.488, 0.50, 0.15, 0.31),               # the drawn dial, generously
              cut=[(0.46, 0.53, 0.185, 0.30),                # the dial's pin, under the temperature
                   (0.46, 0.535, 0.70, 1.0)])                # the lever rod below (it is 3D now)
ZONES = {"ST-D5021": VELTRO, "ST-D5022": VELTRO}

def layout(key):
    """plate extent, dial centre and cell seams (metres) from an exported model"""
    V, G, cur = [], [], None
    for l in open(os.path.join(OUT, key + ".obj")):
        if l.startswith("o "): cur = l.split()[1]
        elif l.startswith("v "): V.append([float(x) for x in l.split()[1:4]]); G.append(cur)
    V = np.array(V); G = np.array(G)
    P = V[G == "plate"]; D = V[G == "dial"]; B = V[G == "button"]
    xs = np.sort(B[:, 0]); groups = np.split(xs, np.where(np.diff(xs) > 0.01)[0] + 1)
    bx = [(g.min() + g.max()) / 2 for g in groups if g.max() - g.min() > 0.02]
    dx = (D[:, 0].min() + D[:, 0].max()) / 2
    centres = [dx] + bx
    seams = [(a + b) / 2 for a, b in zip(centres, centres[1:])]
    return P[:, 0].min(), P[:, 0].max(), dx, seams

def prints(code):
    from PIL import Image, ImageFilter
    if code in ZONES: return prints_zoned(code)
    p0, p1, dx, seams = layout(PRINTS[code])
    Wm = p1 - p0
    u = lambda mm: mm / 1000.0 / Wm                 # mm from the plate's left edge -> photo fraction
    first = (seams[0] - p0) * 1000                   # the dial cell's right edge, mm
    dmm = (dx - p0) * 1000
    # measured on D5018's photo and expressed in mm, so they carry across the family:
    # red line ~37-55, the dial's top pin ~dmm-15..dmm-1, "38" + blue line to the seam
    zones = [(u(first), 1.0, 0.08, 0.20),                                  # icon row, outlet cells
             (u(dmm - 33), u(dmm - 15), 0.09, 0.15), (u(dmm - 1), u(first + 12), 0.09, 0.15),   # to past the seam; the seam finder takes the line itself
             (u(15), u(28.5), 0.47, 0.58)]                                 # STOUT mark
    src = os.path.join(ROOT, "assets", "products", "face")
    out = os.path.join(ROOT, "assets", "products", "print"); os.makedirs(out, exist_ok=True)
    for path in sorted(p for p in os.listdir(src) if p.startswith(code + "-") and p.endswith(".png")):
        im = Image.open(os.path.join(src, path)).convert("RGBA"); W, H = im.size
        rgb = np.asarray(im)[..., :3].astype(float); L = rgb @ [.2126, .7152, .0722]
        mx, mn = rgb.max(2), rgb.min(2); sat = (mx - mn) / np.maximum(mx, 1)
        X, Y = np.meshgrid(np.arange(W) / W, np.arange(H) / H)
        zone = np.zeros((H, W), bool)
        for x0, x1, y0, y1 in zones: zone |= (X > x0) & (X < x1) & (Y > y0) & (Y < y1)
        # the plate around each mark, not the plate's average: rose gold and brushed
        # finishes carry a shading gradient that otherwise reads as faint grey boxes
        Li = Image.fromarray(L.clip(0, 255).astype(np.uint8))
        bg = Li.resize((max(1, W // 4), max(1, H // 4))).filter(ImageFilter.MedianFilter(9)).resize((W, H), Image.BILINEAR)
        bgL = np.asarray(bg).astype(float)
        dev = np.abs(L - bgL)
        # the cell seams, found in THIS photo (it is a straightened 3/4 shot, so they
        # do not sit exactly where the CAD puts them): columns dark the whole height
        colm = (dev > 25).mean(0)
        top = (dev[int(0.22 * H): int(0.45 * H)] > 25).mean(0)   # below the marking row, above the drawn dial
        # and the dial cell's own right seam: the strongest line within 3% of where
        # the CAD puts it, whatever its strength
        uc = (seams[0] - p0) / Wm; lo, hi = int((uc - 0.03) * W), int((uc + 0.03) * W)
        extra = [lo + int(np.argmax(top[lo:hi]))] if hi > lo else []
        for c in list(np.where((colm > 0.55) | (top > 0.8))[0]) + extra:
            zone[:, max(0, c - int(0.006 * W)):c + int(0.006 * W) + 1] = False
        ink = np.clip((dev - 40) / 50, 0, 1)
        # colour only for the temperature line: true red or blue, never the plate's
        # own warm hue (rose gold is saturated too and printed as faint boxes)
        r_, g_, b_ = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        red = (r_ > 1.8 * g_) & (r_ > 1.8 * b_) & (r_ > 90)
        blue = (b_ > 1.3 * r_) & (b_ >= 0.9 * g_) & (b_ > 90)          # blue, and the cyan of the rose gold renders
        col = np.clip((sat - 0.45) / 0.2, 0, 1) * (red | blue)
        a = (np.maximum(ink, col) * zone * 255).astype(np.uint8)
        o = Image.fromarray(np.dstack([rgb.astype(np.uint8), a]))
        base = path[:-4]
        o.save(os.path.join(out, base + ".png"), compress_level=6)
        o.save(os.path.join(out, base + ".webp"), quality=92, method=4)
        print("  print", base, f"{(a > 128).mean() * 100:.2f}% ink")

def ink_alpha(rgb, zone, W, H, extra_seams=(), seams=True):
    """the marks inside `zone`: local-contrast ink + true red/blue; long straight
    lines (pad gaps, cell seams) are the 3D model's own and are dropped"""
    from PIL import Image, ImageFilter
    L = rgb @ [.2126, .7152, .0722]
    mx, mn = rgb.max(2), rgb.min(2); sat = (mx - mn) / np.maximum(mx, 1)
    Li = Image.fromarray(L.clip(0, 255).astype(np.uint8))
    bgL = np.asarray(Li.resize((max(1, W // 4), max(1, H // 4))).filter(ImageFilter.MedianFilter(9)).resize((W, H), Image.BILINEAR)).astype(float)
    dev = np.abs(L - bgL)
    zone = zone.copy()
    for c in (list(np.where((dev > 25).mean(0) > 0.35)[0]) if seams else []) + list(extra_seams):
        zone[:, max(0, c - int(0.006 * W)):c + int(0.006 * W) + 1] = False
    for r in (np.where((dev > 25).mean(1) > 0.5)[0] if seams else []):   # horizontal pad gaps (they cross most of the width)
        zone[max(0, r - int(0.008 * H)):r + int(0.008 * H) + 1, :] = False
    ink = np.clip((dev - 26) / 22, 0, 1)        # rose gold's white marks are faint against the pink: keep them at full strength
    r_, g_, b_ = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    red = (r_ > 1.8 * g_) & (r_ > 1.8 * b_) & (r_ > 90)
    blue = (b_ > 1.3 * r_) & (b_ >= 0.9 * g_) & (b_ > 90)          # blue, and the cyan of the rose gold renders
    col = np.clip((sat - 0.45) / 0.2, 0, 1) * (red | blue)
    return (np.maximum(ink, col) * zone * 255).astype(np.uint8)

def prints_zoned(code):
    from PIL import Image
    src = os.path.join(ROOT, "assets", "products")
    out = os.path.join(src, "print"); os.makedirs(out, exist_ok=True)
    for path in sorted(p for p in os.listdir(src) if p.startswith(code + "-") and p.endswith(".png")):
        im = Image.open(os.path.join(src, path)).convert("RGBA")
        # crop to the plate (the cut-out's alpha), so the photo IS the plate
        im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox())
        W, H = im.size; rgb = np.asarray(im)[..., :3].astype(float)
        X, Y = np.meshgrid(np.arange(W) / W, np.arange(H) / H)
        zone = np.zeros((H, W), bool)
        Z = ZONES[code]
        for x0, x1, y0, y1 in Z["z"]: zone |= (X > x0) & (X < x1) & (Y > y0) & (Y < y1)
        if "knob" in Z:
            kx, ky, rx, ry = Z["knob"]; zone &= ((X - kx) / rx) ** 2 + ((Y - ky) / ry) ** 2 > 1
        for x0, x1, y0, y1 in Z.get("cut", []): zone &= ~((X > x0) & (X < x1) & (Y > y0) & (Y < y1))
        a = ink_alpha(rgb, zone, W, H)
        o = Image.fromarray(np.dstack([rgb.astype(np.uint8), a])); base = path[:-4]
        o.save(os.path.join(out, base + ".png"), compress_level=6)
        o.save(os.path.join(out, base + ".webp"), quality=92, method=4)
        print("  print", base, f"{(a > 128).mean() * 100:.2f}% ink")

# the dial's brushed front, cut round out of the square-on photo: centre and radius
# as fractions of the plate-cropped photo's width/height (radius in width units)
DIALFACE = {"ST-D5021": (0.488, 0.50, 0.100), "ST-D5022": (0.488, 0.50, 0.100)}

def dialfaces(code):
    from PIL import Image, ImageDraw, ImageFilter
    cx, cy, r = DIALFACE[code]
    src = os.path.join(ROOT, "assets", "products")
    out = os.path.join(src, "dialface"); os.makedirs(out, exist_ok=True)
    for path in sorted(p for p in os.listdir(src) if p.startswith(code + "-") and p.endswith(".png")):
        im = Image.open(os.path.join(src, path)).convert("RGBA")
        im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox())
        W, H = im.size; R = r * W
        sq = im.crop((int(cx * W - R), int(cy * H - R), int(cx * W + R), int(cy * H + R))).resize((512, 512), Image.LANCZOS)
        m = Image.new("L", (512, 512), 0); ImageDraw.Draw(m).ellipse((6, 6, 506, 506), fill=255)
        sq.putalpha(m.filter(ImageFilter.GaussianBlur(2)))
        base = path[:-4]
        sq.save(os.path.join(out, base + ".png"), compress_level=6)
        sq.save(os.path.join(out, base + ".webp"), quality=92, method=4)
        print("  dialface", base)

TWINS = {"ST-D5011": "d5011", "ST-D5012": "d5012"}

def model_groups(key):
    V, G, cur = [], [], None
    for l in open(os.path.join(OUT, key + ".obj")):
        if l.startswith("o "): cur = l.split()[1]
        elif l.startswith("v "): V.append([float(x) for x in l.split()[1:4]]); G.append(cur)
    return np.array(V), np.array(G)

def knob_faces(code):
    """the black knob faces, found in the SKU's chrome photo (plate-cropped): centre
    and radius as photo fractions. Every finish shares the framing, and on matt black
    the faces would not stand out, so chrome is the reference for all of them."""
    from PIL import Image
    im = Image.open(os.path.join(ROOT, "assets", "products", f"{code}-chrome.png")).convert("RGBA")
    im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox())
    W, H = im.size; L = np.asarray(im.convert("L")).astype(float)
    dark = L < 45
    # connected components by flood labelling on a coarse grid
    from collections import deque
    seen = np.zeros_like(dark); out = []
    for y0 in range(0, H, 4):
        for x0 in range(0, W, 4):
            if not dark[y0, x0] or seen[y0, x0]: continue
            q = deque([(y0, x0)]); seen[y0, x0] = True; pts = []
            while q:
                y, x = q.popleft(); pts.append((y, x))
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < H and 0 <= xx < W and dark[yy, xx] and not seen[yy, xx]:
                        seen[yy, xx] = True; q.append((yy, xx))
            if len(pts) > 0.01 * W * H:
                P = np.array(pts); r = np.sqrt(len(P) / np.pi)
                out.append(((P[:, 1].mean()) / W, (P[:, 0].mean()) / H, r / W, r / H))
    return sorted(out, key=lambda k: (round(k[1] * 5), k[0]))       # reading order, like dialface/dialface2

def twin_assets(code):
    """print + per-knob dial faces for a twin-dial plate, from the photo (which IS the
    plate, square-on: 1.25 against the CAD's 200 x 160)"""
    from PIL import Image, ImageDraw, ImageFilter
    knobs = knob_faces(code)
    names = ["dialface" + (str(i + 1) if i else "") for i in range(len(knobs))]
    src = os.path.join(ROOT, "assets", "products")
    for path in sorted(p for p in os.listdir(src) if p.startswith(code + "-") and p.endswith(".png")):
        im = Image.open(os.path.join(src, path)).convert("RGBA")
        im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox())
        W, H = im.size; rgb = np.asarray(im)[..., :3].astype(float); base = path[:-4]
        X, Y = np.meshgrid(np.arange(W) / W, np.arange(H) / H)
        zone = (X > 0.02) & (X < 0.98) & (Y > 0.02) & (Y < 0.98)
        for k, (name, (u, v, rx, ry)) in enumerate(zip(names, knobs)):
            # the knob with its chrome ring (drawn heavier on its right)
            zone &= ((X - u - 0.05 * rx) / (rx * 1.36)) ** 2 + ((Y - v) / (ry * 1.33)) ** 2 > 1
            # the pointer pin on top of the thermostat knob, below its "38"
            if k == 1:   # only the thermostat (the second knob on both panels) carries the pin
                zone &= ~((np.abs(X - u) < 0.32 * rx) & (Y > v - 1.68 * ry) & (Y < v - ry))   # measured: pin 1.23-1.64 r above centre, "38" from 1.7 up
            R = rx * W * 0.97
            sq = im.crop((int(u * W - R), int(v * H - R), int(u * W + R), int(v * H + R))).resize((512, 512), Image.LANCZOS)
            m = Image.new("L", (512, 512), 0); ImageDraw.Draw(m).ellipse((6, 6, 506, 506), fill=255)
            sq.putalpha(m.filter(ImageFilter.GaussianBlur(2)))
            od = os.path.join(src, name); os.makedirs(od, exist_ok=True)
            sq.save(os.path.join(od, base + ".png"), compress_level=6); sq.save(os.path.join(od, base + ".webp"), quality=92, method=4)
        a = ink_alpha(rgb, zone, W, H, seams=False)      # no seams on these plates
        o = Image.fromarray(np.dstack([rgb.astype(np.uint8), a])); od = os.path.join(src, "print"); os.makedirs(od, exist_ok=True)
        o.save(os.path.join(od, base + ".png"), compress_level=6); o.save(os.path.join(od, base + ".webp"), quality=92, method=4)
        print("  twin", base, f"{(a > 128).mean() * 100:.2f}% ink")

# MANFRA: the photo is the whole fitting to scale (plate + the lever hanging below
# it), 105 x 310 mm. In photo fractions: the plate is the top 84%, the digital display
# is x .224-.771 y .351-.467, the button cluster is centred (.5, .155) with a 25 mm
# (0.24 W) face. The 3D cluster's box is 56 mm, so its decal is cut 28 mm round.
MANFRA = {"ST-D5015": "d5015", "ST-D5016": "d5016"}

def manfra_assets(code):
    from PIL import Image, ImageDraw, ImageFilter
    V, G = model_groups(MANFRA[code])
    P = V[G == "plate"]; top = V[:, 1].max(); bot = V[:, 1].min()
    plate_frac = (top - P[:, 1].min()) / (top - bot)          # 0.84
    src = os.path.join(ROOT, "assets", "products")
    for path in sorted(p for p in os.listdir(src) if p.startswith(code + "-") and p.endswith(".png")):
        im = Image.open(os.path.join(src, path)).convert("RGBA")
        im = im.crop(im.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox())
        W, H = im.size; base = path[:-4]
        # plate print: the display, copied solid
        pl = im.crop((0, 0, W, int(round(H * plate_frac))))
        pw, ph = pl.size
        a = Image.new("L", (pw, ph), 0)
        x0, x1, y0, y1 = 0.224 * pw, 0.771 * pw, 0.351 * H, 0.467 * H
        ImageDraw.Draw(a).rounded_rectangle((x0, y0, x1, y1), radius=0.012 * pw, fill=255)
        pl.putalpha(a.filter(ImageFilter.GaussianBlur(1)))
        od = os.path.join(src, "print"); os.makedirs(od, exist_ok=True)
        pl.save(os.path.join(od, base + ".png"), compress_level=6); pl.save(os.path.join(od, base + ".webp"), quality=92, method=4)
        # the button cluster's face
        cx, cy, R = 0.5 * W, 0.155 * H, 0.2667 * W          # 28 mm box half-width
        sq = im.crop((int(cx - R), int(cy - R), int(cx + R), int(cy + R))).resize((512, 512), Image.LANCZOS)
        m = Image.new("L", (512, 512), 0); rr = 256 * 25 / 28
        ImageDraw.Draw(m).ellipse((256 - rr, 256 - rr, 256 + rr, 256 + rr), fill=255)
        sq.putalpha(m.filter(ImageFilter.GaussianBlur(1.5)))
        od = os.path.join(src, "buttonface"); os.makedirs(od, exist_ok=True)
        sq.save(os.path.join(od, base + ".png"), compress_level=6); sq.save(os.path.join(od, base + ".webp"), quality=92, method=4)
        print("  manfra", base)

if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "print":
        for c in (args[1:] or PRINTS): prints(c)
    elif args and args[0] == "manfra":
        for c in (args[1:] or MANFRA): manfra_assets(c)
    elif args and args[0] == "twin":
        for c in (args[1:] or TWINS): twin_assets(c)
    elif args and args[0] == "dialface":
        for c in (args[1:] or DIALFACE): dialfaces(c)
    else:
        for k in (args or JOBS): export(k)
