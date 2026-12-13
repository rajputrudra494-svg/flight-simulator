// Deterministic city layout: a street grid of blocks (urban, park, port),
// buildings with heights driven by downtown "districts", landmarks, a bridge
// and an obstacle grid so aircraft, bullets and the camera collide with
// buildings. Pure data (no three.js) so it also runs in Node tests.
import { mulberry32 } from './noise.js';
import { FLAVORS, PROFILES, ARCH, GROUND } from './architecture.js';

const clamp01 = (v) => (v < 0 ? 0 : v > 1 ? 1 : v);

export const CELL = { NONE: 0, URBAN: 1, PARK: 2, PORT: 3 };

// Facade styles understood by the building shader (City.js)
export const STYLE = { GLASS: 0, OFFICE: 1, RESIDENTIAL: 2, GULF: 3, GOLD: 4, WAREHOUSE: 5, EURO: 6 };
export const SHAPE = { BOX: 0, ROUND: 1, HEX: 2 };

export class CityLayout {
  constructor(map, def) {
    this.map = map;
    this.def = def;
    this.cell = def.cell || 120;
    this.street = def.street || 18;
    this.flavor = FLAVORS[def.style] || null;
    this.plotWalls = [];
    // the grid also covers outlying sites (a castle on a hill outside a town)
    let reach = def.radius;
    if (def.castle) reach = Math.max(reach, Math.hypot(def.castle.x - def.x, def.castle.z - def.z) + 260);
    const N = Math.ceil((reach * 2) / this.cell) + 4;
    this.N = N;
    this.x0 = def.x - (N / 2) * this.cell;
    this.z0 = def.z - (N / 2) * this.cell;
    this.types = new Uint8Array(N * N);
    this.heightClass = new Uint8Array(N * N);
    this.buildings = [];
    this.containers = [];
    this.cranes = [];
    this.landmarks = [];
    this.spires = [];
    this.obstacles = [];
    this.buckets = new Array(N * N);
    this.rand = mulberry32((def.seed || 77) >>> 0);
    this._cells();
    this._buildings();
    this._landmarks();
    if (def.castle) this._castle(def.castle);
    if (def.bridge) this._bridge(def.bridge);
    this.arches = [];
    for (const b of def.bridges || []) this._archBridge(b);
  }

  index(x, z) {
    const i = Math.floor((x - this.x0) / this.cell);
    const j = Math.floor((z - this.z0) / this.cell);
    if (i < 0 || j < 0 || i >= this.N || j >= this.N) return -1;
    return j * this.N + i;
  }

  typeAt(x, z) {
    const k = this.index(x, z);
    return k < 0 ? 0 : this.types[k];
  }

  center(i, j) {
    return { x: this.x0 + (i + 0.5) * this.cell, z: this.z0 + (j + 0.5) * this.cell };
  }

  // tallest obstacle containing (x, z) whose underside is below height y
  obstacleTop(x, z, y = Infinity) {
    const k = this.index(x, z);
    if (k < 0) return -Infinity;
    const list = this.buckets[k];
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

  _addObstacle(x0, x1, z0, z1, bottom, top) {
    const id = this.obstacles.length;
    this.obstacles.push({ x0, x1, z0, z1, bottom, top });
    const c = this.cell;
    const i0 = Math.max(0, Math.floor((x0 - this.x0) / c)), i1 = Math.min(this.N - 1, Math.floor((x1 - this.x0) / c));
    const j0 = Math.max(0, Math.floor((z0 - this.z0) / c)), j1 = Math.min(this.N - 1, Math.floor((z1 - this.z0) / c));
    for (let j = j0; j <= j1; j++) {
      for (let i = i0; i <= i1; i++) {
        const k = j * this.N + i;
        (this.buckets[k] || (this.buckets[k] = [])).push(id);
      }
    }
  }

  _density(x, z) {
    let peak = 0;
    for (const d of this.def.districts || []) {
      const t = Math.hypot(x - d.x, z - d.z) / d.r;
      peak = Math.max(peak, d.h * Math.exp(-t * t));
    }
    return peak;
  }

  _excluded(x, z, margin = 0) {
    const map = this.map;
    const ab = map.airbase;
    if (ab) {
      const { u, v } = map.toAirbaseLocal(x, z);
      if (Math.abs(u) < ab.halfL + 450 + margin && Math.abs(v) < ab.halfW + 380 + margin) return true;
    }
    for (const e of this.def.exclude || []) if (Math.hypot(x - e.x, z - e.z) < e.r + margin) return true;
    return false;
  }

  // buildings under the runway approach paths stay low
  _approachCap(x, z) {
    const ab = this.map.airbase;
    if (!ab) return Infinity;
    const { u, v } = this.map.toAirbaseLocal(x, z);
    const beyond = Math.abs(u) - ab.length / 2;
    if (beyond > 0 && beyond < 7000 && Math.abs(v) < 500 + beyond * 0.15) return 18 + beyond * 0.02;
    return Infinity;
  }

  _cells() {
    const { def, map, N } = this;
    const base = map.base;
    const wl = map.waterLevel;
    const half = (this.cell - this.street) / 2;
    const water = new Uint8Array(N * N);
    for (let j = 0; j < N; j++) {
      for (let i = 0; i < N; i++) {
        const { x, z } = this.center(i, j);
        const k = j * N + i;
        const hs = [base(x, z), base(x - half, z - half), base(x + half, z - half), base(x - half, z + half), base(x + half, z + half)];
        let mn = Infinity, mx = -Infinity;
        for (const h of hs) { mn = Math.min(mn, h); mx = Math.max(mx, h); }
        if (mn < wl + 1.5) { water[k] = 1; continue; }
        const dist = Math.hypot(x - def.x, z - def.z);
        const ragged = def.radius * (0.84 + 0.26 * map.n2.noise(x / 2600 + 3.1, z / 2600 - 7.7));
        if (dist > ragged) continue;
        if (def.shape && !def.shape(x, z)) continue;
        if (mx - mn > 16) continue;
        if (this._excluded(x, z)) continue;
        let type = CELL.URBAN;
        const parkChance = (def.parks ?? 0.07) * (0.6 + (dist / def.radius) * 0.8);
        if (this.rand() < parkChance && this._density(x, z) < 260) type = CELL.PARK;
        this.types[k] = type;
      }
    }
    // port: urban cells on the shore inside the port sector become docks
    if (def.port) {
      const P = def.port;
      for (let j = 1; j < N - 1; j++) {
        for (let i = 1; i < N - 1; i++) {
          const k = j * N + i;
          if (!this.types[k]) continue;
          const { x, z } = this.center(i, j);
          if (Math.hypot(x - P.x, z - P.z) > P.r) continue;
          let shore = false;
          for (let dj = -1; dj <= 1 && !shore; dj++) for (let di = -1; di <= 1; di++) if (water[(j + dj) * N + i + di]) { shore = true; break; }
          if (shore || this.rand() < 0.35) this.types[k] = CELL.PORT;
        }
      }
    }
    this.water = water;
  }

  _height(x, z, dist) {
    const def = this.def;
    const peak = this._density(x, z);
    const low = (def.lowRise ?? 14) * (1 - Math.min(1, dist / def.radius) * 0.5);
    return { peak, low };
  }

  _place(b) {
    const map = this.map;
    const hw = b.w / 2, hd = b.d / 2;
    if (b.y0 === undefined) {
      let y0 = Infinity;
      for (const [dx, dz] of [[-hw, -hd], [hw, -hd], [-hw, hd], [hw, hd], [0, 0]]) y0 = Math.min(y0, map.base(b.x + dx, b.z + dz));
      b.y0 = y0 - 1.2;
    }
    const cap = this._approachCap(b.x, b.z);
    if (b.h > cap) {
      b.h = Math.max(6, cap);
      if (b.arch) b.upper = Math.max(0, Math.floor((b.h - b.sink - b.gH - b.top) / b.prof.floorH));
    }
    this.buildings.push(b);
    this._addObstacle(b.x - hw, b.x + hw, b.z - hd, b.z + hd, -1e4, b.y0 + b.h);
    return b;
  }

  _tower(x, z, w, d, h, opts) {
    const r = this.rand;
    const gulf = this.def.style === 'gulf';
    let style = opts.style;
    if (style === undefined) {
      if (gulf) style = r() < 0.45 ? STYLE.GULF : r() < 0.6 ? STYLE.GOLD : STYLE.GLASS;
      else style = h > 70 ? (r() < 0.72 ? STYLE.GLASS : STYLE.OFFICE) : h > 28 ? (r() < 0.65 ? STYLE.OFFICE : STYLE.GLASS) : STYLE.RESIDENTIAL;
    }
    const seed = r();
    const lit = 0.35 + r() * 0.45;
    let shape = SHAPE.BOX;
    if (h > 60 && r() < (gulf ? 0.35 : 0.2)) shape = gulf && r() < 0.6 ? SHAPE.HEX : SHAPE.ROUND;
    if (shape !== SHAPE.BOX) w = d = Math.min(w, d);
    const tint = opts.tint ?? this._tint(style);
    // tall towers sometimes step back in tiers
    if (shape === SHAPE.BOX && h > 90 && r() < 0.45) {
      const t1 = h * (0.45 + r() * 0.2), t2 = h * (0.75 + r() * 0.1);
      this._place({ x, z, w, d, h: t1, style, shape, seed, lit, tint });
      const b2 = this._place({ x, z, w: w * 0.78, d: d * 0.78, h: t2, style, shape, seed, lit, tint });
      const b3 = this._place({ x, z, w: w * 0.55, d: d * 0.55, h, style, shape, seed, lit, tint });
      if (h > 140 && r() < 0.7) this.spires.push({ x, z, y: b3.y0 + b3.h, h: 12 + r() * 30 });
      void b2;
      return;
    }
    const b = this._place({ x, z, w, d, h, style, shape, seed, lit, tint, roof: opts.roof && h < 30 ? 'gable' : 0 });
    if (h > 120 && r() < 0.55) this.spires.push({ x, z, y: b.y0 + b.h, h: 10 + r() * 35 });
  }

  _tint(style) {
    const r = this.rand();
    switch (style) {
      case STYLE.GLASS: return [[0.32, 0.48, 0.58], [0.25, 0.4, 0.45], [0.38, 0.46, 0.52], [0.22, 0.3, 0.42]][Math.floor(r * 4)];
      case STYLE.OFFICE: return [[0.72, 0.7, 0.66], [0.6, 0.6, 0.6], [0.78, 0.74, 0.66], [0.5, 0.52, 0.55]][Math.floor(r * 4)];
      case STYLE.RESIDENTIAL: return [[0.66, 0.42, 0.32], [0.82, 0.78, 0.7], [0.72, 0.62, 0.5], [0.85, 0.82, 0.76], [0.55, 0.5, 0.46]][Math.floor(r * 5)];
      case STYLE.GULF: return [[0.92, 0.88, 0.8], [0.86, 0.8, 0.7], [0.95, 0.94, 0.92]][Math.floor(r * 3)];
      case STYLE.GOLD: return [[0.78, 0.62, 0.34], [0.7, 0.58, 0.4]][Math.floor(r * 2)];
      case STYLE.EURO: return [[0.86, 0.8, 0.66], [0.8, 0.72, 0.58], [0.9, 0.86, 0.78], [0.74, 0.66, 0.56], [0.84, 0.74, 0.6], [0.7, 0.72, 0.7]][Math.floor(r * 6)];
      default: return [0.6, 0.6, 0.6];
    }
  }

  _buildings() {
    const { N, def } = this;
    const r = this.rand;
    const inner = this.cell - this.street - 8;
    // building line of the street-frontage blocks: the back of a 3.5 m sidewalk
    const front = this.cell - this.street - 7;
    for (let j = 0; j < N; j++) {
      for (let i = 0; i < N; i++) {
        const k = j * N + i;
        const type = this.types[k];
        if (!type || type === CELL.PARK || type > 3) continue;
        const { x, z } = this.center(i, j);
        const dist = Math.hypot(x - def.x, z - def.z);
        if (type === CELL.PORT) {
          this._portBlock(x, z, inner);
          continue;
        }
        const { peak, low } = this._height(x, z, dist);
        this.heightClass[k] = Math.min(255, Math.round(peak));
        const jitter = (s) => (r() - 0.5) * s;
        if (peak > 110) {
          // downtown: one or two towers, sometimes on a podium
          if (r() < 0.35) this._place({ x, z, w: inner, d: inner, h: 10 + r() * 12, style: STYLE.OFFICE, shape: SHAPE.BOX, seed: r(), lit: 0.6, tint: this._tint(STYLE.OFFICE) });
          if (r() < 0.62) {
            const s = inner * (0.55 + r() * 0.3);
            this._tower(x + jitter(inner - s), z + jitter(inner - s), s, s * (0.75 + r() * 0.4), peak * (0.45 + r() * 0.75), {});
          } else {
            const s = inner * 0.42;
            this._tower(x - inner * 0.26, z + jitter(10), s, s * (0.8 + r() * 0.4), peak * (0.35 + r() * 0.7), {});
            this._tower(x + inner * 0.26, z + jitter(10), s, s * (0.8 + r() * 0.4), peak * (0.35 + r() * 0.7), {});
          }
          continue;
        }
        if (this.flavor) {
          this._flavorBlock(x, z, front, peak, dist);
          continue;
        }
        if (def.style === 'euro' && peak <= 110) {
          this._perimeterBlock(x, z, inner, low, peak);
          continue;
        }
        if (peak > 35) {
          // midtown: up to four mid-rise buildings
          for (let q = 0; q < 4; q++) {
            if (r() < 0.12) continue;
            const qx = x + (q % 2 ? 1 : -1) * inner * 0.25, qz = z + (q < 2 ? 1 : -1) * inner * 0.25;
            const s = inner * 0.5 * (0.7 + r() * 0.25);
            this._tower(qx, qz, s, s * (0.8 + r() * 0.4), Math.max(low, 12 + r() * peak), {});
          }
        } else {
          // suburbs: small low buildings
          const n = 2;
          for (let a = 0; a < n; a++) {
            for (let b = 0; b < n; b++) {
              if (r() < 0.22) continue;
              const qx = x + (a - (n - 1) / 2) * inner / n, qz = z + (b - (n - 1) / 2) * inner / n;
              const s = (inner / n) * (0.5 + r() * 0.3);
              this._tower(qx, qz, s, s * (0.8 + r() * 0.5), low * (0.45 + r() * 0.7), { style: STYLE.RESIDENTIAL, roof: r() < (def.pitched ?? 0.55) ? 'gable' : 0 });
            }
          }
        }
      }
    }
  }

  // ------------------------------------------------------------------
  // Architectural blocks: plots along the street, storeys that follow the
  // zone (not per-building dice), party walls between terraced houses.
  // ------------------------------------------------------------------
  _pick(list) {
    return list[Math.floor(this.rand() * list.length) % list.length];
  }

  _flavorBlock(x, z, front, peak, dist) {
    const f = this.flavor, r = this.rand;
    // slow noise so neighbouring blocks share a height character
    const nz = clamp01(0.5 + 0.5 * this.map.n2.noise(x / 900 + 11.3, z / 900 - 4.1));
    const inCore = dist < this.def.radius * f.core;
    if (peak > 35) {
      const t = clamp01((peak - 35) / 75);
      const fl = Math.round(f.midFloors[0] + (f.midFloors[1] - f.midFloors[0]) * (t * 0.7 + nz * 0.3));
      if (f.midMode === 'slabs' && r() < 0.65) this._slabBlock(x, z, front, fl);
      else this._frontage(x, z, front, fl, f.mid, true);
      return;
    }
    const k = clamp01(nz * 0.7 + (inCore ? 0.35 : -0.1) + peak / 80);
    const fl = Math.round(f.floors[0] + (f.floors[1] - f.floors[0]) * k);
    if (f.attached || inCore) this._frontage(x, z, front, fl, f.low, false);
    else this._detached(x, z, front, fl);
  }

  // a terraced street block: four rows of buildings around a courtyard
  _frontage(x, z, front, floors, list, mid) {
    const f = this.flavor, r = this.rand;
    const uniform = this.def.style === 'euro';
    const half = front / 2;
    const D = Math.min(f.depth[0] + (f.depth[1] - f.depth[0]) * r(), half - 4);
    const blockStyle = this._pick(list);
    if (front < 2 * D + 8) {
      this._archBuilding(x, z, front, front, floors, blockStyle, {});
      return;
    }
    const sides = [
      { cx: x, cz: z - half + D / 2, L: front, alongX: true, front: 8 },
      { cx: x, cz: z + half - D / 2, L: front, alongX: true, front: 4 },
      { cx: x - half + D / 2, cz: z, L: front - 2 * D, alongX: false, front: 2 },
      { cx: x + half - D / 2, cz: z, L: front - 2 * D, alongX: false, front: 1 },
    ];
    for (const s of sides) {
      const widths = [];
      let rem = s.L;
      while (rem > 0.5) {
        let pw = f.plot[0] + (f.plot[1] - f.plot[0]) * r();
        if (rem - pw < f.plot[0] * 0.7) pw = rem;
        widths.push(pw);
        rem -= pw;
      }
      // storeys and profile per plot, then runs of equal plots become one
      // building that remembers its plot lines (drawn as downpipes and joints)
      const plots = widths.map((pw, k) => {
        const first = k === 0, last = k === widths.length - 1;
        let fl = floors;
        if (!uniform) fl += r() < f.vary * 0.6 ? -1 : r() < f.vary * 0.4 ? 1 : 0;
        if (s.alongX && (first || last) && r() < (uniform ? 0.25 : 0.35)) fl += 1;
        return { pw, fl: Math.max(1, fl), id: r() < 0.25 ? this._pick(list) : blockStyle };
      });
      let off = -s.L / 2;
      for (let k = 0; k < plots.length;) {
        let e = k + 1;
        while (e < plots.length && plots[e].fl === plots[k].fl && plots[e].id === plots[k].id && e - k < 6) e++;
        let len = 0;
        const splits = [];
        for (let q = k; q < e; q++) {
          if (q > k) splits.push(len);
          len += plots[q].pw;
        }
        const c = off + len / 2;
        // party walls: faces against a neighbour (bits: 1 +x, 2 -x, 4 +z, 8 -z)
        let party = 0;
        if (s.alongX) {
          if (k > 0) party |= 2;
          if (e < plots.length) party |= 1;
        } else party |= 4 | 8;
        const b = this._archBuilding(s.alongX ? s.cx + c : s.cx, s.alongX ? s.cz : s.cz + c, s.alongX ? len : D, s.alongX ? D : len, plots[k].fl, plots[k].id, { party, mid });
        if (b && splits.length) b.splits = splits.map((v) => v - len / 2);
        if (b) b.front = s.front;
        off += len;
        k = e;
      }
    }
  }

  // detached houses on their own plots, set back from the street
  _detached(x, z, front, floors) {
    const f = this.flavor, r = this.rand;
    const half = front / 2;
    const pd = Math.min(half - 1, f.house[1] + 9);
    const rows = [
      { alongX: true, sgn: -1, L: front }, { alongX: true, sgn: 1, L: front },
      { alongX: false, sgn: -1, L: front - 2 * pd }, { alongX: false, sgn: 1, L: front - 2 * pd },
    ];
    for (const row of rows) {
      if (row.L < f.plot[0]) continue;
      const n = Math.max(1, Math.floor(row.L / (f.plot[0] + (f.plot[1] - f.plot[0]) * 0.5)));
      const pw = row.L / n;
      for (let k = 0; k < n; k++) {
        if (r() < 0.12) continue;
        const along = -row.L / 2 + pw * (k + 0.5);
        const hw = Math.min(pw - 3, f.house[0] + (f.house[1] - f.house[0]) * r());
        const hd = Math.min(pd - 4, f.house[0] + (f.house[1] - f.house[0]) * r());
        if (hw < 5 || hd < 5) continue;
        const sb = 2 + r() * 3;
        const depthC = half - sb - hd / 2;
        const bx = row.alongX ? x + along : x + row.sgn * depthC;
        const bz = row.alongX ? z + row.sgn * depthC : z + along;
        let fl = Math.max(1, Math.min(f.floors[1], floors + (r() < 0.3 ? -1 : r() > 0.8 ? 1 : 0)));
        const id = this._pick(f.low);
        const b = this._archBuilding(bx, bz, row.alongX ? hw : hd, row.alongX ? hd : hw, fl, id, {});
        if (b) b.front = row.alongX ? (row.sgn < 0 ? 8 : 4) : (row.sgn < 0 ? 2 : 1);
        if (f.walls) {
          // plot boundary wall
          const px = row.alongX ? x + along : x + row.sgn * (half - pd / 2);
          const pz = row.alongX ? z + row.sgn * (half - pd / 2) : z + along;
          const ew = row.alongX ? pw - 0.6 : pd, ed = row.alongX ? pd : pw - 0.6;
          this.plotWalls.push([px - ew / 2, pz - ed / 2, px + ew / 2, pz + ed / 2]);
        }
        // stepped adobe: a smaller room block on the roof, set back from the street
        if (b && f.stepped && fl < 3 && r() < f.stepped) {
          const p = PROFILES[id];
          const sw = b.w * (0.45 + r() * 0.2), sd = b.d * (0.45 + r() * 0.2);
          const ox = row.alongX ? (r() - 0.5) * (b.w - sw) : -row.sgn * (b.w - sw) / 2;
          const oz = row.alongX ? -row.sgn * (b.d - sd) / 2 : (r() - 0.5) * (b.d - sd);
          this._archBuilding(b.x + ox, b.z + oz, sw, sd, 1, id, { y0: b.y0 + b.h - b.top, sink: 0, groundH: p.floorH, ground: GROUND.NONE });
        }
      }
    }
  }

  // residential towers ("housing societies") inside a walled compound
  _slabBlock(x, z, front, floors) {
    const f = this.flavor, r = this.rand;
    const half = front / 2;
    this.plotWalls.push([x - half, z - half, x + half, z + half]);
    const spots = front > 70 ? [[-1, -1], [1, -1], [-1, 1], [1, 1]] : [[-1, 0], [1, 0]];
    for (const [a, b] of spots) {
      if (spots.length > 2 && r() < 0.25) continue;
      const w = 15 + r() * 7, d = 11 + r() * 5;
      const along = r() < 0.5;
      const bx = x + a * front * (spots.length > 2 ? 0.24 : 0.25), bz = z + b * front * 0.24;
      const fl = Math.max(6, floors + Math.round((r() - 0.5) * 6));
      this._archBuilding(bx, bz, along ? w : d, along ? d : w, fl, this._pick(f.mid || f.low), { ground: GROUND.DOORS, groundH: 3.4, mid: true });
    }
  }

  // one building of a profile: storeys snapped so painted windows, modelled
  // sills and the roof line agree
  _archBuilding(x, z, w, d, floors, id, extra) {
    const r = this.rand;
    if (id === STYLE.EURO) {
      const h = 1.2 + 4.2 + floors * 3.5;
      return this._place({ x, z, w, d, h, style: STYLE.EURO, shape: SHAPE.BOX, seed: r(), lit: 0.45 + r() * 0.3, tint: this._tint(STYLE.EURO), roof: 'gable', party: extra.party || 0 });
    }
    const p = PROFILES[id];
    const gH = extra.groundH ?? p.groundH;
    const pitched = p.roof !== 'flat' && !extra.flat;
    const top = pitched ? 0.5 : (p.parapet ?? 0.5) + 0.4;
    const sink = extra.sink ?? 1.2;
    const upper = Math.max(0, floors - 1);
    const h = sink + gH + upper * p.floorH + top;
    if (extra.castle) extra.ground = extra.ground ?? GROUND.NONE;
    const pick = (a) => a[Math.floor(r() * a.length) % a.length];
    const b = {
      x, z, w, d, h, style: id, shape: SHAPE.BOX, seed: r(), lit: 0.3 + r() * 0.4,
      tint: pick(p.walls), trim: p.trim, roof: pitched ? p.roof : 0, roofCol: p.roofCols ? pick(p.roofCols) : null,
      party: extra.party || 0, upper, gH, gType: extra.ground ?? p.ground, sink, top, prof: p, arch: true, mid: !!extra.mid,
    };
    if (extra.y0 !== undefined) b.y0 = extra.y0;
    return this._place(b);
  }

  // European city block: buildings around a courtyard, 5-8 storeys, pitched
  // tile or slate roofs, with the odd taller corner building
  _perimeterBlock(x, z, inner, low, peak) {
    const r = this.rand;
    const depth = 13 + r() * 4;
    const base = Math.max(14, Math.min(28, low * 1.2 + peak * 0.12));
    const sides = [
      [x, z - inner / 2 + depth / 2, inner, depth], [x, z + inner / 2 - depth / 2, inner, depth],
      [x - inner / 2 + depth / 2, z, depth, inner - depth * 2], [x + inner / 2 - depth / 2, z, depth, inner - depth * 2],
    ];
    for (const [bx, bz, w, d] of sides) {
      // split each side into two or three houses of slightly different height
      const n = 1 + Math.floor(r() * 2);
      const along = w > d;
      const L = along ? w : d;
      for (let i = 0; i < n; i++) {
        const seg = L / n;
        const off = -L / 2 + seg * (i + 0.5);
        const h = base * (0.85 + r() * 0.3) + (r() < 0.06 ? 10 : 0);
        const tint = this._tint(STYLE.EURO);
        this._place({ x: along ? bx + off : bx, z: along ? bz : bz + off, w: along ? seg - 0.6 : w, d: along ? d : seg - 0.6, h, style: STYLE.EURO, shape: SHAPE.BOX, seed: r(), lit: 0.45 + r() * 0.3, tint, roof: 'gable' });
      }
    }
  }

  _portBlock(x, z, inner) {
    const r = this.rand;
    if (r() < 0.3) {
      // warehouse
      this._place({ x, z, w: inner * 0.9, d: inner * (0.45 + r() * 0.3), h: 12 + r() * 8, style: STYLE.WAREHOUSE, shape: SHAPE.BOX, seed: r(), lit: 0.2, tint: [0.62, 0.64, 0.66] });
      return;
    }
    const colors = [[0.7, 0.18, 0.12], [0.12, 0.32, 0.6], [0.85, 0.62, 0.12], [0.2, 0.5, 0.3], [0.85, 0.85, 0.82], [0.5, 0.2, 0.45], [0.9, 0.42, 0.1]];
    let top = -Infinity;
    for (let row = 0; row < 6; row++) {
      for (let col = 0; col < 6; col++) {
        if (r() < 0.25) continue;
        const cx = x - inner * 0.42 + col * (inner * 0.84 / 5);
        const cz = z - inner * 0.4 + row * (inner * 0.8 / 5);
        const stack = 1 + Math.floor(r() * 4);
        const y0 = this.map.base(cx, cz);
        for (let s = 0; s < stack; s++) {
          this.containers.push({ x: cx, z: cz, y: y0 + s * 2.6, color: colors[Math.floor(r() * colors.length)], rot: row % 2 });
        }
        top = Math.max(top, y0 + stack * 2.6);
      }
    }
    if (top > -Infinity) this._addObstacle(x - inner / 2, x + inner / 2, z - inner / 2, z + inner / 2, -1e4, top);
    if (r() < 0.25) this.cranes.push({ x: x + (r() - 0.5) * inner * 0.6, z, y: this.map.base(x, z), h: 45 + r() * 15, rot: r() < 0.5 ? 0 : Math.PI / 2 });
  }

  _landmarks() {
    for (const lm of this.def.landmarks || []) {
      const y0 = this.map.base(lm.x, lm.z) - 1;
      const L = { ...lm, y0 };
      this.landmarks.push(L);
      if (lm.type === 'needle') {
        this._addObstacle(lm.x - 9, lm.x + 9, lm.z - 9, lm.z + 9, -1e4, y0 + lm.h);
        this._addObstacle(lm.x - 26, lm.x + 26, lm.z - 26, lm.z + 26, y0 + lm.h * 0.76, y0 + lm.h * 0.84);
      } else if (lm.type === 'supertall') {
        const tiers = [[34, 0.32], [28, 0.55], [21, 0.76], [13, 0.9], [7, 0.97], [2.5, 1.0]];
        for (const [hw, f] of tiers) this._addObstacle(lm.x - hw, lm.x + hw, lm.z - hw, lm.z + hw, -1e4, y0 + lm.h * f);
      } else if (lm.type === 'stadium') {
        this._addObstacle(lm.x - lm.r, lm.x + lm.r, lm.z - lm.r * 0.8, lm.z + lm.r * 0.8, -1e4, y0 + lm.h);
      } else if (lm.type === 'dome') {
        this._addObstacle(lm.x - lm.r, lm.x + lm.r, lm.z - lm.r, lm.z + lm.r, -1e4, y0 + lm.h * 0.55);
        this._addObstacle(lm.x - lm.r * 0.7, lm.x + lm.r * 0.7, lm.z - lm.r * 0.7, lm.z + lm.r * 0.7, -1e4, y0 + lm.h);
      } else if (lm.type === 'church') {
        // nave with a steep roof and a west tower carrying a spire
        const id = lm.style ?? ARCH.STONE;
        const ax = lm.axis === 'x';
        const nw = 12, nl = 26;
        this._archBuilding(lm.x, lm.z, ax ? nl : nw, ax ? nw : nl, 1, id, { groundH: 9, ground: GROUND.NONE, church: true });
        const tx = ax ? lm.x - nl / 2 - 3.6 : lm.x, tz = ax ? lm.z : lm.z - nl / 2 - 3.6;
        const t = this._archBuilding(tx, tz, 7.2, 7.2, 1, id, { groundH: lm.h ?? 22, ground: GROUND.NONE, flat: true });
        this.spires.push({ x: tx, z: tz, y: t.y0 + t.h, h: lm.spire ?? 18, r: 3.7, kind: lm.spireKind || 'spire' });
      } else if (lm.type === 'twin') {
        for (const s of [-1, 1]) this._addObstacle(lm.x + s * 40 - 22, lm.x + s * 40 + 22, lm.z - 22, lm.z + 22, -1e4, y0 + lm.h);
        this._addObstacle(lm.x - 20, lm.x + 20, lm.z - 5, lm.z + 5, y0 + lm.h * 0.4, y0 + lm.h * 0.43);
      }
    }
  }

  // A castle on a hilltop: an irregular curtain wall following the summit,
  // drum towers at its corners, a gatehouse facing the town, a keep with
  // corner turrets, a great hall and a chapel in the bailey.
  _castle(c) {
    const map = this.map;
    const r = mulberry32((c.seed || 1307) >>> 0);
    const cx = c.x, cz = c.z;
    const summit = map.base(cx, cz);
    const R = c.r || 70;
    const nV = 9;
    const verts = [];
    for (let k = 0; k < nV; k++) {
      const a = (k / nV) * Math.PI * 2 + 0.3;
      const rad = R * (0.82 + 0.32 * r());
      verts.push({ x: cx + Math.cos(a) * rad, z: cz + Math.sin(a) * rad });
    }
    const wallTop = summit + 11;
    const castle = { x: cx, z: cz, summit, wallTop, verts, segs: [], towers: [], gate: null, keep: null };
    // gate on the side facing the town
    let gi = 0, gd = Infinity;
    for (let k = 0; k < nV; k++) {
      const a = verts[k], b = verts[(k + 1) % nV];
      const d = Math.hypot((a.x + b.x) / 2 - this.def.x, (a.z + b.z) / 2 - this.def.z);
      if (d < gd) { gd = d; gi = k; }
    }
    for (let k = 0; k < nV; k++) {
      const a = verts[k], b = verts[(k + 1) % nV];
      const L = Math.hypot(b.x - a.x, b.z - a.z);
      const n = Math.max(1, Math.ceil(L / 6));
      for (let s = 0; s < n; s++) {
        const t0 = s / n, t1 = (s + 1) / n;
        const x0 = a.x + (b.x - a.x) * t0, z0 = a.z + (b.z - a.z) * t0;
        const x1 = a.x + (b.x - a.x) * t1, z1 = a.z + (b.z - a.z) * t1;
        const base = Math.min(map.base(x0, z0), map.base(x1, z1), map.base((x0 + x1) / 2, (z0 + z1) / 2)) - 2.5;
        const gate = k === gi && Math.abs((t0 + t1) / 2 - 0.5) < 0.5 / n + 0.01;
        castle.segs.push({ x0, z0, x1, z1, base, gate });
        this._addObstacle(Math.min(x0, x1) - 1.8, Math.max(x0, x1) + 1.8, Math.min(z0, z1) - 1.8, Math.max(z0, z1) + 1.8, -1e4, wallTop + 1.3);
      }
      const tr = 5 + r() * 1.5;
      const top = wallTop + 5 + r() * 3.5;
      const cone = k % 3 !== 1;
      castle.towers.push({ x: a.x, z: a.z, r: tr, y0: map.base(a.x, a.z) - 3, top, roof: cone ? 'cone' : 'crenel' });
      this._addObstacle(a.x - tr, a.x + tr, a.z - tr, a.z + tr, -1e4, top + (cone ? tr * 1.7 : 1.4));
    }
    // gatehouse: two drum towers either side of the gate
    {
      const a = verts[gi], b = verts[(gi + 1) % nV];
      const L = Math.hypot(b.x - a.x, b.z - a.z);
      const ux = (b.x - a.x) / L, uz = (b.z - a.z) / L;
      const mx = (a.x + b.x) / 2, mz = (a.z + b.z) / 2;
      castle.gate = { x: mx, z: mz, ux, uz };
      for (const s of [-1, 1]) {
        const x = mx + ux * s * 6.5, z = mz + uz * s * 6.5;
        castle.towers.push({ x, z, r: 4.6, y0: map.base(x, z) - 3, top: wallTop + 6, roof: 'crenel' });
        this._addObstacle(x - 4.6, x + 4.6, z - 4.6, z + 4.6, -1e4, wallTop + 7.4);
      }
    }
    // keep on the far side of the bailey from the gate, hall and chapel beside it
    const gx = castle.gate.x - cx, gz = castle.gate.z - cz;
    const gl = Math.hypot(gx, gz) || 1;
    const kx = cx - (gx / gl) * R * 0.32, kz = cz - (gz / gl) * R * 0.32;
    const keep = this._archBuilding(kx, kz, 21, 17, 5, ARCH.KEEP, { castle: true });
    castle.keep = { x: kx, z: kz, w: 21, d: 17, y0: keep.y0, top: keep.y0 + keep.h };
    for (const [sx, sz] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
      const x = kx + sx * 10.5, z = kz + sz * 8.5;
      castle.towers.push({ x, z, r: 2.4, y0: castle.keep.top - 7, top: castle.keep.top + 3.5, roof: 'cone', turret: true });
    }
    const side = Math.abs(gx) > Math.abs(gz);
    this._archBuilding(kx + (side ? 0 : 26), kz + (side ? 24 : 0), side ? 26 : 11, side ? 11 : 26, 2, ARCH.STONE, { ground: GROUND.NONE, groundH: 5, castle: true });
    this._archBuilding(kx - (side ? 0 : 22), kz - (side ? 21 : 0), side ? 14 : 8, side ? 8 : 14, 1, ARCH.STONE, { ground: GROUND.NONE, groundH: 7.5, church: true, castle: true });
    this.castle = castle;
    // the hilltop inside the walls is lawn, not streets
    for (let j = 0; j < this.N; j++) {
      for (let i = 0; i < this.N; i++) {
        const p = this.center(i, j);
        if (Math.hypot(p.x - cx, p.z - cz) < R * 1.25) this.types[j * this.N + i] = 5;
      }
    }
  }

  _bridge(b) {
    const deckY = b.deckY;
    this.bridge = { ...b };
    this._addObstacle(b.x0, b.x1, b.z - 15, b.z + 15, deckY - 3.5, deckY + 1.5);
    for (const tx of b.towers) this._addObstacle(tx - 7, tx + 7, b.z - 19, b.z + 19, -1e4, deckY + b.towerH);
  }

  // stone arch bridge across a river running along z: deck from x0 to x1 at z
  _archBridge(b) {
    const deckY = b.deckY ?? 12;
    const br = { ...b, deckY };
    this.arches.push(br);
    this._addObstacle(b.x0, b.x1, b.z - (b.w || 22) / 2, b.z + (b.w || 22) / 2, deckY - 3, deckY + 1);
  }

  // open ground (park or plaza) near a point, for placing ground units
  openSpot(x, z, rand, maxR = 3000) {
    let best = null;
    for (let n = 0; n < 200; n++) {
      const a = rand() * Math.PI * 2, rr = Math.sqrt(rand()) * maxR;
      const px = x + Math.cos(a) * rr, pz = z + Math.sin(a) * rr;
      const t = this.typeAt(px, pz);
      if (t === CELL.PARK || t === CELL.PORT) {
        if (this.obstacleTop(px, pz) > this.map.base(px, pz) + 1) continue;
        best = { x: px, z: pz, y: this.map.base(px, pz) };
        break;
      }
    }
    return best;
  }

  // a flat rooftop near a point (for rooftop air-defence sites)
  roofSpot(x, z, rand, minH = 30, maxH = 160) {
    const cand = this.buildings.filter((b) => b.h >= minH && b.h <= maxH && b.w > 22 && b.d > 22 && Math.hypot(b.x - x, b.z - z) < 4000);
    if (!cand.length) return null;
    const b = cand[Math.floor(rand() * cand.length)];
    return { x: b.x, z: b.z, y: b.y0 + b.h };
  }
}
