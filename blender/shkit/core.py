# Strike Horizon environment kit - core helpers.
#
# Scene and collection handling, a small mesh builder (boxes, quads, panels
# with window openings) that writes real-world-scale UVs per material, and the
# material library: tiling textures baked in Blender from procedural shader
# nodes (seamless thanks to a 4D torus mapping of the noise), so the glTF
# export carries plain image textures the browser can use.
import bpy, bmesh, math, os, json
from mathutils import Vector

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
KIT_DIR = os.path.join(ROOT, "public", "kits")
TEX_DIR = os.path.join(ROOT, "blender", "textures")
PROFILES = json.load(open(os.path.join(ROOT, "blender", "kit_profiles.json"), encoding="utf-8"))
TAU = math.tau


def log(*a):
    print("[shkit]", *a)


# ---------------------------------------------------------------- scene
def get_scene(name="SH Kit"):
    sc = bpy.data.scenes.get(name) or bpy.data.scenes.new(name)
    sc.unit_settings.system = "METRIC"
    if bpy.context.window:
        bpy.context.window.scene = sc
    return sc


def get_coll(name, parent=None, clear=False):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
    parent = parent or bpy.context.scene.collection
    if c.name not in parent.children:
        try:
            parent.children.link(c)
        except RuntimeError:
            pass
    if clear:
        for o in list(c.objects):
            me = o.data if o.type == "MESH" else None
            bpy.data.objects.remove(o, do_unlink=True)
            if me and me.users == 0:
                bpy.data.meshes.remove(me)
        for ch in list(c.children):
            get_coll(ch.name, c, clear=True)
    return c


# ---------------------------------------------------------------- mesh builder
class MB:
    """Accumulates faces with material and UV, then makes one mesh object.
    Module convention: X along the facade, Z up, +Y out of the wall."""
    # facade modules: a box whose back (-y) face lies on or behind the wall
    # surface never shows it, so it is left out (set by facades.py)
    AUTO_BACK = None

    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.mats = []
        self.xf = None  # optional point transform (a rotation) applied to every face

    def mi(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def face(self, pts, mat, flip=False):
        if flip:
            pts = list(reversed(pts))
        if self.xf:
            pts = [self.xf(p) for p in pts]
        vs = [self.bm.verts.new(p) for p in pts]
        try:
            f = self.bm.faces.new(vs)
        except ValueError:
            return None
        f.material_index = self.mi(mat)
        f.normal_update()
        n = f.normal
        tile = mat.get("tile_m", 1.0) if mat else 1.0
        ax = max(range(3), key=lambda i: abs(n[i]))
        for loop in f.loops:
            co = loop.vert.co
            if ax == 0:
                u, v = co.y * (1 if n.x > 0 else -1), co.z
            elif ax == 1:
                u, v = co.x * (-1 if n.y > 0 else 1), co.z
            else:
                u, v = co.x, co.y
            loop[self.uv].uv = (u / tile, v / tile)
        return f

    def quad(self, a, b, c, d, mat):
        return self.face([a, b, c, d], mat)

    def box(self, x0, y0, z0, x1, y1, z1, mat, skip=()):
        if x1 < x0: x0, x1 = x1, x0
        if y1 < y0: y0, y1 = y1, y0
        if z1 < z0: z0, z1 = z1, z0
        if MB.AUTO_BACK is not None and y0 <= MB.AUTO_BACK + 1e-4:
            skip = tuple(skip) + ("-y",)
        P = lambda x, y, z: (x, y, z)
        if "-z" not in skip: self.quad(P(x0, y0, z0), P(x0, y1, z0), P(x1, y1, z0), P(x1, y0, z0), mat)
        if "+z" not in skip: self.quad(P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1), mat)
        if "-y" not in skip: self.quad(P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1), mat)
        if "+y" not in skip: self.quad(P(x1, y1, z0), P(x0, y1, z0), P(x0, y1, z1), P(x1, y1, z1), mat)
        if "-x" not in skip: self.quad(P(x0, y1, z0), P(x0, y0, z0), P(x0, y0, z1), P(x0, y1, z1), mat)
        if "+x" not in skip: self.quad(P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1), mat)

    def cyl(self, cx, cy, z0, z1, r, mat, n=10, caps=True, r1=None):
        r1 = r if r1 is None else r1
        ring0 = [(cx + math.cos(TAU * i / n) * r, cy + math.sin(TAU * i / n) * r, z0) for i in range(n)]
        ring1 = [(cx + math.cos(TAU * i / n) * r1, cy + math.sin(TAU * i / n) * r1, z1) for i in range(n)]
        for i in range(n):
            j = (i + 1) % n
            self.quad(ring0[i], ring0[j], ring1[j], ring1[i], mat)
        if caps:
            self.face(list(reversed(ring0)), mat)
            if r1 > 0.001:
                self.face(ring1, mat)

    def panel(self, x0, x1, z0, z1, y, holes, mat, reveal_mat=None, depth=0.2):
        """Wall surface at depth y (facing +Y) from x0..x1, z0..z1 with
        rectangular openings [(hx0, hx1, hz0, hz1)]; each opening gets reveal
        faces running back by `depth`."""
        reveal_mat = reveal_mat or mat
        xs = sorted({x0, x1, *[h[0] for h in holes], *[h[1] for h in holes]})
        zs = sorted({z0, z1, *[h[2] for h in holes], *[h[3] for h in holes]})
        xs = [x for x in xs if x0 <= x <= x1]
        zs = [z for z in zs if z0 <= z <= z1]
        for i in range(len(xs) - 1):
            for j in range(len(zs) - 1):
                cx, cz = (xs[i] + xs[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
                if any(h[0] < cx < h[1] and h[2] < cz < h[3] for h in holes):
                    continue
                self.quad((xs[i], y, zs[j]), (xs[i + 1], y, zs[j]), (xs[i + 1], y, zs[j + 1]), (xs[i], y, zs[j + 1]), mat)
        yb = y - depth
        for hx0, hx1, hz0, hz1 in holes:
            self.quad((hx0, y, hz0), (hx0, yb, hz0), (hx0, yb, hz1), (hx0, y, hz1), reveal_mat)
            self.quad((hx1, yb, hz0), (hx1, y, hz0), (hx1, y, hz1), (hx1, yb, hz1), reveal_mat)
            self.quad((hx0, yb, hz0), (hx0, y, hz0), (hx1, y, hz0), (hx1, yb, hz0), reveal_mat)
            self.quad((hx0, y, hz1), (hx0, yb, hz1), (hx1, yb, hz1), (hx1, y, hz1), reveal_mat)

    def arch_panel(self, x0, x1, z0, z1, y, hx0, hx1, hz0, spring, mat, reveal_mat=None, depth=0.3, seg=10):
        """Wall surface with one round-headed opening from hz0 up to the arch
        springing line `spring`, semicircle on top."""
        reveal_mat = reveal_mat or mat
        r = (hx1 - hx0) / 2
        xc = (hx0 + hx1) / 2
        pts = [(xc - r * math.cos(math.pi * i / seg), spring + r * math.sin(math.pi * i / seg)) for i in range(seg + 1)]
        self.quad((x0, y, z0), (hx0, y, z0), (hx0, y, z1), (x0, y, z1), mat)
        self.quad((hx1, y, z0), (x1, y, z0), (x1, y, z1), (hx1, y, z1), mat)
        if hz0 > z0:
            self.quad((hx0, y, z0), (hx1, y, z0), (hx1, y, hz0), (hx0, y, hz0), mat)
        for i in range(seg):
            (ax, az), (bx, bz) = pts[i], pts[i + 1]
            self.quad((ax, y, az), (bx, y, bz), (bx, y, z1), (ax, y, z1), mat)
        yb = y - depth
        self.quad((hx0, y, hz0), (hx0, yb, hz0), (hx0, yb, spring), (hx0, y, spring), reveal_mat)
        self.quad((hx1, yb, hz0), (hx1, y, hz0), (hx1, y, spring), (hx1, yb, spring), reveal_mat)
        if hz0 > z0:
            self.quad((hx0, yb, hz0), (hx0, y, hz0), (hx1, y, hz0), (hx1, yb, hz0), reveal_mat)
        for i in range(seg):
            (ax, az), (bx, bz) = pts[i], pts[i + 1]
            self.quad((ax, y, az), (ax, yb, az), (bx, yb, bz), (bx, y, bz), reveal_mat)
        return pts

    def obj(self, name, coll, smooth=False):
        me = bpy.data.meshes.get(name)
        if me:
            for o in list(me.users_collection if hasattr(me, "users_collection") else []):
                pass
        me = bpy.data.meshes.new(name)
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=0.0005)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        old = bpy.data.objects.get(name)
        if old:
            bpy.data.objects.remove(old, do_unlink=True)
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        if smooth:
            for p in me.polygons:
                p.use_smooth = True
        return ob


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


# ---------------------------------------------------------------- textures
def _torus(nt, uv, fu, fv, x=0):
    """Seamless 4D coordinates for a 0..1 tile: u and v each wrap round a circle.
    fu, fv: features across the tile. Returns (vector socket, w socket)."""
    N, L = nt.nodes, nt.links
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(uv, sep.inputs[0])

    def trig(src, fn, k):
        m1 = N.new("ShaderNodeMath"); m1.operation = "MULTIPLY"; m1.inputs[1].default_value = TAU
        L.new(src, m1.inputs[0])
        m2 = N.new("ShaderNodeMath"); m2.operation = fn
        L.new(m1.outputs[0], m2.inputs[0])
        m3 = N.new("ShaderNodeMath"); m3.operation = "MULTIPLY"; m3.inputs[1].default_value = k / TAU
        L.new(m2.outputs[0], m3.inputs[0])
        return m3.outputs[0]

    cu, su = trig(sep.outputs[0], "COSINE", fu), trig(sep.outputs[0], "SINE", fu)
    cv, sv = trig(sep.outputs[1], "COSINE", fv), trig(sep.outputs[1], "SINE", fv)
    comb = N.new("ShaderNodeCombineXYZ")
    L.new(cu, comb.inputs[0]); L.new(su, comb.inputs[1]); L.new(cv, comb.inputs[2])
    if x:
        add = N.new("ShaderNodeVectorMath"); add.operation = "ADD"; add.inputs[1].default_value = (x, x * 1.7, x * 2.3)
        L.new(comb.outputs[0], add.inputs[0])
        return add.outputs[0], sv
    return comb.outputs[0], sv


def _noise(nt, uv, fu, fv, detail=6.0, rough=0.55, seed=0, kind="fac"):
    v, w = _torus(nt, uv, fu, fv, seed)
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.noise_dimensions = "4D"
    n.inputs["Scale"].default_value = 1.0
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    nt.links.new(v, n.inputs["Vector"])
    nt.links.new(w, n.inputs["W"])
    return n.outputs["Fac"]


def _voronoi(nt, uv, f, feature="DISTANCE_TO_EDGE", seed=0):
    v, w = _torus(nt, uv, f, f, seed)
    n = nt.nodes.new("ShaderNodeTexVoronoi")
    n.voronoi_dimensions = "4D"
    n.feature = feature
    n.inputs["Scale"].default_value = 1.0
    nt.links.new(v, n.inputs["Vector"])
    nt.links.new(w, n.inputs["W"])
    return n


def _math(nt, op, a, b=None, clamp=False):
    m = nt.nodes.new("ShaderNodeMath")
    m.operation = op
    m.use_clamp = clamp
    for i, s in enumerate((a, b)):
        if s is None:
            continue
        if isinstance(s, (int, float)):
            m.inputs[i].default_value = s
        else:
            nt.links.new(s, m.inputs[i])
    return m.outputs[0]


def _ramp(nt, fac, stops):
    r = nt.nodes.new("ShaderNodeValToRGB")
    els = r.color_ramp.elements
    while len(els) > 1:
        els.remove(els[-1])
    els[0].position, els[0].color = stops[0][0], (*stops[0][1], 1)
    for p, c in stops[1:]:
        e = els.new(p)
        e.color = (*c, 1)
    nt.links.new(fac, r.inputs[0])
    return r.outputs[0]


def _mix(nt, fac, a, b, blend="MIX"):
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type = "RGBA"
    m.blend_type = blend
    for idx, s in ((0, fac), (6, a), (7, b)):
        if isinstance(s, (int, float)):
            m.inputs[idx].default_value = s
        elif isinstance(s, tuple):
            m.inputs[idx].default_value = (*s, 1) if len(s) == 3 else s
        else:
            nt.links.new(s, m.inputs[idx])
    return m.outputs[2]


def _brick(nt, uv, bw, rh, c1, c2, mortar, msize, offset=0.5, freq=2, bias=0.0):
    b = nt.nodes.new("ShaderNodeTexBrick")
    b.offset = offset
    b.offset_frequency = freq
    b.inputs["Scale"].default_value = 1.0
    b.inputs["Brick Width"].default_value = bw
    b.inputs["Row Height"].default_value = rh
    b.inputs["Mortar Size"].default_value = msize
    b.inputs["Mortar Smooth"].default_value = 0.1
    b.inputs["Bias"].default_value = bias
    b.inputs["Color1"].default_value = (*c1, 1)
    b.inputs["Color2"].default_value = (*c2, 1)
    b.inputs["Mortar"].default_value = (*mortar, 1)
    nt.links.new(uv, b.inputs["Vector"])
    return b


# Each texture: (tile size in metres, pixel size, builder(nt, uv) -> colour socket)
def _tex_plaster(nt, uv):
    n1 = _noise(nt, uv, 3, 3, 8, 0.6)
    n2 = _noise(nt, uv, 24, 24, 4, 0.5, 3)
    c = _ramp(nt, n1, [(0.3, (0.84, 0.83, 0.8)), (0.7, (0.97, 0.96, 0.93))])
    return _mix(nt, 0.25, c, _ramp(nt, n2, [(0.35, (0.8, 0.8, 0.78)), (0.65, (1, 1, 1))]), "MULTIPLY")


def _tex_weathered(nt, uv):
    base = _tex_plaster(nt, uv)
    streak = _noise(nt, uv, 14, 1.2, 5, 0.55, 7)
    s = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", streak, 0.5, True), 3.0, True)
    mould = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _noise(nt, uv, 2, 2, 6, 0.6, 11), 0.58, True), 5.0, True)
    dirt = _mix(nt, s, base, (0.5, 0.52, 0.48), "MULTIPLY")
    return _mix(nt, _math(nt, "MULTIPLY", mould, 0.7), dirt, (0.36, 0.4, 0.34))


def _tex_brick(nt, uv):
    b = _brick(nt, uv, 0.25, 1 / 12, (0.62, 0.32, 0.22), (0.5, 0.25, 0.18), (0.66, 0.63, 0.58), 0.012, bias=0.1)
    n = _noise(nt, uv, 6, 6, 6, 0.6, 5)
    return _mix(nt, 0.35, b.outputs["Color"], _ramp(nt, n, [(0.3, (0.75, 0.72, 0.7)), (0.7, (1, 1, 1))]), "MULTIPLY")


def _tex_ashlar(nt, uv):
    b = _brick(nt, uv, 0.5, 0.25, (0.93, 0.9, 0.84), (0.86, 0.83, 0.77), (0.66, 0.63, 0.58), 0.008, offset=0.5, freq=2, bias=0.0)
    n = _noise(nt, uv, 5, 5, 8, 0.6, 9)
    return _mix(nt, 0.3, b.outputs["Color"], _ramp(nt, n, [(0.25, (0.78, 0.77, 0.74)), (0.75, (1, 1, 1))]), "MULTIPLY")


def _tex_boards(nt, uv):
    b = _brick(nt, uv, 0.25, 1.0, (0.95, 0.95, 0.95), (0.88, 0.88, 0.88), (0.42, 0.42, 0.42), 0.012, offset=0.0, freq=1)
    g = _noise(nt, uv, 40, 2, 4, 0.5, 13)
    return _mix(nt, 0.2, b.outputs["Color"], _ramp(nt, g, [(0.3, (0.82, 0.82, 0.82)), (0.7, (1, 1, 1))]), "MULTIPLY")


def _tex_planks(nt, uv):
    b = _brick(nt, uv, 1.0, 0.25, (0.95, 0.93, 0.9), (0.85, 0.82, 0.78), (0.35, 0.3, 0.26), 0.014, offset=0.0, freq=1)
    g = _noise(nt, uv, 2, 36, 5, 0.55, 17)
    return _mix(nt, 0.45, b.outputs["Color"], _ramp(nt, g, [(0.3, (0.7, 0.66, 0.62)), (0.7, (1, 1, 1))]), "MULTIPLY")


def _tex_rubble(nt, uv):
    v = _voronoi(nt, uv, 6, "DISTANCE_TO_EDGE", 3)
    edge = _math(nt, "MULTIPLY", v.outputs["Distance"], 12.0, True)
    cell = _voronoi(nt, uv, 6, "F1", 3)
    tint = _ramp(nt, cell.outputs["Distance"], [(0.0, (0.66, 0.64, 0.6)), (0.5, (0.56, 0.55, 0.52)), (1.0, (0.7, 0.66, 0.6))])
    return _mix(nt, edge, (0.32, 0.31, 0.3), tint)


def _tex_adobe(nt, uv):
    n1 = _noise(nt, uv, 2, 2, 6, 0.6, 21)
    n2 = _noise(nt, uv, 16, 16, 6, 0.6, 22)
    c = _ramp(nt, n1, [(0.25, (0.86, 0.82, 0.76)), (0.75, (1.0, 0.98, 0.94))])
    return _mix(nt, 0.3, c, _ramp(nt, n2, [(0.3, (0.82, 0.8, 0.76)), (0.7, (1, 1, 1))]), "MULTIPLY")


def _tex_rooftile(nt, uv):
    b = _brick(nt, uv, 0.25, 0.125, (0.95, 0.95, 0.95), (0.86, 0.86, 0.86), (0.38, 0.38, 0.38), 0.01, offset=0.5, freq=2)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(uv, sep.inputs[0])
    ridge = _math(nt, "ABSOLUTE", _math(nt, "SINE", _math(nt, "MULTIPLY", sep.outputs[0], TAU * 8)))
    shade = _ramp(nt, ridge, [(0.0, (0.72, 0.72, 0.72)), (1.0, (1, 1, 1))])
    n = _noise(nt, uv, 4, 4, 6, 0.6, 25)
    c = _mix(nt, 1.0, b.outputs["Color"], shade, "MULTIPLY")
    return _mix(nt, 0.35, c, _ramp(nt, n, [(0.3, (0.75, 0.75, 0.75)), (0.7, (1, 1, 1))]), "MULTIPLY")


def _tex_slate(nt, uv):
    b = _brick(nt, uv, 1 / 3, 0.125, (0.95, 0.95, 0.95), (0.8, 0.8, 0.82), (0.25, 0.25, 0.26), 0.012, offset=0.5, freq=2)
    n = _noise(nt, uv, 6, 6, 6, 0.6, 27)
    return _mix(nt, 0.3, b.outputs["Color"], _ramp(nt, n, [(0.3, (0.8, 0.8, 0.8)), (0.7, (1, 1, 1))]), "MULTIPLY")


def _tex_seam(nt, uv):
    b = _brick(nt, uv, 0.5, 1.0, (0.95, 0.95, 0.95), (0.9, 0.9, 0.9), (0.55, 0.55, 0.55), 0.03, offset=0.0, freq=1)
    s = _noise(nt, uv, 3, 1, 6, 0.6, 29)
    return _mix(nt, 0.25, b.outputs["Color"], _ramp(nt, s, [(0.3, (0.82, 0.82, 0.82)), (0.7, (1, 1, 1))]), "MULTIPLY")


def _tex_wood(nt, uv):
    g = _noise(nt, uv, 2, 30, 6, 0.6, 31)
    return _ramp(nt, g, [(0.25, (0.62, 0.55, 0.48)), (0.5, (0.85, 0.8, 0.74)), (0.75, (0.7, 0.63, 0.55))])


def _tex_concrete(nt, uv):
    n1 = _noise(nt, uv, 3, 3, 8, 0.6, 33)
    n2 = _noise(nt, uv, 30, 30, 3, 0.5, 34)
    c = _ramp(nt, n1, [(0.3, (0.8, 0.79, 0.76)), (0.7, (0.95, 0.94, 0.91))])
    return _mix(nt, 0.3, c, _ramp(nt, n2, [(0.4, (0.85, 0.85, 0.85)), (0.6, (1, 1, 1))]), "MULTIPLY")


def _tex_pavers(nt, uv):
    b = _brick(nt, uv, 0.25, 0.25, (0.95, 0.94, 0.92), (0.85, 0.84, 0.82), (0.5, 0.49, 0.47), 0.02, offset=0.5, freq=2)
    n = _noise(nt, uv, 4, 4, 6, 0.6, 37)
    return _mix(nt, 0.35, b.outputs["Color"], _ramp(nt, n, [(0.3, (0.72, 0.72, 0.7)), (0.7, (1, 1, 1))]), "MULTIPLY")


def _tex_castle(nt, uv):
    b = _brick(nt, uv, 0.25, 1 / 6, (0.9, 0.88, 0.84), (0.78, 0.76, 0.72), (0.5, 0.48, 0.45), 0.012, offset=0.4, freq=2, bias=0.15)
    n = _noise(nt, uv, 3, 3, 8, 0.6, 41)
    lich = _math(nt, "MULTIPLY", _math(nt, "SUBTRACT", _noise(nt, uv, 6, 6, 6, 0.6, 42), 0.6, True), 4.0, True)
    c = _mix(nt, 0.4, b.outputs["Color"], _ramp(nt, n, [(0.25, (0.62, 0.62, 0.6)), (0.75, (1, 1, 1))]), "MULTIPLY")
    return _mix(nt, _math(nt, "MULTIPLY", lich, 0.5), c, (0.55, 0.58, 0.48))


TEXTURES = {
    "plaster": (2.0, 512, _tex_plaster),
    "weathered": (4.0, 512, _tex_weathered),
    "brick": (1.0, 512, _tex_brick),
    "ashlar": (2.0, 512, _tex_ashlar),
    "boards": (1.0, 256, _tex_boards),
    "planks": (1.0, 256, _tex_planks),
    "rubble": (2.0, 512, _tex_rubble),
    "adobe": (3.0, 512, _tex_adobe),
    "rooftile": (2.0, 512, _tex_rooftile),
    "slate": (1.5, 512, _tex_slate),
    "seam": (2.0, 256, _tex_seam),
    "wood": (1.0, 256, _tex_wood),
    "concrete": (3.0, 512, _tex_concrete),
    "pavers": (1.0, 256, _tex_pavers),
    "castle": (3.0, 512, _tex_castle),
}


def bake_textures(names=None, force=False):
    """Bake each procedural texture to a seamless PNG in blender/textures."""
    os.makedirs(TEX_DIR, exist_ok=True)
    names = names or list(TEXTURES)
    todo = [n for n in names if force or not os.path.exists(os.path.join(TEX_DIR, n + ".png"))]
    if not todo:
        return
    prev = bpy.context.window.scene if bpy.context.window else bpy.context.scene
    sc = bpy.data.scenes.get("SH Bake") or bpy.data.scenes.new("SH Bake")
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 1
    sc.cycles.device = "CPU"
    if bpy.context.window:
        bpy.context.window.scene = sc
    me = bpy.data.meshes.get("sh_bake_plane") or bpy.data.meshes.new("sh_bake_plane")
    if not len(me.polygons):
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new("UVMap")
        f = bm.faces.new([bm.verts.new(p) for p in ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))])
        for loop, c in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[uv].uv = c
        bm.to_mesh(me)
        bm.free()
    ob = bpy.data.objects.get("sh_bake_plane") or bpy.data.objects.new("sh_bake_plane", me)
    if ob.name not in sc.collection.objects:
        sc.collection.objects.link(ob)
    for name in todo:
        tile, px, fn = TEXTURES[name]
        mat = bpy.data.materials.get("bake_" + name)
        if mat:
            bpy.data.materials.remove(mat)
        mat = bpy.data.materials.new("bake_" + name)
        mat.use_nodes = True
        nt = mat.node_tree
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        col = fn(nt, tc.outputs["UV"])
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(col, em.inputs["Color"])
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(em.outputs[0], out.inputs[0])
        img = bpy.data.images.get("tx_" + name)
        if img:
            bpy.data.images.remove(img)
        img = bpy.data.images.new("tx_" + name, px, px, alpha=False)
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        nt.nodes.active = tn
        me.materials.clear()
        me.materials.append(mat)
        with bpy.context.temp_override(scene=sc, view_layer=sc.view_layers[0], active_object=ob, object=ob, selected_objects=[ob], selected_editable_objects=[ob]):
            bpy.ops.object.bake(type="EMIT", margin=0, use_clear=True)
        img.filepath_raw = os.path.join(TEX_DIR, name + ".png")
        img.file_format = "PNG"
        img.save()
        bpy.data.materials.remove(mat)
        log("baked texture", name, px)
    if bpy.context.window:
        bpy.context.window.scene = prev


# ---------------------------------------------------------------- materials
MATS = {}


def mat(name, tex=None, color=(0.8, 0.8, 0.8), rough=0.85, metal=0.0, emit=None, tile=None, alpha=None):
    """A Principled material, optionally with one of the baked textures
    (multiplied by `color`). `tile` overrides the texture's metres per repeat."""
    key = name
    if key in MATS and MATS[key].name in bpy.data.materials:
        return MATS[key]
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs[0], out.inputs[0])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if tex:
        path = os.path.join(TEX_DIR, tex + ".png")
        img = bpy.data.images.get(tex + ".png") or bpy.data.images.load(path, check_existing=True)
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = img
        if color != (1, 1, 1):
            mul = nt.nodes.new("ShaderNodeMix")
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            mul.inputs[0].default_value = 1.0
            nt.links.new(t.outputs["Color"], mul.inputs[6])
            mul.inputs[7].default_value = (*color, 1)
            nt.links.new(mul.outputs[2], b.inputs["Base Color"])
        else:
            nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        m["tile_m"] = tile or TEXTURES[tex][0]
    else:
        b.inputs["Base Color"].default_value = (*color, 1)
        m["tile_m"] = tile or 1.0
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 1.0
    if alpha is not None:
        b.inputs["Alpha"].default_value = alpha
    m.diffuse_color = (*color, 1)
    m.roughness = rough
    # the parameters the game rebuilds the material from (public/kits/kit.json)
    m["sh_tex"] = tex or ""
    m["sh_color"] = list(color)
    m["sh_rough"] = rough
    m["sh_metal"] = metal
    m["sh_emit"] = list(emit) if emit else [0, 0, 0]
    MATS[key] = m
    return m


def tint_by_instancer(m):
    """Multiply the base colour by the instancer's 'tint' colour attribute (the
    showcase's per-building wall colour); without the attribute it stays white."""
    nt = m.node_tree
    if nt.nodes.get("sh_tint"):
        return
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    src = b.inputs["Base Color"].links[0].from_socket if b.inputs["Base Color"].links else None
    at = nt.nodes.new("ShaderNodeAttribute")
    at.name = "sh_tint"
    at.attribute_type = "INSTANCER"
    at.attribute_name = "tint"
    # alpha is 0 where the attribute is missing: fall back to white
    fb = nt.nodes.new("ShaderNodeMix")
    fb.data_type = "RGBA"
    nt.links.new(at.outputs["Alpha"], fb.inputs[0])
    fb.inputs[6].default_value = (1, 1, 1, 1)
    nt.links.new(at.outputs["Color"], fb.inputs[7])
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 1.0
    if src:
        nt.links.new(src, mul.inputs[6])
    else:
        mul.inputs[6].default_value = b.inputs["Base Color"].default_value
    nt.links.new(fb.outputs[2], mul.inputs[7])
    nt.links.new(mul.outputs[2], b.inputs["Base Color"])
