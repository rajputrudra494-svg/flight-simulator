# Strike Horizon environment kit - street and roof props.
# Streetlights (five families), street trees (six), two parked cars, and roof
# furniture: water tanks, chimneys, mansard dormers, wind towers, stair huts.
# Origin at the foot of each prop; lamps reach towards +Y (the street).
import math, random
from .core import MB, mat, get_coll, tri_count, log

TAU = math.tau


def M():
    return {
        "iron": mat("iron", color=(0.07, 0.07, 0.075), rough=0.45, metal=0.7),
        "steel": mat("steel_pole", color=(0.45, 0.46, 0.47), rough=0.4, metal=0.85),
        "green": mat("lamp_green", color=(0.08, 0.16, 0.12), rough=0.5, metal=0.5),
        "glow": mat("lamp_glow", color=(1.0, 0.92, 0.75), rough=0.3, emit=(1.0, 0.78, 0.45)),
        "glass": mat("glass", color=(0.05, 0.06, 0.07), rough=0.06, metal=0.7),
        "concrete": mat("concrete", "concrete", (0.78, 0.77, 0.74), 0.9),
        "bark": mat("bark", "wood", (0.32, 0.25, 0.19), 0.95),
        "birch": mat("birch_bark", color=(0.85, 0.84, 0.8), rough=0.8),
        "palm": mat("palm_trunk", "planks", (0.5, 0.42, 0.32), 0.95, tile=0.5),
        "leaf": mat("foliage", color=(0.2, 0.33, 0.12), rough=0.85),
        "leaf2": mat("foliage_dark", color=(0.1, 0.2, 0.09), rough=0.85),
        "frond": mat("palm_frond", color=(0.25, 0.38, 0.14), rough=0.8),
        "olive": mat("foliage_olive", color=(0.36, 0.4, 0.26), rough=0.85),
        "body": mat("car_paint", color=(0.6, 0.6, 0.62), rough=0.25, metal=0.6),
        "tyre": mat("tyre", color=(0.04, 0.04, 0.04), rough=0.9),
        "chrome": mat("chrome", color=(0.8, 0.8, 0.82), rough=0.15, metal=1.0),
        "redlight": mat("tail_light", color=(0.5, 0.03, 0.02), rough=0.3, emit=(0.6, 0.02, 0.01)),
        "tank": mat("tank_black", color=(0.05, 0.05, 0.055), rough=0.55),
        "brick": mat("chimney_brick", "brick", (1, 1, 1), 0.9),
        "stone": mat("chimney_stone", "ashlar", (0.62, 0.6, 0.57), 0.9),
        "zinc": mat("zinc", "seam", (0.42, 0.45, 0.48), 0.45, 0.6),
        "plaster": mat("prop_plaster", "plaster", (0.9, 0.84, 0.72), 0.9),
    }


# ------------------------------------------------------------ helpers
def blob(mb, cx, cy, cz, r, m, seed, sub=1, squash=1.0):
    """A lumpy icosphere for foliage clusters."""
    rnd = random.Random(seed)
    t = (1 + 5 ** 0.5) / 2
    V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
         (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    V = [tuple(c / math.sqrt(sum(x * x for x in v)) for c in v) for v in V]
    for _ in range(sub):
        cache, nf = {}, []
        def mid(a, b):
            k = (min(a, b), max(a, b))
            if k not in cache:
                p = [(V[a][i] + V[b][i]) / 2 for i in range(3)]
                l = math.sqrt(sum(x * x for x in p))
                V.append(tuple(x / l for x in p))
                cache[k] = len(V) - 1
            return cache[k]
        for a, b, c in F:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            nf += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        F = nf
    jit = [1 + (rnd.random() - 0.5) * 0.35 for _ in V]
    P = [(cx + v[0] * r * j, cy + v[1] * r * j, cz + v[2] * r * j * squash) for v, j in zip(V, jit)]
    for a, b, c in F:
        mb.face([P[a], P[b], P[c]], m)


def tube(mb, pts, r0, r1, m, n=7):
    """A tapered tube through a list of points."""
    k = len(pts)
    for i in range(k - 1):
        r_a = r0 + (r1 - r0) * i / (k - 1)
        r_b = r0 + (r1 - r0) * (i + 1) / (k - 1)
        (ax, ay, az), (bx, by, bz) = pts[i], pts[i + 1]
        for j in range(n):
            a0, a1 = TAU * j / n, TAU * (j + 1) / n
            mb.quad((ax + math.cos(a0) * r_a, ay + math.sin(a0) * r_a, az), (ax + math.cos(a1) * r_a, ay + math.sin(a1) * r_a, az),
                    (bx + math.cos(a1) * r_b, by + math.sin(a1) * r_b, bz), (bx + math.cos(a0) * r_b, by + math.sin(a0) * r_b, bz), m)


# ------------------------------------------------------------ streetlights
def lamps(m):
    out = {}
    # simple: tapered steel pole, short arm, flat LED head
    mb = MB()
    mb.cyl(0, 0, 0, 6.8, 0.09, m["steel"], 8, r1=0.055)
    mb.box(-0.03, 0, 6.6, 0.03, 1.3, 6.68, m["steel"])
    mb.box(-0.16, 1.0, 6.5, 0.16, 1.6, 6.62, m["steel"])
    mb.quad((-0.13, 1.05, 6.495), (-0.13, 1.55, 6.495), (0.13, 1.55, 6.495), (0.13, 1.05, 6.495), m["glow"])
    out["lamp_simple"] = mb
    # tall: 9.5 m galvanised pole and a long outreach (Indian / Gulf arterials)
    mb = MB()
    mb.cyl(0, 0, 0, 0.7, 0.2, m["concrete"], 8)
    mb.cyl(0, 0, 0.7, 9.6, 0.11, m["steel"], 8, r1=0.07)
    tube(mb, [(0, 0, 9.3), (0, 0.8, 9.6), (0, 2.2, 9.7)], 0.05, 0.04, m["steel"], 6)
    mb.box(-0.2, 1.9, 9.55, 0.2, 2.75, 9.72, m["steel"])
    mb.quad((-0.17, 1.95, 9.545), (-0.17, 2.7, 9.545), (0.17, 2.7, 9.545), (0.17, 1.95, 9.545), m["glow"])
    out["lamp_tall"] = mb
    # cobra: American davit pole, curved arm, cobra head
    mb = MB()
    mb.cyl(0, 0, 0, 0.5, 0.2, m["concrete"], 8)
    pts = [(0, 0, 0.5), (0, 0, 7.6)] + [(0, 1.4 * (1 - math.cos(a)), 7.6 + 1.0 * math.sin(a)) for a in (0.4, 0.8, 1.2, 1.57)]
    tube(mb, pts, 0.11, 0.05, m["steel"], 7)
    mb.box(-0.22, 1.35, 8.35, 0.22, 2.3, 8.62, m["steel"])
    mb.quad((-0.18, 1.45, 8.345), (-0.18, 2.2, 8.345), (0.18, 2.2, 8.345), (0.18, 1.45, 8.345), m["glow"])
    out["lamp_cobra"] = mb
    # ornate: cast-iron boulevard lantern
    mb = MB()
    mb.cyl(0, 0, 0, 0.5, 0.26, m["green"], 8, r1=0.2)
    mb.cyl(0, 0, 0.5, 0.75, 0.2, m["green"], 8, r1=0.12)
    mb.cyl(0, 0, 0.75, 3.9, 0.075, m["green"], 8, r1=0.06)
    mb.cyl(0, 0, 3.9, 4.05, 0.12, m["green"], 8)
    mb.cyl(0, 0, 4.05, 4.75, 0.17, m["glow"], 6, r1=0.25)
    mb.cyl(0, 0, 4.75, 5.05, 0.29, m["green"], 6, r1=0.03)
    out["lamp_ornate"] = mb
    # lantern: black post with a four-sided lantern (old towns)
    mb = MB()
    mb.box(-0.08, -0.08, 0, 0.08, 0.08, 3.6, m["iron"])
    mb.box(-0.16, -0.16, 3.6, 0.16, 0.16, 3.68, m["iron"])
    mb.box(-0.13, -0.13, 3.68, 0.13, 0.13, 4.18, m["glow"])
    for sx in (-0.15, 0.13):
        for sy in (-0.15, 0.13):
            mb.box(sx, sy, 3.68, sx + 0.02, sy + 0.02, 4.18, m["iron"])
    mb.cyl(0, 0, 4.18, 4.42, 0.22, m["iron"], 4, r1=0.02)
    out["lamp_lantern"] = mb
    return out


# ------------------------------------------------------------ trees
def trees(m):
    out = {}
    # plane tree: tall clean trunk, broad high crown (boulevards)
    mb = MB()
    tube(mb, [(0, 0, 0), (0.05, 0, 3.0), (0.1, 0.05, 5.0)], 0.22, 0.14, m["bark"], 7)
    for (x, y, z, r) in ((0, 0, 7.2, 2.8), (1.6, 0.6, 6.4, 2.0), (-1.5, -0.4, 6.6, 2.1), (0.3, -1.6, 6.2, 1.9), (-0.4, 1.6, 6.8, 1.9), (0.2, 0.2, 8.6, 1.8)):
        blob(mb, x, y, z, r, m["leaf"], int(x * 10 + y * 7 + z), squash=0.8)
    out["tree_plane"] = mb
    # broadleaf street tree
    mb = MB()
    tube(mb, [(0, 0, 0), (0.05, 0.03, 2.2), (0, 0.1, 3.4)], 0.17, 0.11, m["bark"], 7)
    for (x, y, z, r) in ((0, 0, 4.6, 2.2), (1.2, 0.4, 4.0, 1.5), (-1.1, -0.3, 4.2, 1.6), (0.2, -1.1, 3.9, 1.4), (0.1, 1.0, 4.3, 1.5)):
        blob(mb, x, y, z, r, m["leaf2"] if x > 0.5 else m["leaf"], int(x * 13 + z * 5), squash=0.85)
    out["tree_broadleaf"] = mb
    # palm: curved ringed trunk, drooping fronds
    mb = MB()
    pts = [(0.35 * (k / 6) ** 2, 0, 8.0 * k / 6) for k in range(7)]
    tube(mb, pts, 0.2, 0.15, m["palm"], 7)
    top = pts[-1]
    for i in range(10):
        a = TAU * i / 10 + 0.3
        ca, sa = math.cos(a), math.sin(a)
        prev = top
        for k in range(1, 5):
            t = k / 4
            p = (top[0] + ca * 3.2 * t, top[1] + sa * 3.2 * t, top[2] + 0.8 * t - 2.4 * t * t)
            w = 0.55 * math.sin(math.pi * min(0.95, t + 0.1))
            px, py = -sa * w, ca * w
            q0 = (prev[0] - px, prev[1] - py, prev[2]); q1 = (prev[0] + px, prev[1] + py, prev[2])
            q2 = (p[0] + px, p[1] + py, p[2]); q3 = (p[0] - px, p[1] - py, p[2])
            mb.quad(q0, q1, q2, q3, m["frond"])
            mb.quad(q3, q2, q1, q0, m["frond"])
            prev = p
    blob(mb, top[0], 0, top[2] - 0.2, 0.45, m["bark"], 3)
    out["tree_palm"] = mb
    # conifer: stacked tiers
    mb = MB()
    mb.cyl(0, 0, 0, 1.5, 0.18, m["bark"], 6, r1=0.14)
    for i, (z, r, h) in enumerate(((1.2, 2.3, 3.2), (3.0, 1.9, 2.9), (4.7, 1.5, 2.6), (6.3, 1.0, 2.4), (7.8, 0.55, 2.0))):
        mb.cyl(0, 0, z, z + h, r, m["leaf2"], 9, r1=0.05)
    out["tree_conifer"] = mb
    # birch: white trunk, narrow airy crown
    mb = MB()
    tube(mb, [(0, 0, 0), (0.1, 0, 3.5), (0.15, 0.05, 6.0)], 0.12, 0.06, m["birch"], 6)
    for (x, y, z, r) in ((0.1, 0, 6.2, 1.4), (0.5, 0.3, 5.0, 1.1), (-0.4, -0.2, 5.3, 1.1), (0.2, 0.0, 7.4, 0.9)):
        blob(mb, x, y, z, r, m["leaf"], int(z * 11), squash=1.3)
    out["tree_birch"] = mb
    # desert: low olive-green mesquite
    mb = MB()
    tube(mb, [(0, 0, 0), (0.3, 0, 1.2), (0.6, 0.2, 2.0)], 0.14, 0.08, m["bark"], 6)
    tube(mb, [(0.2, 0, 0.9), (-0.5, 0.3, 1.8)], 0.08, 0.05, m["bark"], 5)
    for (x, y, z, r) in ((0.6, 0.2, 2.4, 1.3), (-0.5, 0.3, 2.2, 1.1), (0.1, -0.6, 2.3, 1.0)):
        blob(mb, x, y, z, r, m["olive"], int(x * 17 + 3), squash=0.6)
    out["tree_desert"] = mb
    return out


# ------------------------------------------------------------ cars
def cars(m):
    out = {}
    for name, L, Wd, h0, h1, cab0, cab1 in (("car_sedan", 4.6, 1.8, 0.72, 1.42, -1.25, 0.95), ("car_hatch", 3.9, 1.72, 0.75, 1.5, -0.9, 1.45)):
        mb = MB()
        b = m["body"]
        x = Wd / 2
        # lower body with a bonnet slope at the front (-Y)
        mb.box(-x, -L / 2, 0.3, x, L / 2, h0, b)
        cy0, cy1 = cab0, cab1
        r = x - 0.12
        # glasshouse: sloped screens front and back
        mb.quad((-r, cy0 - 0.65, h0), (r, cy0 - 0.65, h0), (r, cy0, h1), (-r, cy0, h1), m["glass"])
        mb.quad((r, cy1 + 0.4, h0), (-r, cy1 + 0.4, h0), (-r, cy1, h1), (r, cy1, h1), m["glass"])
        mb.quad((-r, cy0, h1), (r, cy0, h1), (r, cy1, h1), (-r, cy1, h1), b)
        for s in (-1, 1):
            xs = s * r
            pts = [(xs, cy0 - 0.65, h0), (xs, cy1 + 0.4, h0), (xs, cy1, h1), (xs, cy0, h1)]
            mb.face(pts if s > 0 else list(reversed(pts)), m["glass"])
        # wheels
        for wy in (-L / 2 + 0.8, L / 2 - 0.75):
            for s in (-1, 1):
                n = 10
                xs0, xs1 = s * (x - 0.02), s * (x + 0.04)
                ring = [(math.cos(TAU * i / n) * 0.33, math.sin(TAU * i / n) * 0.33) for i in range(n)]
                for i in range(n):
                    (y0, z0), (y1, z1) = ring[i], ring[(i + 1) % n]
                    mb.quad((xs0, wy + y0, 0.33 + z0), (xs0, wy + y1, 0.33 + z1), (xs1, wy + y1, 0.33 + z1), (xs1, wy + y0, 0.33 + z0), m["tyre"])
                cap = [(xs1, wy + y, 0.33 + z) for y, z in ring]
                mb.face(cap if s > 0 else list(reversed(cap)), m["tyre"])
        mb.box(-x + 0.15, -L / 2 - 0.01, 0.55, -x + 0.45, -L / 2 + 0.02, 0.65, m["chrome"])
        mb.box(x - 0.45, -L / 2 - 0.01, 0.55, x - 0.15, -L / 2 + 0.02, 0.65, m["chrome"])
        mb.box(-x + 0.1, L / 2 - 0.02, 0.58, -x + 0.4, L / 2 + 0.01, 0.7, m["redlight"])
        mb.box(x - 0.4, L / 2 - 0.02, 0.58, x - 0.1, L / 2 + 0.01, 0.7, m["redlight"])
        out[name] = mb
    return out


# ------------------------------------------------------------ roof furniture
def roofprops(m):
    out = {}
    # rooftop plastic water tank on a little stand
    mb = MB()
    for sx in (-0.5, 0.42):
        for sy in (-0.5, 0.42):
            mb.box(sx, sy, 0, sx + 0.08, sy + 0.08, 0.5, m["concrete"])
    mb.box(-0.6, -0.6, 0.5, 0.6, 0.6, 0.6, m["concrete"])
    mb.cyl(0, 0, 0.6, 1.95, 0.58, m["tank"], 14)
    mb.cyl(0, 0, 1.95, 2.1, 0.58, m["tank"], 14, r1=0.25)
    for z in (0.95, 1.35, 1.75):
        mb.cyl(0, 0, z, z + 0.05, 0.6, m["tank"], 14, caps=False)
    out["roof_tank"] = mb
    for name, mm in (("roof_chimney", m["brick"]), ("roof_chimney_stone", m["stone"])):
        mb = MB()
        mb.box(-0.45, -0.3, 0, 0.45, 0.3, 1.6, mm)
        mb.box(-0.52, -0.37, 1.6, 0.52, 0.37, 1.72, m["concrete"])
        for sx in (-0.22, 0.22):
            mb.cyl(sx, 0, 1.72, 2.05, 0.09, m["chimney_pot"] if "chimney_pot" in m else mat("chimney_pot", color=(0.55, 0.3, 0.2), rough=0.8), 6)
        out[name] = mb
    # mansard dormer: window box with a curved zinc hood
    mb = MB()
    mb.box(-0.6, -0.4, 0, 0.6, 0.5, 1.5, m["plaster"])
    mb.quad((-0.42, 0.501, 0.15), (0.42, 0.501, 0.15), (0.42, 0.501, 1.3), (-0.42, 0.501, 1.3), m["glass"])
    for k in range(6):
        a0, a1 = math.pi * k / 6, math.pi * (k + 1) / 6
        mb.quad((-0.7 * math.cos(a0), -0.45, 1.5 + 0.35 * math.sin(a0)), (-0.7 * math.cos(a1), -0.45, 1.5 + 0.35 * math.sin(a1)),
                (-0.7 * math.cos(a1), 0.6, 1.5 + 0.35 * math.sin(a1)), (-0.7 * math.cos(a0), 0.6, 1.5 + 0.35 * math.sin(a0)), m["zinc"])
    out["roof_dormer"] = mb
    # Gulf wind tower (barjeel)
    mb = MB()
    mb.box(-1.3, -1.3, 0, 1.3, 1.3, 4.0, m["plaster"])
    for k in range(4):
        for i in range(3):
            o = -0.7 + i * 0.7
            if k == 0: mb.box(o - 0.15, 1.3, 1.6, o + 0.15, 1.31, 3.6, mat("recess", color=(0.03, 0.03, 0.035), rough=1.0))
            if k == 1: mb.box(o - 0.15, -1.31, 1.6, o + 0.15, -1.3, 3.6, mat("recess"))
            if k == 2: mb.box(1.3, o - 0.15, 1.6, 1.31, o + 0.15, 3.6, mat("recess"))
            if k == 3: mb.box(-1.31, o - 0.15, 1.6, -1.3, o + 0.15, 3.6, mat("recess"))
    mb.box(-1.45, -1.45, 4.0, 1.45, 1.45, 4.25, m["plaster"])
    out["roof_windtower"] = mb
    # stair hut on a flat roof
    mb = MB()
    mb.box(-1.4, -1.6, 0, 1.4, 1.6, 2.6, m["plaster"])
    mb.box(-1.55, -1.75, 2.6, 1.55, 1.75, 2.75, m["concrete"])
    mb.box(-0.45, 1.6, 0.05, 0.45, 1.64, 2.1, mat("door_steel", color=(0.3, 0.32, 0.33), rough=0.5, metal=0.4))
    out["roof_stair"] = mb
    return out


def build_all(parent):
    m = M()
    c = get_coll("kit_props", parent, clear=True)
    allp = {}
    for fn in (lamps, trees, cars, roofprops):
        allp.update(fn(m))
    x = 0.0
    for name, mb in allp.items():
        ob = mb.obj("props__" + name + "__L0", c)
        ob["sh_module"] = name
        ob["sh_style"] = "props"
        ob["sh_lod"] = 0
        ob.location = (x, 20.0, 0)
        x += 6.0
    log("props", {o.name: tri_count(o) for o in c.objects})
    return c
