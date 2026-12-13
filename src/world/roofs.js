// Pitched roofs for the procedural buildings, merged into one mesh per city
// tile: gable, hip, mansard, broad alpine "chalet" and steep northern roofs,
// each with overhanging eaves, a darker soffit underneath and gable end walls
// in the facade colour. Flat-shaded triangles with vertex colours; the slopes
// carry UVs for the tile texture, the walls sample a plain texel.
import * as THREE from 'three';

const ROOF_SHAPE = {
  gable: { pitch: 0.62, over: 0.35 },
  chalet: { pitch: 0.34, over: 1.6 },
  steep: { pitch: 0.95, over: 0.45 },
  hip: { pitch: 0.48, over: 0.8 },
  mansard: { pitch: 2.6, over: 0.15 },
};
const PLAIN_UV = [0.035, 0.012];

export class RoofBuilder {
  constructor() {
    this.pos = [];
    this.col = [];
    this.uv = [];
  }

  // (the shape code lists corners clockwise seen from outside; emit them CCW)
  _tri(a, b, c, col, ua, ub, uc) {
    this.pos.push(...a, ...c, ...b);
    for (let i = 0; i < 3; i++) this.col.push(col[0], col[1], col[2]);
    this.uv.push(...(ua || PLAIN_UV), ...(uc || PLAIN_UV), ...(ub || PLAIN_UV));
  }

  // quad a b c d (counter-clockwise seen from outside) with UVs along the slope
  _quad(a, b, c, d, col, uvs) {
    this._tri(a, b, c, col, uvs && uvs[0], uvs && uvs[1], uvs && uvs[2]);
    this._tri(a, c, d, col, uvs && uvs[0], uvs && uvs[2], uvs && uvs[3]);
  }

  // a roof slope with its soffit (underside) a little darker
  _slope(a, b, c, d, col, soffit, uvs) {
    this._quad(a, b, c, d, col, uvs);
    this._quad(d, c, b, a, soffit, null);
  }

  _slopeTri(a, b, c, col, soffit, uvs) {
    this._tri(a, b, c, col, uvs && uvs[0], uvs && uvs[1], uvs && uvs[2]);
    this._tri(c, b, a, soffit);
  }

  add(b) {
    const kind = b.roof === 1 || b.roof === true ? 'gable' : b.roof;
    const shape = ROOF_SHAPE[kind] || ROOF_SHAPE.gable;
    const prof = b.prof;
    const pitch = prof && prof.pitch ? prof.pitch : shape.pitch;
    const over = prof && prof.overhang !== undefined ? prof.overhang : shape.over;
    let col = b.roofCol;
    if (!col) {
      const k = (b.seed * 97.3) % 1;
      col = k < 0.45 ? [0.55 + k * 0.2, 0.25 + k * 0.1, 0.15] : k < 0.65 ? [0.48, 0.32, 0.24] : k < 0.88 ? [0.27, 0.29, 0.32] : [0.4, 0.43, 0.45];
    }
    const v = 0.9 + ((b.seed * 31.7) % 1) * 0.2;
    col = [col[0] * v, col[1] * v, col[2] * v];
    const soffit = kind === 'chalet' ? [0.32, 0.22, 0.14] : [col[0] * 0.4 + 0.12, col[1] * 0.4 + 0.12, col[2] * 0.4 + 0.12];
    const wall = b.tint;
    const y = b.y0 + b.h;
    const alongX = b.w >= b.d;
    const L = alongX ? b.w : b.d, S = alongX ? b.d : b.w;
    // local (l along the ridge, s across it) -> world
    const P = (l, s, yy) => (alongX ? [b.x + l, yy, b.z + s] : [b.x + s, yy, b.z - l]);
    const hl = L / 2, hs = S / 2;
    if (kind === 'mansard') {
      // steep lower slope (zinc), shallow top hip
      const inset = 1.1, mh = Math.min(3.2, hs * 0.9);
      const y1 = y + mh;
      const ol = hl + over, os = hs + over;
      const il = hl - inset, is = hs - inset;
      const ring = [[-ol, -os], [ol, -os], [ol, os], [-ol, os]];
      const top = [[-il, -is], [il, -is], [il, is], [-il, is]];
      for (let i = 0; i < 4; i++) {
        const j = (i + 1) % 4;
        const a = P(ring[i][0], ring[i][1], y - over * 0.3), bb = P(ring[j][0], ring[j][1], y - over * 0.3);
        const c = P(top[j][0], top[j][1], y1), d = P(top[i][0], top[i][1], y1);
        const len = i % 2 ? S : L;
        this._slope(a, bb, c, d, col, soffit, [[0, 0], [len / 3, 0], [len / 3, mh / 3], [0, mh / 3]]);
      }
      const rh = Math.min(is, 4) * 0.28;
      const rl = Math.max(0, il - is);
      const ridgeA = P(-rl, 0, y1 + rh), ridgeB = P(rl, 0, y1 + rh);
      const tc = [col[0] * 0.85, col[1] * 0.85, col[2] * 0.85];
      this._quad(P(-il, -is, y1), P(il, -is, y1), ridgeB, ridgeA, tc, [[0, 0], [L / 3, 0], [L / 3, 1], [0, 1]]);
      this._quad(P(il, is, y1), P(-il, is, y1), ridgeA, ridgeB, tc, [[0, 0], [L / 3, 0], [L / 3, 1], [0, 1]]);
      this._tri(P(il, -is, y1), P(il, is, y1), ridgeB, tc, [0, 0], [S / 3, 0], [S / 6, 1]);
      this._tri(P(-il, is, y1), P(-il, -is, y1), ridgeA, tc, [0, 0], [S / 3, 0], [S / 6, 1]);
      return;
    }
    const rise = hs * pitch;
    const ye = y - over * pitch;
    const yr = y + rise;
    const sl = Math.hypot(hs + over, rise + over * pitch);
    if (kind === 'hip') {
      const ol = hl + over, os = hs + over;
      const rl = Math.max(0, hl - hs);
      const A = P(-ol, -os, ye), B = P(ol, -os, ye), C = P(ol, os, ye), D = P(-ol, os, ye);
      const R1 = P(-rl, 0, yr), R2 = P(rl, 0, yr);
      const uvL = [[0, 0], [(2 * ol) / 3, 0], [(ol + rl) / 3, sl / 3], [(ol - rl) / 3, sl / 3]];
      this._slope(A, B, R2, R1, col, soffit, uvL);
      this._slope(C, D, R1, R2, col, soffit, uvL);
      const uvE = [[0, 0], [(2 * os) / 3, 0], [os / 3, sl / 3]];
      this._slopeTri(B, C, R2, col, soffit, uvE);
      this._slopeTri(D, A, R1, col, soffit, uvE);
      return;
    }
    // gable family: two slopes running past the gable walls, wall-coloured gable ends
    const ol = hl + over;
    const os = hs + over;
    const uv = [[0, 0], [(2 * ol) / 3, 0], [(2 * ol) / 3, sl / 3], [0, sl / 3]];
    this._slope(P(-ol, -os, ye), P(ol, -os, ye), P(ol, 0, yr), P(-ol, 0, yr), col, soffit, uv);
    this._slope(P(ol, os, ye), P(-ol, os, ye), P(-ol, 0, yr), P(ol, 0, yr), col, soffit, uv);
    // ridge cap: a thin darker strip makes the ridge read at a distance
    const rc = [col[0] * 0.7, col[1] * 0.7, col[2] * 0.7];
    this._quad(P(-ol, -0.18, yr - 0.06), P(ol, -0.18, yr - 0.06), P(ol, 0, yr + 0.05), P(-ol, 0, yr + 0.05), rc);
    this._quad(P(ol, 0.18, yr - 0.06), P(-ol, 0.18, yr - 0.06), P(-ol, 0, yr + 0.05), P(ol, 0, yr + 0.05), rc);
    const gw = kind === 'chalet' ? [wall[0] * 0.9, wall[1] * 0.9, wall[2] * 0.9] : wall;
    this._tri(P(hl, -hs, y), P(hl, hs, y), P(hl, 0, y + rise), gw);
    this._tri(P(-hl, hs, y), P(-hl, -hs, y), P(-hl, 0, y + rise), gw);
  }

  build() {
    if (!this.pos.length) return null;
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(this.pos, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(this.col, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(this.uv, 2));
    g.computeVertexNormals();
    g.computeBoundingSphere();
    return g;
  }
}

// how far above the eaves a roof rises (for chimneys, dormers, collision)
export function roofRise(b) {
  const kind = b.roof === 1 || b.roof === true ? 'gable' : b.roof;
  if (!kind) return 0;
  const shape = ROOF_SHAPE[kind] || ROOF_SHAPE.gable;
  const S = Math.min(b.w, b.d);
  if (kind === 'mansard') return Math.min(3.2, S * 0.45) + Math.min(S / 2 - 1.1, 4) * 0.28;
  const pitch = b.prof && b.prof.pitch ? b.prof.pitch : shape.pitch;
  return (S / 2) * pitch;
}
