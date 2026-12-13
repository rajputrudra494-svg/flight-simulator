// Facade assembly: decides which Blender-built kit module goes where on an
// architectural building (cityLayout buildings with `arch: true`), and where
// street props stand. Pure data, no THREE, so the same placements can be
// dumped from Node and assembled in Blender for the showcase renders.
//
// Module frame (glTF, as exported from Blender): X along the facade, Y up,
// -Z out of the wall; the building box face is the plane Z = 0. A placement
// is { m: module name, x, y, z, ry, sx, sy } — position of the module origin,
// rotation about Y, and scale along the facade and up.
import { ARCH, GROUND, PROFILES, FLAVORS, bayLayout } from './architecture.js';

export const KIT_STYLE = {
  [ARCH.TROPICAL]: 'tropical', [ARCH.ADOBE]: 'adobe', [ARCH.CHALET]: 'chalet', [ARCH.NORDIC]: 'nordic',
  [ARCH.STONE]: 'stone', [ARCH.INDIAN]: 'indian', [ARCH.BROWNSTONE]: 'brownstone', [ARCH.HAUSSMANN]: 'haussmann',
  [ARCH.DECO]: 'deco', [ARCH.ARABIC]: 'arabic', [ARCH.KEEP]: 'keep',
};

// modules each style kit has (mirrors blender/shkit/facades.py)
const HAS = {
  tropical: ['win', 'gwin', 'door', 'top', 'corner', 'verandah'],
  adobe: ['win', 'gwin', 'door', 'top', 'corner', 'portal'],
  chalet: ['win', 'bal', 'gwin', 'door', 'top', 'corner'],
  nordic: ['win', 'gwin', 'door', 'top', 'corner'],
  stone: ['win', 'gwin', 'door', 'top', 'corner'],
  indian: ['win', 'grille', 'ac', 'bal', 'cage', 'shop', 'shop2', 'door', 'gwin', 'top', 'corner'],
  brownstone: ['win', 'gwin', 'door', 'top', 'corner', 'fire', 'fire_b'],
  haussmann: ['win', 'bal', 'shop', 'shop2', 'door', 'top', 'corner'],
  deco: ['win', 'shop', 'door', 'top', 'corner'],
  arabic: ['win', 'gwin', 'bal', 'arch', 'door', 'top', 'corner'],
  keep: ['win', 'gwin', 'slit', 'door', 'top', 'corner'],
};
const FALLBACK = { shop2: 'shop', shop: 'gwin', arch: 'shop', gwin: 'win', door: 'gwin', bal: 'win', grille: 'win', ac: 'win', cage: 'bal', slit: 'win' };

function resolve(style, m) {
  const has = HAS[style];
  while (m && !has.includes(m)) m = FALLBACK[m];
  return m || 'win';
}

function hash(a, b, c) {
  let h = Math.imul((a * 73856093) ^ (b * 19349663) ^ (c * 83492791), 0x9e3779b1);
  h ^= h >>> 15;
  h = Math.imul(h, 0x85ebca6b);
  h ^= h >>> 13;
  return (h >>> 0) / 4294967296;
}

// faces of a building box: outward normal, half extent along the normal, width
function faces(b) {
  return [
    { nx: 1, nz: 0, bit: 1, half: b.w / 2, W: b.d },
    { nx: -1, nz: 0, bit: 2, half: b.w / 2, W: b.d },
    { nx: 0, nz: 1, bit: 4, half: b.d / 2, W: b.w },
    { nx: 0, nz: -1, bit: 8, half: b.d / 2, W: b.w },
  ];
}

// upper storey module for floor `f` (0 = first above ground) in bay column `i`
function upperModule(style, b, f, i, n, seed) {
  const top = f === b.upper - 1;
  switch (style) {
    case 'haussmann':
      return f === 0 || (f === 3 && b.upper > 4) || (top && b.upper > 2) ? 'bal' : 'win';
    case 'chalet':
      return top && b.upper > 0 ? 'bal' : 'win';
    case 'brownstone': {
      const col = Math.floor(seed * 97) % Math.max(1, n);
      if (n >= 3 && seed < 0.55 && i === col) return top ? 'fire_b' : 'fire';
      return 'win';
    }
    case 'arabic': {
      const col = Math.floor(seed * 89) % Math.max(1, n);
      return i === col && f % 2 === 0 ? 'bal' : 'win';
    }
    case 'indian': {
      // balconies stack in columns, the rest is a jumble of retrofits
      const balCol = hash(i, 7, Math.floor(seed * 1e6)) < 0.4;
      const r = hash(i, f, Math.floor(seed * 1e6));
      if (balCol) return r < 0.3 ? 'cage' : 'bal';
      return r < 0.35 ? 'grille' : r < 0.55 ? 'ac' : 'win';
    }
    case 'keep':
      return f % 2 === 1 ? 'win' : 'slit';
    default:
      return 'win';
  }
}

function groundModule(style, b, i, n, front, seed) {
  const mid = Math.floor(n / 2);
  const g = b.gType;
  if (g === GROUND.SHOPS) {
    if (front && i === mid && n > 2) return 'door';
    return hash(i, 3, Math.floor(seed * 1e6)) < 0.5 ? 'shop' : 'shop2';
  }
  if (g === GROUND.ARCADE) return 'arch';
  if (g === GROUND.DOORS) return i % 2 === 0 ? 'door' : 'gwin';
  return front && i === mid ? 'door' : 'gwin';
}

// Kit placements for one building. `lod` 0/1 picks nothing here (the
// renderer swaps meshes); returns [] for non-architectural buildings.
export function assembleBuilding(b) {
  if (!b.arch) return [];
  const style = KIT_STYLE[b.style];
  if (!style) return [];
  const p = b.prof;
  const out = [];
  const seed = b.seed;
  const yG = b.y0 + b.sink;
  const yTop = yG + b.gH + b.upper * p.floorH;
  // nominal storey heights of the modules as built in Blender
  const G = p.groundH, H = p.floorH, T = b.top;
  for (const fc of faces(b)) {
    if (b.party & fc.bit) continue;
    const ry = Math.atan2(-fc.nx, -fc.nz);
    const tx = Math.cos(ry), tz = -Math.sin(ry);
    const cx = b.x + fc.nx * fc.half, cz = b.z + fc.nz * fc.half;
    const L = bayLayout(fc.W, p.colW);
    const sx = L.w / p.colW;
    const front = b.front ? (b.front & fc.bit) !== 0 : fc.nz === -1;
    for (let i = 0; i < L.n; i++) {
      const o = L.start + (i + 0.5) * L.w;
      const x = cx + tx * o, z = cz + tz * o;
      out.push({ m: resolve(style, groundModule(style, b, i, L.n, front, seed)), x, y: yG, z, ry, sx, sy: b.gH / G });
      for (let f = 0; f < b.upper; f++) {
        out.push({ m: resolve(style, upperModule(style, b, f, i, L.n, seed)), x, y: yG + b.gH + f * H, z, ry, sx, sy: 1 });
      }
      out.push({ m: 'top', x, y: yTop, z, ry, sx, sy: 1 });
      if (front && b.gType === GROUND.NONE && (style === 'tropical' || style === 'adobe') && i !== Math.floor(L.n / 2) && hash(i, 11, Math.floor(seed * 1e6)) < 0.7) {
        out.push({ m: style === 'tropical' ? 'verandah' : 'portal', x, y: yG, z, ry, sx, sy: b.gH / G });
      }
    }
    // corner pier at this face's +t end, one per storey
    const ex = cx + tx * (fc.W / 2), ez = cz + tz * (fc.W / 2);
    out.push({ m: 'corner', x: ex, y: yG - b.sink, z: ez, ry, sx: 1, sy: (b.gH + b.sink) / H });
    for (let f = 0; f < b.upper; f++) out.push({ m: 'corner', x: ex, y: yG + b.gH + f * H, z: ez, ry, sx: 1, sy: 1 });
    out.push({ m: 'corner', x: ex, y: yTop, z: ez, ry, sx: 1, sy: T / H });
  }
  return out;
}

// Roof furniture: water tanks and stair huts on flat roofs, wind towers in the
// Gulf, chimneys on pitched roofs. `rise` is the pitched roof's height.
export function assembleRoof(b, rise = 0) {
  if (!b.arch) return [];
  const style = KIT_STYLE[b.style];
  const out = [];
  const yTop = b.y0 + b.h;
  const r = (k) => hash(Math.floor(b.x * 10), Math.floor(b.z * 10), k);
  const along = b.w >= b.d;
  if (!b.roof) {
    const ins = 0.8;
    const px = (k) => b.x + (r(k) - 0.5) * Math.max(0, b.w - 4 - ins);
    const pz = (k) => b.z + (r(k + 1) - 0.5) * Math.max(0, b.d - 4 - ins);
    if (style === 'indian') {
      const n = 1 + Math.floor(r(1) * 3);
      for (let k = 0; k < n; k++) out.push({ m: 'roof_tank', x: px(10 + k * 2), y: yTop - 0.9, z: pz(10 + k * 2), ry: r(30 + k) * 6.28, sx: 1, sy: 1 });
      if (b.w > 9 && b.d > 9) out.push({ m: 'roof_stair', x: px(3), y: yTop - 0.9, z: pz(3), ry: along ? 0 : Math.PI / 2, sx: 1, sy: 1 });
    } else if (style === 'arabic') {
      if (r(2) < 0.45 && b.w > 8 && b.d > 8) out.push({ m: 'roof_windtower', x: px(4), y: yTop - 0.9, z: pz(4), ry: 0, sx: 1, sy: 1 });
      if (r(5) < 0.6) out.push({ m: 'roof_tank', x: px(6), y: yTop - 0.9, z: pz(6), ry: 0, sx: 1, sy: 1 });
    } else if (style === 'deco' || style === 'brownstone') {
      if (b.w > 9 && b.d > 9) out.push({ m: 'roof_stair', x: px(7), y: yTop - 0.9, z: pz(7), ry: along ? 0 : Math.PI / 2, sx: 1, sy: 1 });
      if (style === 'brownstone' && r(8) < 0.5) out.push({ m: 'roof_chimney', x: px(9), y: yTop - 0.9, z: pz(9), ry: 0, sx: 1, sy: 1 });
    }
    return out;
  }
  if (rise > 0.5 && style !== 'tropical' && style !== 'arabic' && style !== 'adobe') {
    // a chimney stack through the ridge
    const m = style === 'chalet' || style === 'stone' ? 'roof_chimney_stone' : 'roof_chimney';
    const L = along ? b.w : b.d;
    const o = (r(12) - 0.5) * L * 0.6;
    out.push({ m, x: b.x + (along ? o : 0), y: yTop + rise - 1.4, z: b.z + (along ? 0 : o), ry: along ? 0 : Math.PI / 2, sx: 1, sy: 1 });
  }
  return out;
}

// Castle placements from layout.castle: wall courses stacked from each
// segment's footing, wall-walk on top, gate, and towers stacked in drums.
export function assembleCastle(c) {
  const out = [];
  const T = 2.6;
  for (const s of c.segs) {
    const dx = s.x1 - s.x0, dz = s.z1 - s.z0;
    const L = Math.hypot(dx, dz);
    const mx = (s.x0 + s.x1) / 2, mz = (s.z0 + s.z1) / 2;
    // outward normal: away from the castle centre
    let nx = dz / L, nz = -dx / L;
    if ((mx - c.x) * nx + (mz - c.z) * nz < 0) { nx = -nx; nz = -nz; }
    const ry = Math.atan2(-nx, -nz);
    const sx = (L + 0.3) / 6;
    if (s.gate) {
      out.push({ m: 'castle_gate', x: mx, y: s.base, z: mz, ry, sx, sy: (c.wallTop + 2.4 - s.base) / 14 });
      continue;
    }
    const h = c.wallTop - s.base;
    const n = Math.max(1, Math.ceil(h / 4));
    for (let k = 0; k < n; k++) out.push({ m: 'castle_wall', x: mx, y: c.wallTop - (k + 1) * 4, z: mz, ry, sx, sy: 1 });
    out.push({ m: 'castle_wallwalk', x: mx, y: c.wallTop, z: mz, ry, sx, sy: 1 });
  }
  for (const t of c.towers) {
    const h = t.top - t.y0;
    const n = Math.max(1, Math.ceil(h / 4));
    for (let k = 0; k < n; k++) out.push({ m: 'castle_drum', x: t.x, y: t.top - (k + 1) * 4, z: t.z, ry: 0, sx: t.r, sy: 1, sz: t.r });
    out.push({ m: t.roof === 'cone' ? 'castle_cone' : 'castle_crenel', x: t.x, y: t.top, z: t.z, ry: 0, sx: t.r, sy: t.roof === 'cone' ? t.r : 1, sz: t.r });
  }
  return out;
}

// Street props for one city cell: lamps along the kerb, street trees between
// them and parked cars, using the flavor's lamp/tree types.
export function assembleStreet(layout, i, j) {
  const f = layout.flavor;
  if (!f) return [];
  const t = layout.types[j * layout.N + i];
  if (t !== 1 && t !== 3 && t !== 4) return [];
  const map = layout.map;
  const cell = layout.cell, st = layout.street;
  const c = layout.center(i, j);
  const out = [];
  const kerb = cell / 2 - st / 2 - 0.7; // on the sidewalk, just behind the kerb
  const lamp = 'lamp_' + f.lamp;
  const tree = 'tree_' + f.trees;
  // two sides of each cell (the other two belong to the neighbours)
  for (const side of [0, 1]) {
    const nx = side === 0 ? 0 : 1, nz = side === 0 ? 1 : 0;
    const tx = nz, tz = -nx;
    const L = cell - st - 4;
    const n = Math.max(1, Math.floor(L / 30));
    for (let k = 0; k < n; k++) {
      const o = -L / 2 + (k + 0.5) * (L / n);
      const x = c.x + nx * kerb + tx * o, z = c.z + nz * kerb + tz * o;
      const ry = Math.atan2(-nx, -nz); // the lamp arm reaches over the road
      out.push({ m: lamp, x, y: map.base(x, z), z, ry, sx: 1, sy: 1 });
      const r = hash(i * 2 + side, j, k);
      if (f.trees && r < 0.75) {
        const o2 = o + L / n / 2;
        if (o2 < L / 2) {
          const x2 = c.x + nx * kerb + tx * o2, z2 = c.z + nz * kerb + tz * o2;
          out.push({ m: tree, x: x2, y: map.base(x2, z2) - 0.1, z: z2, ry: r * 40, sx: 0.85 + r * 0.3, sy: 0.85 + r * 0.3, sz: 0.85 + r * 0.3 });
        }
      }
      if (hash(j, i * 2 + side, k + 5) < f.cars) {
        const o3 = o + 6 + hash(k, i, j) * 8;
        if (o3 < L / 2) {
          const kc = kerb + 0.7 + 1.3;
          const x3 = c.x + nx * kc + tx * o3, z3 = c.z + nz * kc + tz * o3;
          out.push({ m: hash(k, j, i) < 0.5 ? 'car_sedan' : 'car_hatch', x: x3, y: map.base(x3, z3), z: z3, ry: Math.atan2(tx, tz), sx: 1, sy: 1, tint: hash(i, k, j) });
        }
      }
    }
  }
  return out;
}

export { PROFILES, FLAVORS };
