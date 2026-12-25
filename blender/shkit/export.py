# Strike Horizon environment kit - export to the game.
#   public/kits/kit.glb        every module (styles, castle, props) at LOD0/LOD1,
#                              Draco compressed; mesh names "<style>__<module>__L<lod>"
#   public/kits/kit_atlas.jpg  the baked tiling textures packed 4 x 4 (512 px cells)
#   public/kits/kit.json       per material: atlas cell, colour, roughness,
#                              metalness, emission, tint slot; per style: module list
import bpy, os, json
import numpy as np
from .core import KIT_DIR, TEX_DIR, TEXTURES, log

CELL = 512
GRID = 4


def build_atlas():
    names = sorted(TEXTURES.keys())
    assert len(names) <= GRID * GRID
    S = CELL * GRID
    atlas = np.zeros((S, S, 4), dtype=np.float32)
    atlas[..., 3] = 1.0
    cells = {}
    for k, name in enumerate(names):
        img = bpy.data.images.load(os.path.join(TEX_DIR, name + ".png"), check_existing=False)
        if img.size[0] != CELL:
            img.scale(CELL, CELL)
        px = np.array(img.pixels[:], dtype=np.float32).reshape(CELL, CELL, 4)
        bpy.data.images.remove(img)
        cx, cy = k % GRID, k // GRID
        # Blender pixel rows run bottom-up; atlas cell (cx, cy) counts from the top
        y0 = S - (cy + 1) * CELL
        atlas[y0:y0 + CELL, cx * CELL:(cx + 1) * CELL] = px
        cells[name] = k
    out = bpy.data.images.get("kit_atlas") or bpy.data.images.new("kit_atlas", S, S, alpha=False)
    if out.size[0] != S:
        out.scale(S, S)
    out.pixels.foreach_set(atlas.ravel())
    path = os.path.join(KIT_DIR, "kit_atlas.jpg")
    sc = bpy.context.scene
    st = sc.render.image_settings
    old = (st.file_format, st.quality, st.color_mode)
    st.file_format = "JPEG"
    st.quality = 88
    st.color_mode = "RGB"
    out.save_render(path, scene=sc)
    st.file_format, st.quality, st.color_mode = old
    log("atlas", path, os.path.getsize(path) // 1024, "KB")
    return cells


def export(collection_names):
    os.makedirs(KIT_DIR, exist_ok=True)
    cells = build_atlas()
    # the terrain paves town streets with two of the baked textures
    import shutil
    shutil.copyfile(os.path.join(TEX_DIR, "pavers.png"), os.path.join(KIT_DIR, "pavers.png"))
    shutil.copyfile(os.path.join(TEX_DIR, "concrete.png"), os.path.join(KIT_DIR, "asphalt.png"))
    obs = []
    for cn in collection_names:
        obs += [o for o in bpy.data.collections[cn].objects if o.type == "MESH" and "sh_module" in o]
    mats, styles = {}, {}
    for o in obs:
        styles.setdefault(o["sh_style"], set()).add(o["sh_module"])
        for m in o.data.materials:
            if m and m.name not in mats:
                tex = m.get("sh_tex", "")
                mats[m.name] = {
                    "cell": cells.get(tex, -1),
                    "tile": float(m.get("tile_m", 1.0)),
                    "color": [round(c, 4) for c in m.get("sh_color", list(m.diffuse_color)[:3])],
                    "rough": round(float(m.get("sh_rough", 0.8)), 3),
                    "metal": round(float(m.get("sh_metal", 0.0)), 3),
                    "emit": [round(c, 3) for c in m.get("sh_emit", [0, 0, 0])],
                    "tint": m.get("sh_tint", ""),
                    "glass": m.name in ("glass",),
                }
    # export with every module at the origin and visible; the game reads the
    # mesh data only (node transforms are ignored)
    saved = []
    for o in obs:
        saved.append((o, tuple(o.location), o.hide_get(), o.hide_viewport, o.hide_render))
        o.location = (0, 0, 0)
        o.hide_set(False)
        o.hide_viewport = False
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    path = os.path.join(KIT_DIR, "kit.glb")
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, use_active_scene=True, export_yup=True,
        export_apply=False, export_materials="EXPORT", export_image_format="NONE", export_normals=True,
        export_texcoords=True, export_attributes=False, export_extras=False,
        export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6,
        export_draco_position_quantization=14, export_draco_normal_quantization=10,
        export_draco_texcoord_quantization=12,
    )
    for o, loc, h, hv, hr in saved:
        o.location = loc
        o.hide_set(h)
        o.hide_viewport = hv
        o.hide_render = hr
    manifest = {
        "version": 1,
        "atlas": {"file": "kit_atlas.jpg", "grid": GRID, "cell": CELL},
        "materials": mats,
        "styles": {k: sorted(v) for k, v in styles.items()},
        # mesh primitives keep their material by slot order; list per mesh
        "meshes": {o.name: [m.name for m in o.data.materials] for o in obs},
    }
    json.dump(manifest, open(os.path.join(KIT_DIR, "kit.json"), "w"), indent=1)
    log("exported", len(obs), "modules", os.path.getsize(path) // 1024, "KB")
    return path
