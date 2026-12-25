# Strike Horizon environment kit - castle pieces.
# The curtain wall, towers and gatehouse are stacked from 4 m courses so the
# stone never stretches whatever the terrain does under the wall:
#   castle_wall      4 m tall, 6 m long wall course (X along the wall, +Y out)
#   castle_wallwalk  parapet: wall-walk, corbelled crenellations both faces
#   castle_gate      gate passage with an arch, portcullis and machicolation
#   castle_drum      4 m course of a round tower, radius 1 (scaled in game)
#   castle_crenel    crenellated drum top on corbels, radius 1
#   castle_cone      conical slate roof over a drum, radius 1, height 1.7
import math
from .core import MB, mat, get_coll, tri_count, log

TAU = math.tau
WALL_T = 2.6  # curtain wall thickness


def M():
    return {
        "stone": mat("castle_stone", "castle", (0.66, 0.63, 0.58), 0.92),
        "dark": mat("recess", color=(0.03, 0.03, 0.035), rough=1.0),
        "slate": mat("castle_slate", "slate", (0.3, 0.32, 0.36), 0.6),
        "wood": mat("wood_dark", "wood", (0.42, 0.28, 0.17), 0.7),
        "iron": mat("iron", color=(0.07, 0.07, 0.075), rough=0.45, metal=0.7),
        "lead": mat("lead_cap", color=(0.3, 0.31, 0.32), rough=0.4, metal=0.6),
    }


def ring(n, r, z, a0=0.0):
    return [(math.cos(a0 + TAU * i / n) * r, math.sin(a0 + TAU * i / n) * r, z) for i in range(n)]


def band(mb, n, r0, r1, z0, z1, m, inside=False):
    A, B = ring(n, r0, z0), ring(n, r1, z1)
    for i in range(n):
        j = (i + 1) % n
        if inside:
            mb.quad(A[j], A[i], B[i], B[j], m)
        else:
            mb.quad(A[i], A[j], B[j], B[i], m)


def disc(mb, n, r, z, m, up=True):
    pts = ring(n, r, z)
    mb.face(pts if up else list(reversed(pts)), m)


def merlons(mb, x0, x1, y0, y1, z, m, step=1.6, h=1.1, lod=0):
    n = max(2, int((x1 - x0) / step))
    for i in range(n):
        xa = x0 + (i + 0.2) * (x1 - x0) / n
        xb = x0 + (i + 0.8) * (x1 - x0) / n
        mb.box(xa, y0, z, xb, y1, z + h, m)


def build(lod):
    m = M()
    out = {}
    L = 6.0
    seg = 16 if lod == 0 else 10
    T = WALL_T
    # wall course: outer face +Y, inner face -Y, ends open (courses abut)
    mb = MB()
    mb.box(-L / 2, -T / 2, 0, L / 2, T / 2, 4.0, m["stone"], skip=("-x", "+x", "-z", "+z"))
    out["castle_wall"] = mb
    # wall-walk: corbel table on the outer face, parapet with merlons, low inner rail
    mb = MB()
    mb.quad((-L / 2, -T / 2, 0.0), (L / 2, -T / 2, 0.0), (L / 2, T / 2, 0.0), (-L / 2, T / 2, 0.0), m["stone"])
    mb.box(-L / 2, T / 2 - 0.6, 0.0, L / 2, T / 2 + 0.5, 1.2, m["stone"], skip=("-x", "+x"))
    mb.box(-L / 2, -T / 2, 0.0, L / 2, -T / 2 + 0.45, 0.9, m["stone"], skip=("-x", "+x"))
    merlons(mb, -L / 2, L / 2, T / 2 - 0.6, T / 2 + 0.5, 1.2, m["stone"], 1.5, 1.2)
    if lod == 0:
        for i in range(8):
            xx = -L / 2 + (i + 0.5) * L / 8
            mb.box(xx - 0.15, T / 2, -0.7, xx + 0.15, T / 2 + 0.45, 0.0, m["stone"])
    out["castle_wallwalk"] = mb
    # gate: 6 m wide, 14 m tall from the ground, arched passage through the wall
    mb = MB()
    aw, ah = 3.6, 5.2
    spring = ah - aw / 2
    mb.arch_panel(-L / 2, L / 2, 0, 14.0, T / 2 + 0.6, -aw / 2, aw / 2, 0.0, spring, m["stone"], depth=0.6, seg=seg)
    mb.xf = lambda p: (-p[0], -p[1], p[2])
    mb.arch_panel(-L / 2, L / 2, 0, 14.0, T / 2, -aw / 2, aw / 2, 0.0, spring, m["stone"], depth=0.01, seg=seg)
    mb.xf = None
    # passage vault
    pts = [(-aw / 2 + aw / 2 * (1 - math.cos(math.pi * k / seg)), spring + aw / 2 * math.sin(math.pi * k / seg)) for k in range(seg + 1)]
    pts = [(-aw / 2, 0.0)] + pts + [(aw / 2, 0.0)]
    y0, y1 = -T / 2, T / 2
    for i in range(len(pts) - 1):
        (ax, az), (bx, bz) = pts[i], pts[i + 1]
        mb.quad((ax, y1, az), (bx, y1, bz), (bx, y0, bz), (ax, y0, az), m["stone"])
    # portcullis half raised
    pz = 2.8
    for i in range(7):
        xx = -aw / 2 + (i + 0.5) * aw / 7
        mb.box(xx - 0.05, T / 2 + 0.2, pz, xx + 0.05, T / 2 + 0.3, spring + 0.6, m["iron"])
    for k in range(4):
        zz = pz + k * 0.6
        mb.box(-aw / 2, T / 2 + 0.18, zz, aw / 2, T / 2 + 0.32, zz + 0.08, m["iron"])
    # gates (timber leaves standing open against the passage)
    mb.box(-aw / 2 + 0.05, -T / 2 + 0.2, 0, -aw / 2 + 0.2, -T / 2 + 0.2 + aw / 2, spring, m["wood"])
    mb.box(aw / 2 - 0.2, -T / 2 + 0.2, 0, aw / 2 - 0.05, -T / 2 + 0.2 + aw / 2, spring, m["wood"])
    # machicolation box over the gate and crenels
    mb.box(-2.4, T / 2 + 0.6, 10.5, 2.4, T / 2 + 1.6, 12.6, m["stone"])
    if lod == 0:
        for i in range(6):
            xx = -2.4 + (i + 0.5) * 4.8 / 6
            mb.box(xx - 0.15, T / 2 + 0.6, 9.8, xx + 0.15, T / 2 + 1.5, 10.5, m["stone"])
    merlons(mb, -L / 2, L / 2, T / 2 - 0.1, T / 2 + 0.6, 14.0, m["stone"], 1.5, 1.2)
    mb.quad((-L / 2, -T / 2, 14.0), (L / 2, -T / 2, 14.0), (L / 2, T / 2 + 0.6, 14.0), (-L / 2, T / 2 + 0.6, 14.0), m["stone"])
    out["castle_gate"] = mb
    # drum course with arrow slits
    mb = MB()
    band(mb, seg, 1.0, 1.0, 0.0, 4.0, m["stone"])
    if lod == 0:
        for i in range(3):
            a = TAU * i / 3 + 0.5
            cx, cy = math.cos(a) * 1.002, math.sin(a) * 1.002
            tx, ty = -math.sin(a), math.cos(a)
            w = 0.035
            p = [(cx - tx * w, cy - ty * w, 1.4), (cx + tx * w, cy + ty * w, 1.4), (cx + tx * w, cy + ty * w, 2.8), (cx - tx * w, cy - ty * w, 2.8)]
            mb.face(p, m["dark"])
    out["castle_drum"] = mb
    # crenellated top: corbel ring, overhanging parapet, merlons, roof disc
    mb = MB()
    if lod == 0:
        for i in range(seg):
            a = TAU * (i + 0.5) / seg
            cx, cy = math.cos(a), math.sin(a)
            mb.box(cx * 1.0 - 0.04, cy * 1.0 - 0.04, -0.6, cx * 1.12 + 0.04, cy * 1.12 + 0.04, 0.0, m["stone"])
    band(mb, seg, 1.0, 1.15, -0.05, 0.0, m["stone"])
    band(mb, seg, 1.15, 1.15, 0.0, 0.9, m["stone"])
    band(mb, seg, 0.95, 0.95, 0.0, 0.9, m["stone"], inside=True)
    disc(mb, seg, 0.95, 0.15, m["stone"])
    A, B = ring(seg, 0.95, 0.9), ring(seg, 1.15, 0.9)
    for i in range(seg):
        j = (i + 1) % seg
        mb.quad(A[i], B[i], B[j], A[j], m["stone"])
    nm = 8
    for i in range(nm):
        a0, a1 = TAU * (i + 0.15) / nm, TAU * (i + 0.65) / nm
        for k in range(2):
            b0 = a0 + (a1 - a0) * k / 2
            b1 = a0 + (a1 - a0) * (k + 1) / 2
            p0 = (math.cos(b0), math.sin(b0)); p1 = (math.cos(b1), math.sin(b1))
            o0 = (p0[0] * 1.15, p0[1] * 1.15); o1 = (p1[0] * 1.15, p1[1] * 1.15)
            i0 = (p0[0] * 0.95, p0[1] * 0.95); i1 = (p1[0] * 0.95, p1[1] * 0.95)
            mb.quad((*o0, 0.9), (*o1, 0.9), (*o1, 1.75), (*o0, 1.75), m["stone"])
            mb.quad((*i1, 0.9), (*i0, 0.9), (*i0, 1.75), (*i1, 1.75), m["stone"])
            mb.quad((*o0, 1.75), (*o1, 1.75), (*i1, 1.75), (*i0, 1.75), m["stone"])
        q0 = (math.cos(a0), math.sin(a0)); q1 = (math.cos(a1), math.sin(a1))
        mb.quad((q0[0] * 0.95, q0[1] * 0.95, 0.9), (q0[0] * 1.15, q0[1] * 1.15, 0.9), (q0[0] * 1.15, q0[1] * 1.15, 1.75), (q0[0] * 0.95, q0[1] * 0.95, 1.75), m["stone"])
        mb.quad((q1[0] * 1.15, q1[1] * 1.15, 0.9), (q1[0] * 0.95, q1[1] * 0.95, 0.9), (q1[0] * 0.95, q1[1] * 0.95, 1.75), (q1[0] * 1.15, q1[1] * 1.15, 1.75), m["stone"])
    out["castle_crenel"] = mb
    # conical roof with a flared eave and a lead finial
    mb = MB()
    band(mb, seg, 1.18, 1.05, -0.15, 0.2, m["slate"])
    band(mb, seg, 1.05, 0.04, 0.2, 1.7, m["slate"])
    disc(mb, seg, 1.18, -0.15, m["wood"], up=False)
    mb.cyl(0, 0, 1.68, 2.05, 0.03, m["lead"], 6, r1=0.01)
    out["castle_cone"] = mb
    return out


def build_all(parent):
    c = get_coll("kit_castle", parent, clear=True)
    st = {}
    for lod in (0, 1):
        for name, mb in build(lod).items():
            ob = mb.obj(f"castle__{name}__L{lod}", c)
            ob["sh_module"] = name
            ob["sh_style"] = "castle"
            ob["sh_lod"] = lod
            st.setdefault(name, [0, 0])[lod] = tri_count(ob)
    log("castle", st)
    return c
