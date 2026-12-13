# Strike Horizon environment kit - facade modules per architectural style.
#
# Every style is a set of bay modules that tile a facade:
#   win   upper-storey window bay          bal    balcony / oriel variant
#   gwin  ground-storey window bay         door   entrance bay
#   shop  shopfront bay                    shop2  shopfront with awning
#   arch  arcade bay (arabic)              top    parapet / cornice / eaves band
#   corner  corner pier (one storey high, scaled per storey in the game)
# plus a few style extras (fire escape, verandah, portal, grille, ac).
#
# Module frame: X along the facade, centred (-W/2..W/2); Z up from the storey
# floor; +Y out of the wall. The building's base box face is the plane Y = 0;
# the modelled wall surface stands at Y = D, glazing sits just in front of
# Y = 0, so the box face is never seen through a window.
# Each module is built at LOD0 (full detail) and LOD1 (wall, openings, glazing,
# sills and slabs only).
import math
from .core import MB, mat, PROFILES, log

D = 0.22
LOD = 0  # the level being built; LOD1 paints raised windows flat on the wall
FLAT_Z = 0.3  # openings starting higher than this are windows (flat at LOD1)


def _flat(zb):
    return LOD == 1 and zb > FLAT_Z


# ------------------------------------------------------------ materials
def style_mats(s):
    p = PROFILES["profiles"][s]
    tr = tuple(p["trim"])
    M = {
        "glass": mat("glass", color=(0.05, 0.06, 0.07), rough=0.06, metal=0.7),
        "iron": mat("iron", color=(0.07, 0.07, 0.075), rough=0.45, metal=0.7),
        "alu": mat("alu", color=(0.32, 0.33, 0.34), rough=0.35, metal=0.8),
        "concrete": mat("concrete", "concrete", (0.78, 0.77, 0.74), 0.9),
        "wood": mat("wood_dark", "wood", (0.42, 0.28, 0.17), 0.7),
        "dark": mat("recess", color=(0.03, 0.03, 0.035), rough=1.0),
        "flower": mat("flowers", color=(0.75, 0.08, 0.1), rough=0.8),
        "leaf": mat("leaves", color=(0.12, 0.28, 0.08), rough=0.9),
        "trim": mat(s + "_trim", color=tr, rough=0.6),
    }
    wall_tex = {"tropical": "plaster", "adobe": "adobe", "chalet": "planks", "nordic": "boards", "stone": "ashlar",
                "indian": "weathered", "brownstone": "brick", "haussmann": "ashlar", "deco": "ashlar", "arabic": "plaster", "keep": "castle"}[s]
    M["wall"] = mat(s + "_wall", wall_tex, (1, 1, 1), 0.88)
    M["wall"]["sh_tint"] = "wall"
    from .core import tint_by_instancer
    tint_by_instancer(M["wall"])
    # a second wall material: ground storey stone, or dressed stone trim
    second = {"chalet": ("rubble", (0.95, 0.93, 0.9)), "stone": ("ashlar", (1.08, 1.06, 1.02)), "haussmann": ("ashlar", (1.04, 1.02, 0.98)),
              "brownstone": ("ashlar", (0.62, 0.48, 0.38)), "deco": ("ashlar", (0.86, 0.82, 0.76))}.get(s, (None, None))
    M["wall2"] = mat(s + "_dress", second[0], second[1], 0.85) if second[0] else M["wall"]
    acc = {"tropical": (0.16, 0.45, 0.42), "adobe": (0.2, 0.38, 0.52), "chalet": (0.18, 0.38, 0.22), "nordic": (0.55, 0.12, 0.08),
           "stone": (0.1, 0.18, 0.14), "indian": (0.15, 0.3, 0.55), "brownstone": (0.12, 0.1, 0.09), "haussmann": (0.12, 0.2, 0.16),
           "deco": (0.25, 0.2, 0.12), "arabic": (0.36, 0.24, 0.14), "keep": (0.3, 0.2, 0.1)}[s]
    M["accent"] = mat(s + "_accent", "wood" if s in ("chalet", "adobe", "arabic", "stone", "haussmann", "brownstone") else None, acc, 0.6)
    M["accent"]["sh_tint"] = "accent"
    return p, M


# ------------------------------------------------------------ parts
def window(mb, M, xc, zb, w, h, lod, frame=None, bars="cross", ft=0.06, sill=True, sill_mat=None, depth=None, glass_y=0.03):
    """Frame, glazing bars and glass for an opening; the opening itself is cut
    by the caller's panel. Frame/glass stand near Y = 0 inside the reveal."""
    frame = frame or M["trim"]
    x0, x1, z0, z1 = xc - w / 2, xc + w / 2, zb, zb + h
    if _flat(zb):
        gy = (depth if depth is not None else D) + 0.006
        mb.quad((x0, gy, z0), (x1, gy, z0), (x1, gy, z1), (x0, gy, z1), M["glass"])
        if sill:
            sm = sill_mat or M["trim"]
            dd = depth if depth is not None else D
            mb.box(x0 - 0.08, dd, z0 - 0.07, x1 + 0.08, dd + 0.09, z0 + 0.01, sm, skip=("-y", "-x", "+x"))
        return
    fy0, fy1 = glass_y - 0.02, glass_y + 0.07
    mb.quad((x0, glass_y, z0), (x1, glass_y, z0), (x1, glass_y, z1), (x0, glass_y, z1), M["glass"])
    if lod == 0:
        mb.box(x0, fy0, z0, x0 + ft, fy1, z1, frame, skip=("-y",))
        mb.box(x1 - ft, fy0, z0, x1, fy1, z1, frame, skip=("-y",))
        mb.box(x0, fy0, z0, x1, fy1, z0 + ft, frame, skip=("-y",))
        mb.box(x0, fy0, z1 - ft, x1, fy1, z1, frame, skip=("-y",))
    if lod == 0 and bars:
        b = 0.035
        if bars in ("cross", "french", "four", "sash6", "grid"):
            mb.box(xc - b / 2, fy0, z0, xc + b / 2, fy1 - 0.01, z1, frame)
        if bars == "cross":
            zt = z0 + h * 0.68
            mb.box(x0, fy0, zt - b / 2, x1, fy1 - 0.01, zt + b / 2, frame)
        elif bars == "four":
            zt = z0 + h * 0.5
            mb.box(x0, fy0, zt - b / 2, x1, fy1 - 0.01, zt + b / 2, frame)
        elif bars == "french":
            for k in (0.3, 0.55, 0.8):
                zt = z0 + h * k
                mb.box(x0, fy0, zt - b / 3, x1, fy1 - 0.02, zt + b / 3, frame)
        elif bars == "sash":
            zt = z0 + h * 0.5
            mb.box(x0, fy0, zt - 0.03, x1, fy1 + 0.02, zt + 0.03, frame)
        elif bars == "sash6":
            zt = z0 + h * 0.5
            mb.box(x0, fy0, zt - 0.03, x1, fy1 + 0.02, zt + 0.03, frame)
            for k in (1 / 3, 2 / 3):
                xx = x0 + w * k
                mb.box(xx - 0.015, fy0, z0, xx + 0.015, fy1 - 0.02, z1, frame)
            for k in (0.25, 0.75):
                zz = z0 + h * k
                mb.box(x0, fy0, zz - 0.015, x1, fy1 - 0.02, zz + 0.015, frame)
        elif bars == "grid":
            for k in (1 / 3, 2 / 3):
                zz = z0 + h * k
                mb.box(x0, fy0, zz - b / 2, x1, fy1 - 0.01, zz + b / 2, frame)
        elif bars == "slider":
            mb.box(xc - 0.03, fy0, z0, xc + 0.03, fy1 + 0.03, z1, frame)
    if sill:
        sm = sill_mat or M["trim"]
        dd = depth if depth is not None else D
        mb.box(x0 - 0.08, 0.0, z0 - 0.07, x1 + 0.08, dd + 0.09, z0 + 0.01, sm, skip=("-y",))


def surround(mb, m, xc, zb, w, h, width=0.13, out=0.04, top=True):
    x0, x1 = xc - w / 2, xc + w / 2
    mb.box(x0 - width, D, zb, x0, D + out, zb + h + (width if top else 0), m)
    mb.box(x1, D, zb, x1 + width, D + out, zb + h + (width if top else 0), m)
    if top:
        mb.box(x0 - width, D, zb + h, x1 + width, D + out, zb + h + width, m)


def lintel(mb, m, xc, zt, w, hgt=0.22, out=0.06, ext=0.15, key=False):
    mb.box(xc - w / 2 - ext, D, zt, xc + w / 2 + ext, D + out, zt + hgt, m)
    if key:
        mb.box(xc - 0.12, D, zt - 0.05, xc + 0.12, D + out + 0.04, zt + hgt + 0.06, m)


def railing(mb, m, x0, x1, y, z0, hgt, lod, spacing=0.11, bar=0.022, top=0.05, kind="bars"):
    """Balusters between a bottom and a top rail along X at depth y."""
    mb.box(x0, y - 0.03, z0 + hgt - top, x1, y + 0.03, z0 + hgt, m)
    mb.box(x0, y - 0.02, z0, x1, y + 0.02, z0 + 0.05, m)
    if lod > 0:
        return
    n = max(2, int((x1 - x0) / spacing))
    if kind == "boards":
        n = max(2, int((x1 - x0) / 0.16))
        for i in range(n):
            xx = x0 + (i + 0.5) * (x1 - x0) / n
            mb.box(xx - 0.055, y - 0.015, z0 + 0.05, xx + 0.055, y + 0.015, z0 + hgt - top, m)
        return
    for i in range(n + 1):
        xx = x0 + i * (x1 - x0) / n
        mb.box(xx - bar / 2, y - bar / 2, z0 + 0.05, xx + bar / 2, y + bar / 2, z0 + hgt - top, m, skip=("-z", "+z"))
    if kind == "iron":
        # decorative band of short bars under the hand rail
        zb = z0 + hgt - top - 0.16
        mb.box(x0, y - 0.012, zb - 0.012, x1, y + 0.012, zb + 0.012, m)
        for i in range(n):
            xx = x0 + (i + 0.5) * (x1 - x0) / n
            mb.box(xx - 0.008, y - 0.008, zb, xx + 0.008, y + 0.008, zb + 0.14, m, skip=("-z", "+z"))
    if kind == "grid":
        for k in range(1, 4):
            zz = z0 + hgt * k / 4
            mb.box(x0, y - bar / 2, zz - bar / 2, x1, y + bar / 2, zz + bar / 2, m, skip=("-x", "+x"))


def shutters(mb, m, xc, zb, w, h, lod, louvre=True):
    sw = w * 0.5
    for s in (-1, 1):
        xa = xc + s * (w / 2) if s > 0 else xc - w / 2 - sw
        xb = xa + sw
        mb.box(xa, D, zb, xb, D + 0.035, zb + h, m)
        if lod == 0 and louvre:
            n = int(h / 0.09)
            for i in range(1, n):
                zz = zb + i * h / n
                mb.box(xa + 0.05, D + 0.035, zz - 0.012, xb - 0.05, D + 0.05, zz + 0.012, m, skip=("-y", "-x", "+x"))


def flowerbox(mb, M, xc, z, w, lod):
    mb.box(xc - w / 2, D, z - 0.22, xc + w / 2, D + 0.26, z, M["wood"])
    if lod == 0:
        n = max(2, int(w / 0.22))
        for i in range(n):
            xx = xc - w / 2 + (i + 0.5) * w / n
            mb.box(xx - 0.09, D + 0.04, z, xx + 0.09, D + 0.22, z + 0.16 + 0.05 * (i % 2), M["flower"] if i % 3 else M["leaf"])


def wall(mb, M, W, H, holes, m=None, depth=D, z0=0.0):
    cut = [h for h in holes if not _flat(h[2])]
    mb.panel(-W / 2, W / 2, z0, H, depth, cut, m or M["wall"], m or M["wall"], depth=depth - 0.0)


def band(mb, m, W, z, hgt=0.2, out=0.07):
    mb.box(-W / 2, D, z, W / 2, D + out, z + hgt, m)


# ------------------------------------------------------------ style builders
def build_style(s, lod):
    global LOD
    LOD = lod
    MB.AUTO_BACK = D
    try:
        return _build_style(s, lod)
    finally:
        MB.AUTO_BACK = None
        LOD = 0


def _build_style(s, lod):
    p, M = style_mats(s)
    W, H, G = p["colW"], p["floorH"], p["groundH"]
    ww, wh, wb = p["winW"] * W, p["winH"] * H, p["winB"] * H
    top_h = 0.5 if p["roof"] != "flat" else (p.get("parapet", 0.5) + 0.4)
    out = {}
    F = globals()["_" + s]
    F(out, p, M, W, H, G, ww, wh, wb, top_h, lod)
    return out


def _std_upper(M, W, H, ww, wh, wb, lod, bars, frame=None, depth=D, wallm=None):
    mb = MB()
    wall(mb, M, W, H, [(-ww / 2, ww / 2, wb, wb + wh)], wallm, depth)
    window(mb, M, 0, wb, ww, wh, lod, frame, bars, depth=depth)
    return mb


def _corner(M, H, m=None, quoins=None, lod=0):
    """Corner pier at a building corner (the origin). Face A is the plane
    y = 0 facing +Y with the building towards -X; face B is x = 0 facing +X
    with the building towards -Y. The pier covers the 0.4 m corner margin of
    each face and stands out D like the bay modules."""
    mb = MB()
    mb.box(-0.4, -0.4, 0, D, D, H, m or M["wall"], skip=("-x", "-y", "-z", "+z"))
    if quoins and lod == 0:
        z, k = 0.0, 0
        while z < H - 0.05:
            hgt = min(0.32, H - z)
            long = 0.62 if k % 2 == 0 else 0.36
            mb.box(D - long, D, z + 0.015, D + 0.04, D + 0.04, z + hgt - 0.015, quoins)
            mb.box(D, D - long, z + 0.015, D + 0.04, D + 0.04, z + hgt - 0.015, quoins)
            z += hgt
            k += 1
    return mb


def _tropical(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    mb = _std_upper(M, W, H, ww, wh, wb, lod, "french")
    shutters(mb, M["accent"], 0, wb, ww, wh, lod)
    out["win"] = mb
    gw = MB()
    gwh = min(G - 1.4, wh)
    wall(gw, M, W, G, [(-ww / 2, ww / 2, 0.9, 0.9 + gwh)])
    window(gw, M, 0, 0.9, ww, gwh, lod, bars="french")
    shutters(gw, M["accent"], 0, 0.9, ww, gwh, lod)
    out["gwin"] = gw
    dr = MB()
    dw, dh = 1.3, 2.5
    wall(dr, M, W, G, [(-dw / 2, dw / 2, 0.15, 0.15 + dh)])
    dr.box(-dw / 2, 0.02, 0.15, dw / 2, 0.08, 0.15 + dh * 0.78, M["accent"])
    window(dr, M, 0, 0.15 + dh * 0.8, dw, dh * 0.2, lod, bars="cross", sill=False)
    dr.box(-dw / 2 - 0.3, 0, 0, dw / 2 + 0.3, D + 0.5, 0.15, M["concrete"])
    out["door"] = dr
    tp = MB()
    wall(tp, M, W, top_h, [])
    tp.box(-W / 2, D, top_h - 0.18, W / 2, D + 0.08, top_h, M["trim"])
    out["top"] = tp
    out["corner"] = _corner(M, H)
    # verandah bay for the street front: deck, posts, a lean-to roof
    v = MB()
    dep = 2.2
    v.box(-W / 2, D, 0, W / 2, D + dep, 0.18, M["wood"])
    for sx in (-W / 2, W / 2):
        v.box(sx - 0.07, D + dep - 0.2, 0.18, sx + 0.07, D + dep - 0.06, G - 0.35, M["trim"])
    v.box(-W / 2, D + dep - 0.22, G - 0.5, W / 2, D + dep - 0.04, G - 0.35, M["trim"])
    roof = M["accent"]
    v.quad((-W / 2, D, G + 0.2), (W / 2, D, G + 0.2), (W / 2, D + dep + 0.35, G - 0.32), (-W / 2, D + dep + 0.35, G - 0.32), roof)
    v.quad((W / 2, D, G + 0.17), (-W / 2, D, G + 0.17), (-W / 2, D + dep + 0.35, G - 0.35), (W / 2, D + dep + 0.35, G - 0.35), M["trim"])
    railing(v, M["trim"], -W / 2 + 0.07, W / 2 - 0.07, D + dep - 0.13, 0.18, 0.9, lod, spacing=0.14, bar=0.04)
    out["verandah"] = v


def _adobe(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    dd = 0.35
    for name, hh, zb, hgt in (("win", H, wb, wh), ("gwin", G, 0.95, min(wh, G - 1.6))):
        mb = MB()
        wall(mb, M, W, hh, [(-ww / 2, ww / 2, zb, zb + hgt)], depth=dd)
        window(mb, M, 0, zb, ww, hgt, lod, M["accent"], "four", sill=False)
        mb.box(-ww / 2 - 0.3, dd - 0.05, zb + hgt, ww / 2 + 0.3, dd + 0.08, zb + hgt + 0.2, M["wood"])
        mb.box(-ww / 2 - 0.05, dd - 0.02, zb - 0.06, ww / 2 + 0.05, dd + 0.05, zb, M["wall"])
        out[name] = mb
    dr = MB()
    dw, dh = 1.15, 2.25
    wall(dr, M, W, G, [(-dw / 2, dw / 2, 0.0, dh)], depth=dd)
    dr.box(-dw / 2, 0.02, 0.0, dw / 2, 0.09, dh, M["accent"])
    if lod == 0:
        for k in range(1, 5):
            xx = -dw / 2 + k * dw / 5
            dr.box(xx - 0.01, 0.09, 0.05, xx + 0.01, 0.1, dh - 0.05, M["wood"])
    dr.box(-dw / 2 - 0.35, dd - 0.05, dh, dw / 2 + 0.35, dd + 0.1, dh + 0.22, M["wood"])
    out["door"] = dr
    tp = MB()
    wall(tp, M, W, top_h, [], depth=dd)
    tp.box(-W / 2, dd - 0.1, top_h - 0.08, W / 2, dd + 0.04, top_h + 0.04, M["wall"])
    # vigas: roof beam ends through the wall below the parapet
    n = max(2, int(W / 0.9))
    for i in range(n):
        xx = -W / 2 + (i + 0.5) * W / n
        if lod == 0:
            tp.cyl(xx, dd + 0.25, 0.08, 0.32, 0.11, M["wood"], n=6)
            tp.cyl(xx, dd + 0.25, 0.08, 0.32, 0.11, M["wood"], n=6)
        tp.box(xx - 0.1, dd, 0.1, xx + 0.1, dd + 0.55, 0.3, M["wood"])
    out["top"] = tp
    out["corner"] = _corner(M, H)
    # portal: a timber porch along the street
    v = MB()
    dep = 2.4
    for sx in (-W / 2 + 0.12, W / 2 - 0.12):
        v.box(sx - 0.11, dd + dep - 0.3, 0, sx + 0.11, dd + dep - 0.08, G - 0.45, M["wood"])
        v.box(sx - 0.35, dd + dep - 0.3, G - 0.62, sx + 0.35, dd + dep - 0.08, G - 0.45, M["wood"])
    v.box(-W / 2, dd + dep - 0.32, G - 0.45, W / 2, dd + dep - 0.06, G - 0.2, M["wood"])
    v.box(-W / 2, dd, G - 0.2, W / 2, dd + dep + 0.1, G, M["wall"])
    out["portal"] = v


def _chalet(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    for name, bal in (("win", False), ("bal", True)):
        mb = _std_upper(M, W, H, ww, wh, wb, lod, "four")
        shutters(mb, M["accent"], 0, wb, ww, wh, lod, louvre=False)
        if not bal:
            flowerbox(mb, M, 0, wb - 0.08, ww + 0.1, lod)
        else:
            dep = 1.3
            mb.box(-W / 2, D, -0.05, W / 2, D + dep, 0.12, M["wood"])
            railing(mb, M["wood"], -W / 2, W / 2, D + dep - 0.03, 0.12, 1.0, lod, kind="boards")
            flowerbox(mb, M, 0, 1.36, W - 0.2, lod) if lod == 0 else None
            if lod == 0:
                for sx in (-W / 2 + 0.3, W / 2 - 0.3):
                    mb.box(sx - 0.07, D, -0.65, sx + 0.07, D + 1.0, -0.05, M["wood"])
        out[name] = mb
    gw = MB()
    gwh = min(G - 1.3, wh)
    wall(gw, M, W, G, [(-ww / 2, ww / 2, 0.85, 0.85 + gwh)], M["wall2"])
    window(gw, M, 0, 0.85, ww, gwh, lod, bars="four")
    shutters(gw, M["accent"], 0, 0.85, ww, gwh, lod, louvre=False)
    out["gwin"] = gw
    dr = MB()
    dw, dh = 1.1, 2.2
    wall(dr, M, W, G, [(-dw / 2, dw / 2, 0, dh)], M["wall2"])
    dr.box(-dw / 2, 0.02, 0, dw / 2, 0.09, dh, M["accent"])
    dr.box(-dw / 2 - 0.2, D, dh, dw / 2 + 0.2, D + 0.12, dh + 0.25, M["wood"])
    out["door"] = dr
    tp = MB()
    wall(tp, M, W, top_h, [])
    if lod == 0:
        tp.box(-0.09, D, 0.05, 0.09, D + 1.5, 0.3, M["wood"])
    out["top"] = tp
    out["corner"] = _corner(M, H, M["wood"])


def _nordic(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    for name, hh, zb, hgt in (("win", H, wb, wh), ("gwin", G, 0.9, min(wh, G - 1.3))):
        mb = MB()
        wall(mb, M, W, hh, [(-ww / 2, ww / 2, zb, zb + hgt)])
        window(mb, M, 0, zb, ww, hgt, lod, bars="four", ft=0.08)
        surround(mb, M["trim"], 0, zb, ww, hgt, width=0.13, out=0.035)
        mb.box(-ww / 2 - 0.2, D, zb + hgt + 0.13, ww / 2 + 0.2, D + 0.09, zb + hgt + 0.2, M["trim"])
        out[name] = mb
    dr = MB()
    dw, dh = 1.0, 2.2
    wall(dr, M, W, G, [(-dw / 2, dw / 2, 0.25, 0.25 + dh)])
    dr.box(-dw / 2, 0.02, 0.25, dw / 2, 0.09, 0.25 + dh, M["accent"])
    surround(dr, M["trim"], 0, 0.25, dw, dh, 0.13, 0.035)
    dr.box(-0.9, D, 0, 0.9, D + 1.0, 0.25, M["wood"])
    # small canopy over the door
    dr.quad((-0.9, D, dh + 0.75), (0.9, D, dh + 0.75), (0.9, D + 0.9, dh + 0.5), (-0.9, D + 0.9, dh + 0.5), M["iron"])
    dr.quad((0.9, D, dh + 0.72), (-0.9, D, dh + 0.72), (-0.9, D + 0.9, dh + 0.47), (0.9, D + 0.9, dh + 0.47), M["trim"])
    out["door"] = dr
    tp = MB()
    wall(tp, M, W, top_h, [])
    tp.box(-W / 2, D, 0.05, W / 2, D + 0.03, top_h, M["trim"])
    out["top"] = tp
    cr = _corner(M, H)
    cr.box(D - 0.2, D, 0, D + 0.03, D + 0.03, H, M["trim"])
    cr.box(D, D - 0.2, 0, D + 0.03, D + 0.03, H, M["trim"])
    out["corner"] = cr


def _stone(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    for name, hh, zb, hgt in (("win", H, wb, wh), ("gwin", G, 0.8, min(wh, G - 1.2))):
        mb = MB()
        wall(mb, M, W, hh, [(-ww / 2, ww / 2, zb, zb + hgt)])
        window(mb, M, 0, zb, ww, hgt, lod, bars="sash6", sill_mat=M["wall2"])
        surround(mb, M["wall2"], 0, zb, ww, hgt, width=0.16, out=0.05, top=False)
        lintel(mb, M["wall2"], 0, zb + hgt, ww, 0.28, 0.06, 0.16)
        out[name] = mb
    dr = MB()
    dw, dh = 1.05, 2.3
    wall(dr, M, W, G, [(-dw / 2, dw / 2, 0.2, 0.2 + dh)])
    dr.box(-dw / 2, 0.02, 0.2, dw / 2, 0.09, 0.2 + dh * 0.82, M["accent"])
    window(dr, M, 0, 0.2 + dh * 0.84, dw, dh * 0.16, lod, bars="cross", sill=False)
    surround(dr, M["wall2"], 0, 0.2, dw, dh, 0.18, 0.06)
    dr.box(-dw / 2 - 0.35, D, 0.2 + dh + 0.18, dw / 2 + 0.35, D + 0.32, 0.2 + dh + 0.36, M["wall2"])
    dr.box(-0.8, 0, 0, 0.8, D + 0.45, 0.2, M["wall2"])
    out["door"] = dr
    tp = MB()
    wall(tp, M, W, top_h, [])
    tp.box(-W / 2, D, 0.15, W / 2, D + 0.12, top_h, M["wall2"])
    tp.box(-W / 2, D + 0.12, top_h - 0.12, W / 2, D + 0.3, top_h, M["iron"])
    out["top"] = tp
    out["corner"] = _corner(M, H, quoins=M["wall2"], lod=lod)


def _indian(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    def chajja(mb, w, z, dep=0.6):
        mb.box(-w / 2, D, z, w / 2, D + dep, z + 0.08, M["concrete"])
        if lod == 0:
            for sx in (-w / 2, w / 2 - 0.08):
                mb.box(sx, D, z - 0.35, sx + 0.08, D + dep, z, M["concrete"])

    base = lambda: _std_upper(M, W, H, ww, wh, wb, lod, "slider", frame=M["alu"])
    mb = base()
    chajja(mb, ww + 0.6, wb + wh + 0.12)
    out["win"] = mb
    g = base()
    chajja(g, ww + 0.6, wb + wh + 0.12)
    # mild-steel window grille cage
    gy = D + 0.22
    g.box(-ww / 2 - 0.05, D, wb - 0.05, ww / 2 + 0.05, gy, wb, M["iron"])
    railing(g, M["iron"], -ww / 2, ww / 2, gy, wb, wh, lod, spacing=0.17, bar=0.02, top=0.03, kind="grid")
    out["grille"] = g
    a = base()
    chajja(a, ww + 0.6, wb + wh + 0.12)
    a.box(-0.42, D, wb - 0.72, 0.42, D + 0.32, wb - 0.14, mat("ac_unit", color=(0.86, 0.86, 0.84), rough=0.5))
    if lod == 0:
        a.cyl(0.12, D + 0.322, wb - 0.43, wb - 0.43, 0.2, M["dark"], n=12, caps=False)
        a.quad((-0.08, D + 0.323, wb - 0.62), (0.32, D + 0.323, wb - 0.62), (0.32, D + 0.323, wb - 0.24), (-0.08, D + 0.323, wb - 0.24), M["dark"])
    out["ac"] = a
    # balcony: slab, solid parapet with a rail, french door, slab above
    b = MB()
    dw, dh = 1.3, 2.25
    wall(b, M, W, H, [(-dw / 2, dw / 2, 0.12, 0.12 + dh)])
    window(b, M, 0, 0.12, dw, dh, lod, M["alu"], "slider", sill=False)
    dep = 1.15
    b.box(-W / 2, D, -0.02, W / 2, D + dep, 0.14, M["concrete"])
    b.box(-W / 2, D + dep - 0.12, 0.14, W / 2, D + dep, 0.95, M["wall"])
    railing(b, M["iron"], -W / 2, W / 2, D + dep - 0.06, 0.95, 0.3, lod, spacing=0.15, bar=0.02, top=0.03)
    b.box(-W / 2, D, H - 0.14, W / 2, D + dep, H - 0.04, M["concrete"])
    out["bal"] = b
    # enclosed balcony cage, the commonest retrofit
    c = MB()
    wall(c, M, W, H, [(-dw / 2, dw / 2, 0.12, 0.12 + dh)])
    window(c, M, 0, 0.12, dw, dh, lod, M["alu"], "slider", sill=False)
    c.box(-W / 2, D, -0.02, W / 2, D + dep, 0.14, M["concrete"])
    c.box(-W / 2, D + dep - 0.12, 0.14, W / 2, D + dep, 0.9, M["wall"])
    railing(c, M["iron"], -W / 2, W / 2, D + dep - 0.06, 0.9, H - 1.0, lod, spacing=0.18, bar=0.018, top=0.03, kind="grid")
    c.box(-W / 2, D, H - 0.14, W / 2, D + dep, H - 0.04, M["concrete"])
    out["cage"] = c
    # ground: shops with fascia signboards and rolling shutters
    for name, awning in (("shop", False), ("shop2", True)):
        s = MB()
        x0, x1 = -W / 2 + 0.15, W / 2 - 0.15
        wall(s, M, W, G, [(x0, x1, 0.0, G - 1.05)])
        sz = G - 1.05
        s.box(x0, 0.0, 0.0, x1, 0.06, 0.4, M["concrete"])
        s.quad((x0, 0.03, 0.4), (x1, 0.03, 0.4), (x1, 0.03, sz * 0.62), (x0, 0.03, sz * 0.62), M["glass"])
        # rolling shutter half up, its box at the head
        shutter = mat("shutter_metal", "seam", (0.55, 0.56, 0.57), 0.5, 0.5, tile=0.4)
        s.box(x0, 0.02, sz * 0.62, x1, 0.08, sz, shutter)
        s.box(x0 - 0.05, 0.0, sz - 0.05, x1 + 0.05, 0.28, sz + 0.12, M["alu"])
        sign = mat("indian_sign", color=(0.85, 0.75, 0.2), rough=0.5)
        sign["sh_tint"] = "accent"
        s.box(-W / 2, D, G - 1.0, W / 2, D + 0.16, G - 0.12, sign)
        if awning:
            s.quad((-W / 2, D + 0.16, G - 1.08), (W / 2, D + 0.16, G - 1.08), (W / 2, D + 1.4, G - 1.55), (-W / 2, D + 1.4, G - 1.55), M["accent"])
            s.quad((W / 2, D + 0.16, G - 1.11), (-W / 2, D + 0.16, G - 1.11), (-W / 2, D + 1.4, G - 1.58), (W / 2, D + 1.4, G - 1.58), M["alu"])
            if lod == 0:
                s.box(W / 2 - 0.1, D + 0.16, G - 0.4, W / 2 - 0.02, D + 0.9, G + 0.6, sign)
        out[name] = s
    dr = MB()
    dw2 = min(W - 0.5, 2.2)
    wall(dr, M, W, G, [(-dw2 / 2, dw2 / 2, 0.0, 2.6)])
    window(dr, M, 0, 0.0, dw2, 2.6, lod, M["alu"], "cross", sill=False)
    dr.box(-dw2 / 2 - 0.5, D, 2.75, dw2 / 2 + 0.5, D + 1.6, 2.9, M["concrete"])
    out["door"] = dr
    out["gwin"] = _std_upper(M, W, G, ww, min(wh, G - 1.4), 0.9, lod, "slider", frame=M["alu"])
    tp = MB()
    wall(tp, M, W, top_h, [])
    tp.box(-W / 2, D - 0.05, top_h - 0.1, W / 2, D + 0.08, top_h + 0.02, M["concrete"])
    tp.box(-W / 2, D, -0.02, W / 2, D + 0.05, 0.12, M["concrete"])
    out["top"] = tp
    out["corner"] = _corner(M, H)


def _brownstone(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    for name, hh, zb, hgt in (("win", H, wb, wh), ("gwin", G, 0.95, min(wh, G - 1.4))):
        mb = MB()
        wall(mb, M, W, hh, [(-ww / 2, ww / 2, zb, zb + hgt)])
        window(mb, M, 0, zb, ww, hgt, lod, mat("sash_dark", color=(0.1, 0.09, 0.08), rough=0.5), "sash", sill_mat=M["wall2"])
        lintel(mb, M["wall2"], 0, zb + hgt, ww, 0.3, 0.07, 0.14, key=lod == 0)
        out[name] = mb
    dr = MB()
    dw, dh, z0 = 1.3, 2.45, 0.95
    wall(dr, M, W, G, [(-dw / 2, dw / 2, z0, z0 + dh)])
    dr.box(-dw / 2, 0.02, z0, dw / 2, 0.09, z0 + dh * 0.8, M["accent"])
    window(dr, M, 0, z0 + dh * 0.82, dw, dh * 0.18, lod, bars="cross", sill=False)
    surround(dr, M["wall2"], 0, z0, dw, dh, 0.2, 0.07)
    dr.box(-dw / 2 - 0.4, D, z0 + dh + 0.2, dw / 2 + 0.4, D + 0.38, z0 + dh + 0.42, M["wall2"])
    # stoop: steps up to the parlour floor with stone cheeks and an iron rail
    n = 5
    for i in range(n):
        zz = (i + 1) * z0 / n
        dr.box(-0.75, D, zz - z0 / n, 0.75, D + 2.0 - i * 0.36, zz, M["wall2"])
    for sx in (-0.86, 0.86):
        dr.box(sx - 0.12, D, 0, sx + 0.12, D + 2.0, 0.45, M["wall2"])
        if lod == 0:
            dr.box(sx - 0.02, D + 0.1, 0.45, sx + 0.02, D + 1.9, 0.5, M["iron"])
            for k in range(6):
                yy = D + 0.15 + k * 0.33
                dr.box(sx - 0.012, yy - 0.012, 0.45, sx + 0.012, yy + 0.012, z0 + 0.9 - (yy - D) * 0.42, M["iron"])
    out["door"] = dr
    tp = MB()
    wall(tp, M, W, top_h, [])
    tp.box(-W / 2, D, 0.0, W / 2, D + 0.08, 0.38, M["wall2"])
    tp.box(-W / 2, D, 0.55, W / 2, D + 0.55, top_h, mat("cornice_metal", color=(0.2, 0.19, 0.18), rough=0.5, metal=0.4))
    if lod == 0:
        for k in range(4):
            xx = -W / 2 + (k + 0.5) * W / 4
            tp.box(xx - 0.07, D, 0.38, xx + 0.07, D + 0.45, 0.55, M["wall2"])
    out["top"] = tp
    out["corner"] = _corner(M, H)
    # fire escape bay: platform, railing, a stair down to the next one, drop ladder
    for name, stair in (("fire", True), ("fire_b", False)):
        f = MB()
        dep = 1.05
        iron = M["iron"]
        f.box(-W / 2, D, -0.04, W / 2, D + dep, 0.02, iron)
        railing(f, iron, -W / 2, W / 2, D + dep, 0.02, 1.0, lod, spacing=0.14, bar=0.02, top=0.03)
        if stair and lod == 0:
            # a sloping stringer pair from this platform down to the one below
            run = W * 0.85
            steps = 9
            for i in range(steps):
                t = i / steps
                xx = -run / 2 + t * run
                zz = -t * H
                f.box(xx, D + 0.2, zz - 0.03, xx + run / steps + 0.02, D + 0.75, zz, iron)
        out[name] = f


def _haussmann(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    for name, bal in (("win", False), ("bal", True)):
        mb = MB()
        wall(mb, M, W, H, [(-ww / 2, ww / 2, wb, wb + wh)])
        window(mb, M, 0, wb, ww, wh, lod, bars="french", sill=False)
        surround(mb, M["wall2"], 0, wb, ww, wh, 0.14, 0.04)
        # moulded hood over the window
        mb.box(-ww / 2 - 0.25, D, wb + wh + 0.2, ww / 2 + 0.25, D + 0.16, wb + wh + 0.32, M["wall2"])
        band(mb, M["wall2"], W, 0.0, 0.16, 0.06)
        if bal:
            dep = 0.95
            mb.box(-W / 2, D, -0.05, W / 2, D + dep, 0.16, M["wall2"])
            if lod == 0:
                for sx in (-W / 4, W / 4):
                    mb.box(sx - 0.1, D, -0.5, sx + 0.1, D + dep - 0.1, -0.05, M["wall2"])
            railing(mb, M["iron"], -W / 2, W / 2, D + dep - 0.05, 0.16, 1.0, lod, spacing=0.19, kind="iron")
        else:
            railing(mb, M["iron"], -ww / 2 - 0.05, ww / 2 + 0.05, D + 0.09, wb, 0.95, lod, spacing=0.19, kind="iron")
        out[name] = mb
    rustic = M["wall2"]
    for name, awning in (("shop", False), ("shop2", True)):
        s = MB()
        x0, x1 = -W / 2 + 0.32, W / 2 - 0.32
        sz = G - 1.2
        wall(s, M, W, G, [(x0, x1, 0.0, sz)], rustic)
        if lod == 0:
            for k in range(1, int(G / 0.42)):
                zz = k * 0.42
                for sx in (-W / 2, x1):
                    s.box(sx, D - 0.02, zz - 0.02, sx + 0.32, D + 0.005, zz + 0.02, M["dark"])
        s.box(x0, 0.0, 0.0, x1, 0.08, 0.45, M["accent"])
        s.quad((x0, 0.04, 0.45), (x1, 0.04, 0.45), (x1, 0.04, sz - 0.1), (x0, 0.04, sz - 0.1), M["glass"])
        s.box(x0, 0.0, sz - 0.12, x1, 0.12, sz, M["accent"])
        if lod == 0:
            s.box(-0.03, 0.0, 0.45, 0.03, 0.1, sz - 0.1, M["accent"])
        s.box(-W / 2 + 0.2, D, sz + 0.05, W / 2 - 0.2, D + 0.18, sz + 0.8, M["accent"])
        if awning:
            canvas = mat("awning_canvas", color=(0.6, 0.12, 0.1), rough=0.9)
            canvas["sh_tint"] = "accent"
            s.quad((x0, D + 0.18, sz + 0.0), (x1, D + 0.18, sz + 0.0), (x1, D + 1.5, sz - 0.65), (x0, D + 1.5, sz - 0.65), canvas)
            s.quad((x1, D + 0.18, sz - 0.03), (x0, D + 0.18, sz - 0.03), (x0, D + 1.5, sz - 0.68), (x1, D + 1.5, sz - 0.68), canvas)
            s.box(x0, D + 1.45, sz - 0.9, x1, D + 1.52, sz - 0.65, canvas)
        out[name] = s
    dr = MB()
    dw, dh = 2.0, 3.6
    wall(dr, M, W, G, [(-dw / 2, dw / 2, 0, dh)], rustic)
    dr.box(-dw / 2, 0.02, 0, dw / 2, 0.1, dh, M["accent"])
    if lod == 0:
        dr.box(-0.02, 0.1, 0, 0.02, 0.12, dh, M["dark"])
        for zz in (0.9, 2.0, 3.0):
            dr.box(-dw / 2 + 0.1, 0.1, zz, dw / 2 - 0.1, 0.13, zz + 0.06, M["wood"])
    surround(dr, M["wall2"], 0, 0, dw, dh, 0.22, 0.05)
    out["door"] = dr
    out["gwin"] = out["shop"]
    tp = MB()
    wall(tp, M, W, top_h, [])
    tp.box(-W / 2, D, 0.0, W / 2, D + 0.6, 0.32, M["wall2"])
    tp.box(-W / 2, D, 0.32, W / 2, D + 0.4, top_h, M["wall2"])
    if lod == 0:
        n = int(W / 0.22)
        for k in range(n):
            xx = -W / 2 + (k + 0.5) * W / n
            tp.box(xx - 0.05, D + 0.4, -0.12, xx + 0.05, D + 0.5, 0.0, M["wall2"])
    out["top"] = tp
    out["corner"] = _corner(M, H)


def _deco(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    mb = MB()
    wall(mb, M, W, H, [(-ww / 2, ww / 2, wb, wb + wh)])
    window(mb, M, 0, wb, ww, wh, lod, M["trim"], "grid", sill=False)
    # dark spandrel panel under the window and full-height piers at the bay edges
    sp = mat("deco_spandrel", color=(0.18, 0.16, 0.13), rough=0.4, metal=0.5)
    mb.box(-ww / 2, D - 0.08, 0.0, ww / 2, D - 0.02, wb, sp)
    if lod == 0:
        for k in range(3):
            xx = -ww / 2 + (k + 0.5) * ww / 3
            mb.box(xx - 0.12, D - 0.02, wb * 0.25, xx + 0.12, D + 0.01, wb * 0.75, M["wall2"])
    for sx in (-W / 2, W / 2 - 0.36):
        mb.box(sx, D, 0, sx + 0.36, D + 0.3, H, M["wall2"])
    out["win"] = mb
    s = MB()
    x0, x1 = -W / 2 + 0.36, W / 2 - 0.36
    wall(s, M, W, G, [(x0, x1, 0.0, G - 0.8)], M["wall2"])
    s.box(x0, 0.0, 0.0, x1, 0.1, 0.5, M["wall2"])
    window(s, M, 0, 0.5, x1 - x0, G - 1.3, lod, M["trim"], "grid", sill=False)
    for sx in (-W / 2, W / 2 - 0.36):
        s.box(sx, D, 0, sx + 0.36, D + 0.3, G, M["wall2"])
    out["shop"] = s
    out["shop2"] = s
    dr = MB()
    wall(dr, M, W, G, [(x0, x1, 0.0, G - 0.8)], M["wall2"])
    window(dr, M, 0, 0.0, x1 - x0, G - 0.8, lod, M["trim"], "cross", sill=False)
    dr.box(-W / 2 - 0.5, D, G - 0.75, W / 2 + 0.5, D + 2.2, G - 0.5, sp)
    out["door"] = dr
    out["gwin"] = s
    tp = MB()
    wall(tp, M, W, top_h, [])
    for sx in (-W / 2, W / 2 - 0.36):
        tp.box(sx, D, 0, sx + 0.36, D + 0.3, top_h + 0.6, M["wall2"])
        if lod == 0:
            tp.box(sx + 0.06, D, top_h + 0.6, sx + 0.3, D + 0.22, top_h + 1.1, M["wall2"])
    tp.box(-W / 2, D, top_h - 0.25, W / 2, D + 0.1, top_h, M["wall2"])
    out["top"] = tp
    out["corner"] = _corner(M, H, M["wall2"])


def _arabic(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    seg = 10 if lod == 0 else 5
    for name, hh, zb, hgt in (("win", H, wb, wh), ("gwin", G, 1.0, min(wh, G - 1.6))):
        mb = MB()
        spring = zb + hgt - ww / 2
        pts = mb.arch_panel(-W / 2, W / 2, 0, hh, D + 0.08, -ww / 2, ww / 2, zb, spring, M["wall"], depth=0.3, seg=seg)
        # glass and a timber frame following the arch
        poly = [(-ww / 2, 0.03, zb), (ww / 2, 0.03, zb)] + [(x, 0.03, z) for x, z in reversed(pts)]
        mb.face(poly, M["glass"])
        mb.box(-ww / 2, 0.01, zb, -ww / 2 + 0.07, 0.1, spring, M["accent"])
        mb.box(ww / 2 - 0.07, 0.01, zb, ww / 2, 0.1, spring, M["accent"])
        mb.box(-ww / 2, 0.01, zb, ww / 2, 0.1, zb + 0.07, M["accent"])
        if lod == 0:
            mb.box(-0.025, 0.01, zb, 0.025, 0.09, spring + ww / 2, M["accent"])
            mb.box(-ww / 2, 0.01, spring - 0.03, ww / 2, 0.09, spring + 0.03, M["accent"])
        mb.box(-ww / 2 - 0.1, 0, zb - 0.08, ww / 2 + 0.1, D + 0.18, zb, M["trim"])
        out[name] = mb
    # mashrabiya oriel: a projecting timber screen box on corbels
    b = MB()
    spring = wb + wh - ww / 2
    pts = b.arch_panel(-W / 2, W / 2, 0, H, D + 0.08, -ww / 2, ww / 2, wb, spring, M["wall"], depth=0.3, seg=seg)
    b.face([(-ww / 2, 0.03, wb), (ww / 2, 0.03, wb)] + [(x, 0.03, z) for x, z in reversed(pts)], M["glass"])
    ow, oh, od, oz = min(W - 0.5, 2.0), H * 0.82, 0.7, wb - 0.35
    wd = M["accent"]
    b.box(-ow / 2, D, oz - 0.12, ow / 2, D + od, oz, wd)
    b.box(-ow / 2 - 0.05, D, oz + oh, ow / 2 + 0.05, D + od + 0.08, oz + oh + 0.16, wd)
    for sx in (-ow / 2, ow / 2 - 0.08):
        b.box(sx, D, oz, sx + 0.08, D + od, oz + oh, wd)
    b.box(-ow / 2, D + od - 0.08, oz, ow / 2, D + od, oz + 0.35, wd)
    lat_z0, lat_z1 = oz + 0.35, oz + oh
    yy = D + od - 0.04
    if lod == 0:
        n = int(ow / 0.1)
        for i in range(n + 1):
            xx = -ow / 2 + i * ow / n
            b.box(xx - 0.012, yy - 0.012, lat_z0, xx + 0.012, yy + 0.012, lat_z1, wd)
        m = int((lat_z1 - lat_z0) / 0.1)
        for j in range(m + 1):
            zz = lat_z0 + j * (lat_z1 - lat_z0) / m
            b.box(-ow / 2, yy - 0.012, zz - 0.012, ow / 2, yy + 0.012, zz + 0.012, wd)
        for sx in (-ow / 2 + 0.2, ow / 2 - 0.2):
            b.box(sx - 0.08, D, oz - 0.6, sx + 0.08, D + od - 0.1, oz - 0.12, wd)
    else:
        b.quad((-ow / 2, yy, lat_z0), (ow / 2, yy, lat_z0), (ow / 2, yy, lat_z1), (-ow / 2, yy, lat_z1), wd)
    out["bal"] = b
    # arcade bay: round arch into a shaded loggia with a shopfront at the back
    a = MB()
    aw = W * 0.78
    spring = G - 0.45 - aw / 2
    dep = 2.2
    a.arch_panel(-W / 2, W / 2, 0, G, D + 0.1, -aw / 2, aw / 2, 0.0, spring, M["wall"], depth=dep, seg=seg)
    a.quad((-aw / 2, D + 0.1 - dep, 0.0), (aw / 2, D + 0.1 - dep, 0.0), (aw / 2, D + 0.1 - dep, G - 0.45), (-aw / 2, D + 0.1 - dep, G - 0.45), M["wall"])
    a.quad((-aw / 2 + 0.2, D + 0.13 - dep, 0.3), (aw / 2 - 0.2, D + 0.13 - dep, 0.3), (aw / 2 - 0.2, D + 0.13 - dep, spring), (-aw / 2 + 0.2, D + 0.13 - dep, spring), M["glass"])
    a.quad((-aw / 2, D + 0.1 - dep, 0.01), (-aw / 2, D + 0.1, 0.01), (aw / 2, D + 0.1, 0.01), (aw / 2, D + 0.1 - dep, 0.01), M["concrete"])
    out["arch"] = a
    out["shop"] = a
    out["shop2"] = a
    dr = MB()
    dw, dh = 1.5, 2.8
    spring = dh - dw / 2
    dr.arch_panel(-W / 2, W / 2, 0, G, D + 0.08, -dw / 2, dw / 2, 0.0, spring, M["wall"], depth=0.35, seg=seg)
    dr.box(-dw / 2, -0.05, 0, dw / 2, 0.03, spring, M["accent"])
    out["door"] = dr
    tp = MB()
    wall(tp, M, W, top_h, [], depth=D + 0.08)
    tp.box(-W / 2, D - 0.1, top_h - 0.4, W / 2, D + 0.2, top_h - 0.3, M["trim"])
    # stepped merlons (shurafat) along the parapet
    n = max(2, int(W / 1.2))
    for i in range(n):
        xx = -W / 2 + (i + 0.5) * W / n
        tp.box(xx - 0.3, D - 0.15, top_h, xx + 0.3, D + 0.08, top_h + 0.35, M["wall"])
        tp.box(xx - 0.16, D - 0.15, top_h + 0.35, xx + 0.16, D + 0.08, top_h + 0.65, M["wall"])
    out["top"] = tp
    out["corner"] = _corner(M, H, None)


def _keep(out, p, M, W, H, G, ww, wh, wb, top_h, lod):
    seg = 8 if lod == 0 else 4
    dd = 0.6
    for name, hh, kind in (("win", H, "window"), ("gwin", G, "slit"), ("slit", H, "slit")):
        mb = MB()
        if kind == "window":
            w, zb, h = 0.9, 1.1, 1.9
        else:
            w, zb, h = 0.22, 1.4 if hh < 5.5 else 2.2, 1.5
        spring = zb + h - w / 2
        pts = mb.arch_panel(-W / 2, W / 2, 0, hh, dd, -w / 2, w / 2, zb, spring, M["wall"], depth=dd - 0.02, seg=seg)
        mb.face([(-w / 2, 0.02, zb), (w / 2, 0.02, zb)] + [(x, 0.02, z) for x, z in reversed(pts)], M["dark"] if kind == "slit" else M["glass"])
        if kind == "window" and lod == 0:
            mb.box(-0.02, 0.03, zb, 0.02, 0.07, spring + w / 2, M["iron"])
            mb.box(-w / 2, 0.03, zb + h * 0.45, w / 2, 0.07, zb + h * 0.45 + 0.04, M["iron"])
        out[name] = mb
    dr = MB()
    dw, dh = 2.2, 3.6
    spring = dh - dw / 2
    dr.arch_panel(-W / 2, W / 2, 0, G, dd, -dw / 2, dw / 2, 0.0, spring, M["wall"], depth=dd + 0.2, seg=seg)
    dr.box(-dw / 2, -0.25, 0, dw / 2, -0.15, spring, M["accent"])
    if lod == 0:
        for zz in (0.6, 1.6, 2.4):
            dr.box(-dw / 2, -0.15, zz, dw / 2, -0.11, zz + 0.08, M["iron"])
    out["door"] = dr
    tp = MB()
    # parapet raised on a corbel table, merlons with crenels
    tp.box(-W / 2, dd - 0.05, 0.0, W / 2, dd + 0.45, 0.3, M["wall"])
    tp.box(-W / 2, 0.0, 0.0, W / 2, dd, top_h, M["wall"], skip=("-y",))
    if lod == 0:
        n = int(W / 0.75)
        for i in range(n):
            xx = -W / 2 + (i + 0.5) * W / n
            tp.box(xx - 0.16, dd, -0.55, xx + 0.16, dd + 0.42, 0.0, M["wall"])
    tp.box(-W / 2, dd, 0.3, W / 2, dd + 0.45, 1.0, M["wall"])
    n = max(2, int(W / 1.5))
    for i in range(n):
        xx = -W / 2 + (i + 0.25) * W / n
        tp.box(xx, dd + 0.05, 1.0, xx + W / n * 0.5, dd + 0.45, 1.9, M["wall"])
    out["top"] = tp
    out["corner"] = _corner(M, H)


STYLES = ["tropical", "adobe", "chalet", "nordic", "stone", "indian", "brownstone", "haussmann", "deco", "arabic", "keep"]


def build_all(coll_parent):
    """Build every style's modules at both LODs into collections Kit/<style>."""
    from .core import get_coll, tri_count
    stats = {}
    for s in STYLES:
        c = get_coll("kit_" + s, coll_parent, clear=True)
        st = {}
        for lod in (0, 1):
            mods = build_style(s, lod)
            seen = {}
            for name, mb in mods.items():
                if id(mb) in seen:
                    continue
                seen[id(mb)] = name
                ob = mb.obj(f"{s}__{name}__L{lod}", c)
                ob["sh_module"] = name
                ob["sh_style"] = s
                ob["sh_lod"] = lod
                st.setdefault(name, [0, 0])[lod] = tri_count(ob)
            # aliases (e.g. haussmann gwin = shop) recorded for the game
            for name, mb in mods.items():
                if seen.get(id(mb)) != name:
                    c[f"alias_{name}"] = seen[id(mb)]
        stats[s] = st
        log(s, {k: v for k, v in st.items()})
    return stats
