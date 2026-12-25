// Dump a piece of a game map for the Blender showcase: building boxes, kit
// placements (the same ones the game makes), roof triangles, castle, street
// props and a terrain patch with its paint. Blender assembles it from the kit
// modules (blender/shkit/showcase.py), so the renders show the game's layout.
//   node scripts/showcase-dump.mjs <map> <x> <z> <radius> <out.json>
import fs from 'node:fs';
import { MapRuntime, MAPS } from '../src/world/maps.js';
import { assembleBuilding, assembleRoof, assembleCastle, assembleStreet, KIT_STYLE } from '../src/world/facadeAssembly.js';
import { RoofBuilder, roofRise } from '../src/world/roofs.js';

const [, , mapId, sx, sz, srad, out] = process.argv;
const ox = +sx, oz = +sz, R = +srad;
const map = new MapRuntime(MAPS[mapId]);
const L = map.city;
const near = (x, z, r = 0) => Math.hypot(x - ox, z - oz) < R + r;
const buildings = L.buildings.filter((b) => near(b.x, b.z, Math.max(b.w, b.d) / 2));
const place = [];
const boxes = [];
const rb = new RoofBuilder();
for (const b of buildings) {
  boxes.push([b.x, b.y0, b.z, b.w, b.h, b.d, ...(b.tint || [0.7, 0.7, 0.7]), b.arch ? 1 : 0, b.roof ? 1 : 0]);
  for (const p of assembleBuilding(b)) place.push({ ...p, s: b.style, ks: KIT_STYLE[b.style], tint: b.tint });
  for (const p of assembleRoof(b, roofRise(b))) place.push({ ...p, s: 'props' });
  if (b.roof) rb.add(b);
}
if (L.castle && near(L.castle.x, L.castle.z, 120)) for (const p of assembleCastle(L.castle)) place.push({ ...p, s: 'castle' });
for (let j = 0; j < L.N; j++) for (let i = 0; i < L.N; i++) {
  const c = L.center(i, j);
  if (!near(c.x, c.z, L.cell)) continue;
  for (const p of assembleStreet(L, i, j)) if (near(p.x, p.z)) place.push({ ...p, s: 'props' });
}
const roof = rb.build();
// terrain patch: heights and paint (0 lot, 1 sidewalk, 2 road, 3 lawn) on a 2 m grid
const step = 2, n = Math.ceil((R * 2) / step) + 1;
const H = [], P = [];
const hs = L.street / 2, C = L.cell;
for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
  const x = ox - R + i * step, z = oz - R + j * step;
  H.push(+map.base(x, z).toFixed(2));
  const gi = Math.floor((x - L.x0) / C), gj = Math.floor((z - L.z0) / C);
  const t = gi >= 0 && gj >= 0 && gi < L.N && gj < L.N ? L.types[gj * L.N + gi] : 0;
  let k = 3;
  if (t === 1 || t === 3 || t === 4) {
    const fx = x - L.x0 - gi * C, fz = z - L.z0 - gj * C;
    const e = Math.min(fx, C - fx, fz, C - fz);
    k = e < hs ? 2 : e < hs + 3.5 ? 1 : 0;
  } else if (t === 2) k = 3;
  P.push(k);
}
// the nearest street crossing, where the cameras stand
const street = [L.x0 + Math.round((ox - L.x0) / C) * C, L.z0 + Math.round((oz - L.z0) / C) * C];
const json = {
  map: mapId, origin: [ox, oz], radius: R, street, ground: map.base(street[0], street[1]),
  boxes, place,
  roof: roof ? { pos: Array.from(roof.attributes.position.array, (v) => +v.toFixed(3)), col: Array.from(roof.attributes.color.array, (v) => +v.toFixed(3)), uv: Array.from(roof.attributes.uv.array, (v) => +v.toFixed(3)) } : null,
  terrain: { n, step, H, P },
  flavor: MAPS[mapId].city.style,
};
fs.writeFileSync(out, JSON.stringify(json));
const counts = {};
for (const p of place) counts[p.m] = (counts[p.m] || 0) + 1;
console.log(mapId, 'buildings', buildings.length, 'placements', place.length, JSON.stringify(counts));
