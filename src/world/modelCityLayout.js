// Layout for a city modelled in Blender (Aurora Bay). It offers the same
// interface as CityLayout - obstacleTop() for collisions, typeAt() for
// vegetation and ground units, openSpot()/roofSpot() for missions and the
// cell grid the terrain shader paints - but its data comes from the export
// of blender/aurora_bay_city.py instead of being generated here.
// Pure data (no three.js) so it also runs in Node tests.
import { CELL } from './cityLayout.js';
import { AURORA_DATA } from './cities/auroraBayData.js';
import { waterSD, citySD, inAirport } from './cities/auroraBayGeo.js';

// raw grid values understood by the terrain shader for model cities
export const MODEL_CELL = { PAVED: 4, LAWN: 5 };

export function decodeBase64(b64, Type) {
  const bin = typeof atob === 'function' ? atob(b64) : Buffer.from(b64, 'base64').toString('binary');
  const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  return new Type(u8.buffer);
}

function insidePoly(poly, x, z) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, zi] = poly[i], [xj, zj] = poly[j];
    if ((zi > z) !== (zj > z) && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) inside = !inside;
  }
  return inside;
}

export class ModelCityLayout {
  constructor(map, def) {
    this.isModel = true;
    this.map = map;
    this.def = def;
    this.data = AURORA_DATA;
    this.cityY = AURORA_DATA.cityY;
    // ground-paint grid (16 m cells) covering the whole city
    this.cell = 16;
    this.street = 0;
    this.x0 = -4400;
    this.z0 = -3900;
    this.N = Math.ceil(9600 / this.cell);
    const N = this.N;
    this.types = new Uint8Array(N * N);
    this.heightClass = new Uint8Array(N * N);
    for (let j = 0; j < N; j++) {
      const z = this.z0 + (j + 0.5) * this.cell;
      for (let i = 0; i < N; i++) {
        const x = this.x0 + (i + 0.5) * this.cell;
        // the airfield keeps the terrain's own grass between runway and taxiways
        if (citySD(x, z) > 0 && waterSD(x, z) > 0 && !inAirport(x, z)) this.types[j * N + i] = MODEL_CELL.PAVED;
      }
    }
    this.parks = AURORA_DATA.parks;
    for (const poly of this.parks) {
      let mnx = Infinity, mxx = -Infinity, mnz = Infinity, mxz = -Infinity;
      for (const [x, z] of poly) { mnx = Math.min(mnx, x); mxx = Math.max(mxx, x); mnz = Math.min(mnz, z); mxz = Math.max(mxz, z); }
      const i0 = Math.max(0, Math.floor((mnx - this.x0) / this.cell)), i1 = Math.min(N - 1, Math.floor((mxx - this.x0) / this.cell));
      const j0 = Math.max(0, Math.floor((mnz - this.z0) / this.cell)), j1 = Math.min(N - 1, Math.floor((mxz - this.z0) / this.cell));
      for (let j = j0; j <= j1; j++) {
        for (let i = i0; i <= i1; i++) {
          if (insidePoly(poly, this.x0 + (i + 0.5) * this.cell, this.z0 + (j + 0.5) * this.cell)) this.types[j * N + i] = MODEL_CELL.LAWN;
        }
      }
    }
    // collision boxes, bucketed on a coarser grid
    const o = decodeBase64(AURORA_DATA.obstacles, Int16Array);
    this.obstacles = [];
    this.bcell = 64;
    this.bN = Math.ceil(9600 / this.bcell);
    this.buckets = new Array(this.bN * this.bN);
    for (let k = 0; k < o.length; k += 6) this._addObstacle(o[k], o[k + 2], o[k + 1], o[k + 3], o[k + 4] <= -9999 ? -1e4 : o[k + 4], o[k + 5]);
    // rooftops (for rooftop air-defence sites) in the CityLayout building format
    this.buildings = AURORA_DATA.roofs.map(([x, z, y, w, d]) => ({ x, z, w, d, y0: this.cityY, h: y - this.cityY }));
    this.landmarks = [];
    this.spires = [];
    this.arches = [];
    this.containers = [];
    this.cranes = [];
  }

  _addObstacle(x0, x1, z0, z1, bottom, top) {
    const id = this.obstacles.length;
    this.obstacles.push({ x0, x1, z0, z1, bottom, top });
    const c = this.bcell, N = this.bN;
    const i0 = Math.max(0, Math.floor((x0 - this.x0) / c)), i1 = Math.min(N - 1, Math.floor((x1 - this.x0) / c));
    const j0 = Math.max(0, Math.floor((z0 - this.z0) / c)), j1 = Math.min(N - 1, Math.floor((z1 - this.z0) / c));
    for (let j = j0; j <= j1; j++) {
      for (let i = i0; i <= i1; i++) {
        const k = j * N + i;
        (this.buckets[k] || (this.buckets[k] = [])).push(id);
      }
    }
  }

  index(x, z) {
    const i = Math.floor((x - this.x0) / this.cell);
    const j = Math.floor((z - this.z0) / this.cell);
    if (i < 0 || j < 0 || i >= this.N || j >= this.N) return -1;
    return j * this.N + i;
  }

  typeAt(x, z) {
    const k = this.index(x, z);
    if (k < 0) return CELL.NONE;
    const t = this.types[k];
    return t === MODEL_CELL.PAVED ? CELL.URBAN : t === MODEL_CELL.LAWN ? CELL.PARK : CELL.NONE;
  }

  // tallest obstacle containing (x, z) whose underside is below height y
  obstacleTop(x, z, y = Infinity) {
    const i = Math.floor((x - this.x0) / this.bcell);
    const j = Math.floor((z - this.z0) / this.bcell);
    if (i < 0 || j < 0 || i >= this.bN || j >= this.bN) return -Infinity;
    const list = this.buckets[j * this.bN + i];
    if (!list) return -Infinity;
    let best = -Infinity;
    for (let n = 0; n < list.length; n++) {
      const o = this.obstacles[list[n]];
      if (x < o.x0 || x > o.x1 || z < o.z0 || z > o.z1) continue;
      if (o.bottom > y + 3) continue;
      if (o.top > best) best = o.top;
    }
    return best;
  }

  _density() {
    return 0;
  }

  // open ground (park, plaza, port yard) near a point, for placing ground units
  openSpot(x, z, rand, maxR = 3000) {
    const cand = this.data.open.filter(([px, pz]) => Math.hypot(px - x, pz - z) < maxR && this.obstacleTop(px, pz) < this.cityY + 1);
    if (!cand.length) return null;
    const [px, pz] = cand[Math.floor(rand() * cand.length)];
    return { x: px, z: pz, y: this.map.base(px, pz) };
  }

  // a flat rooftop near a point (for rooftop air-defence sites)
  roofSpot(x, z, rand, minH = 30, maxH = 160) {
    const cand = this.buildings.filter((b) => b.h >= minH && b.h <= maxH && b.w > 22 && b.d > 22 && Math.hypot(b.x - x, b.z - z) < 4000);
    if (!cand.length) return null;
    const b = cand[Math.floor(rand() * cand.length)];
    return { x: b.x, z: b.z, y: b.y0 + b.h };
  }
}
