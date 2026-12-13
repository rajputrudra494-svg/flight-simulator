# Strike Horizon environment kit - showcase scene.
# Assembles a piece of a game map in Blender from the kit modules, using the
# placements the game itself makes (scripts/showcase-dump.mjs writes them):
# terrain with roads and sidewalks, building boxes, the game's roofs, every
# facade module, street prop and castle piece instanced by Geometry Nodes.
# Then lights it (overcast sky, soft sun) and sets up the review cameras.
import bpy, bmesh, json, math, os
from .core import mat, get_scene, get_coll, log

GAME_TO_B = None  # set per dump: game (x, y, z) -> Blender (x - ox, -(z - oz), y - gy)


def _to_b(x, y, z):
    ox, oz, gy = GAME_TO_B
    return (x - ox, -(z - oz), y - gy)


def _instancer_group():
    ng = bpy.data.node_groups.get("SH_Instancer")
    if ng:
        return ng
    ng = bpy.data.node_groups.new("SH_Instancer", "GeometryNodeTree")
    ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket(name="Module", in_out="INPUT", socket_type="NodeSocketObject")
    ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    oi = N.new("GeometryNodeObjectInfo")
    oi.transform_space = "ORIGINAL"
    iop = N.new("GeometryNodeInstanceOnPoints")
    rot = N.new("GeometryNodeInputNamedAttribute")
    rot.data_type = "FLOAT_VECTOR"
    rot.inputs["Name"].default_value = "rot"
    scl = N.new("GeometryNodeInputNamedAttribute")
    scl.data_type = "FLOAT_VECTOR"
    scl.inputs["Name"].default_value = "scl"
    L = ng.links
    L.new(gi.outputs["Module"], oi.inputs["Object"])
    L.new(gi.outputs["Geometry"], iop.inputs["Points"])
    L.new(oi.outputs["Geometry"], iop.inputs["Instance"])
    L.new(rot.outputs["Attribute"], iop.inputs["Rotation"])
    L.new(scl.outputs["Attribute"], iop.inputs["Scale"])
    L.new(iop.outputs["Instances"], go.inputs["Geometry"])
    return ng


def _points(name, coll, pts):
    """pts: [(pos, rot_z, scale(xyz), tint rgb)] -> a vertex cloud with attributes"""
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(pts))
    me.vertices.foreach_set("co", [c for p in pts for c in p[0]])
    a = me.attributes.new("rot", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", [c for p in pts for c in (0.0, 0.0, p[1])])
    s = me.attributes.new("scl", "FLOAT_VECTOR", "POINT")
    s.data.foreach_set("vector", [c for p in pts for c in p[2]])
    t = me.attributes.new("tint", "FLOAT_COLOR", "POINT")
    t.data.foreach_set("color", [c for p in pts for c in (*p[3], 1.0)])
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def _terrain(T, coll, mats):
    n, step = T["n"], T["step"]
    R = (n - 1) * step / 2
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    verts = []
    ox, oz, gy = GAME_TO_B
    for j in range(n):
        for i in range(n):
            x = -R + i * step
            zg = -R + j * step
            verts.append(bm.verts.new((x, -zg, T["H"][j * n + i] - gy)))
    for j in range(n - 1):
        for i in range(n - 1):
            a, b, c, d = j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i
            f = bm.faces.new((verts[a], verts[d], verts[c], verts[b]))
            k = max(T["P"][a], T["P"][b], T["P"][c], T["P"][d]) if 2 in (T["P"][a], T["P"][b], T["P"][c], T["P"][d]) else T["P"][a]
            f.material_index = k
            for lp in f.loops:
                co = lp.vert.co
                lp[uvl].uv = (co.x / 3.0, co.y / 3.0)
    me = bpy.data.meshes.new("sc_terrain")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new("sc_terrain", me)
    coll.objects.link(ob)
    return ob


def _boxes(boxes, coll):
    bm = bmesh.new()
    col = bm.loops.layers.color.new("tint")
    for (x, y0, z, w, h, d, r, g, b, arch, roof) in boxes:
        x0, y0b, z0 = _to_b(x - w / 2, y0, z + d / 2)
        x1, y1b, z1 = _to_b(x + w / 2, y0 + h, z - d / 2)
        res = bmesh.ops.create_cube(bm, size=1.0)
        for v in res["verts"]:
            v.co.x = x0 + (v.co.x + 0.5) * (x1 - x0)
            v.co.y = y0b + (v.co.y + 0.5) * (y1b - y0b)
            v.co.z = z0 + (v.co.z + 0.5) * (z1 - z0)
        for f in {f for v in res["verts"] for f in v.link_faces}:
            top = f.normal.z > 0.5
            for lp in f.loops:
                lp[col] = (0.55, 0.54, 0.52, 1) if top else (r, g, b, 1)
    me = bpy.data.meshes.new("sc_boxes")
    bm.to_mesh(me)
    bm.free()
    m = bpy.data.materials.get("sc_box") or bpy.data.materials.new("sc_box")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    at = nt.nodes.new("ShaderNodeVertexColor")
    at.layer_name = "tint"
    nt.links.new(at.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    me.materials.append(m)
    ob = bpy.data.objects.new("sc_boxes", me)
    coll.objects.link(ob)
    return ob


def _roof(R, coll):
    if not R:
        return None
    pos, colr, uv = R["pos"], R["col"], R["uv"]
    me = bpy.data.meshes.new("sc_roofs")
    nv = len(pos) // 3
    verts = [_to_b(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]) for i in range(nv)]
    faces = [(i, i + 1, i + 2) for i in range(0, nv, 3)]
    me.from_pydata(verts, [], faces)
    cl = me.color_attributes.new("rcol", "FLOAT_COLOR", "CORNER")
    cl.data.foreach_set("color", [c for i in range(nv) for c in (colr[i * 3], colr[i * 3 + 1], colr[i * 3 + 2], 1.0)])
    ul = me.uv_layers.new(name="UVMap")
    ul.data.foreach_set("uv", [c for i in range(nv) for c in (uv[i * 2], uv[i * 2 + 1])])
    m = bpy.data.materials.get("sc_roof") or bpy.data.materials.new("sc_roof")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "rcol"
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.get("rooftile.png") or bpy.data.images.load(os.path.join(os.path.dirname(__file__), "..", "textures", "rooftile.png"))
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs[0].default_value = 1.0
    nt.links.new(vc.outputs["Color"], mul.inputs[6])
    nt.links.new(tex.outputs["Color"], mul.inputs[7])
    nt.links.new(mul.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.75
    me.materials.append(m)
    ob = bpy.data.objects.new("sc_roofs", me)
    coll.objects.link(ob)
    return ob


def _world_overcast(sc, sun_elev=38.0, sun_az=145.0, overcast=0.8):
    w = bpy.data.worlds.get("SH Overcast") or bpy.data.worlds.new("SH Overcast")
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    # an overcast dome: bright grey zenith, lighter horizon haze
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.62, 0.64, 0.66, 1)
    cr.elements[1].position = 0.5
    cr.elements[1].color = (0.42, 0.45, 0.5, 1)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nrm = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Normal"], nrm.inputs[0])
    nt.links.new(nrm.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.85
    nt.links.new(bg.outputs[0], out.inputs[0])
    sc.world = w
    sun = bpy.data.objects.get("SH Sun")
    if not sun:
        sun = bpy.data.objects.new("SH Sun", bpy.data.lights.new("SH Sun", "SUN"))
        sc.collection.objects.link(sun)
    elif sun.name not in sc.collection.objects:
        sc.collection.objects.link(sun)
    sun.data.energy = 3.4 * (1 - overcast * 0.5)
    sun.data.angle = math.radians(4 + 14 * overcast)
    sun.data.color = (1.0, 0.96, 0.9)
    sun.rotation_euler = (math.radians(90 - sun_elev), 0, math.radians(sun_az))
    return sun


def _camera(sc, name, pos, target, lens=24):
    cam = bpy.data.objects.get(name)
    if not cam:
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        sc.collection.objects.link(cam)
    cam.data.lens = lens
    cam.data.clip_end = 6000
    cam.location = pos
    d = [target[i] - pos[i] for i in range(3)]
    yaw = math.atan2(d[1], d[0]) - math.pi / 2
    pitch = math.atan2(d[2], math.hypot(d[0], d[1]))
    cam.rotation_euler = (math.pi / 2 + pitch, 0, yaw)
    return cam


def build(dump_path, scene_name="SH Showcase"):
    global GAME_TO_B
    D = json.load(open(dump_path, encoding="utf-8"))
    ox, oz = D["street"]
    gy = D["ground"]
    GAME_TO_B = (ox, oz, gy)
    sc = get_scene(scene_name)
    coll = get_coll("showcase_" + D["map"], sc.collection, clear=True)
    # the kit collections must be in this scene's library (hidden) for Object Info
    mats = [
        mat("sc_lot", "concrete", (0.55, 0.54, 0.51), 0.95),
        mat("sc_sidewalk", "pavers", (0.68, 0.66, 0.62), 0.9),
        mat("sc_road", "concrete", (0.11, 0.11, 0.115), 0.85, tile=4),
        mat("sc_lawn", "plaster", (0.16, 0.24, 0.09), 0.95, tile=3),
    ]
    _terrain(D["terrain"], coll, mats)
    _boxes(D["boxes"], coll)
    _roof(D["roof"], coll)
    ng = _instancer_group()
    # module objects are found by name
    made = 0
    missing = set()
    by_key = {}
    for p in D["place"]:
        s = p["s"]
        if s in ("props", "castle"):
            name = f"{s}__{p['m']}__L0"
        else:
            name = f"{p['ks']}__{p['m']}__L0" if "ks" in p else None
        if not name:
            continue
        by_key.setdefault(name, []).append(p)
    for name, lst in by_key.items():
        mod = bpy.data.objects.get(name)
        if not mod:
            missing.add(name)
            continue
        pts = []
        for p in lst:
            t = p.get("tint")
            if isinstance(t, (int, float)):
                k = t
                t = [0.85, 0.85, 0.85] if k < 0.25 else [0.05, 0.05, 0.06] if k < 0.45 else [0.45, 0.46, 0.48] if k < 0.6 else [0.5, 0.06, 0.05] if k < 0.72 else [0.08, 0.16, 0.35] if k < 0.84 else [0.6, 0.55, 0.45]
            pts.append((_to_b(p["x"], p["y"], p["z"]), p["ry"], (p["sx"], p.get("sz", 1.0), p["sy"]), t or [1, 1, 1]))
        ob = _points("sc_" + name, coll, pts)
        # one copy of the instancer per module, its Object Info pointing at it
        g = bpy.data.node_groups.get("SH_Inst_" + name) or ng.copy()
        g.name = "SH_Inst_" + name
        oi = next(n for n in g.nodes if n.bl_idname == "GeometryNodeObjectInfo")
        for l in list(oi.inputs["Object"].links):
            g.links.remove(l)
        oi.inputs["Object"].default_value = mod
        mo = ob.modifiers.new("instances", "NODES")
        mo.node_group = g
        made += len(pts)
    sun = _world_overcast(sc, overcast=0.75 if D["map"] == "harbour" else 0.35)
    log("showcase", D["map"], "instances", made, "missing", sorted(missing)[:10])
    return D, sc


def cameras(D, sc):
    """The same review poses as the in-game screenshots."""
    gb = lambda dx, h, dz: (dx, -dz, h)
    cams = {
        "street": _camera(sc, "CAM street", gb(2.5, 1.7, 8), gb(1, 6, 80), 22),
        "chase": _camera(sc, "CAM chase", gb(-4, 24, -30), gb(0, 14, 60), 24),
        "low": _camera(sc, "CAM low", gb(-60, 70, -90), gb(0, 10, 40), 28),
        "aerial": _camera(sc, "CAM aerial", gb(-170, 190, -210), gb(0, 0, 0), 30),
    }
    return cams


def render(sc, cam, path, res=(1600, 900), samples=48):
    sc.camera = cam
    r = sc.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x, r.resolution_y = res
    r.resolution_percentage = 100
    try:
        sc.eevee.taa_render_samples = samples
        sc.eevee.use_shadows = True
    except Exception:
        pass
    r.image_settings.file_format = "PNG"
    r.filepath = path
    bpy.ops.render.render(write_still=True, scene=sc.name)
    return path
