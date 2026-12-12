# Aurora Bay - a hand-built waterfront metropolis for Strike Horizon.
#
# Run inside Blender (through the Blender MCP add-on socket, or
# `blender -b -P blender/aurora_bay_city.py`). It builds the whole city in the
# "Aurora Bay" scene - generated facade/ground textures, towers, landmarks,
# streets, parks, quays and bridges - then exports
#   public/cities/aurora-bay.glb        (Draco-compressed city model)
#   src/world/cities/auroraBayData.js   (collision boxes, trees, lamps, traffic)
#
# Coordinates: Blender X = game x (east), Blender Y = -game z, Blender Z = up.
# The geography functions below are mirrored in src/world/cities/auroraBayGeo.js
# and must stay identical.
import bpy, math, random, os, json, base64, time
import numpy as np

T0 = time.time()
PROJECT = r"D:\Flight simulator\Flight-Simulator\Flight-Simulator-claude-laughing-lamport-3k8dcx"
GLB_PATH = os.path.join(PROJECT, "public", "cities", "aurora-bay.glb")
DATA_PATH = os.path.join(PROJECT, "src", "world", "cities", "auroraBayData.js")
# export only from a background Blender (blender -b -P ...); in the GUI it just builds the scene
DO_EXPORT = globals().get("DO_EXPORT", bpy.app.background)
CITY_Y = 6.0
TILE = 2200.0
SKY_H = 55.0
SHOP_H = 4.5
rng = random.Random(2027)
R = rng.random
LOG = []


def log(*a):
    s = " ".join(str(x) for x in a)
    LOG.append(f"[{time.time() - T0:6.1f}s] {s}")
    print(LOG[-1])


# ---------------------------------------------------------------------------
# Geography (game coordinates x, z)  -- keep in sync with auroraBayGeo.js
# ---------------------------------------------------------------------------
def sstep(a, b, x):
    t = (x - a) / (b - a)
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    return t * t * (3 - 2 * t)


def coastZ(x):
    return 2300 - 650 * math.exp(-((x - 700) / 2000) ** 2) + 180 * math.sin(x / 1300 + 0.4)


def coastDz(x):
    return 650 * math.exp(-((x - 700) / 2000) ** 2) * 2 * (x - 700) / 4e6 + 180 / 1300 * math.cos(x / 1300 + 0.4)


def riverX(z):
    return 1350 + 220 * math.sin(z / 1400) + 90 * math.sin(z / 520 + 1.0)


def riverDx(z):
    return 220 / 1400 * math.cos(z / 1400) + 90 / 520 * math.cos(z / 520 + 1.0)


def riverHW(z):
    return 62 + 55 * sstep(600, 1900, z)


OCX, OCZ, ORX, ORZ = 400.0, -500.0, 4300.0, 3100.0


def outlineSD(x, z):
    u = abs((x - OCX) / ORX)
    v = abs((z - OCZ) / ORZ)
    return (1 - (u ** 3 + v ** 3) ** (1 / 3)) * 3100


def coastSD(x, z):
    return (coastZ(x) - z) / math.sqrt(1 + coastDz(x) ** 2)


def riverSD(x, z):
    return (abs(x - riverX(z)) - riverHW(z)) / math.sqrt(1 + riverDx(z) ** 2)


# Reclaimed land in the bay for Aurora Bay Airport (runway 09/27 at
# x=-1600, z=2750): a rounded rectangle, > 0 inside.
LF_CX, LF_CZ, LF_HX, LF_HZ, LF_R = -1600.0, 2560.0, 1950.0, 710.0, 150.0
AIRPORT = (-1600.0, 2750.0, 90.0)


def landfillSD(x, z):
    qx = abs(x - LF_CX) - LF_HX + LF_R
    qz = abs(z - LF_CZ) - LF_HZ + LF_R
    outside = math.hypot(max(qx, 0.0), max(qz, 0.0)) + min(max(qx, qz), 0.0) - LF_R
    return -outside


def naturalSD(x, z):
    return min(coastSD(x, z), riverSD(x, z))


def waterSD(x, z):
    return max(naturalSD(x, z), landfillSD(x, z))


def citySD(x, z):
    return max(outlineSD(x, z), landfillSD(x, z))


def in_airport(x, z, margin=0.0):
    # the airfield: everything on the reclaimed land south of the old shore
    return landfillSD(x, z) > -margin and z > 1880 - margin


ISLAND = (600.0, 3700.0, 320.0)  # lighthouse island (game x, z, radius); flat top at 12 m


# Blender-coordinate wrappers
def wsd(X, Y):
    return waterSD(X, -Y)


def osd(X, Y):
    return citySD(X, -Y)


def airport(X, Y, margin=0.0):
    return in_airport(X, -Y, margin)


def west_of_river(X, Y):
    return X < riverX(-Y)


# ---------------------------------------------------------------------------
# Procedural textures (numpy)
# ---------------------------------------------------------------------------
def vnoise(H, W, cy, cx, seed, octaves=1):
    g = np.random.default_rng(seed)
    out = np.zeros((H, W), np.float32)
    amp, tot = 1.0, 0.0
    for _ in range(octaves):
        grid = g.random((cy, cx)).astype(np.float32)
        yi = np.arange(H) * cy / H
        xi = np.arange(W) * cx / W
        y0 = np.floor(yi).astype(int); ty = yi - y0; y1 = (y0 + 1) % cy
        x0 = np.floor(xi).astype(int); tx = xi - x0; x1 = (x0 + 1) % cx
        ty = ty * ty * (3 - 2 * ty); tx = tx * tx * (3 - 2 * tx)
        rows = grid[y0] * (1 - ty)[:, None] + grid[y1] * ty[:, None]
        full = rows[:, x0] * (1 - tx)[None, :] + rows[:, x1] * tx[None, :]
        out += full * amp
        tot += amp
        amp *= 0.5
        cy *= 2
        cx *= 2
    return out / tot


def cellgrid(H, W, ny, nx):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    gy = yy / H * ny
    gx = xx / W * nx
    cy = np.floor(gy).astype(int)
    cx = np.floor(gx).astype(int)
    return gx - cx, gy - cy, cx, cy


def band(f, a, b, soft=0.004):
    return np.clip((f - a) / soft + 0.5, 0, 1) * np.clip((b - f) / soft + 0.5, 0, 1)


def cellrand(cx, cy, seed, salt=0):
    h = (cx * 73856093) ^ (cy * 19349663) ^ (seed * 83492791 + salt * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return ((h & 0xFFFFFF).astype(np.float32)) / float(0xFFFFFF)


def rgb(*c):
    return np.array(c, np.float32)


def put(img, mask, col):
    m = mask[..., None]
    return img * (1 - m) + col * m


IMAGES = {}


def make_image(name, arr, non_color=False):
    H, W, _ = arr.shape
    old = bpy.data.images.get(name)
    if old:
        bpy.data.images.remove(old)
    img = bpy.data.images.new(name, W, H, alpha=False)
    px = np.ones((H, W, 4), np.float32)
    px[..., :3] = np.clip(arr, 0, 1)
    img.pixels.foreach_set(px.ravel())
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    img.pack()
    IMAGES[name] = img
    return img


def orm(rough, metal):
    H, W = rough.shape
    a = np.ones((H, W, 3), np.float32)
    a[..., 1] = rough
    a[..., 2] = metal
    return a


def lit_rooms(cx, cy, seed, frac, group=3):
    # offices lit in runs of neighbouring bays on each floor
    room = (cx // group)
    on = cellrand(room, cy, seed, 1) < frac
    warm = cellrand(room, cy, seed, 2)
    level = 0.55 + 0.45 * cellrand(room, cy, seed, 3)
    col = np.where((warm < 0.72)[..., None], rgb(1.0, 0.78, 0.5), rgb(0.78, 0.88, 1.0))
    return on, col, level


def tex_glass():
    S = 1024
    fx, fy, cx, cy = cellgrid(S, S, 8, 8)
    n = vnoise(S, S, 8, 8, 11, 3)
    pane = 0.82 + 0.3 * cellrand(cx, cy, 5) + 0.12 * (n - 0.5)
    sky = 0.88 + 0.22 * (fy[..., None] * 0.0 + (1 - fy)[..., None] * 0.3)
    col = rgb(0.46, 0.56, 0.62) * pane[..., None] * sky
    spandrel = band(fy, -1, 0.15)
    mull = np.maximum(band(fx, -1, 0.025), band(fx, 0.975, 2))
    tran = band(fy, 0.15, 0.175)
    col = put(col, spandrel, rgb(0.24, 0.28, 0.31))
    col = put(col, np.maximum(mull, tran), rgb(0.62, 0.64, 0.66))
    rough = np.full((S, S), 0.07, np.float32) + 0.05 * n
    metal = np.full((S, S), 0.92, np.float32)
    rough = np.where(spandrel > 0.5, 0.3, rough); metal = np.where(spandrel > 0.5, 0.75, metal)
    rough = np.where(np.maximum(mull, tran) > 0.5, 0.35, rough); metal = np.where(np.maximum(mull, tran) > 0.5, 1.0, metal)
    on, lc, lev = lit_rooms(cx, cy, 21, 0.42)
    inner = (1 - spandrel) * (1 - mull) * (1 - tran)
    glow = on * lev * (0.55 + 0.45 * fy) * inner
    emit = lc * glow[..., None]
    return col, orm(rough, metal), emit


def tex_office():
    S = 1024
    fx, fy, cx, cy = cellgrid(S, S, 8, 8)
    n = vnoise(S, S, 16, 16, 12, 3)
    wall = rgb(0.8, 0.79, 0.76) * (0.9 + 0.2 * n)[..., None]
    win = band(fy, 0.3, 0.86)
    mull = band(np.abs(fx - 0.5), -1, 0.012) + band(fx, -1, 0.012) + band(fx, 0.988, 2)
    sill = band(fy, 0.26, 0.3)
    gl = rgb(0.12, 0.15, 0.18) * (0.8 + 0.5 * cellrand(cx, cy, 7) + 0.2 * fy)[..., None]
    col = put(wall, sill, rgb(0.55, 0.55, 0.54))
    col = put(col, win, gl)
    col = put(col, np.clip(mull, 0, 1) * win, rgb(0.35, 0.36, 0.38))
    rough = np.where(win > 0.5, 0.1, 0.78).astype(np.float32)
    metal = np.where(win > 0.5, 0.75, 0.0).astype(np.float32)
    on, lc, lev = lit_rooms(cx, cy, 22, 0.38)
    emit = lc * (on * lev * win * (1 - np.clip(mull, 0, 1)))[..., None]
    return col, orm(rough, metal), emit


def tex_stone():
    S = 1024
    fx, fy, cx, cy = cellgrid(S, S, 8, 8)
    n = vnoise(S, S, 32, 32, 13, 4)
    wall = rgb(0.76, 0.71, 0.62) * (0.88 + 0.22 * n)[..., None]
    joints = band((fy * 4) % 1, -1, 0.02) + band((fx * 2 + 0.5 * ((fy * 4).astype(int) % 2)) % 1, -1, 0.01)
    wall = wall * (1 - 0.08 * np.clip(joints, 0, 1))[..., None]
    win = band(fx, 0.28, 0.72) * band(fy, 0.22, 0.82)
    frame = win * (1 - band(fx, 0.31, 0.69) * band(fy, 0.25, 0.79))
    shadow = win * (band(fy, 0.7, 0.82) + band(fx, 0.28, 0.36)).clip(0, 1)
    gl = rgb(0.16, 0.2, 0.24) * (0.8 + 0.5 * cellrand(cx, cy, 8) + 0.3 * fy)[..., None]
    col = put(wall, win, gl)
    col = col * (1 - 0.45 * shadow)[..., None]
    col = put(col, frame, rgb(0.85, 0.83, 0.78))
    col = put(col, band(fy, 0.16, 0.22) * band(fx, 0.25, 0.75), rgb(0.86, 0.82, 0.74))
    glass = win * (1 - frame)
    rough = np.where(glass > 0.5, 0.12, 0.85).astype(np.float32)
    metal = np.where(glass > 0.5, 0.6, 0.0).astype(np.float32)
    on, lc, lev = lit_rooms(cx, cy, 23, 0.36, 1)
    emit = lc * (on * lev * glass)[..., None]
    return col, orm(rough, metal), emit


def tex_brick():
    S = 1024
    fx, fy, cx, cy = cellgrid(S, S, 8, 8)
    n = vnoise(S, S, 64, 64, 14, 3)
    bx = ((fx * 10 + 0.5 * ((fy * 30).astype(int) % 2)) % 1)
    by = (fy * 30) % 1
    brick = rgb(0.56, 0.31, 0.23) * (0.8 + 0.35 * n + 0.15 * cellrand((fx * 10 + cx * 10).astype(int), (fy * 30 + cy * 30).astype(int), 4))[..., None]
    mortar = np.maximum(band(by, -1, 0.12), band(bx, -1, 0.05))
    col = put(brick, mortar * 0.7, rgb(0.62, 0.58, 0.52))
    win = band(fx, 0.3, 0.7) * band(fy, 0.25, 0.8)
    frame = win * (1 - band(fx, 0.33, 0.67) * band(fy, 0.28, 0.77))
    cross = win * band(np.abs(fx - 0.5), -1, 0.012)
    lintel = band(fx, 0.27, 0.73) * band(fy, 0.8, 0.86)
    sill = band(fx, 0.28, 0.72) * band(fy, 0.21, 0.25)
    gl = rgb(0.14, 0.17, 0.2) * (0.8 + 0.6 * cellrand(cx, cy, 9) + 0.2 * fy)[..., None]
    curtain = (cellrand(cx, cy, 10) > 0.6) * band(fy, 0.6, 0.77)
    col = put(col, win, gl)
    col = put(col, curtain * win, rgb(0.75, 0.7, 0.6))
    col = put(col, np.clip(frame + cross, 0, 1), rgb(0.9, 0.9, 0.88))
    col = put(col, np.maximum(lintel, sill), rgb(0.78, 0.74, 0.68))
    glass = win * (1 - np.clip(frame + cross, 0, 1))
    rough = np.where(glass > 0.5, 0.12, 0.9).astype(np.float32)
    metal = np.where(glass > 0.5, 0.5, 0.0).astype(np.float32)
    on, lc, lev = lit_rooms(cx, cy, 24, 0.4, 1)
    emit = lc * (on * lev * glass * (1 - curtain * 0.5))[..., None]
    return col, orm(rough, metal), emit


def tex_plaster():
    S = 1024
    fx, fy, cx, cy = cellgrid(S, S, 8, 8)
    n = vnoise(S, S, 32, 32, 15, 4)
    wall = rgb(0.9, 0.87, 0.8) * (0.9 + 0.16 * n)[..., None]
    cornice = band(fy, 0.93, 1.01)
    wall = put(wall, cornice, rgb(0.95, 0.94, 0.9))
    wall = wall * (1 - 0.12 * band(fy, 0.9, 0.93))[..., None]
    win = band(fx, 0.34, 0.66) * band(fy, 0.24, 0.8)
    frame = win * (1 - band(fx, 0.36, 0.64) * band(fy, 0.26, 0.78))
    shut_c = np.where((cellrand(cx // 8, cy // 8, 3) > 0.5)[..., None], rgb(0.3, 0.42, 0.34), rgb(0.42, 0.44, 0.46))
    shutter = (band(fx, 0.22, 0.33) + band(fx, 0.67, 0.78)) * band(fy, 0.24, 0.8) * (cellrand(cx, cy, 11) > 0.35)
    slat = 1 - 0.25 * band((fy * 40) % 1, -1, 0.3)
    gl = rgb(0.13, 0.16, 0.19) * (0.8 + 0.6 * cellrand(cx, cy, 12) + 0.2 * fy)[..., None]
    col = put(wall, win, gl)
    col = put(col, frame, rgb(0.95, 0.95, 0.93))
    col = put(col, shutter, shut_c * slat[..., None])
    glass = win * (1 - frame)
    rough = np.where(glass > 0.5, 0.12, 0.92).astype(np.float32)
    metal = np.where(glass > 0.5, 0.45, 0.0).astype(np.float32)
    on, lc, lev = lit_rooms(cx, cy, 25, 0.42, 1)
    emit = lc * (on * lev * glass)[..., None]
    return col, orm(rough, metal), emit


def tex_house():
    S = 512
    fx, fy, cx, cy = cellgrid(S, S, 4, 4)
    n = vnoise(S, S, 16, 16, 16, 3)
    siding = rgb(0.9, 0.88, 0.84) * (0.92 + 0.12 * n)[..., None] * (1 - 0.12 * band((fy * 14) % 1, -1, 0.12))[..., None]
    win = band(fx, 0.3, 0.7) * band(fy, 0.32, 0.78) * (cellrand(cx, cy, 13) > 0.25)
    frame = win * (1 - band(fx, 0.33, 0.67) * band(fy, 0.35, 0.75))
    cross = win * np.maximum(band(np.abs(fx - 0.5), -1, 0.015), band(np.abs(fy - 0.55), -1, 0.012))
    door = (cy % 2 == 0) * (cx % 4 == 1) * band(fx, 0.4, 0.62) * band(fy, -1, 0.68)
    gl = rgb(0.12, 0.15, 0.18) * (0.9 + 0.4 * fy)[..., None]
    col = put(siding, win, gl)
    col = put(col, np.clip(frame + cross, 0, 1), rgb(0.97, 0.97, 0.96))
    col = put(col, door, rgb(0.42, 0.26, 0.16))
    glass = win * (1 - np.clip(frame + cross, 0, 1))
    rough = np.where(glass > 0.5, 0.15, 0.85).astype(np.float32)
    metal = np.zeros((S, S), np.float32)
    on = cellrand(cx, cy, 26) < 0.45
    emit = rgb(1.0, 0.76, 0.46) * (on * glass * 0.8)[..., None]
    return col, orm(rough, metal), emit


def tex_warehouse():
    S = 512
    fx, fy, cx, cy = cellgrid(S, S, 4, 4)
    n = vnoise(S, S, 16, 16, 17, 3)
    rib = 0.82 + 0.18 * np.sin(fx * math.pi * 2 * 10) ** 2
    col = rgb(0.72, 0.74, 0.76) * (rib * (0.9 + 0.15 * n))[..., None]
    door = (cy % 4 == 0) * (cx % 2 == 0) * band(fx, 0.1, 0.9) * band(fy, -1, 0.88)
    slats = 1 - 0.18 * band((fy * 18) % 1, -1, 0.15)
    col = put(col, door, rgb(0.5, 0.52, 0.5) * slats[..., None])
    winb = (cy % 4 == 2) * band(fy, 0.55, 0.85) * band(fx, 0.05, 0.95)
    col = put(col, winb, rgb(0.3, 0.36, 0.4))
    rough = np.where(winb > 0.5, 0.2, 0.5).astype(np.float32)
    metal = np.where(winb > 0.5, 0.5, 0.65).astype(np.float32)
    emit = rgb(0.9, 0.95, 1.0) * (winb * 0.5 * (cellrand(cx, cy, 27) < 0.5))[..., None]
    return col, orm(rough, metal), emit


def tex_shop():
    H, W = 256, 1024
    fx, fy, cx, cy = cellgrid(H, W, 1, 8)
    n = vnoise(H, W, 8, 32, 18, 3)
    wall = rgb(0.68, 0.64, 0.58) * (0.9 + 0.2 * n)[..., None]
    glass = band(fx, 0.06, 0.94) * band(fy, 0.04, 0.6)
    mull = glass * (band(np.abs(fx - 0.35), -1, 0.006) + band(np.abs(fx - 0.7), -1, 0.006)).clip(0, 1)
    k = cellrand(cx, cy, 19)
    brand = np.stack([0.3 + 0.6 * cellrand(cx, cy, 30), 0.15 + 0.5 * cellrand(cx, cy, 31), 0.1 + 0.6 * cellrand(cx, cy, 32)], -1).astype(np.float32)
    sign = band(fx, 0.1, 0.9) * band(fy, 0.68, 0.82)
    awn = (k > 0.45) * band(fy, 0.6, 0.67) * band(fx, 0.04, 0.96)
    stripes = band((fx * 24) % 1, -1, 0.5)
    interior = rgb(0.16, 0.14, 0.12) + rgb(0.25, 0.2, 0.14) * vnoise(H, W, 4, 64, 33, 2)[..., None] * fy[..., None]
    col = put(wall, glass, interior)
    col = put(col, mull, rgb(0.2, 0.2, 0.22))
    col = put(col, sign, brand * 0.9)
    col = put(col, awn, brand * (0.7 + 0.3 * stripes)[..., None] + (1 - stripes)[..., None] * 0.25)
    rough = np.where(glass > 0.5, 0.08, 0.8).astype(np.float32)
    metal = np.where(glass > 0.5, 0.6, 0.0).astype(np.float32)
    emit = rgb(1.0, 0.86, 0.62) * (glass * (1 - mull) * (0.5 + 0.5 * k))[..., None] + brand * 1.3 * sign[..., None]
    return col, orm(rough, metal), emit


def tex_roof_flat():
    S = 1024
    n = vnoise(S, S, 16, 16, 40, 5)
    n2 = vnoise(S, S, 4, 4, 41, 2)
    fx, fy, cx, cy = cellgrid(S, S, 16, 16)
    seams = np.maximum(band(fx, -1, 0.02), band(fy, -1, 0.02))
    col = rgb(0.5, 0.49, 0.47) * (0.75 + 0.35 * n + 0.15 * (n2 - 0.5))[..., None]
    col = col * (1 - 0.15 * seams)[..., None]
    patch = (vnoise(S, S, 6, 6, 42, 1) > 0.62)
    col = put(col, patch.astype(np.float32), rgb(0.34, 0.34, 0.35) * (0.85 + 0.2 * n)[..., None])
    rough = np.full((S, S), 0.9, np.float32)
    return col, orm(rough, np.zeros((S, S), np.float32)), None


def tex_roof_tile():
    S = 512
    fx, fy, cx, cy = cellgrid(S, S, 24, 16)
    n = vnoise(S, S, 16, 16, 43, 3)
    shade = 0.62 + 0.38 * fy
    off = ((fx + 0.5 * (cy % 2)) % 1)
    gap = band(off, -1, 0.06)
    col = rgb(0.86, 0.86, 0.86) * (shade * (0.88 + 0.18 * n) * (1 - 0.3 * gap) * (0.9 + 0.2 * cellrand(cx, cy, 44)))[..., None]
    rough = np.full((S, S), 0.75, np.float32)
    return col, orm(rough, np.zeros((S, S), np.float32)), None


def tex_road(width, lanes_each, median):
    # u across the carriageway (0..1 over `width` m), v along it (1 tile = 40 m)
    H, W = 1024, 512
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / W * width
    v = yy / H * 40.0
    n = vnoise(H, W, 32, 16, 50, 4)
    col = rgb(0.4, 0.405, 0.41) * (0.86 + 0.25 * n)[..., None]
    wear = vnoise(H, W, 4, 2, 51, 2)
    col = col * (0.95 + 0.1 * wear)[..., None]
    paint = np.zeros((H, W), np.float32)
    yellow = np.zeros((H, W), np.float32)
    lw = 0.15
    if median:  # one-way carriageway: edge lines and lane dashes
        paint += band(u, 0.5, 0.5 + lw * 2, 0.05) + band(u, width - 0.5 - lw * 2, width - 0.5, 0.05)
        lane = (width - 1.0) / lanes_each
        for k in range(1, lanes_each):
            c = 0.5 + k * lane
            paint += band(u, c - lw, c + lw, 0.05) * band((v % 12) / 12, -1, 0.5, 0.01)
    else:
        c = width / 2
        yellow += band(u, c - 0.35, c - 0.12, 0.05) + band(u, c + 0.12, c + 0.35, 0.05)
        paint += band(u, 2.4 - lw, 2.4 + lw, 0.05) + band(u, width - 2.4 - lw, width - 2.4 + lw, 0.05)
        for s in (-1, 1):
            d = c + s * 3.6
            paint += band(u, d - lw, d + lw, 0.05) * band((v % 12) / 12, -1, 0.5, 0.01)
    paint = np.clip(paint, 0, 1) * (0.75 + 0.25 * wear)
    col = put(col, paint, rgb(0.9, 0.9, 0.88))
    col = put(col, np.clip(yellow, 0, 1) * 0.9, rgb(0.92, 0.75, 0.2))
    # tyre tracks
    rough = np.full((H, W), 0.88, np.float32) - 0.25 * paint
    return col, orm(rough, np.zeros((H, W), np.float32)), None


def tex_crosswalk():
    H, W = 256, 512
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    n = vnoise(H, W, 8, 16, 52, 3)
    col = rgb(0.4, 0.405, 0.41) * (0.86 + 0.25 * n)[..., None]
    stripe = band((xx / W * 10) % 1, 0.15, 0.85, 0.02) * band(yy / H, 0.08, 0.92, 0.02)
    col = put(col, stripe * (0.8 + 0.2 * n), rgb(0.92, 0.92, 0.9))
    return col, orm(np.full((H, W), 0.85, np.float32), np.zeros((H, W), np.float32)), None


def tex_asphalt():
    S = 512
    n = vnoise(S, S, 32, 32, 53, 4)
    col = rgb(0.4, 0.405, 0.41) * (0.86 + 0.25 * n)[..., None]
    return col, orm(np.full((S, S), 0.9, np.float32), np.zeros((S, S), np.float32)), None


def tex_sidewalk():
    S = 512
    fx, fy, cx, cy = cellgrid(S, S, 8, 8)
    n = vnoise(S, S, 32, 32, 54, 3)
    col = rgb(0.66, 0.65, 0.62) * (0.9 + 0.12 * n + 0.08 * cellrand(cx, cy, 55))[..., None]
    joint = np.maximum(band(fx, -1, 0.03), band(fy, -1, 0.03))
    col = col * (1 - 0.25 * joint)[..., None]
    return col, orm(np.full((S, S), 0.85, np.float32), np.zeros((S, S), np.float32)), None


def tex_plaza():
    S = 1024
    fx, fy, cx, cy = cellgrid(S, S, 8, 8)
    n = vnoise(S, S, 32, 32, 56, 4)
    tone = 0.85 + 0.2 * cellrand(cx, cy, 57)
    col = rgb(0.78, 0.75, 0.69) * (tone * (0.92 + 0.12 * n))[..., None]
    joint = np.maximum(band(fx, -1, 0.012), band(fy, -1, 0.012))
    col = col * (1 - 0.3 * joint)[..., None]
    inlay = (cx % 4 == 0) * band(fx, -1, 0.12)
    col = put(col, inlay, rgb(0.45, 0.43, 0.42))
    return col, orm(np.full((S, S), 0.7, np.float32), np.zeros((S, S), np.float32)), None


def tex_grass():
    S = 1024
    n = vnoise(S, S, 8, 8, 58, 6)
    n2 = vnoise(S, S, 64, 64, 59, 2)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    mow = 0.96 + 0.06 * np.sign(np.sin(xx / S * math.pi * 2 * 6))
    col = rgb(0.3, 0.45, 0.17) * ((0.75 + 0.45 * n) * (0.9 + 0.15 * n2) * mow)[..., None]
    col = col + rgb(0.08, 0.05, 0.0) * (n2 > 0.7)[..., None]
    return col, orm(np.full((S, S), 0.95, np.float32), np.zeros((S, S), np.float32)), None


def tex_quay():
    S = 512
    fx, fy, cx, cy = cellgrid(S, S, 8, 4)
    n = vnoise(S, S, 32, 32, 60, 4)
    off = (fx + 0.5 * (cy % 2)) % 1
    col = rgb(0.6, 0.57, 0.52) * (0.85 + 0.2 * n + 0.1 * cellrand(cx, cy, 61))[..., None]
    joint = np.maximum(band(off, -1, 0.03), band(fy, -1, 0.04))
    col = col * (1 - 0.35 * joint)[..., None]
    algae = np.clip(1 - fy * 0.0, 0, 1)
    return col, orm(np.full((S, S), 0.9, np.float32), np.zeros((S, S), np.float32)), None


def tex_helipad():
    S = 512
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    u = xx / S * 2 - 1
    v = yy / S * 2 - 1
    r = np.sqrt(u * u + v * v)
    n = vnoise(S, S, 16, 16, 62, 3)
    col = rgb(0.32, 0.34, 0.33) * (0.9 + 0.15 * n)[..., None]
    ring = band(r, 0.72, 0.8, 0.01)
    col = put(col, ring, rgb(0.95, 0.8, 0.15))
    hbar = (band(u, -0.38, -0.26, 0.01) + band(u, 0.26, 0.38, 0.01)) * band(v, -0.45, 0.45, 0.01) + band(u, -0.3, 0.3, 0.01) * band(v, -0.06, 0.06, 0.01)
    col = put(col, np.clip(hbar, 0, 1), rgb(0.95, 0.95, 0.95))
    return col, orm(np.full((S, S), 0.8, np.float32), np.zeros((S, S), np.float32)), None


def tex_container():
    S = 256
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    rib = 0.8 + 0.2 * np.sin(xx / S * math.pi * 2 * 14) ** 2
    n = vnoise(S, S, 8, 8, 63, 3)
    col = rgb(0.85, 0.85, 0.85) * (rib * (0.88 + 0.2 * n))[..., None]
    return col, orm(np.full((S, S), 0.6, np.float32), np.full((S, S), 0.3, np.float32)), None


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------
# name: (texture fn, tile width m, tile height m, defaults)
MATDEF = {
    "f_glass": (tex_glass, 12.0, 32.0),
    "f_office": (tex_office, 24.0, 30.4),
    "f_stone": (tex_stone, 22.4, 28.8),
    "f_brick": (tex_brick, 25.6, 24.0),
    "f_plaster": (tex_plaster, 25.6, 25.6),
    "f_house": (tex_house, 12.0, 12.0),
    "f_warehouse": (tex_warehouse, 24.0, 16.0),
    "f_shop": (tex_shop, 48.0, SHOP_H),
    "r_flat": (tex_roof_flat, 32.0, 32.0),
    "r_tile": (tex_roof_tile, 8.0, 6.0),
    "g_road": (lambda: tex_road(20.0, 2, False), 20.0, 40.0),
    "g_avenue": (lambda: tex_road(13.0, 3, True), 13.0, 40.0),
    "g_crosswalk": (tex_crosswalk, 20.0, 4.0),
    "g_asphalt": (tex_asphalt, 24.0, 24.0),
    "g_sidewalk": (tex_sidewalk, 8.0, 8.0),
    "g_plaza": (tex_plaza, 16.0, 16.0),
    "g_grass": (tex_grass, 24.0, 24.0),
    "g_quay": (tex_quay, 16.0, 8.0),
    "d_helipad": (tex_helipad, 1.0, 1.0),
    "d_container": (tex_container, 12.0, 2.6),
}
PLAIN = {
    # name: (base colour, roughness, metallic, emission colour or None)
    "m_metal": ((0.62, 0.64, 0.66), 0.4, 0.85, None),
    "m_dark": ((0.12, 0.13, 0.14), 0.5, 0.6, None),
    "m_concrete": ((0.72, 0.71, 0.68), 0.85, 0.0, None),
    "m_white": ((0.92, 0.92, 0.9), 0.35, 0.05, None),
    "m_glass_dark": ((0.1, 0.14, 0.18), 0.06, 0.9, None),
    "m_water": ((0.05, 0.1, 0.12), 0.04, 0.3, None),
    "m_crown": ((0.75, 0.78, 0.8), 0.3, 0.9, (0.8, 0.95, 1.0)),
    "m_crown_warm": ((0.8, 0.75, 0.65), 0.3, 0.9, (1.0, 0.75, 0.45)),
    "m_lamp": ((0.95, 0.9, 0.7), 0.4, 0.0, (1.0, 0.85, 0.55)),
    "m_red": ((0.7, 0.1, 0.08), 0.5, 0.1, None),
    "m_foliage": ((1.0, 1.0, 1.0), 0.9, 0.0, None),
    "m_hull": ((0.95, 0.95, 0.95), 0.3, 0.1, None),
}
MATS = {}


def build_materials():
    for name, (fn, tw, th) in MATDEF.items():
        col, ormap, emit = fn()
        ci = make_image("tx_" + name, col)
        oi = make_image("tx_" + name + "_orm", ormap, non_color=True)
        ei = make_image("tx_" + name + "_emit", emit) if emit is not None else None
        MATS[name] = make_mat(name, ci, oi, ei)
    for name, (c, ro, me, em) in PLAIN.items():
        MATS[name] = make_mat(name, None, None, None, base=c, rough=ro, metal=me, emit_col=em)


def make_mat(name, col_img, orm_img, emit_img, base=(1, 1, 1), rough=0.8, metal=0.0, emit_col=None):
    old = bpy.data.materials.get(name)
    if old:
        bpy.data.materials.remove(old)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = name not in ("m_foliage",)
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    bsdf = N.get("Principled BSDF")
    out = N.get("Material Output")
    bsdf.location = (300, 0)
    out.location = (650, 0)
    vc = N.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    vc.location = (-500, -200)
    mix = N.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    mix.location = (0, 150)
    if col_img:
        t = N.new("ShaderNodeTexImage")
        t.image = col_img
        t.location = (-500, 250)
        L.new(t.outputs["Color"], mix.inputs[6])
    else:
        mix.inputs[6].default_value = (*base, 1.0)
    L.new(vc.outputs["Color"], mix.inputs[7])
    L.new(mix.outputs[2], bsdf.inputs["Base Color"])
    if orm_img:
        t = N.new("ShaderNodeTexImage")
        t.image = orm_img
        t.location = (-500, -450)
        sep = N.new("ShaderNodeSeparateColor")
        sep.location = (-150, -450)
        L.new(t.outputs["Color"], sep.inputs[0])
        L.new(sep.outputs[1], bsdf.inputs["Roughness"])
        L.new(sep.outputs[2], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
    if emit_img:
        t = N.new("ShaderNodeTexImage")
        t.image = emit_img
        t.location = (-500, -750)
        L.new(t.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.0
    elif emit_col:
        bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.0
    return m


# ---------------------------------------------------------------------------
# Mesh accumulation: buckets keyed by (layer, tile i, tile j, material)
# ---------------------------------------------------------------------------
class Bucket:
    __slots__ = ("v", "f", "uv", "col", "nrm")

    def __init__(self):
        self.v = []
        self.f = []
        self.uv = []
        self.col = []
        self.nrm = []


BUCKETS = {}
STATS = {"buildings": 0, "towers": 0}


def tile_of(X, Y):
    return (int(math.floor(X / TILE)), int(math.floor(Y / TILE)))


def bucket(layer, X, Y, mat):
    ti, tj = tile_of(X, Y)
    key = (layer, ti, tj, mat)
    b = BUCKETS.get(key)
    if b is None:
        b = BUCKETS[key] = Bucket()
    return b


def face_normal(p):
    # Newell's method
    nx = ny = nz = 0.0
    n = len(p)
    for i in range(n):
        x0, y0, z0 = p[i]
        x1, y1, z1 = p[(i + 1) % n]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (nx / l, ny / l, nz / l)


def add_face(b, pts, uvs, col, nrms=None):
    base = len(b.v)
    b.v.extend(pts)
    b.f.append(tuple(range(base, base + len(pts))))
    b.uv.extend(uvs)
    b.col.extend([col] * len(pts))
    if nrms is None:
        fn = face_normal(pts)
        b.nrm.extend([fn] * len(pts))
    else:
        b.nrm.extend(nrms)


# ---------------------------------------------------------------------------
# Geometry primitives (Blender coords; polygons CCW seen from +Z)
# ---------------------------------------------------------------------------
def poly_area(poly):
    a = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        a += x0 * y1 - x1 * y0
    return a / 2


def centroid(poly):
    return (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))


def walls(layer, poly, z0, z1, mat, col, cx, cy, u_off=0.0, v_base=None, shop=False, smooth_c=None, top_out=None):
    """Extrude the walls of polygon `poly` from z0 to z1. With `shop`, the
    first SHOP_H metres use the shop-front material. `smooth_c` = centre for
    radial normals (cylinders). `top_out`: polygon at z1 (lofted walls)."""
    top = top_out or poly
    if v_base is None:
        v_base = z0
    per = u_off
    zs = z0
    if shop and z1 - z0 > SHOP_H + 3:
        _wall_band(layer, poly, poly, z0, z0 + SHOP_H, "f_shop", col_shop(), cx, cy, per, z0, smooth_c)
        zs = z0 + SHOP_H
        v_base = zs
    _wall_band(layer, poly, top, zs, z1, mat, col, cx, cy, per, v_base, smooth_c, z0_poly=z0)


def col_shop():
    return (1.0, 1.0, 1.0)


def _wall_band(layer, bot, top, za, zb, mat, col, cx, cy, u_off, v_base, smooth_c, z0_poly=None):
    if mat in MATDEF:
        tw, th = MATDEF[mat][1], MATDEF[mat][2]
    else:
        tw, th = 8.0, 8.0
    b = bucket(layer, cx, cy, mat)
    n = len(bot)
    # lofted walls interpolate the polygon between bot (at z0_poly) and top (at zb)
    if top is not bot and z0_poly is not None and zb > z0_poly:
        ta = (za - z0_poly) / (zb - z0_poly)
        lo = [(bot[i][0] + (top[i][0] - bot[i][0]) * ta, bot[i][1] + (top[i][1] - bot[i][1]) * ta) for i in range(n)]
        hi = top
    else:
        lo = bot
        hi = bot if top is bot else top
    per = u_off
    for i in range(n):
        j = (i + 1) % n
        a0, b0 = lo[i], lo[j]
        a1, b1 = hi[i], hi[j]
        L = math.hypot(b0[0] - a0[0], b0[1] - a0[1])
        u0, u1 = per / tw, (per + L) / tw
        va, vb = (za - v_base) / th, (zb - v_base) / th
        pts = [(a0[0], a0[1], za), (b0[0], b0[1], za), (b1[0], b1[1], zb), (a1[0], a1[1], zb)]
        uvs = [(u0, va), (u1, va), (u1, vb), (u0, vb)]
        if smooth_c is not None:
            def rn(p):
                dx, dy = p[0] - smooth_c[0], p[1] - smooth_c[1]
                l = math.hypot(dx, dy) or 1
                return (dx / l, dy / l, 0.0)
            nr = [rn(a0), rn(b0), rn(b1), rn(a1)]
            add_face(b, pts, uvs, col, nr)
        else:
            add_face(b, pts, uvs, col)
        per += L


def cap(layer, poly, z, mat, col, cx, cy, down=False, uv_scale=None):
    tw = MATDEF[mat][1] if mat in MATDEF else 8.0
    b = bucket(layer, cx, cy, mat)
    pts = [(p[0], p[1], z) for p in poly]
    if down:
        pts = pts[::-1]
    if uv_scale == "unit":
        xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
        mnx, mxx, mny, mxy = min(xs), max(xs), min(ys), max(ys)
        uvs = [((p[0] - mnx) / (mxx - mnx), (p[1] - mny) / (mxy - mny)) for p in pts]
    else:
        uvs = [(p[0] / tw, p[1] / tw) for p in pts]
    nz = -1.0 if down else 1.0
    add_face(b, pts, uvs, col, [(0.0, 0.0, nz)] * len(pts))


def prism(layer, poly, z0, z1, wall_mat, roof_mat, col, roof_col=(1, 1, 1), shop=False, u_off=0.0, smooth_c=None, top=True, cxy=None):
    cx, cy = cxy or centroid(poly)
    walls(layer, poly, z0, z1, wall_mat, col, cx, cy, u_off=u_off, shop=shop, smooth_c=smooth_c)
    if top and roof_mat:
        cap(layer, poly, z1, roof_mat, roof_col, cx, cy)


def rect(cx, cy, w, d, ang=0.0):
    c, s = math.cos(ang), math.sin(ang)
    hw, hd = w / 2, d / 2
    return [(cx + c * x - s * y, cy + s * x + c * y) for x, y in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd))]


def ngon(cx, cy, r, n, ang=0.0, ry=None):
    ry = ry or r
    return [(cx + r * math.cos(ang + 2 * math.pi * k / n), cy + ry * math.sin(ang + 2 * math.pi * k / n)) for k in range(n)]


def chamfer_rect(cx, cy, w, d, c, ang=0.0):
    hw, hd = w / 2, d / 2
    pts = [(-hw + c, -hd), (hw - c, -hd), (hw, -hd + c), (hw, hd - c), (hw - c, hd), (-hw + c, hd), (-hw, hd - c), (-hw, -hd + c)]
    co, si = math.cos(ang), math.sin(ang)
    return [(cx + co * x - si * y, cy + si * x + co * y) for x, y in pts]


def scale_poly(poly, k, cx, cy, rot=0.0):
    c, s = math.cos(rot), math.sin(rot)
    out = []
    for x, y in poly:
        dx, dy = (x - cx) * k, (y - cy) * k
        out.append((cx + c * dx - s * dy, cy + s * dx + c * dy))
    return out


def box(layer, cx, cy, w, d, z0, z1, mat, col=(1, 1, 1), ang=0.0, top_mat=None):
    poly = rect(cx, cy, w, d, ang)
    prism(layer, poly, z0, z1, mat, top_mat or mat, col, col, cxy=(cx, cy))


def cylinder(layer, cx, cy, r, z0, z1, mat, col=(1, 1, 1), n=16, top_mat=None, r1=None):
    poly = ngon(cx, cy, r, n)
    toppoly = ngon(cx, cy, r1, n) if r1 is not None else None
    walls(layer, poly, z0, z1, mat, col, cx, cy, smooth_c=(cx, cy), top_out=toppoly)
    if top_mat:
        cap(layer, toppoly or poly, z1, top_mat, col, cx, cy)


def cone(layer, cx, cy, r, z0, h, mat, col=(1, 1, 1), n=8):
    b = bucket(layer, cx, cy, mat)
    for k in range(n):
        a0 = 2 * math.pi * k / n
        a1 = 2 * math.pi * (k + 1) / n
        p0 = (cx + r * math.cos(a0), cy + r * math.sin(a0), z0)
        p1 = (cx + r * math.cos(a1), cy + r * math.sin(a1), z0)
        tip = (cx, cy, z0 + h)
        sl = r / math.hypot(r, h)
        n0 = (math.cos(a0) * (1 - sl * sl) ** 0.5, math.sin(a0) * (1 - sl * sl) ** 0.5, sl)
        n1 = (math.cos(a1) * (1 - sl * sl) ** 0.5, math.sin(a1) * (1 - sl * sl) ** 0.5, sl)
        nm = ((n0[0] + n1[0]) / 2, (n0[1] + n1[1]) / 2, sl)
        add_face(b, [p0, p1, tip], [(0, 0), (1, 0), (0.5, 1)], col, [n0, n1, nm])


def beam(layer, p, q, w, h, mat, col=(1, 1, 1)):
    """A rectangular beam from 3D point p to q (w wide, h tall cross-section)."""
    dx, dy, dz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
    L = math.sqrt(dx * dx + dy * dy + dz * dz) or 1
    d = (dx / L, dy / L, dz / L)
    up = (0, 0, 1) if abs(d[2]) < 0.95 else (1, 0, 0)
    sx = (d[1] * up[2] - d[2] * up[1], d[2] * up[0] - d[0] * up[2], d[0] * up[1] - d[1] * up[0])
    l = math.sqrt(sum(c * c for c in sx)) or 1
    sx = tuple(c / l for c in sx)
    sy = (sx[1] * d[2] - sx[2] * d[1], sx[2] * d[0] - sx[0] * d[2], sx[0] * d[1] - sx[1] * d[0])
    hw, hh = w / 2, h / 2
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    ring = lambda o: [tuple(o[k] + sx[k] * a + sy[k] * c for k in range(3)) for a, c in corners]
    A, B = ring(p), ring(q)
    b = bucket(layer, (p[0] + q[0]) / 2, (p[1] + q[1]) / 2, mat)
    for i in range(4):
        j = (i + 1) % 4
        add_face(b, [A[j], A[i], B[i], B[j]], [(0, 0), (1, 0), (1, L / 4), (0, L / 4)], col)
    add_face(b, A, [(0, 0)] * 4, col)
    add_face(b, B[::-1], [(0, 0)] * 4, col)


def hip_roof(layer, cx, cy, w, d, ang, z, h, col, over=0.4):
    """Hipped roof over a w x d rectangle (local frame rotated by ang)."""
    if w < d:
        w, d = d, w
        ang += math.pi / 2
    w += over * 2
    d += over * 2
    co, si = math.cos(ang), math.sin(ang)
    T = lambda x, y, zz: (cx + co * x - si * y, cy + si * x + co * y, zz)
    hw, hd = w / 2, d / 2
    rl = max(0.0, hw - hd)
    A, Bp, C, D = T(-hw, -hd, z), T(hw, -hd, z), T(hw, hd, z), T(-hw, hd, z)
    E, F = T(-rl, 0, z + h), T(rl, 0, z + h)
    b = bucket(layer, cx, cy, "r_tile")
    s = math.hypot(hd, h)
    tw, th = 8.0, 6.0
    add_face(b, [A, Bp, F, E], [(-hw / tw, 0), (hw / tw, 0), (rl / tw, s / th), (-rl / tw, s / th)], col)
    add_face(b, [C, D, E, F], [(hw / tw, 0), (-hw / tw, 0), (-rl / tw, s / th), (rl / tw, s / th)], col)
    s2 = math.hypot(hw - rl, h)
    add_face(b, [Bp, C, F], [(-hd / tw, 0), (hd / tw, 0), (0, s2 / th)], col)
    add_face(b, [D, A, E], [(-hd / tw, 0), (hd / tw, 0), (0, s2 / th)], col)


def gable_roof(layer, cx, cy, w, d, ang, z, h, col, wall_mat, wall_col, over=0.5):
    if w < d:
        w, d = d, w
        ang += math.pi / 2
    co, si = math.cos(ang), math.sin(ang)
    T = lambda x, y, zz: (cx + co * x - si * y, cy + si * x + co * y, zz)
    hw, hd = w / 2 + over, d / 2 + over
    A, Bp, C, D = T(-hw, -hd, z - 0.3), T(hw, -hd, z - 0.3), T(hw, hd, z - 0.3), T(-hw, hd, z - 0.3)
    E, F = T(-hw, 0, z + h), T(hw, 0, z + h)
    b = bucket(layer, cx, cy, "r_tile")
    s = math.hypot(hd, h)
    tw, th = 8.0, 6.0
    add_face(b, [A, Bp, F, E], [(-hw / tw, 0), (hw / tw, 0), (hw / tw, s / th), (-hw / tw, s / th)], col)
    add_face(b, [C, D, E, F], [(hw / tw, 0), (-hw / tw, 0), (-hw / tw, s / th), (hw / tw, s / th)], col)
    # gable triangles (wall material)
    hw2, hd2 = w / 2, d / 2
    g = bucket(layer, cx, cy, wall_mat)
    tw2, th2 = MATDEF[wall_mat][1], MATDEF[wall_mat][2]
    for sx in (-1, 1):
        p0, p1, p2 = T(sx * hw2, -hd2 * sx, z), T(sx * hw2, hd2 * sx, z), T(sx * hw2, 0, z + h * 0.92)
        add_face(g, [p0, p1, p2], [(0, 0), (d / tw2, 0), (d / 2 / tw2, h / th2)], wall_col)


# ---------------------------------------------------------------------------
# Collision and gameplay data (game coordinates)
# ---------------------------------------------------------------------------
OBST = []      # x0, z0, x1, z1, bottom, top
ROOFS = []     # x, z, y, w, d   (flat roofs for rooftop air defence)
TREES = []     # x, z, y, scale, kind(0 round, 1 cone, 2 palm), rot
LAMPS = []     # x, z, y, post(0/1)
BEACONS = []   # x, y, z
RUNS = []      # x0, z0, dx, dz, len, kind(0 street, 1 avenue), y
BOATS = []     # x, z, rot, scale, kind
PARKS = []     # game-space polygons (list of x,z) of parks
OPEN = []      # open ground spots x, z


def obstacle_poly(poly, bottom, top):
    """Collision for a footprint: axis-aligned slices of its bounding shape."""
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    x0, x1 = min(xs), max(xs)
    ext = (x1 - x0) * (max(ys) - min(ys))
    area = abs(poly_area(poly))
    if area > ext * 0.8 or len(poly) > 8:
        slices = 1 if area > ext * 0.8 else 3
    else:
        slices = 4
    for k in range(slices):
        a = x0 + (x1 - x0) * k / slices
        bnd = x0 + (x1 - x0) * (k + 1) / slices
        lo, hi = 1e9, -1e9
        n = len(poly)
        for i in range(n):
            p, q = poly[i], poly[(i + 1) % n]
            # clip segment to [a, b] in x and collect y range
            for t in (0.0, 1.0):
                px = p[0] + (q[0] - p[0]) * t
                if a - 1e-6 <= px <= bnd + 1e-6:
                    py = p[1] + (q[1] - p[1]) * t
                    lo, hi = min(lo, py), max(hi, py)
            if (p[0] - a) * (q[0] - a) < 0:
                t = (a - p[0]) / (q[0] - p[0]); py = p[1] + (q[1] - p[1]) * t
                lo, hi = min(lo, py), max(hi, py)
            if (p[0] - bnd) * (q[0] - bnd) < 0:
                t = (bnd - p[0]) / (q[0] - p[0]); py = p[1] + (q[1] - p[1]) * t
                lo, hi = min(lo, py), max(hi, py)
        if lo > hi:
            continue
        # game z = -Y
        OBST.append((a, -hi, bnd, -lo, bottom, top))


def tree(X, Y, z, scale, kind):
    TREES.append((X, -Y, z, scale, kind, R() * 6.283))


def lamp(X, Y, z, post=1):
    LAMPS.append((X, -Y, z, post))


def beacon(X, Y, z):
    BEACONS.append((X, z, -Y))


# ---------------------------------------------------------------------------
# Street grids
# ---------------------------------------------------------------------------
class Grid:
    def __init__(self, name, ox, oy, ang_deg, bu, bv, irange, jrange):
        self.name = name
        self.ox, self.oy = ox, oy
        self.ang = math.radians(ang_deg)
        self.ca, self.sa = math.cos(self.ang), math.sin(self.ang)
        self.cu = self._lines(bu, *irange)
        self.cv = self._lines(bv, *jrange)
        self.i0, self.i1 = irange
        self.j0, self.j1 = jrange

    @staticmethod
    def width(k):
        return 34.0 if k % 5 == 0 else 20.0

    def _lines(self, B, k0, k1):
        d = {0: 0.0}
        for k in range(0, k1 + 1):
            d[k + 1] = d[k] + self.width(k) / 2 + B + self.width(k + 1) / 2
        for k in range(0, k0 - 1, -1):
            d[k - 1] = d[k] - self.width(k) / 2 - B - self.width(k - 1) / 2
        return d

    def W(self, u, v):
        return (self.ox + u * self.ca - v * self.sa, self.oy + u * self.sa + v * self.ca)

    def block(self, i, j):
        u0 = self.cu[i] + self.width(i) / 2
        u1 = self.cu[i + 1] - self.width(i + 1) / 2
        v0 = self.cv[j] + self.width(j) / 2
        v1 = self.cv[j + 1] - self.width(j + 1) / 2
        return u0, u1, v0, v1

    def cell_at(self, X, Y):
        dx, dy = X - self.ox, Y - self.oy
        u = dx * self.ca + dy * self.sa
        v = -dx * self.sa + dy * self.ca
        i = max(k for k in self.cu if self.cu[k] <= u)
        j = max(k for k in self.cv if self.cv[k] <= v)
        return i, j


GW = Grid("west", 700.0, -900.0, 0.0, 110.0, 110.0, (-38, 8), (-12, 36))
GE = Grid("east", 2450.0, -700.0, 14.0, 125.0, 95.0, (-14, 22), (-20, 40))

DISTRICTS = [
    (650.0, -1150.0, 850.0, 330.0),   # CBD west (on the bay)
    (2450.0, -650.0, 600.0, 230.0),   # CBD east
    (-900.0, 0.0, 900.0, 110.0),      # midtown
    (1700.0, 1900.0, 650.0, 120.0),   # north hub
    (-2300.0, 1600.0, 600.0, 70.0),   # uptown
]


def density(X, Y):
    p = 0.0
    for x, y, r, h in DISTRICTS:
        t = math.hypot(X - x, Y - y) / r
        p = max(p, h * math.exp(-t * t))
    return p


# ---------------------------------------------------------------------------
# City generation
# ---------------------------------------------------------------------------
SUPER = []   # (grid, i0, i1, j0, j1, kind)
USED = set()


def reserve(grid, X, Y, ni, nj, kind):
    i, j = grid.cell_at(X, Y)
    i0 = i - (ni - 1) // 2
    j0 = j - (nj - 1) // 2
    SUPER.append((grid, i0, i0 + ni - 1, j0, j0 + nj - 1, kind))
    for a in range(i0, i0 + ni):
        for c in range(j0, j0 + nj):
            USED.add((grid.name, a, c))


def super_of(grid, i, j):
    for s in SUPER:
        if s[0] is grid and s[1] <= i <= s[2] and s[3] <= j <= s[4]:
            return s
    return None


def land_ok(X, Y, wm=40.0, om=30.0):
    return wsd(X, Y) >= wm and osd(X, Y) >= om and not airport(X, Y, 60)


def tint_for(mat):
    r = R()
    if mat == "f_glass":
        return [(0.95, 1.0, 1.0), (0.82, 0.95, 0.92), (0.78, 0.86, 1.0), (1.0, 0.93, 0.8), (0.86, 0.88, 0.9), (0.7, 0.8, 0.86)][int(r * 6)]
    if mat in ("f_office", "f_stone"):
        return [(1, 1, 1), (0.95, 0.93, 0.88), (0.86, 0.86, 0.88), (1.0, 0.96, 0.9), (0.8, 0.8, 0.82)][int(r * 5)]
    if mat == "f_brick":
        return [(1, 1, 1), (0.9, 0.85, 0.82), (1.0, 0.9, 0.8), (0.8, 0.75, 0.75), (0.95, 0.8, 0.7)][int(r * 5)]
    if mat == "f_plaster":
        return [(1, 1, 1), (1.0, 0.94, 0.82), (0.95, 0.88, 0.8), (0.88, 0.92, 0.95), (1.0, 0.9, 0.86), (0.92, 0.95, 0.88)][int(r * 6)]
    if mat == "f_house":
        return [(1, 1, 1), (0.95, 0.9, 0.78), (0.82, 0.88, 0.95), (0.9, 0.95, 0.88), (0.98, 0.88, 0.85), (0.85, 0.85, 0.85)][int(r * 6)]
    if mat == "f_warehouse":
        return [(1, 1, 1), (0.75, 0.85, 1.0), (0.9, 0.95, 0.9), (1.0, 0.95, 0.85)][int(r * 4)]
    return (1, 1, 1)


def roof_tile_col():
    return [(0.75, 0.38, 0.26), (0.62, 0.32, 0.24), (0.36, 0.37, 0.4), (0.48, 0.34, 0.28), (0.3, 0.3, 0.33), (0.7, 0.45, 0.3)][int(R() * 6)]


FLOOR = {"f_glass": 4.0, "f_office": 3.8, "f_stone": 3.6, "f_brick": 3.0, "f_plaster": 3.2, "f_house": 3.0, "f_warehouse": 4.0}


def snap_h(h, mat, shop):
    f = FLOOR.get(mat, 3.5)
    base = SHOP_H if shop else 0.0
    n = max(1, round((h - base) / f))
    return base + n * f


def roof_units(layer, poly, z, cx, cy, ang, size):
    k = int(1 + R() * 3)
    for _ in range(k):
        w = 2 + R() * min(8, size * 0.18)
        d = 2 + R() * min(6, size * 0.15)
        ox = (R() - 0.5) * size * 0.45
        oy = (R() - 0.5) * size * 0.45
        c, s = math.cos(ang), math.sin(ang)
        box(layer, cx + c * ox - s * oy, cy + s * ox + c * oy, w, d, z, z + 1.5 + R() * 2.5, "m_metal", (0.85, 0.86, 0.88), ang)


def tower(cx, cy, w, d, H, ang, mat, z0=CITY_Y, podium=None, layer=None):
    """A skyscraper with one of several massing types, crowned and lit."""
    STATS["towers"] += 1
    col = tint_for(mat)
    shop = podium is None
    H = snap_h(H, mat, shop)
    top = z0 + H
    layer = layer or ("sky" if top - CITY_Y >= SKY_H else "low")
    kinds = ["box", "setback", "chamfer", "cyl", "taper"]
    weights = [0.2, 0.32, 0.18, 0.12, 0.13]
    if H > 180:
        kinds.append("twist"); weights.append(0.07)
    kind = rng.choices(kinds, weights)[0]
    u_off = int(R() * 8) * MATDEF[mat][1] / 8
    roof_z = top
    fp = rect(cx, cy, w, d, ang)
    if kind == "box":
        prism(layer, fp, z0, top, mat, "r_flat", col, shop=shop, u_off=u_off, cxy=(cx, cy))
        obstacle_poly(fp, -1e4, top)
        roof_poly = fp
    elif kind == "chamfer":
        fp = chamfer_rect(cx, cy, w, d, min(w, d) * 0.2, ang)
        prism(layer, fp, z0, top, mat, "r_flat", col, shop=shop, u_off=u_off, cxy=(cx, cy))
        obstacle_poly(fp, -1e4, top)
        roof_poly = fp
    elif kind == "cyl":
        r = min(w, d) / 2
        fp = ngon(cx, cy, r, 24, ang)
        if shop:
            walls(layer, fp, z0, z0 + SHOP_H, "f_shop", (1, 1, 1), cx, cy, smooth_c=(cx, cy))
            walls(layer, fp, z0 + SHOP_H, top, mat, col, cx, cy, u_off=u_off, smooth_c=(cx, cy))
        else:
            walls(layer, fp, z0, top, mat, col, cx, cy, u_off=u_off, smooth_c=(cx, cy))
        cap(layer, fp, top, "r_flat", (1, 1, 1), cx, cy)
        obstacle_poly(rect(cx, cy, r * 1.8, r * 1.8), -1e4, top)
        roof_poly = fp
    elif kind == "setback":
        tiers = 2 + int(R() * 3)
        cur = fp
        fr = [0.0]
        for t in range(tiers):
            fr.append(fr[-1] + (1 - fr[-1]) * (0.45 + R() * 0.25) if t < tiers - 1 else 1.0)
        za = z0
        for t in range(tiers):
            zb = snap_h(H * fr[t + 1], mat, shop) + z0 if t < tiers - 1 else top
            if zb <= za + 4:
                continue
            k = 1 - 0.16 * t
            cur = rect(cx, cy, w * k, d * k, ang)
            prism(layer, cur, za, zb, mat, "r_flat", col, shop=(shop and t == 0), u_off=u_off, cxy=(cx, cy))
            if t > 0 and R() < 0.6:
                kk = 1 - 0.16 * (t - 1)
                ox = (w * kk + w * k) / 4
                roof_units(layer, cur, za, cx + math.cos(ang) * ox, cy + math.sin(ang) * ox, ang, (w * kk - w * k) * 1.5)
            obstacle_poly(cur, -1e4, zb)
            za = zb
        roof_poly = cur
    elif kind in ("taper", "twist"):
        segs = max(2, int(H / 12))
        k_top = 0.55 + R() * 0.25 if kind == "taper" else 0.72
        twist = 0.0 if kind == "taper" else math.radians(45 + R() * 45) * (1 if R() < 0.5 else -1)
        base = chamfer_rect(cx, cy, w, d, min(w, d) * 0.12, ang) if R() < 0.5 else rect(cx, cy, w, d, ang)
        prev = base
        if shop:
            walls(layer, base, z0, z0 + SHOP_H, "f_shop", (1, 1, 1), cx, cy)
        zs = z0 + (SHOP_H if shop else 0)
        for sgi in range(segs):
            t1 = (sgi + 1) / segs
            nxt = scale_poly(base, 1 - (1 - k_top) * t1, cx, cy, twist * t1)
            za = zs + (top - zs) * sgi / segs
            zb = zs + (top - zs) * t1
            # loft between prev and nxt
            _wall_band(layer, prev, nxt, za, zb, mat, col, cx, cy, u_off, zs, None, z0_poly=za)
            prev = nxt
        cap(layer, prev, top, "r_flat", (1, 1, 1), cx, cy)
        for sgi in range(4):
            kk = 1 - (1 - k_top) * sgi / 4
            obstacle_poly(rect(cx, cy, w * kk * 1.05, d * kk * 1.05, ang), -1e4, z0 + H * (sgi + 1) / 4)
        roof_poly = prev
    # crown
    rc = centroid(roof_poly)
    size = min(w, d)
    hgt = top - CITY_Y
    if hgt > 90:
        r = R()
        if kind != "cyl" and r < 0.45:
            # lit crown band just under the roof
            band_poly = scale_poly(roof_poly, 1.015, rc[0], rc[1])
            walls(layer, band_poly, top - 3.0, top - 1.2, "m_crown" if R() < 0.6 else "m_crown_warm", (1, 1, 1), rc[0], rc[1], smooth_c=None)
        if r < 0.3 and hgt > 150:
            pz = top
            cone(layer, rc[0], rc[1], size * 0.08, pz, 25 + R() * 45, "m_metal")
            beacon(rc[0], rc[1], pz + 40)
            OBST.append((rc[0] - 2, -rc[1] - 2, rc[0] + 2, -rc[1] + 2, -1e4, pz + 40))
        elif r < 0.55 and hgt > 120:
            # helipad
            hp = ngon(rc[0], rc[1], min(size * 0.32, 13), 16)
            prism(layer, hp, top, top + 0.6, "m_dark", None, (1, 1, 1), top=False)
            cap(layer, hp, top + 0.6, "d_helipad", (1, 1, 1), rc[0], rc[1], uv_scale="unit")
            beacon(rc[0], rc[1], top + 1)
        else:
            # mechanical penthouse with antennas
            pw = size * 0.45
            box(layer, rc[0], rc[1], pw, pw * 0.8, top, top + 6, "m_dark", (1, 1, 1), ang, "r_flat")
            for q in range(int(1 + R() * 3)):
                ax = rc[0] + (R() - 0.5) * pw * 0.6
                ay = rc[1] + (R() - 0.5) * pw * 0.5
                ah = 8 + R() * 18
                box(layer, ax, ay, 0.6, 0.6, top + 6, top + 6 + ah, "m_metal")
            beacon(rc[0], rc[1], top + 7)
        if hgt > 100:
            beacon(rc[0], rc[1], top + 1)
    else:
        roof_units(layer, roof_poly, top, rc[0], rc[1], ang, size)
    if hgt >= 30 and size > 22:
        ROOFS.append((rc[0], -rc[1], top, size, size))
    return top


def midrise(cx, cy, w, d, H, ang, mat, layer=None):
    STATS["buildings"] += 1
    col = tint_for(mat)
    H = snap_h(H, mat, True)
    top = CITY_Y + H
    layer = layer or ("sky" if H >= SKY_H else "low")
    fp = rect(cx, cy, w, d, ang)
    prism(layer, fp, CITY_Y, top, mat, "r_flat", col, shop=True, u_off=int(R() * 8) * MATDEF[mat][1] / 8, cxy=(cx, cy))
    obstacle_poly(fp, -1e4, top)
    roof_units(layer, fp, top, cx, cy, ang, min(w, d))
    if R() < 0.25 and H > 20:
        # parapet setback penthouse
        box(layer, cx, cy, w * 0.5, d * 0.5, top, top + 4, mat, col, ang, "r_flat")
    if R() < 0.12 and mat in ("f_brick", "f_stone", "f_plaster"):
        # water tank
        tx, ty = cx + (R() - 0.5) * w * 0.4, cy + (R() - 0.5) * d * 0.4
        cylinder(layer, tx, ty, 2.6, top + 2.5, top + 7.5, "m_concrete", (0.55, 0.42, 0.3), 10, top_mat=None)
        cone(layer, tx, ty, 2.8, top + 7.5, 1.8, "m_concrete", (0.4, 0.3, 0.22), 10)
        for q in range(4):
            a = q * math.pi / 2 + 0.6
            box(layer, tx + math.cos(a) * 2, ty + math.sin(a) * 2, 0.3, 0.3, top, top + 2.5, "m_dark")
    if H >= 30 and min(w, d) > 22:
        ROOFS.append((cx, -cy, top, w, d))
    return top


def lot_slab(grid, u0, u1, v0, v1, top_mat="g_sidewalk", h=0.18):
    poly = [grid.W(u0, v0), grid.W(u1, v0), grid.W(u1, v1), grid.W(u0, v1)]
    cx, cy = centroid(poly)
    walls("ground", poly, CITY_Y - 0.3, CITY_Y + h, "g_sidewalk", (0.9, 0.9, 0.9), cx, cy)
    cap("ground", poly, CITY_Y + h, top_mat, (1, 1, 1), cx, cy)
    return poly


def overlay(grid, u0, u1, v0, v1, mat, z=CITY_Y + 0.18, col=(1, 1, 1)):
    poly = [grid.W(u0, v0), grid.W(u1, v0), grid.W(u1, v1), grid.W(u0, v1)]
    cx, cy = centroid(poly)
    cap("ground", poly, z, mat, col, cx, cy)
    return poly


def scatter_trees(grid, u0, u1, v0, v1, spacing, z, kinds=(0, 0, 0, 1), avoid=None):
    nu = max(1, int((u1 - u0) / spacing))
    nv = max(1, int((v1 - v0) / spacing))
    for a in range(nu):
        for b in range(nv):
            if R() < 0.25:
                continue
            u = u0 + (a + 0.2 + R() * 0.6) * (u1 - u0) / nu
            v = v0 + (b + 0.2 + R() * 0.6) * (v1 - v0) / nv
            if avoid and avoid(u, v):
                continue
            X, Y = grid.W(u, v)
            tree(X, Y, z, 0.8 + R() * 0.6, rng.choice(kinds))


def gen_block(grid, i, j, u0, u1, v0, v1, zone):
    W_, D_ = u1 - u0, v1 - v0
    ang = grid.ang
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    X, Y = grid.W(cu, cv)
    zt = CITY_Y + 0.18
    if zone == "park":
        lot_slab(grid, u0, u1, v0, v1)
        overlay(grid, u0 + 3, u1 - 3, v0 + 3, v1 - 3, "g_grass", zt + 0.01)
        # cross paths
        overlay(grid, cu - 2, cu + 2, v0 + 3, v1 - 3, "g_plaza", zt + 0.02)
        overlay(grid, u0 + 3, u1 - 3, cv - 2, cv + 2, "g_plaza", zt + 0.02)
        scatter_trees(grid, u0 + 6, u1 - 6, v0 + 6, v1 - 6, 16, zt, avoid=lambda u, v: abs(u - cu) < 5 or abs(v - cv) < 5)
        PARKS.append([(p[0], -p[1]) for p in [grid.W(u0, v0), grid.W(u1, v0), grid.W(u1, v1), grid.W(u0, v1)]])
        OPEN.append((X + 20, -Y + 20))
        return
    if zone == "plaza":
        lot_slab(grid, u0, u1, v0, v1, "g_plaza")
        cylinder("ground", X, Y, 9, zt, zt + 0.6, "g_plaza", (0.9, 0.9, 0.9), 20, top_mat="m_water")
        cylinder("ground", X, Y, 1.2, zt, zt + 3.2, "m_white", (1, 1, 1), 10, top_mat="m_white")
        for a in range(4):
            for b in range(4):
                if 0 < a < 3 and 0 < b < 3:
                    continue
                tx, ty = grid.W(u0 + 10 + a * (W_ - 20) / 3, v0 + 10 + b * (D_ - 20) / 3)
                tree(tx, ty, zt, 0.9, 0)
        OPEN.append((X + 25, -Y))
        PARKS.append([(p[0], -p[1]) for p in [grid.W(u0, v0), grid.W(u1, v0), grid.W(u1, v1), grid.W(u0, v1)]])
        return
    lot_slab(grid, u0, u1, v0, v1)
    inner_u0, inner_u1, inner_v0, inner_v1 = u0 + 4, u1 - 4, v0 + 4, v1 - 4
    iw, idp = inner_u1 - inner_u0, inner_v1 - inner_v0
    peak = density(X, Y)
    if zone == "cbd":
        if R() < 0.4:
            # podium + tower
            pod_h = snap_h(12 + R() * 10, "f_stone", True)
            pmat = rng.choice(["f_stone", "f_office", "f_glass"])
            fp = rect(X, Y, iw, idp, ang)
            prism("low", fp, CITY_Y, CITY_Y + pod_h, pmat, "r_flat", tint_for(pmat), shop=True, cxy=(X, Y))
            obstacle_poly(fp, -1e4, CITY_Y + pod_h)
            s = min(iw, idp) * (0.5 + R() * 0.25)
            tower(X, Y, s, s * (0.8 + R() * 0.3), peak * (0.5 + R() * 0.6), ang, rng.choice(["f_glass", "f_glass", "f_office"]), z0=CITY_Y + pod_h, podium=True)
            # roof garden on the podium
            gp = rect(X + math.cos(ang) * iw * 0.33, Y + math.sin(ang) * iw * 0.33, iw * 0.25, idp * 0.7, ang)
            cap("low", gp, CITY_Y + pod_h + 0.05, "g_grass", (1, 1, 1), X, Y)
        elif R() < 0.65:
            s = min(iw, idp) * (0.55 + R() * 0.3)
            ou = (R() - 0.5) * (iw - s) * 0.8
            ov = (R() - 0.5) * (idp - s) * 0.8
            tx, ty = grid.W(cu + ou, cv + ov)
            mat = rng.choices(["f_glass", "f_office", "f_stone"], [0.65, 0.22, 0.13])[0]
            tower(tx, ty, s, s * (0.75 + R() * 0.4), peak * (0.45 + R() * 0.7), ang, mat)
            # plaza trees in front
            for k in range(3):
                tx2, ty2 = grid.W(u0 + 8 + R() * (W_ - 16), v0 + 7)
                tree(tx2, ty2, zt, 0.8, 0)
        else:
            s = min(iw, idp) * 0.44
            for sgn in (-1, 1):
                tx, ty = grid.W(cu + sgn * iw * 0.26, cv + (R() - 0.5) * 8)
                mat = rng.choices(["f_glass", "f_office", "f_stone"], [0.55, 0.3, 0.15])[0]
                tower(tx, ty, s, s * (0.85 + R() * 0.3), peak * (0.3 + R() * 0.6), ang, mat)
        return
    if zone == "mid":
        n = rng.choice([2, 3, 4, 4])
        if n == 2:
            for sgn in (-1, 1):
                bx, by = grid.W(cu + sgn * iw * 0.25, cv)
                mat = rng.choice(["f_office", "f_stone", "f_glass", "f_brick", "f_plaster"])
                midrise(bx, by, iw * 0.46, idp * (0.7 + R() * 0.3), max(16, 12 + R() * peak * 1.1), ang, mat)
        else:
            for q in range(4):
                if q >= n:
                    break
                su = -1 if q % 2 == 0 else 1
                sv = -1 if q < 2 else 1
                bx, by = grid.W(cu + su * iw * 0.25, cv + sv * idp * 0.25)
                mat = rng.choice(["f_office", "f_stone", "f_glass", "f_brick", "f_plaster", "f_plaster"])
                midrise(bx, by, iw * 0.46, idp * 0.46, max(14, 10 + R() * peak * 1.2), ang, mat)
        return
    if zone == "resi":
        # perimeter block around a planted courtyard
        dep = 13 + R() * 3
        base_h = 15 + R() * 10
        overlay(grid, inner_u0 + dep, inner_u1 - dep, inner_v0 + dep, inner_v1 - dep, "g_grass", zt + 0.01)
        scatter_trees(grid, inner_u0 + dep + 4, inner_u1 - dep - 4, inner_v0 + dep + 4, inner_v1 - dep - 4, 15, zt)
        pitched = R() < 0.55
        sides = [
            (cu, inner_v0 + dep / 2, iw, dep),
            (cu, inner_v1 - dep / 2, iw, dep),
            (inner_u0 + dep / 2, cv, dep, idp - dep * 2),
            (inner_u1 - dep / 2, cv, dep, idp - dep * 2),
        ]
        for (su, sv, sw, sd) in sides:
            along = sw > sd
            Lh = sw if along else sd
            n = 1 + int(R() * 3)
            for k in range(n):
                seg = Lh / n
                off = -Lh / 2 + seg * (k + 0.5)
                bu = su + off if along else su
                bv = sv if along else sv + off
                bw = seg - 0.5 if along else sw
                bd = sd if along else seg - 0.5
                bx, by = grid.W(bu, bv)
                mat = rng.choice(["f_brick", "f_plaster", "f_plaster", "f_stone"])
                h = snap_h(base_h * (0.85 + R() * 0.3), mat, True)
                col = tint_for(mat)
                fp = rect(bx, by, bw, bd, ang)
                prism("low", fp, CITY_Y, CITY_Y + h, mat, None if pitched else "r_flat", col, shop=R() < 0.6, u_off=int(R() * 8) * MATDEF[mat][1] / 8, cxy=(bx, by))
                if pitched:
                    hip_roof("low", bx, by, bw, bd, ang, CITY_Y + h, min(bw, bd) * 0.38, roof_tile_col())
                    obstacle_poly(fp, -1e4, CITY_Y + h + min(bw, bd) * 0.3)
                else:
                    obstacle_poly(fp, -1e4, CITY_Y + h)
                    if R() < 0.5:
                        roof_units("low", fp, CITY_Y + h, bx, by, ang, min(bw, bd))
                STATS["buildings"] += 1
        # street trees
        for k in range(int(W_ / 16)):
            for vv in (v0 + 2, v1 - 2):
                if R() < 0.45:
                    tx, ty = grid.W(u0 + 8 + k * 16, vv)
                    tree(tx, ty, zt, 0.75 + R() * 0.3, 0)
        return
    if zone == "suburb":
        overlay(grid, u0 + 3, u1 - 3, v0 + 3, v1 - 3, "g_grass", zt + 0.01)
        # houses facing the two long streets
        long_u = W_ >= D_
        Lh = (W_ if long_u else D_) - 6
        n = max(2, int(Lh / 19))
        for side in (-1, 1):
            for k in range(n):
                if R() < 0.08:
                    continue
                t = -Lh / 2 + Lh * (k + 0.5) / n
                depth_half = (D_ if long_u else W_) / 2
                inset = depth_half * 0.42
                if long_u:
                    hu, hv = cu + t, cv + side * inset
                else:
                    hu, hv = cu + side * inset, cv + t
                hx, hy = grid.W(hu, hv)
                hw_ = 9 + R() * 4
                hd_ = 8 + R() * 3
                hh = 3.0 * (1 + (R() < 0.6))
                col = tint_for("f_house")
                fp = rect(hx, hy, hw_, hd_, ang)
                prism("low", fp, CITY_Y, CITY_Y + hh, "f_house", None, col, u_off=R() * 12, cxy=(hx, hy))
                rcol = roof_tile_col()
                if R() < 0.6:
                    gable_roof("low", hx, hy, hw_, hd_, ang + (0 if long_u else math.pi / 2), CITY_Y + hh, 2.6 + R() * 1.2, rcol, "f_house", col)
                else:
                    hip_roof("low", hx, hy, hw_, hd_, ang, CITY_Y + hh, 2.4 + R(), rcol)
                obstacle_poly(fp, -1e4, CITY_Y + hh + 3)
                STATS["buildings"] += 1
                # back garden: a tree, sometimes a pool
                gu = hu + (0 if long_u else -side * (inset * 0.75))
                gv = hv + (-side * (inset * 0.75) if long_u else 0)
                if R() < 0.5:
                    gx, gy = grid.W(gu + (R() - 0.5) * 8, gv + (R() - 0.5) * 4)
                    tree(gx, gy, zt, 0.7 + R() * 0.5, rng.choice((0, 0, 1)))
                if R() < 0.12:
                    px, py = grid.W(gu + 4, gv)
                    pp = rect(px, py, 7, 3.5, ang)
                    cap("ground", pp, zt + 0.03, "m_water", (0.6, 1.4, 1.6), px, py)
        return
    if zone == "port":
        if R() < 0.4:
            w = iw * 0.9
            d = idp * (0.5 + R() * 0.35)
            h = 12 + R() * 8
            fp = rect(X, Y, w, d, ang)
            prism("low", fp, CITY_Y, CITY_Y + h, "f_warehouse", "r_flat", tint_for("f_warehouse"), cxy=(X, Y))
            obstacle_poly(fp, -1e4, CITY_Y + h)
            roof_units("low", fp, CITY_Y + h, X, Y, ang, min(w, d))
            STATS["buildings"] += 1
        else:
            colors = [(0.75, 0.16, 0.1), (0.12, 0.3, 0.62), (0.9, 0.62, 0.12), (0.18, 0.5, 0.3), (0.9, 0.9, 0.88), (0.5, 0.2, 0.45), (0.92, 0.42, 0.1), (0.3, 0.32, 0.34)]
            top = CITY_Y
            for row in range(7):
                for c2 in range(4):
                    if R() < 0.2:
                        continue
                    ccu = inner_u0 + 8 + c2 * (iw - 16) / 3
                    ccv = inner_v0 + 6 + row * (idp - 12) / 6
                    stack = 1 + int(R() * 4)
                    bx, by = grid.W(ccu, ccv)
                    for s_ in range(stack):
                        box("low", bx, by, 12.2, 2.44, CITY_Y + s_ * 2.6, CITY_Y + s_ * 2.6 + 2.55, "d_container", rng.choice(colors), ang)
                    top = max(top, CITY_Y + stack * 2.6)
            fp = rect(X, Y, iw, idp, ang)
            obstacle_poly(fp, -1e4, top)
            OPEN.append((X, -Y))


def zone_for(X, Y):
    peak = density(X, Y)
    od = osd(X, Y)
    if X < -2250 and wsd(X, Y) < 520:
        return "port"
    if peak > 125:
        return "plaza" if R() < 0.06 else "cbd"
    if peak > 42:
        return "park" if R() < 0.05 else "mid"
    if od < 650 and peak < 25:
        return "park" if R() < 0.04 else "suburb"
    return "park" if R() < 0.07 else "resi"


def gen_grid(grid, west):
    count = 0
    for i in range(grid.i0, grid.i1):
        for j in range(grid.j0, grid.j1):
            if (grid.name, i, j) in USED:
                continue
            u0, u1, v0, v1 = grid.block(i, j)
            cx, cy = grid.W((u0 + u1) / 2, (v0 + v1) / 2)
            if west_of_river(cx, cy) != west:
                continue
            corners = [grid.W(u0, v0), grid.W(u1, v0), grid.W(u1, v1), grid.W(u0, v1)]
            if all(land_ok(*c) for c in corners):
                gen_block(grid, i, j, u0, u1, v0, v1, zone_for(cx, cy))
                count += 1
            elif land_ok(cx, cy, 30, 20):
                # partial block near water: keep the quarters that fit
                hu, hv = (u0 + u1) / 2, (v0 + v1) / 2
                for (a0, a1, b0, b1) in ((u0, hu - 4, v0, hv - 4), (hu + 4, u1, v0, hv - 4), (u0, hu - 4, hv + 4, v1), (hu + 4, u1, hv + 4, v1)):
                    cs = [grid.W(a0, b0), grid.W(a1, b0), grid.W(a1, b1), grid.W(a0, b1)]
                    if all(land_ok(*c) for c in cs):
                        qx, qy = grid.W((a0 + a1) / 2, (b0 + b1) / 2)
                        z = zone_for(qx, qy)
                        if z == "cbd":
                            z = "mid"
                        if z == "suburb":
                            z = "park"
                        gen_block(grid, i, j, a0, a1, b0, b1, z)
                        count += 1
    return count


# ---------------------------------------------------------------------------
# Streets: lane-marked carriageways, crosswalks, intersections, medians,
# street lights and traffic runs
# ---------------------------------------------------------------------------
def street_ok(grid, west, X, Y):
    return wsd(X, Y) >= 46 and osd(X, Y) >= 34 and west_of_river(X, Y) == west and not airport(X, Y, 50)


def strip(grid, along_u, line_c, s0, s1, off0, off1, mat, z, tex_w, flip=False):
    """Quad on a street: along_u -> runs along u at v=line_c (+offset)."""
    if along_u:
        P = [grid.W(s0, line_c + off0), grid.W(s1, line_c + off0), grid.W(s1, line_c + off1), grid.W(s0, line_c + off1)]
        uv = [(0, s0 / 40), (0, s1 / 40), (1, s1 / 40), (1, s0 / 40)]
    else:
        P = [grid.W(line_c + off1, s0), grid.W(line_c + off1, s1), grid.W(line_c + off0, s1), grid.W(line_c + off0, s0)]
        uv = [(1, s0 / 40), (1, s1 / 40), (0, s1 / 40), (0, s0 / 40)]
    cx, cy = centroid(P)
    b = bucket("ground", cx, cy, mat)
    pts = [(p[0], p[1], z) for p in P]
    if face_normal(pts)[2] < 0:
        pts = pts[::-1]
        uv = uv[::-1]
    add_face(b, pts, uv, (1, 1, 1), [(0, 0, 1)] * 4)


def gen_streets(grid, west):
    zr = CITY_Y + 0.04
    segs = 0
    for along_u in (True, False):
        lines = grid.cv if along_u else grid.cu
        cross = grid.cu if along_u else grid.cv
        krange = range(grid.j0, grid.j1 + 1) if along_u else range(grid.i0, grid.i1 + 1)
        crange = list(range(grid.i0, grid.i1 + 1)) if along_u else list(range(grid.j0, grid.j1 + 1))
        for k in krange:
            if k not in lines:
                continue
            lc = lines[k]
            w = grid.width(k)
            avenue = w > 30
            run_start = None
            run_len = 0
            for idx in range(len(crange) - 1):
                a, bk = crange[idx], crange[idx + 1]
                if a not in cross or bk not in cross:
                    continue
                s0 = cross[a] + grid.width(a) / 2
                s1 = cross[bk] - grid.width(bk) / 2
                pa = grid.W(cross[a], lc) if along_u else grid.W(lc, cross[a])
                pb = grid.W(cross[bk], lc) if along_u else grid.W(lc, cross[bk])
                pm = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
                # streets don't run through superblocks
                inside = False
                if along_u:
                    for s in SUPER:
                        if s[0] is grid and s[1] <= a and bk <= s[2] + 1 and s[3] < k <= s[4]:
                            inside = True
                else:
                    for s in SUPER:
                        if s[0] is grid and s[3] <= a and bk <= s[4] + 1 and s[1] < k <= s[2]:
                            inside = True
                ok = not inside and street_ok(grid, west, *pa) and street_ok(grid, west, *pb) and street_ok(grid, west, *pm)
                if ok:
                    segs += 1
                    cw = 5.0
                    if avenue:
                        for sgn in (-1, 1):
                            o0, o1 = (4.0, 17.0) if sgn > 0 else (-17.0, -4.0)
                            strip(grid, along_u, lc, s0 + cw + 1, s1 - cw - 1, o0, o1, "g_avenue", zr, 13)
                            strip(grid, along_u, lc, s0 + 0.5, s0 + cw + 0.5, o0, o1, "g_crosswalk", zr, 13)
                            strip(grid, along_u, lc, s1 - cw - 0.5, s1 - 0.5, o0, o1, "g_crosswalk", zr, 13)
                        # planted median
                        if along_u:
                            mp = [grid.W(s0 + 2, lc - 4), grid.W(s1 - 2, lc - 4), grid.W(s1 - 2, lc + 4), grid.W(s0 + 2, lc + 4)]
                        else:
                            mp = [grid.W(lc - 4, s0 + 2), grid.W(lc + 4, s0 + 2), grid.W(lc + 4, s1 - 2), grid.W(lc - 4, s1 - 2)]
                        mcx, mcy = centroid(mp)
                        walls("ground", mp, CITY_Y - 0.2, CITY_Y + 0.25, "g_sidewalk", (1, 1, 1), mcx, mcy)
                        cap("ground", mp, CITY_Y + 0.25, "g_grass", (1, 1, 1), mcx, mcy)
                        n = int((s1 - s0 - 6) / 12)
                        for q in range(n + 1):
                            s = s0 + 3 + q * (s1 - s0 - 6) / max(1, n)
                            tx, ty = grid.W(s, lc) if along_u else grid.W(lc, s)
                            if q % 3 == 1:
                                lamp(tx, ty, CITY_Y + 9.5, 1)
                            else:
                                tree(tx, ty, CITY_Y + 0.25, 0.85 + R() * 0.2, 0)
                    else:
                        strip(grid, along_u, lc, s0 + cw + 1, s1 - cw - 1, -10, 10, "g_road", zr, 20)
                        strip(grid, along_u, lc, s0 + 0.5, s0 + cw + 0.5, -10, 10, "g_crosswalk", zr, 20)
                        strip(grid, along_u, lc, s1 - cw - 0.5, s1 - 0.5, -10, 10, "g_crosswalk", zr, 20)
                    # street lights on both kerbs
                    n = max(1, int((s1 - s0) / 34))
                    for q in range(n):
                        s = s0 + (q + 0.5) * (s1 - s0) / n
                        for sgn in (-1, 1):
                            o = sgn * (w / 2 + 1.0)
                            lx, ly = grid.W(s, lc + o) if along_u else grid.W(lc + o, s)
                            lamp(lx, ly, CITY_Y + 8.5, 1 if avenue else 0)
                    # intersection asphalt patch at the start of the segment
                    wa = grid.width(a)
                    if along_u:
                        ip = [grid.W(cross[a] - wa / 2, lc - w / 2), grid.W(cross[a] + wa / 2, lc - w / 2), grid.W(cross[a] + wa / 2, lc + w / 2), grid.W(cross[a] - wa / 2, lc + w / 2)]
                        ix, iy = centroid(ip)
                        cap("ground", ip, CITY_Y + 0.03, "g_asphalt", (1, 1, 1), ix, iy)
                    if run_start is None:
                        run_start = (pa, cross[a])
                        run_len = 0
                    run_len += 1
                if run_start is not None and (not ok or run_len >= 7 or idx == len(crange) - 2):
                    p0 = run_start[0]
                    end_c = cross[bk] if ok else cross[a]
                    p1 = grid.W(end_c, lc) if along_u else grid.W(lc, end_c)
                    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                    if L > 100:
                        dx, dy = (p1[0] - p0[0]) / L, (p1[1] - p0[1]) / L
                        RUNS.append((p0[0], -p0[1], dx, -dy, L, 1 if avenue else 0, CITY_Y))
                    run_start = None
    return segs


# ---------------------------------------------------------------------------
# Waterfront: quay walls, promenades, waterfront boulevard and the ring road
# ---------------------------------------------------------------------------
def boundary_curves():
    curves = []
    # coast, west to east
    pts = []
    x = -4100.0
    while x < 4900:
        z = coastZ(x)
        X, Y = x, -z
        if outlineSD(x, z) > 0 and riverSD(x, z) > 0 and landfillSD(x, z) < -2:
            pts.append((X, Y))
        elif len(pts) > 2:
            curves.append(("coast", pts)); pts = []
        else:
            pts = []
        x += 8.0
    if len(pts) > 2:
        curves.append(("coast", pts))
    # river banks, north to south; west bank then east bank
    for side in (-1, 1):
        pts = []
        z = -3800.0
        while z < 2600:
            X = riverX(z) + side * riverHW(z)
            Y = -z
            if outlineSD(X, z) > 0 and coastSD(X, z) > 0:
                pts.append((X, Y))
            elif len(pts) > 2:
                curves.append(("river%+d" % side, pts)); pts = []
            else:
                pts = []
            z += 8.0
        if len(pts) > 2:
            curves.append(("river%+d" % side, pts))
    # the airport's sea wall around the reclaimed land (counter-clockwise)
    per = []
    n = 900
    for k in range(n):
        a = 2 * math.pi * k / n
        # superellipse-ish sampling of the rounded rectangle via ray marching from its centre
        dx, dz = math.cos(a), math.sin(a)
        lo, hi = 0.0, 3000.0
        for _ in range(40):
            mid = (lo + hi) / 2
            if landfillSD(LF_CX + dx * mid, LF_CZ + dz * mid) > 0:
                lo = mid
            else:
                hi = mid
        per.append((LF_CX + dx * lo, LF_CZ + dz * lo))
    run = []
    for x, z in per + per[:1]:
        if naturalSD(x, z) < -4:
            run.append((x, -z))
        else:
            if len(run) > 2:
                curves.append(("airport", run))
            run = []
    if len(run) > 2:
        curves.append(("airport", run))
    return curves


def inward(X, Y, eps=2.0):
    gx = (wsd(X + eps, Y) - wsd(X - eps, Y)) / (2 * eps)
    gy = (wsd(X, Y + eps) - wsd(X, Y - eps)) / (2 * eps)
    l = math.hypot(gx, gy) or 1
    return gx / l, gy / l


def offset_curve(pts, d):
    out = []
    for X, Y in pts:
        nx, ny = inward(X, Y)
        out.append((X + nx * d, Y + ny * d))
    return out


def ribbon(layer, A, B, z, mat, tex_w, u_across=True, col=(1, 1, 1)):
    """Quads between two parallel polylines A (u=0) and B (u=1)."""
    s = 0.0
    for k in range(len(A) - 1):
        a0, a1, b0, b1 = A[k], A[k + 1], B[k], B[k + 1]
        L = math.hypot(a1[0] - a0[0], a1[1] - a0[1])
        cx, cy = (a0[0] + b1[0]) / 2, (a0[1] + b1[1]) / 2
        b = bucket(layer, cx, cy, mat)
        th = MATDEF[mat][2] if mat in MATDEF else 8.0
        pts = [(a0[0], a0[1], z), (a1[0], a1[1], z), (b1[0], b1[1], z), (b0[0], b0[1], z)]
        if u_across:
            uv = [(0, s / th), (0, (s + L) / th), (1, (s + L) / th), (1, s / th)]
        else:
            tw = MATDEF[mat][1] if mat in MATDEF else 8.0
            uv = [(p[0] / tw, p[1] / tw) for p in pts]
        if face_normal(pts)[2] < 0:
            pts = pts[::-1]; uv = uv[::-1]
        add_face(b, pts, uv, col, [(0, 0, 1)] * 4)
        s += L


def vwall(layer, pts, z0, z1, mat, col=(1, 1, 1), outward_sign=-1):
    s = 0.0
    tw, th = MATDEF[mat][1], MATDEF[mat][2]
    for k in range(len(pts) - 1):
        a, b_ = pts[k], pts[k + 1]
        L = math.hypot(b_[0] - a[0], b_[1] - a[1])
        cx, cy = (a[0] + b_[0]) / 2, (a[1] + b_[1]) / 2
        bk = bucket(layer, cx, cy, mat)
        quad = [(a[0], a[1], z0), (b_[0], b_[1], z0), (b_[0], b_[1], z1), (a[0], a[1], z1)]
        n = face_normal(quad)
        # face away from the land (towards the water)
        nx, ny = inward(cx, cy)
        if n[0] * nx + n[1] * ny > 0:
            quad = [quad[1], quad[0], quad[3], quad[2]]
        add_face(bk, quad, [(s / tw, z0 / th), ((s + L) / tw, z0 / th), ((s + L) / tw, z1 / th), (s / tw, z1 / th)], col)
        s += L


def gen_waterfront():
    curves = boundary_curves()
    for name, pts in curves:
        if name == "airport":
            vwall("ground", pts, -10.0, CITY_Y + 0.05, "g_quay")
            # rock armour along the sea wall
            ribbon("ground", pts, [(X - nx * 6, Y - ny * 6) for (X, Y), (nx, ny) in zip(pts, [inward(*p) for p in pts])], 0.8, "m_concrete", 8.0, u_across=False, col=(0.55, 0.53, 0.5))
            continue
        # quay wall from the promenade down below the water
        vwall("ground", pts, -10.0, CITY_Y + 0.12, "g_quay")
        port_pts = [p for p in pts if p[0] < -2250]
        prom = offset_curve(pts, 16.0)
        # promenade (or port apron) from the quay edge inward
        ribbon("ground", pts, prom, CITY_Y + 0.12, "g_plaza", 16.0, u_across=False)
        # inner kerb
        vwall("ground", prom[::-1], CITY_Y - 0.3, CITY_Y + 0.12, "g_sidewalk")
        # parapet along the water
        par_in = offset_curve(pts, 0.5)
        ribbon("ground", pts, par_in, CITY_Y + 1.0, "m_concrete", 8.0, u_across=False)
        vwall("ground", pts, CITY_Y + 0.12, CITY_Y + 1.0, "g_quay")
        # waterfront boulevard beyond the promenade
        r0 = offset_curve(pts, 19.0)
        r1 = offset_curve(pts, 39.0)
        ribbon("ground", r0, r1, CITY_Y + 0.04, "g_road", 20.0)
        # palms, lamps and benches
        step = 0.0
        for k in range(1, len(pts) - 1):
            X, Y = pts[k]
            step += math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1])
            if step < 18:
                continue
            step = 0.0
            nx, ny = inward(X, Y)
            if X < -2250 and name == "coast":
                continue
            tree(X + nx * 8, Y + ny * 8, CITY_Y + 0.12, 0.9 + R() * 0.3, 2 if name == "coast" else 0)
            if R() < 0.6:
                lamp(X + nx * 13, Y + ny * 13, CITY_Y + 6.5, 1)
        # traffic on the boulevard: chunks of the offset polyline
        mid = offset_curve(pts, 29.0)
        k = 0
        while k < len(mid) - 10:
            a, b_ = mid[k], mid[min(len(mid) - 1, k + 30)]
            L = math.hypot(b_[0] - a[0], b_[1] - a[1])
            if L > 60:
                RUNS.append((a[0], -a[1], (b_[0] - a[0]) / L, -(b_[1] - a[1]) / L, L, 0, CITY_Y))
            k += 30
    log("waterfront curves", len(curves))
    return curves


def gen_ring_road():
    # ring road just inside the city outline
    pts = []
    for k in range(720):
        a = 2 * math.pi * k / 720
        ca, sa = math.cos(a), math.sin(a)
        # superellipse point
        r = 1 / ((abs(ca) / ORX) ** 3 + (abs(sa) / ORZ) ** 3) ** (1 / 3)
        x, z = OCX + ca * r, OCZ + sa * r
        pts.append((x, -z))
    # keep land stretches
    runs, cur = [], []
    for X, Y in pts:
        if wsd(X, Y) > 60 and not airport(X, Y, 80):
            cur.append((X, Y))
        else:
            if len(cur) > 3:
                runs.append(cur)
            cur = []
    if len(cur) > 3:
        runs.append(cur)
    for run in runs:
        def towards_centre(p, d):
            dx, dy = OCX - p[0], -OCZ - p[1]
            l = math.hypot(dx, dy)
            return (p[0] + dx / l * d, p[1] + dy / l * d)
        A = [towards_centre(p, 6) for p in run]
        B = [towards_centre(p, 26) for p in run]
        ribbon("ground", A, B, CITY_Y + 0.04, "g_road", 20.0)
        for k in range(0, len(run), 3):
            lx, ly = towards_centre(run[k], 4)
            lamp(lx, ly, CITY_Y + 9, 1)
        k = 0
        M = [towards_centre(p, 16) for p in run]
        while k < len(M) - 6:
            a, b_ = M[k], M[min(len(M) - 1, k + 12)]
            L = math.hypot(b_[0] - a[0], b_[1] - a[1])
            if L > 60:
                RUNS.append((a[0], -a[1], (b_[0] - a[0]) / L, -(b_[1] - a[1]) / L, L, 0, CITY_Y))
            k += 12


# ---------------------------------------------------------------------------
# Landmarks
# ---------------------------------------------------------------------------
def superblock_rect(s):
    grid, i0, i1, j0, j1, kind = s
    u0 = grid.cu[i0] + grid.width(i0) / 2
    u1 = grid.cu[i1 + 1] - grid.width(i1 + 1) / 2
    v0 = grid.cv[j0] + grid.width(j0) / 2
    v1 = grid.cv[j1 + 1] - grid.width(j1 + 1) / 2
    return grid, u0, u1, v0, v1


def aurora_spire(X, Y):
    """The city's signature supertall: a tapering, twisting glass tower with
    sky gardens, a lit crown and a spire."""
    H = 470.0
    z0 = CITY_Y
    base = chamfer_rect(X, Y, 64, 64, 14)
    segs = 56
    twist = math.radians(80)
    prev = base
    walls("sky", base, z0, z0 + 12, "f_shop", (1, 1, 1), X, Y)
    zs = z0 + 12
    garden_every = 12
    for s in range(segs):
        t0, t1 = s / segs, (s + 1) / segs
        k = lambda t: 1 - 0.55 * t ** 1.3
        za = zs + (H - 12) * t0
        zb = zs + (H - 12) * t1
        nxt = scale_poly(base, k(t1), X, Y, twist * t1)
        if s % garden_every == garden_every - 1:
            # recessed sky garden floor
            inset = scale_poly(base, k(t0) * 0.93, X, Y, twist * t0)
            inset2 = scale_poly(base, k(t1) * 0.93, X, Y, twist * t1)
            cap("sky", prev, za, "r_flat", (1, 1, 1), X, Y)
            _wall_band("sky", inset, inset2, za, zb, "m_glass_dark", (1, 1, 1), X, Y, 0, za, None, z0_poly=za)
            cap("sky", nxt, zb, "m_dark", (1, 1, 1), X, Y, down=True)
            tree_ring = scale_poly(base, k(t0) * 0.96, X, Y, twist * t0)
        else:
            _wall_band("sky", prev, nxt, za, zb, "f_glass", (0.82, 0.9, 1.0), X, Y, 0, zs, None, z0_poly=za)
        prev = nxt
    top = zs + H - 12
    # crown: lit fins and a spire
    crown = scale_poly(prev, 1.03, X, Y)
    walls("sky", crown, top - 6, top + 10, "m_crown", (1, 1, 1), X, Y)
    cap("sky", crown, top + 10, "r_flat", (1, 1, 1), X, Y)
    cylinder("sky", X, Y, 6, top + 10, top + 30, "m_metal", (1, 1, 1), 12, r1=3.5)
    cone("sky", X, Y, 3.5, top + 30, 90, "m_metal", (1, 1, 1), 10)
    beacon(X, Y, top + 120)
    beacon(X, Y, top + 30)
    beacon(X, Y, top * 0.5)
    for q in range(5):
        k = 1 - 0.55 * ((q + 1) / 5) ** 1.3
        obstacle_poly(rect(X, Y, 64 * k + 4, 64 * k + 4), -1e4, zs + (H - 12) * (q + 1) / 5)
    OBST.append((X - 6, -Y - 6, X + 6, -Y + 6, -1e4, top + 120))
    # lobby pavilion and plaza ring
    cylinder("low", X, Y, 46, CITY_Y, CITY_Y + 0.3, "g_plaza", (1, 1, 1), 32, top_mat="g_plaza")
    log("Aurora Spire", round(top + 120), "m")


def needle_tower(X, Y):
    """Observation tower: concrete shaft, saucer pod, antenna mast."""
    z0 = CITY_Y + 0.2
    cylinder("sky", X, Y, 11, z0, z0 + 6, "m_concrete", (1, 1, 1), 16)
    cylinder("sky", X, Y, 8.5, z0 + 6, z0 + 238, "m_concrete", (1, 1, 1), 16, r1=5.5)
    # legs
    for q in range(3):
        a = q * 2 * math.pi / 3
        beam("sky", (X + math.cos(a) * 26, Y + math.sin(a) * 26, z0), (X + math.cos(a) * 6, Y + math.sin(a) * 6, z0 + 120), 3.0, 3.0, "m_concrete")
    pz = z0 + 238
    cylinder("sky", X, Y, 6, pz - 18, pz, "m_concrete", (1, 1, 1), 16, r1=24)
    cylinder("sky", X, Y, 24, pz, pz + 9, "m_glass_dark", (1, 1, 1), 32)
    cylinder("sky", X, Y, 25.5, pz + 9, pz + 12, "m_crown_warm", (1, 1, 1), 32)
    cylinder("sky", X, Y, 25.5, pz + 12, pz + 20, "m_white", (1, 1, 1), 32, r1=12)
    cap("sky", ngon(X, Y, 12, 32), pz + 20, "m_white", (1, 1, 1), X, Y)
    cylinder("sky", X, Y, 2.2, pz + 20, pz + 85, "m_red", (1, 1, 1), 8, r1=0.8)
    beacon(X, Y, pz + 86)
    beacon(X, Y, pz + 21)
    OBST.append((X - 10, -Y - 10, X + 10, -Y + 10, -1e4, pz + 85))
    OBST.append((X - 26, -Y - 26, X + 26, -Y + 26, pz - 18, pz + 20))
    log("needle", round(pz + 85))


def stadium(X, Y, ang):
    z0 = CITY_Y + 0.18
    rx, ry = 150.0, 118.0
    n = 48
    outer = ngon(X, Y, rx, n, ang, ry)
    # outer facade ribs
    walls("sky", outer, z0, z0 + 34, "f_warehouse", (0.95, 0.97, 1.0), X, Y, smooth_c=(X, Y))
    # seating bowl as stepped rings
    for t in range(6):
        k0 = 1 - t * 0.07
        ring_o = ngon(X, Y, rx * k0, n, ang, ry * k0)
        zz = z0 + 34 - t * 5
        ring_i = ngon(X, Y, rx * (k0 - 0.07), n, ang, ry * (k0 - 0.07))
        for q in range(n):
            a, b_ = ring_o[q], ring_o[(q + 1) % n]
            c, d = ring_i[(q + 1) % n], ring_i[q]
            bb = bucket("sky", X, Y, "m_concrete")
            add_face(bb, [(a[0], a[1], zz), (b_[0], b_[1], zz), (c[0], c[1], zz), (d[0], d[1], zz)], [(0, 0)] * 4, (0.75 + 0.1 * (q % 2), 0.75, 0.78), [(0, 0, 1)] * 4)
        walls("sky", [ring_i[(q) % n] for q in range(n)][::-1], zz - 5, zz, "m_concrete", (0.55, 0.6, 0.7), X, Y)
    # pitch
    pitch = rect(X, Y, 105, 68, ang)
    cap("sky", ngon(X, Y, rx * 0.58, n, ang, ry * 0.58), z0 + 0.05, "g_grass", (0.9, 1.1, 0.9), X, Y)
    cap("sky", pitch, z0 + 0.08, "g_grass", (1.1, 1.25, 1.0), X, Y)
    # roof ring
    ro = ngon(X, Y, rx + 6, n, ang, ry + 6)
    ri = ngon(X, Y, rx * 0.72, n, ang, ry * 0.72)
    for q in range(n):
        a, b_ = ro[q], ro[(q + 1) % n]
        c, d = ri[(q + 1) % n], ri[q]
        bb = bucket("sky", X, Y, "m_white")
        add_face(bb, [(a[0], a[1], z0 + 40), (b_[0], b_[1], z0 + 40), (c[0], c[1], z0 + 46), (d[0], d[1], z0 + 46)], [(0, 0)] * 4, (1, 1, 1))
        add_face(bb, [(d[0], d[1], z0 + 45.5), (c[0], c[1], z0 + 45.5), (b_[0], b_[1], z0 + 39.5), (a[0], a[1], z0 + 39.5)], [(0, 0)] * 4, (0.7, 0.7, 0.7))
    walls("sky", ro, z0 + 34, z0 + 40, "m_white", (1, 1, 1), X, Y, smooth_c=(X, Y))
    # floodlight masts
    for q in range(4):
        a = ang + math.pi / 4 + q * math.pi / 2
        mx, my = X + math.cos(a) * (rx + 18), Y + math.sin(a) * (ry + 18)
        cylinder("sky", mx, my, 1.2, z0, z0 + 62, "m_metal", (1, 1, 1), 8)
        box("sky", mx, my, 10, 1.5, z0 + 62, z0 + 68, "m_lamp", (1, 1, 1), a + math.pi / 2)
        beacon(mx, my, z0 + 69)
    obstacle_poly(rect(X, Y, rx * 2, ry * 2, ang), -1e4, z0 + 46)
    OPEN.append((X + math.cos(ang) * (rx + 40), -(Y + math.sin(ang) * (rx + 40))))
    log("stadium")


def pavilion(X, Y):
    """Bay Pavilion concert hall: three white shell domes on a stone plinth."""
    z0 = CITY_Y + 0.18
    plinth = rect(X, Y, 240, 95)
    prism("sky", plinth, CITY_Y, z0 + 4, "g_quay", "g_plaza", (1, 1, 1))
    for (ox, r, h) in ((-62, 46, 34), (8, 58, 44), (78, 40, 28)):
        cx = X + ox
        rings = 10
        n = 36
        prev = None
        for k in range(rings + 1):
            phi = (k / rings) * (math.pi / 2) * 0.96
            rr = r * math.cos(phi)
            zz = z0 + 4 + h * math.sin(phi)
            ring = [(cx + rr * math.cos(2 * math.pi * q / n), Y + rr * 0.8 * math.sin(2 * math.pi * q / n), zz) for q in range(n)]
            if prev:
                bb = bucket("sky", cx, Y, "m_white")
                for q in range(n):
                    a, b_, c, d = prev[q], prev[(q + 1) % n], ring[(q + 1) % n], ring[q]
                    def nrm(p):
                        dx, dy, dz = (p[0] - cx) / r, (p[1] - Y) / (r * 0.8), (p[2] - z0 - 4) / h
                        l = math.sqrt(dx * dx + dy * dy + dz * dz) or 1
                        return (dx / l, dy / l, dz / l)
                    tint = (1, 1, 1) if (q + k) % 2 else (0.93, 0.93, 0.92)
                    add_face(bb, [a, b_, c, d], [(0, 0), (1, 0), (1, 1), (0, 1)], tint, [nrm(a), nrm(b_), nrm(c), nrm(d)])
            prev = ring
        top = [(p[0], p[1]) for p in prev]
        cap("sky", top, prev[0][2], "m_white", (1, 1, 1), cx, Y)
        # glass band at the base
        walls("sky", ngon(cx, Y, r * 0.98, n, 0, r * 0.98 * 0.8), z0 + 4, z0 + 9, "m_glass_dark", (1, 1, 1), cx, Y, smooth_c=(cx, Y))
        obstacle_poly(rect(cx, Y, r * 1.6, r * 1.3), -1e4, z0 + 4 + h)
    log("pavilion")


def twin_towers(X, Y, ang):
    H = 255.0
    for sgn in (-1, 1):
        cx, cy = X + math.cos(ang) * sgn * 42, Y + math.sin(ang) * sgn * 42
        tiers = [(46, 0.0, 0.62), (38, 0.62, 0.84), (28, 0.84, 0.95)]
        for (w, f0, f1) in tiers:
            fp = chamfer_rect(cx, cy, w, w, w * 0.28, ang)
            prism("sky", fp, CITY_Y + H * f0, CITY_Y + H * f1, "f_glass", "r_flat", (0.9, 0.95, 1.0), shop=f0 == 0, cxy=(cx, cy))
            obstacle_poly(fp, -1e4, CITY_Y + H * f1)
        walls("sky", chamfer_rect(cx, cy, 28.6, 28.6, 8, ang), CITY_Y + H * 0.95 - 3, CITY_Y + H * 0.95, "m_crown", (1, 1, 1), cx, cy)
        cone("sky", cx, cy, 5, CITY_Y + H * 0.95, 55, "m_metal")
        beacon(cx, cy, CITY_Y + H * 0.95 + 56)
        OBST.append((cx - 4, -cy - 4, cx + 4, -cy + 4, -1e4, CITY_Y + H * 0.95 + 55))
    # sky bridge
    zb = CITY_Y + H * 0.42
    bp = rect(X, Y, 40, 9, ang)
    prism("sky", bp, zb, zb + 8, "f_glass", "m_metal", (0.8, 0.9, 1.0), cxy=(X, Y))
    cap("sky", bp, zb, "m_metal", (1, 1, 1), X, Y, down=True)
    obstacle_poly(bp, zb - 1, zb + 9)
    log("twin towers")


def ferris_wheel(X, Y, ang):
    R0, hc = 55.0, 64.0
    zc = CITY_Y + hc
    n = 40
    ca, sa = math.cos(ang), math.sin(ang)
    P = lambda a, off: (X + ca * R0 * math.cos(a) - sa * off, Y + sa * R0 * math.cos(a) + ca * off, zc + R0 * math.sin(a))
    for off in (-3.5, 3.5):
        for q in range(n):
            a0, a1 = 2 * math.pi * q / n, 2 * math.pi * (q + 1) / n
            beam("sky", P(a0, off), P(a1, off), 1.1, 1.1, "m_white")
        for q in range(0, n, 2):
            a0 = 2 * math.pi * q / n
            beam("sky", (X - sa * off, Y + ca * off, zc), P(a0, off), 0.35, 0.35, "m_white")
    for q in range(0, n, 2):
        a0 = 2 * math.pi * q / n
        c = P(a0, 0)
        box("sky", c[0], c[1], 3.2, 2.6, c[2] - 4.5, c[2] - 1.5, "m_glass_dark", (1, 1, 1), ang)
        box("sky", c[0], c[1], 3.4, 2.8, c[2] - 1.5, c[2] - 1.1, "m_white", (1, 1, 1), ang)
    # axle and A-frame legs
    beam("sky", (X - sa * 6, Y + ca * 6, zc), (X + sa * 6, Y - ca * 6, zc), 2.0, 2.0, "m_metal")
    for off in (-7, 7):
        for s in (-1, 1):
            beam("sky", (X - sa * off + ca * s * 30, Y + ca * off + sa * s * 30, CITY_Y), (X - sa * off * 0.85, Y + ca * off * 0.85, zc), 1.6, 1.6, "m_white")
    # wheel lights at night
    for q in range(0, n, 1):
        p = P(2 * math.pi * q / n, 4.2)
        lamp(p[0], p[1], p[2], 0)
    beacon(X, Y, zc + R0 + 1)
    OBST.append((X - R0, -Y - 10, X + R0, -Y + 10, CITY_Y, zc + R0))
    log("ferris wheel")


def lighthouse():
    gx, gz, r = ISLAND
    X, Y = gx, -gz
    zb = 12.0
    for k in range(6):
        cylinder("sky", X, Y, 4.2 - k * 0.25, zb + k * 5, zb + (k + 1) * 5, "m_white" if k % 2 == 0 else "m_red", (1, 1, 1), 16, r1=4.2 - (k + 1) * 0.25)
    cylinder("sky", X, Y, 3.4, zb + 30, zb + 31, "m_dark", (1, 1, 1), 16, top_mat="m_dark")
    cylinder("sky", X, Y, 2.4, zb + 31, zb + 35, "m_lamp", (1, 1, 1), 12)
    cone("sky", X, Y, 3.0, zb + 35, 3, "m_red", (1, 1, 1), 12)
    box("sky", X + 12, Y, 10, 7, zb, zb + 4, "f_house", (1, 1, 1))
    hip_roof("sky", X + 12, Y, 10, 7, 0, zb + 4, 2.4, (0.7, 0.2, 0.15))
    beacon(X, Y, zb + 36)
    OBST.append((X - 5, -Y - 5, X + 5, -Y + 5, -1e4, zb + 38))
    for k in range(10):
        a = R() * 6.28
        rr = 40 + R() * 70
        tree(X + math.cos(a) * rr, Y + math.sin(a) * rr, zb, 0.7 + R() * 0.4, 1)


def cable_bridge(z_game, main=True):
    """Bridge across the river at game z: cable-stayed (main) or girder."""
    rx = riverX(z_game)
    hw = riverHW(z_game) * math.sqrt(1 + riverDx(z_game) ** 2)
    x0, x1 = rx - hw - 30, rx + hw + 30
    Y = -z_game
    deck_z = CITY_Y + 0.6
    w = 30.0 if main else 24.0
    L = x1 - x0
    cx = (x0 + x1) / 2
    deck = rect(cx, Y, L, w)
    prism("sky" if main else "low", deck, deck_z - 2.2, deck_z, "m_concrete", None, (0.85, 0.85, 0.85), cxy=(cx, Y))
    cap("sky" if main else "low", deck, deck_z - 2.2, "m_concrete", (0.6, 0.6, 0.6), cx, Y, down=True)
    # roadway with markings and footpaths
    lay = "sky" if main else "low"
    b = bucket(lay, cx, Y, "g_road")
    rw = 20.0
    add_face(b, [(x0, Y - rw / 2, deck_z + 0.02), (x1, Y - rw / 2, deck_z + 0.02), (x1, Y + rw / 2, deck_z + 0.02), (x0, Y + rw / 2, deck_z + 0.02)],
             [(0, 0), (0, L / 40), (1, L / 40), (1, 0)], (1, 1, 1), [(0, 0, 1)] * 4)
    for s in (-1, 1):
        fp = rect(cx, Y + s * (rw / 2 + (w - rw) / 4), L, (w - rw) / 2)
        cap(lay, fp, deck_z + 0.2, "g_sidewalk", (1, 1, 1), cx, Y)
        rail = rect(cx, Y + s * (w / 2 - 0.3), L, 0.5)
        prism(lay, rail, deck_z, deck_z + 1.2, "m_metal", "m_metal", (1, 1, 1), cxy=(cx, Y))
        for q in range(int(L / 30) + 1):
            lamp(x0 + q * L / max(1, int(L / 30)), Y + s * (w / 2 - 1), deck_z + 8, 1)
    OBST.append((x0, -Y - w / 2, x1, -Y + w / 2, deck_z - 3, deck_z + 1.5))
    RUNS.append((x0 - 20, z_game, 1.0, 0.0, L + 40, 1 if main else 0, deck_z))
    if main:
        # single A-shaped pylon on the west bank edge with two cable fans
        px = rx - hw * 0.35
        ph = 150.0
        for s in (-1, 1):
            beam("sky", (px, Y + s * (w / 2 + 3), deck_z - 25), (px, Y + s * 2.2, deck_z + ph), 4.0, 5.0, "m_concrete")
        box("sky", px, Y, 6, 12, deck_z + ph - 25, deck_z + ph + 4, "m_concrete")
        box("sky", px, Y, 4, w + 6, deck_z - 1, deck_z + 2, "m_concrete")
        for s in (-1, 1):
            for q in range(1, 13):
                for d in (-1, 1):
                    ax = px + d * q * (min(px - x0, x1 - px) - 10) / 12
                    beam("sky", (px, Y + s * 2.0, deck_z + ph - 30 + q * 2), (ax, Y + s * (w / 2 - 1.5), deck_z + 1.0), 0.35, 0.35, "m_white")
        beacon(px, Y, deck_z + ph + 5)
        OBST.append((px - 4, -Y - w / 2 - 4, px + 4, -Y + w / 2 + 4, -1e4, deck_z + ph + 4))
    else:
        for q in range(1, 4):
            px = x0 + q * L / 4
            for s in (-1, 1):
                cylinder("low", px, Y + s * 7, 2.2, -10, deck_z - 2.2, "m_concrete", (1, 1, 1), 10)


def marina():
    # floating piers and moored boats off the east waterfront
    x0g = 2700
    for k in range(5):
        gx = x0g + k * 130
        z0 = coastZ(gx) + 2
        Y0 = -z0
        L = 140
        pier = rect(gx, Y0 - L / 2, 4, L)
        prism("low", pier, 0.0, 0.9, "m_concrete", "g_plaza", (0.8, 0.75, 0.68), cxy=(gx, Y0 - L / 2))
        for q in range(9):
            for s in (-1, 1):
                if R() < 0.85:
                    BOATS.append((gx + s * (9 + R() * 2), z0 + 12 + q * 14, (0 if s > 0 else math.pi) + (R() - 0.5) * 0.1, 0.8 + R() * 0.5, 0))
    # a couple of moored boats near the pavilion and two cargo ships at the port
    # a few launches moored off the pavilion
    for k in range(6):
        gx = 520 + k * 24
        BOATS.append((gx, coastZ(gx) + 14, 0.0, 1.1, 0))


def cargo_ship(gx):
    gz = coastZ(gx) + 30
    ang = -math.atan(coastDz(gx))
    X, Y = gx, -gz
    ca, sa = math.cos(ang), math.sin(ang)
    L, W = 180.0, 28.0
    hull = [(-L / 2, -W / 2), (L / 2 - 20, -W / 2), (L / 2, 0), (L / 2 - 20, W / 2), (-L / 2, W / 2)]
    hull = [(X + ca * x - sa * y, Y + sa * x + ca * y) for x, y in hull]
    prism("low", hull, -6, 9, "m_red", "m_dark", (0.9, 0.9, 0.9), cxy=(X, Y))
    walls("low", hull, 6, 9, "m_dark", (1, 1, 1), X, Y)
    # deck containers
    colors = [(0.75, 0.16, 0.1), (0.12, 0.3, 0.62), (0.9, 0.62, 0.12), (0.18, 0.5, 0.3), (0.9, 0.9, 0.88)]
    for bay in range(9):
        for row in range(8):
            if R() < 0.15:
                continue
            lx = -L / 2 + 30 + bay * 13
            ly = -W / 2 + 3 + row * 3.1
            h = 1 + int(R() * 3)
            for s in range(h):
                box("low", X + ca * lx - sa * ly, Y + sa * lx + ca * ly, 12.2, 2.44, 9 + s * 2.6, 9 + s * 2.6 + 2.55, "d_container", rng.choice(colors), ang)
    # bridge house at the stern
    bx, by = X + ca * (-L / 2 + 12), Y + sa * (-L / 2 + 12)
    box("low", bx, by, 14, W - 4, 9, 27, "m_white", (1, 1, 1), ang, "m_dark")
    obstacle_poly(hull, -1e4, 20)
    obstacle_poly(rect(bx, by, 14, W - 4, ang), -1e4, 27)


def port_cranes():
    for gx in (-3550, -3250, -2950, -2650):
        gz = coastZ(gx) - 14
        ang = -math.atan(coastDz(gx))
        X, Y = gx, -gz
        ca, sa = math.cos(ang), math.sin(ang)
        T = lambda x, y, z: (X + ca * x - sa * y, Y + sa * x + ca * y, z)
        z0 = CITY_Y
        for lx in (-9, 9):
            for ly in (-10, 10):
                beam("sky", T(lx, ly, z0), T(lx, ly, z0 + 48), 1.6, 1.6, "m_red")
            beam("sky", T(lx, -10, z0 + 46), T(lx, 10, z0 + 46), 1.4, 1.4, "m_red")
        # boom out over the water (towards -Y local = sea)
        for lx in (-4, 4):
            beam("sky", T(lx, 30, z0 + 50), T(lx, -62, z0 + 50), 1.4, 2.2, "m_red")
        box("sky", T(0, 4, 0)[0], T(0, 4, 0)[1], 12, 10, z0 + 50, z0 + 56, "m_white", (1, 1, 1), ang)
        beam("sky", T(0, 8, z0 + 50), T(0, 8, z0 + 70), 1.2, 1.2, "m_red")
        for lx in (-4, 4):
            beam("sky", T(0, 8, z0 + 70), T(lx, -55, z0 + 51), 0.3, 0.3, "m_white")
            beam("sky", T(0, 8, z0 + 70), T(lx, 28, z0 + 51), 0.3, 0.3, "m_white")
        beacon(*T(0, 8, z0 + 71)[:2], z0 + 71)
        OBST.append((X - 12, -Y - 14, X + 12, -Y + 14, -1e4, z0 + 70))


def central_park(s):
    grid, u0, u1, v0, v1 = superblock_rect(s)
    lot_slab(grid, u0, u1, v0, v1)
    overlay(grid, u0 + 4, u1 - 4, v0 + 4, v1 - 4, "g_grass", CITY_Y + 0.19)
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    # lake: organic blob
    lake = []
    lr_u, lr_v = (u1 - u0) * 0.22, (v1 - v0) * 0.16
    lc_u, lc_v = cu + (u1 - u0) * 0.1, cv + (v1 - v0) * 0.12
    for q in range(40):
        a = 2 * math.pi * q / 40
        rr = 1 + 0.18 * math.sin(3 * a + 0.5) + 0.1 * math.sin(5 * a + 1.3)
        lake.append(grid.W(lc_u + math.cos(a) * lr_u * rr, lc_v + math.sin(a) * lr_v * rr))
    lcx, lcy = centroid(lake)
    cap("ground", lake, CITY_Y + 0.22, "m_water", (1, 1, 1), lcx, lcy)
    ring = scale_poly(lake, 1.04, lcx, lcy)
    walls("ground", ring, CITY_Y + 0.18, CITY_Y + 0.26, "g_plaza", (1, 1, 1), lcx, lcy)

    def in_lake(u, v):
        return ((u - lc_u) / (lr_u * 1.35)) ** 2 + ((v - lc_v) / (lr_v * 1.35)) ** 2 < 1

    # winding paths: a loop and two diagonals
    loop_pts = []
    for q in range(65):
        a = 2 * math.pi * q / 64
        loop_pts.append(grid.W(cu + math.cos(a) * (u1 - u0) * 0.4, cv + math.sin(a) * (v1 - v0) * 0.4))
    for q in range(64):
        a, b_ = loop_pts[q], loop_pts[q + 1]
        dx, dy = b_[0] - a[0], b_[1] - a[1]
        l = math.hypot(dx, dy) or 1
        nx, ny = -dy / l * 2.5, dx / l * 2.5
        p = [(a[0] - nx, a[1] - ny), (b_[0] - nx, b_[1] - ny), (b_[0] + nx, b_[1] + ny), (a[0] + nx, a[1] + ny)]
        cap("ground", p, CITY_Y + 0.2, "g_plaza", (1, 1, 1), a[0], a[1])
    for (a, b_) in (((u0 + 4, v0 + 4), (u1 - 4, v1 - 4)), ((u0 + 4, v1 - 4), (u1 - 4, v0 + 4))):
        A = grid.W(*a); B_ = grid.W(*b_)
        dx, dy = B_[0] - A[0], B_[1] - A[1]
        l = math.hypot(dx, dy)
        nx, ny = -dy / l * 2.2, dx / l * 2.2
        steps = int(l / 30)
        for q in range(steps):
            t0, t1 = q / steps, (q + 1) / steps
            mu, mv = a[0] + (b_[0] - a[0]) * (t0 + t1) / 2, a[1] + (b_[1] - a[1]) * (t0 + t1) / 2
            if in_lake(mu, mv):
                continue
            p0 = (A[0] + dx * t0, A[1] + dy * t0)
            p1 = (A[0] + dx * t1, A[1] + dy * t1)
            p = [(p0[0] - nx, p0[1] - ny), (p1[0] - nx, p1[1] - ny), (p1[0] + nx, p1[1] + ny), (p0[0] + nx, p0[1] + ny)]
            cap("ground", p, CITY_Y + 0.2, "g_plaza", (1, 1, 1), p0[0], p0[1])
    # woods
    scatter_trees(grid, u0 + 8, u1 - 8, v0 + 8, v1 - 8, 13, CITY_Y + 0.19, kinds=(0, 0, 0, 1, 1), avoid=lambda u, v: in_lake(u, v) or (abs(u - cu) < 40 and abs(v - (v0 + 70)) < 40))
    # boathouse
    bx, by = grid.W(lc_u, lc_v - lr_v * 1.25)
    box("low", bx, by, 22, 10, CITY_Y + 0.2, CITY_Y + 5, "f_house", (1, 0.95, 0.85), grid.ang, None)
    hip_roof("low", bx, by, 22, 10, grid.ang, CITY_Y + 5, 3, (0.35, 0.36, 0.4))
    PARKS.append([(p[0], -p[1]) for p in [grid.W(u0, v0), grid.W(u1, v0), grid.W(u1, v1), grid.W(u0, v1)]])
    OPEN.append(((grid.W(cu, v0 + 40))[0], -(grid.W(cu, v0 + 40))[1]))
    # the observation tower stands at the south lawn
    tx, ty = grid.W(cu, v0 + 70)
    needle_tower(tx, ty)


def landmarks():
    for s in SUPER:
        kind = s[5]
        grid, u0, u1, v0, v1 = superblock_rect(s)
        cx, cy = grid.W((u0 + u1) / 2, (v0 + v1) / 2)
        if kind == "spire":
            lot_slab(grid, u0, u1, v0, v1, "g_plaza")
            aurora_spire(cx, cy)
            for k in range(14):
                a = 2 * math.pi * k / 14
                tree(cx + math.cos(a) * 62, cy + math.sin(a) * 62, CITY_Y + 0.18, 1.0, 0)
            OPEN.append((cx + 80, -cy))
        elif kind == "park":
            central_park(s)
        elif kind == "stadium":
            lot_slab(grid, u0, u1, v0, v1, "g_plaza")
            stadium(cx, cy, grid.ang)
        elif kind == "pavilion":
            lot_slab(grid, u0, u1, v0, v1, "g_plaza")
            pavilion(cx, cy)
        elif kind == "twin":
            lot_slab(grid, u0, u1, v0, v1, "g_plaza")
            twin_towers(cx, cy, grid.ang)


def wheel_pier():
    gx = 2050.0
    gz = coastZ(gx)
    X, Y = gx, -gz - 34
    pier = rect(X, Y, 90, 70)
    prism("low", pier, -10, CITY_Y + 0.12, "g_quay", "g_plaza", (1, 1, 1), cxy=(X, Y))
    ferris_wheel(X, Y - 4, 0.0)


# ---------------------------------------------------------------------------
# Tree / boat prototypes (instanced in the game)
# ---------------------------------------------------------------------------
def proto_meshes():
    protos = {}

    def mk(name, faces):
        b = Bucket()
        for pts, col in faces:
            add_face(b, pts, [(0, 0)] * len(pts), col)
        protos[name] = b

    def ico(cx, cy, cz, rx, rz, col, jitter, seed):
        g = random.Random(seed)
        t = (1 + 5 ** 0.5) / 2
        V = [(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)]
        F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
        out = []
        P = []
        for v in V:
            l = math.sqrt(sum(c * c for c in v))
            k = 1 + (g.random() - 0.5) * jitter
            P.append((cx + v[0] / l * rx * k, cy + v[2] / l * rx * k, cz + v[1] / l * rz * k))
        for f in F:
            shade = 0.85 + 0.3 * g.random()
            out.append(([P[f[0]], P[f[2]], P[f[1]]], tuple(c * shade for c in col)))
        return out

    def prismf(r0, r1, z0, z1, n, col):
        out = []
        for k in range(n):
            a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
            out.append(([(r0 * math.cos(a0), r0 * math.sin(a0), z0), (r0 * math.cos(a1), r0 * math.sin(a1), z0), (r1 * math.cos(a1), r1 * math.sin(a1), z1), (r1 * math.cos(a0), r1 * math.sin(a0), z1)], col))
        return out

    trunk = (0.36, 0.26, 0.18)
    leaf = (0.32, 0.5, 0.2)
    mk("proto_tree_round", prismf(0.28, 0.2, 0, 3.2, 5, trunk) + ico(0, 0, 5.4, 3.3, 3.0, leaf, 0.35, 1) + ico(0.9, 0.6, 6.8, 2.1, 1.9, tuple(c * 1.1 for c in leaf), 0.3, 2))
    cone_faces = []
    for (r, z0, z1) in ((3.0, 1.5, 7.5), (2.2, 5.5, 10.5)):
        for k in range(7):
            a0, a1 = 2 * math.pi * k / 7, 2 * math.pi * (k + 1) / 7
            sh = 0.85 + 0.25 * ((k * 37) % 7) / 7
            cone_faces.append(([(r * math.cos(a0), r * math.sin(a0), z0), (r * math.cos(a1), r * math.sin(a1), z0), (0, 0, z1)], (0.18 * sh, 0.36 * sh, 0.2 * sh)))
    mk("proto_tree_cone", prismf(0.25, 0.18, 0, 2.0, 5, trunk) + cone_faces)
    palm = prismf(0.3, 0.18, 0, 9.0, 5, (0.55, 0.45, 0.32))
    for k in range(7):
        a = 2 * math.pi * k / 7
        ca, sa = math.cos(a), math.sin(a)
        tip = (ca * 4.2, sa * 4.2, 7.6)
        mid = (ca * 2.0, sa * 2.0, 9.6)
        side = (-sa * 0.7, ca * 0.7)
        fc = (0.3, 0.52, 0.2)
        palm.append(([(0, 0, 9.0), (mid[0] + side[0], mid[1] + side[1], mid[2]), tip, (mid[0] - side[0], mid[1] - side[1], mid[2])], fc))
        palm.append(([(0, 0, 9.0), (mid[0] - side[0], mid[1] - side[1], mid[2]), tip, (mid[0] + side[0], mid[1] + side[1], mid[2])], tuple(c * 0.8 for c in fc)))
    mk("proto_palm", palm)
    # lamp post
    lp = prismf(0.12, 0.09, 0, 8.0, 6, (0.25, 0.26, 0.28))
    lp += [([(0, -0.1, 7.8), (1.6, -0.1, 7.8), (1.6, 0.1, 7.8), (0, 0.1, 7.8)], (0.25, 0.26, 0.28))]
    lp += [([(1.2, -0.25, 7.6), (2.0, -0.25, 7.6), (2.0, 0.25, 7.6), (1.2, 0.25, 7.6)][::-1], (1.0, 0.95, 0.8))]
    mk("proto_lamp", lp)
    # small motor boat and a sailing yacht
    hull = []
    pts = [(-4.5, -1.3), (3.0, -1.3), (5.0, 0), (3.0, 1.3), (-4.5, 1.3)]
    for k in range(5):
        a, b_ = pts[k], pts[(k + 1) % 5]
        hull.append(([(a[0], a[1], -0.4), (b_[0], b_[1], -0.4), (b_[0], b_[1], 0.9), (a[0], a[1], 0.9)], (0.95, 0.95, 0.96)))
    hull.append(([(p[0], p[1], 0.9) for p in pts], (0.85, 0.8, 0.7)))
    hull += [(q, (0.2, 0.3, 0.45)) for q, _ in prismf(0.9, 0.8, 0.9, 2.0, 4, (1, 1, 1))]
    mk("proto_boat", hull)
    return protos


# ---------------------------------------------------------------------------
# Scene assembly
# ---------------------------------------------------------------------------
def get_scene():
    if bpy.app.background:
        # headless export: build in the active scene so its view layer is the one evaluated
        sc = bpy.context.scene
        sc.name = "Aurora Bay"
        return sc
    sc = bpy.data.scenes.get("Aurora Bay") or bpy.data.scenes.new("Aurora Bay")
    try:
        for w in bpy.context.window_manager.windows:
            w.scene = sc
    except Exception:
        pass
    return sc


def clear_collection(sc, name):
    col = bpy.data.collections.get(name)
    if col:
        for o in list(col.objects):
            m = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if m and m.users == 0 and isinstance(m, bpy.types.Mesh):
                bpy.data.meshes.remove(m)
        for c in list(col.children):
            clear_collection(sc, c.name)
            bpy.data.collections.remove(c)
    else:
        col = bpy.data.collections.new(name)
    if col.name not in [c.name for c in sc.collection.children]:
        sc.collection.children.link(col)
    return col


def to_object(name, b, mat, coll):
    me = bpy.data.meshes.new(name)
    nv = len(b.v)
    if nv == 0:
        return None
    verts = np.array(b.v, np.float32)
    me.vertices.add(nv)
    me.vertices.foreach_set("co", verts.ravel())
    nf = len(b.f)
    loop_total = np.array([len(f) for f in b.f], np.int32)
    loop_start = np.zeros(nf, np.int32)
    loop_start[1:] = np.cumsum(loop_total)[:-1]
    loops = np.concatenate([np.array(f, np.int32) for f in b.f])
    me.loops.add(len(loops))
    me.loops.foreach_set("vertex_index", loops)
    me.polygons.add(nf)
    me.polygons.foreach_set("loop_start", loop_start)
    me.polygons.foreach_set("loop_total", loop_total)
    me.update(calc_edges=True)
    # vertex i belongs to exactly one loop, in order, so per-vertex arrays map to loops directly
    uv = me.uv_layers.new(name="UVMap")
    uvs = np.array(b.uv, np.float32)[loops]
    uv.data.foreach_set("uv", uvs.ravel())
    ca = me.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
    cols = np.ones((len(loops), 4), np.float32)
    cols[:, :3] = np.clip(np.array(b.col, np.float32)[loops], 0, 1)
    ca.data.foreach_set("color_srgb", cols.ravel())
    me.polygons.foreach_set("use_smooth", np.ones(nf, bool))
    nr = np.array(b.nrm, np.float32)[loops]
    try:
        me.normals_split_custom_set(nr.tolist())
    except Exception as e:
        log("custom normals failed", e)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def preview_world(sc, prev_coll):
    # sun, sky and a terrain/water stand-in so the city reads in the viewport
    sun = bpy.data.lights.new("Aurora Sun", "SUN")
    sun.energy = 4.0
    sun.angle = math.radians(1.5)
    so = bpy.data.objects.new("Aurora Sun", sun)
    so.rotation_euler = (math.radians(50), 0, math.radians(140))
    prev_coll.objects.link(so)
    world = bpy.data.worlds.get("Aurora Sky") or bpy.data.worlds.new("Aurora Sky")
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    try:
        sky = nt.nodes.get("Sky Texture") or nt.nodes.new("ShaderNodeTexSky")
        sky.sun_elevation = math.radians(40)
        sky.sun_rotation = math.radians(230)
        nt.links.new(sky.outputs[0], bg.inputs[0])
        bg.inputs[1].default_value = 0.35
    except Exception:
        bg.inputs[0].default_value = (0.55, 0.7, 0.9, 1)
    sc.world = world
    # land and water
    S = 50.0
    xs = np.arange(-6500, 7500 + S, S)
    zs = np.arange(-6500, 5000 + S, S)
    gx, gz = np.meshgrid(xs, zs)
    h = np.zeros_like(gx)
    for a in range(gx.shape[0]):
        for c in range(gx.shape[1]):
            x, z = gx[a, c], gz[a, c]
            w = waterSD(x, z)
            o = outlineSD(x, z)
            land = CITY_Y - 0.15 if o > 0 else CITY_Y + min(30, -o * 0.01)
            if w < 0:
                land = -40
            d = math.hypot(x - ISLAND[0], z - ISLAND[1]) / ISLAND[2]
            if d < 1:
                land = max(land, -12 + 24 * sstep(1.0, 0.5, d))
            h[a, c] = land
    me = bpy.data.meshes.new("preview_land")
    nzr, nxr = gx.shape
    verts = np.stack([gx.ravel(), -gz.ravel(), h.ravel()], -1)
    faces = []
    for a in range(nzr - 1):
        for c in range(nxr - 1):
            i = a * nxr + c
            faces.append((i, i + nxr, i + nxr + 1, i + 1))
    me.from_pydata(verts.tolist(), [], faces)
    me.update()
    m = bpy.data.materials.get("preview_land") or bpy.data.materials.new("preview_land")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.2, 0.25, 0.16, 1)
    me.materials.append(m)
    ob = bpy.data.objects.new("preview_land", me)
    prev_coll.objects.link(ob)
    wm = bpy.data.meshes.new("preview_water")
    wm.from_pydata([(-30000, -30000, 0), (30000, -30000, 0), (30000, 30000, 0), (-30000, 30000, 0)], [], [(0, 1, 2, 3)])
    mw = bpy.data.materials.get("preview_water") or bpy.data.materials.new("preview_water")
    mw.use_nodes = True
    p = mw.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (0.02, 0.08, 0.1, 1)
    p.inputs["Roughness"].default_value = 0.05
    wm.materials.append(mw)
    wo = bpy.data.objects.new("preview_water", wm)
    prev_coll.objects.link(wo)
    cam = bpy.data.cameras.new("Aurora Camera")
    cam.clip_end = 40000
    cam.lens = 32
    co = bpy.data.objects.new("Aurora Camera", cam)
    co.location = (2600, 3800, 420)
    co.rotation_euler = (math.radians(80), 0, math.radians(200))
    prev_coll.objects.link(co)
    sc.camera = co


def instancer(name, pts, proto_ob, coll):
    """Point cloud + Geometry Nodes so the instanced trees show in Blender."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([(p[0], p[1], p[2]) for p in pts], [], [])
    me.update()
    sc_attr = me.attributes.new("scale", "FLOAT", "POINT")
    sc_attr.data.foreach_set("value", [p[3] for p in pts])
    rt = me.attributes.new("rot", "FLOAT", "POINT")
    rt.data.foreach_set("value", [p[4] for p in pts])
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    try:
        ng = bpy.data.node_groups.new(name + "_gn", "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        gi = ng.nodes.new("NodeGroupInput")
        go = ng.nodes.new("NodeGroupOutput")
        iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
        oi = ng.nodes.new("GeometryNodeObjectInfo")
        oi.inputs["Object"].default_value = proto_ob
        sa = ng.nodes.new("GeometryNodeInputNamedAttribute")
        sa.data_type = "FLOAT"
        sa.inputs["Name"].default_value = "scale"
        ra = ng.nodes.new("GeometryNodeInputNamedAttribute")
        ra.data_type = "FLOAT"
        ra.inputs["Name"].default_value = "rot"
        cmb = ng.nodes.new("ShaderNodeCombineXYZ")
        ng.links.new(ra.outputs["Attribute"], cmb.inputs["Z"])
        ng.links.new(gi.outputs[0], iop.inputs["Points"])
        ng.links.new(oi.outputs["Geometry"], iop.inputs["Instance"])
        ng.links.new(sa.outputs["Attribute"], iop.inputs["Scale"])
        ng.links.new(cmb.outputs[0], iop.inputs["Rotation"])
        ng.links.new(iop.outputs[0], go.inputs[0])
        mod = ob.modifiers.new("instances", "NODES")
        mod.node_group = ng
    except Exception as e:
        log("geometry nodes instancer failed:", e)
    return ob


def b64(arr):
    return base64.b64encode(arr.tobytes()).decode("ascii")


def write_data():
    obs = np.array([[math.floor(o[0]), math.floor(o[1]), math.ceil(o[2]), math.ceil(o[3]), max(-32000, math.floor(o[4])), math.ceil(o[5])] for o in OBST], np.int16)
    trees = np.array([[round(t[0]), round(t[1]), round(t[2] * 10), round(t[3] * 100), t[4], round(t[5] * 100)] for t in TREES], np.int16)
    lamps = np.array([[round(l[0]), round(l[1]), round(l[2] * 10), l[3]] for l in LAMPS], np.int16)
    runs = np.array(RUNS, np.float32)
    boats = np.array(BOATS, np.float32)
    data = {
        "cityY": CITY_Y,
        "tile": TILE,
        "obstacles": b64(obs),
        "roofs": [[round(v, 1) for v in r] for r in ROOFS],
        "parks": [[[round(p[0], 1), round(p[1], 1)] for p in poly] for poly in PARKS],
        "open": [[round(p[0], 1), round(p[1], 1)] for p in OPEN],
    }
    extra = {
        "tile": TILE,
        "trees": b64(trees),
        "lamps": b64(lamps),
        "runs": b64(runs),
        "boats": b64(boats),
        "beacons": [round(v, 1) for b in BEACONS for v in b],
    }
    os.makedirs(os.path.dirname(GLB_PATH), exist_ok=True)
    with open(GLB_PATH.replace(".glb", ".json"), "w", encoding="utf-8") as f:
        json.dump(extra, f, separators=(",", ":"))
    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        f.write("// Generated by blender/aurora_bay_city.py - do not edit by hand.\n")
        f.write("// obstacles: base64 little-endian Int16[x0,z0,x1,z1,bottom,top] in game metres.\n")
        f.write("// Render-only data (trees, lamps, traffic, boats, beacons) is in public/cities/aurora-bay.json:\n")
        f.write("// trees Int16[x,z,y*10,scale*100,kind,rot*100], lamps Int16[x,z,y*10,post],\n")
        f.write("// runs Float32[x0,z0,dx,dz,len,kind,y], boats Float32[x,z,rot,scale,kind].\n")
        f.write("export const AURORA_DATA = ")
        f.write(json.dumps(data, separators=(",", ":")))
        f.write(";\n")
    log("data written", DATA_PATH, "obstacles", len(OBST), "trees", len(TREES), "lamps", len(LAMPS), "runs", len(RUNS))


def main():
    sc = get_scene()
    build_materials()
    log("materials", len(MATS))
    # superblocks for the landmarks
    reserve(GW, 650, -1150, 2, 2, "spire")
    reserve(GW, -900, 1350, 5, 6, "park")
    reserve(GE, 3350, 1150, 3, 3, "stadium")
    reserve(GW, 250, -1580, 2, 1, "pavilion")
    reserve(GE, 2450, -650, 2, 1, "twin")
    landmarks()
    n1 = gen_grid(GW, True)
    n2 = gen_grid(GE, False)
    log("blocks", n1, n2)
    s1 = gen_streets(GW, True)
    s2 = gen_streets(GE, False)
    log("street segments", s1, s2)
    gen_waterfront()
    gen_ring_road()
    for zg in (1450.0,):
        cable_bridge(zg, True)
    for zg in (250.0, -950.0, -2300.0):
        cable_bridge(zg, False)
    wheel_pier()
    lighthouse()
    marina()
    # (the old container port sat where the airport is now; its yards remain as a cargo district)
    log("buildings", STATS["buildings"], "towers", STATS["towers"])

    root = clear_collection(sc, "Aurora Bay City")
    cols = {}
    for name in ("sky", "low", "ground"):
        c = bpy.data.collections.new("city_" + name)
        root.children.link(c)
        cols[name] = c
    pc = bpy.data.collections.new("city_protos")
    root.children.link(pc)
    tris = 0
    nobj = 0
    for (layer, ti, tj, mat), b in sorted(BUCKETS.items()):
        name = f"{layer}_{ti}_{tj}__{mat}"
        ob = to_object(name, b, MATS[mat], cols[layer])
        if ob:
            nobj += 1
            tris += sum(len(f) - 2 for f in b.f)
    protos = proto_meshes()
    proto_obs = {}
    for name, b in protos.items():
        ob = to_object(name, b, MATS["m_foliage"] if name != "proto_boat" and name != "proto_lamp" else MATS["m_hull"] if name == "proto_boat" else MATS["m_dark"], pc)
        ob.location = (0, 0, -500)  # keep protos out of sight
        proto_obs[name] = ob
    log("objects", nobj, "triangles", tris)

    if not bpy.app.background:
        # viewport-only stand-ins: terrain, water, sun and instanced trees
        prev = clear_collection(sc, "Aurora Bay Preview")
        preview_world(sc, prev)
        kinds = {0: "proto_tree_round", 1: "proto_tree_cone", 2: "proto_palm"}
        for k, pname in kinds.items():
            pts = [(t[0], -t[1], t[2], t[3], t[5]) for t in TREES if t[4] == k]
            if pts:
                instancer("trees_" + pname, pts, proto_obs[pname], prev)
    write_data()
    if DO_EXPORT:
        export(sc, root)
    # frame the viewport on the city
    try:
        for area in bpy.context.screen.areas:
            if area.type == "VIEW_3D":
                for sp in area.spaces:
                    if sp.type == "VIEW_3D":
                        sp.clip_end = 60000
                        sp.clip_start = 1
                        sp.shading.type = "MATERIAL"
    except Exception:
        pass
    log("done")
    return "\n".join(LOG)


def export(sc, root):
    os.makedirs(os.path.dirname(GLB_PATH), exist_ok=True)
    # select only the city collection objects (incl. protos)
    for o in sc.objects:
        o.select_set(False)
    sel = []
    def walk(c):
        for o in c.objects:
            sel.append(o)
        for ch in c.children:
            walk(ch)
    walk(root)
    vl = sc.view_layers[0]
    for o in sel:
        try:
            o.select_set(True, view_layer=vl)
        except TypeError:
            o.select_set(True)
    protos = [o for o in sel if o.name.startswith("proto_")]
    saved = [o.location.copy() for o in protos]
    for o in protos:
        o.location = (0, 0, 0)
    kw = dict(
        filepath=GLB_PATH, export_format="GLB", use_selection=True,
        export_apply=False, export_texcoords=True, export_normals=True,
        export_tangents=False, export_materials="EXPORT", export_cameras=False,
        export_lights=False, export_yup=True, export_image_format="JPEG",
        export_jpeg_quality=86,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=7,
        export_draco_position_quantization=16,
        export_draco_normal_quantization=10,
        export_draco_texcoord_quantization=16,
        export_draco_color_quantization=8,
    )
    kw["export_vertex_color"] = "ACTIVE"
    props = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    dropped = [k for k in kw if k not in props]
    for k in dropped:
        kw.pop(k)
    if dropped:
        log("exporter ignores:", dropped)
    vl.update()
    try:
        bpy.ops.export_scene.gltf(**kw)
    finally:
        for o, l in zip(protos, saved):
            o.location = l
    log("exported", GLB_PATH, round(os.path.getsize(GLB_PATH) / 1e6, 2), "MB")


RESULT = main()
