// Blender-built architecture in the game.
//
// The modular kit (facade bays, balconies, shopfronts, cornices, corner piers,
// castle courses and towers, street lamps, trees, parked cars, roof furniture)
// is modelled in Blender by blender/shkit and exported to public/kits:
//   kit.glb        Draco meshes "<style>__<module>__L<lod>"
//   kit.json       material table (atlas cell, colour, roughness, metalness,
//                  emission, tint slot) written by blender/shkit/export.py
//   kit_atlas.jpg  the Blender-baked tiling textures, 4 x 4
// Every module becomes one geometry carrying its materials as vertex data, so
// all modules share ONE shader and each module type is ONE instanced draw.
// facadeAssembly.js decides what goes where; this file streams instances in
// around the camera (two LODs), culling back faces and what is off screen.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { assembleBuilding, assembleRoof, assembleCastle, assembleStreet, KIT_STYLE } from './facadeAssembly.js';
import { roofRise } from './roofs.js';

// ------------------------------------------------------------ kit library
let kitPromise = null;

export function loadKit() {
  if (kitPromise) return kitPromise;
  kitPromise = (async () => {
    const [manifest, gltf, atlas] = await Promise.all([
      fetch('./kits/kit.json').then((r) => r.json()),
      new Promise((res, rej) => {
        const draco = new DRACOLoader();
        draco.setDecoderPath('./draco/');
        const loader = new GLTFLoader();
        loader.setDRACOLoader(draco);
        loader.load('./kits/kit.glb', res, undefined, rej);
      }),
      new THREE.TextureLoader().loadAsync('./kits/kit_atlas.jpg'),
    ]);
    atlas.colorSpace = THREE.SRGBColorSpace;
    atlas.anisotropy = 4;
    atlas.generateMipmaps = true;
    atlas.minFilter = THREE.LinearMipmapLinearFilter;
    const geos = new Map();
    gltf.scene.traverse((o) => {
      if (!o.isMesh) return;
      // a multi-material mesh arrives as a group of primitives named after the mesh
      const name = (o.name.includes('__') ? o.name : o.parent && o.parent.name) || '';
      if (!name.includes('__')) return;
      const key = name.replace(/_\d+$/, '');
      if (!geos.has(key)) geos.set(key, []);
      geos.get(key).push(o);
    });
    const modules = new Map();
    for (const [key, prims] of geos) modules.set(key, mergeModule(prims, manifest));
    return { manifest, atlas, modules };
  })();
  return kitPromise;
}

// one module: its primitives merged, materials written into vertex attributes
function mergeModule(prims, manifest) {
  const P = [], N = [], U = [], C = [], K = [], F = [];
  let idx = [];
  let base = 0;
  for (const m of prims) {
    const g = m.geometry;
    const mat = manifest.materials[m.material && m.material.name] || { cell: -1, color: [0.7, 0.7, 0.7], rough: 0.8, metal: 0, emit: [0, 0, 0], tint: '' };
    const pos = g.attributes.position, nor = g.attributes.normal, uv = g.attributes.uv;
    const tint = mat.tint === 'wall' ? 1 : mat.tint === 'accent' ? 2 : 0;
    const fx = mat.glass ? 1 : mat.emit && mat.emit[0] + mat.emit[1] + mat.emit[2] > 0.1 ? 2 : 0;
    for (let i = 0; i < pos.count; i++) {
      P.push(pos.getX(i), pos.getY(i), pos.getZ(i));
      N.push(nor.getX(i), nor.getY(i), nor.getZ(i));
      // glTF stores v flipped; undo it so the tiling matches Blender
      U.push(uv ? uv.getX(i) : 0, uv ? 1 - uv.getY(i) : 0);
      C.push(mat.color[0], mat.color[1], mat.color[2]);
      K.push(mat.cell, mat.rough, mat.metal, tint);
      F.push(fx);
    }
    if (g.index) for (let i = 0; i < g.index.count; i++) idx.push(base + g.index.getX(i));
    else for (let i = 0; i < pos.count; i++) idx.push(base + i);
    base += pos.count;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(P, 3));
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(U, 2));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(C, 3));
  geo.setAttribute('aKit', new THREE.Float32BufferAttribute(K, 4));
  geo.setAttribute('aFx', new THREE.Float32BufferAttribute(F, 1));
  geo.setIndex(base > 65535 ? new THREE.Uint32BufferAttribute(idx, 1) : new THREE.Uint16BufferAttribute(idx, 1));
  geo.computeBoundingSphere();
  return { geo, tris: idx.length / 3 };
}

// the one material all kit modules share
export function createKitMaterial(atlas, grid, uNight) {
  const mat = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, metalness: 0 });
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uAtlas = { value: atlas };
    sh.uniforms.uGrid = { value: grid };
    sh.uniforms.uNight = uNight;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', `#include <common>
        attribute vec4 aKit;
        attribute float aFx;
        attribute vec3 iTint;
        attribute vec3 iAccent;
        varying vec2 vKitUv;
        varying vec4 vKit;
        varying float vFx;
        varying float vLit;`)
      .replace('#include <color_vertex>', `#include <color_vertex>
        vKitUv = uv;
        vKit = aKit;
        vFx = aFx;
        #ifdef USE_INSTANCING
          if ( aKit.w > 0.5 && aKit.w < 1.5 ) vColor.rgb *= iTint;
          else if ( aKit.w > 1.5 ) vColor.rgb = iAccent;
          // a window is lit at night depending on where its bay is
          vec3 ip = instanceMatrix[3].xyz + floor( position.y / 2.5 ) * 17.0;
          vLit = step( fract( sin( dot( ip, vec3( 12.9898, 78.233, 37.719 ) ) ) * 43758.5453 ), 0.32 );
        #else
          vLit = 0.0;
        #endif`);
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', `#include <common>
        uniform sampler2D uAtlas;
        uniform float uGrid;
        uniform float uNight;
        varying vec2 vKitUv;
        varying vec4 vKit;
        varying float vFx;
        varying float vLit;`)
      .replace('#include <map_fragment>', `
        if ( vKit.x > -0.5 ) {
          float cell = floor( vKit.x + 0.5 );
          vec2 cxy = vec2( mod( cell, uGrid ), uGrid - 1.0 - floor( cell / uGrid ) );
          vec2 f = fract( vKitUv );
          vec2 auv = ( cxy + 0.004 + f * 0.992 ) / uGrid;
          vec4 tex = textureGrad( uAtlas, auv, dFdx( vKitUv ) / uGrid, dFdy( vKitUv ) / uGrid );
          diffuseColor.rgb *= tex.rgb;
        }`)
      .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = vKit.y;')
      .replace('#include <metalnessmap_fragment>', 'float metalnessFactor = vKit.z;')
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
        if ( vFx > 0.5 && vFx < 1.5 ) totalEmissiveRadiance += vec3( 1.0, 0.72, 0.42 ) * 0.9 * uNight * vLit;
        else if ( vFx > 1.5 ) totalEmissiveRadiance += vColor.rgb * ( 0.15 + 2.5 * uNight );`);
  };
  mat.customProgramCacheKey = () => 'shkit-v1';
  return mat;
}

// accent colours per style (shutters, doors, signboards, awnings)
const ACCENTS = {
  tropical: [[0.16, 0.45, 0.42], [0.15, 0.3, 0.55], [0.7, 0.55, 0.18], [0.48, 0.13, 0.1], [0.8, 0.8, 0.76]],
  adobe: [[0.2, 0.42, 0.5], [0.15, 0.3, 0.5], [0.36, 0.22, 0.12], [0.45, 0.2, 0.12]],
  chalet: [[0.18, 0.38, 0.22], [0.5, 0.1, 0.08], [0.32, 0.2, 0.1], [0.8, 0.8, 0.76]],
  nordic: [[0.55, 0.12, 0.08], [0.18, 0.32, 0.22], [0.15, 0.25, 0.42], [0.82, 0.82, 0.78]],
  stone: [[0.1, 0.18, 0.14], [0.06, 0.06, 0.07], [0.32, 0.08, 0.08], [0.12, 0.16, 0.28]],
  indian: [[0.85, 0.7, 0.15], [0.7, 0.12, 0.1], [0.12, 0.3, 0.6], [0.15, 0.45, 0.2], [0.85, 0.85, 0.82], [0.85, 0.4, 0.1]],
  brownstone: [[0.06, 0.06, 0.06], [0.1, 0.18, 0.12], [0.3, 0.07, 0.07], [0.22, 0.14, 0.08]],
  haussmann: [[0.1, 0.18, 0.14], [0.05, 0.05, 0.06], [0.1, 0.14, 0.26], [0.42, 0.08, 0.08]],
  deco: [[0.25, 0.2, 0.12], [0.3, 0.26, 0.2], [0.12, 0.12, 0.12]],
  arabic: [[0.36, 0.24, 0.14], [0.28, 0.18, 0.1], [0.16, 0.35, 0.38]],
  keep: [[0.3, 0.2, 0.1]],
};

function hash1(x, z, k) {
  const s = Math.sin(x * 12.9898 + z * 78.233 + k * 37.719) * 43758.5453;
  return s - Math.floor(s);
}

// ------------------------------------------------------------ instancing
class InstanceSet {
  constructor(geo, mat, group, shadow) {
    this.geo = geo;
    this.mat = mat;
    this.group = group;
    this.shadow = shadow;
    this.mesh = null;
    this.cap = 0;
    this.n = 0;
  }
  ensure(n) {
    if (n <= this.cap) return;
    if (this.mesh) {
      this.group.remove(this.mesh);
      this.mesh.dispose();
    }
    this.cap = Math.max(16, Math.ceil(n * 1.5));
    const m = new THREE.InstancedMesh(this.geo, this.mat, this.cap);
    m.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.tint = new THREE.InstancedBufferAttribute(new Float32Array(this.cap * 3), 3);
    this.acc = new THREE.InstancedBufferAttribute(new Float32Array(this.cap * 3), 3);
    this.tint.setUsage(THREE.DynamicDrawUsage);
    this.acc.setUsage(THREE.DynamicDrawUsage);
    // per-instance attributes live on the geometry; each set owns a geometry copy
    if (!this.ownGeo) this.ownGeo = this.geo.clone();
    this.ownGeo.setAttribute('iTint', this.tint);
    this.ownGeo.setAttribute('iAccent', this.acc);
    m.geometry = this.ownGeo;
    m.frustumCulled = false;
    m.castShadow = this.shadow;
    m.receiveShadow = true;
    m.count = 0;
    this.mesh = m;
    this.group.add(m);
  }
  dispose() {
    if (this.mesh) {
      this.group.remove(this.mesh);
      this.mesh.dispose();
    }
    this.ownGeo?.dispose();
  }
}

// writes placements into instance sets keyed by mesh name
class Batch {
  constructor(lib, mat, group, shadowLod0) {
    this.lib = lib;
    this.mat = mat;
    this.group = group;
    this.shadowLod0 = shadowLod0;
    this.sets = new Map();
    this.lists = new Map();
  }
  begin() {
    for (const l of this.lists.values()) l.length = 0;
  }
  add(key, p, tint, acc) {
    let l = this.lists.get(key);
    if (!l) {
      if (!this.lib.modules.has(key)) return false;
      this.lists.set(key, (l = []));
    }
    l.push(p, tint, acc);
    return true;
  }
  end() {
    let tris = 0, draws = 0;
    for (const [key, l] of this.lists) {
      const n = l.length / 3;
      let s = this.sets.get(key);
      if (!s) {
        if (!n) continue;
        const mod = this.lib.modules.get(key);
        s = new InstanceSet(mod.geo, this.mat, this.group, this.shadowLod0 && key.endsWith('L0'));
        s.tris = mod.tris;
        this.sets.set(key, s);
      }
      s.ensure(n);
      const e = s.mesh.instanceMatrix.array, t = s.tint.array, a = s.acc.array;
      for (let i = 0; i < n; i++) {
        const p = l[i * 3], tint = l[i * 3 + 1], acc = l[i * 3 + 2];
        const c = Math.cos(p.ry), sn = Math.sin(p.ry);
        const sx = p.sx, sy = p.sy, sz = p.sz || 1;
        const o = i * 16;
        e[o] = c * sx; e[o + 1] = 0; e[o + 2] = -sn * sx; e[o + 3] = 0;
        e[o + 4] = 0; e[o + 5] = sy; e[o + 6] = 0; e[o + 7] = 0;
        e[o + 8] = sn * sz; e[o + 9] = 0; e[o + 10] = c * sz; e[o + 11] = 0;
        e[o + 12] = p.x; e[o + 13] = p.y; e[o + 14] = p.z; e[o + 15] = 1;
        t[i * 3] = tint[0]; t[i * 3 + 1] = tint[1]; t[i * 3 + 2] = tint[2];
        a[i * 3] = acc[0]; a[i * 3 + 1] = acc[1]; a[i * 3 + 2] = acc[2];
      }
      s.mesh.count = n;
      s.mesh.visible = n > 0;
      s.mesh.instanceMatrix.needsUpdate = true;
      s.tint.needsUpdate = true;
      s.acc.needsUpdate = true;
      if (n) { tris += n * s.tris; draws++; }
    }
    return { tris, draws };
  }
  dispose() {
    for (const s of this.sets.values()) s.dispose();
    this.sets.clear();
  }
}

const WHITE = [1, 1, 1];
const GREY = [0.62, 0.62, 0.62];

// ------------------------------------------------------------ buildings + streets
export class BuildingDetail {
  constructor(layout, quality, parent, uNight) {
    this.layout = layout;
    this.group = new THREE.Group();
    this.group.name = 'kit-detail';
    parent.add(this.group);
    this.uNight = uNight || { value: 0 };
    const q = quality.viewDistance >= 40000 ? 2 : quality.viewDistance >= 32000 ? 1 : 0;
    this.R0 = [45, 65, 85][q];
    this.R1 = [120, 170, 230][q];
    this.Rprops = [220, 320, 420][q];
    this.budget = [5500, 9000, 15000][q];
    this.shadows = !!quality.shadows;
    this.stats = { tris: 0, draws: 0, instances: 0 };
    // arch buildings on a 64 m grid
    this.G = 64;
    this.grid = new Map();
    for (const b of layout.buildings) {
      if (!b.arch || !KIT_STYLE[b.style]) continue;
      const k = Math.floor(b.x / this.G) + ',' + Math.floor(b.z / this.G);
      let l = this.grid.get(k);
      if (!l) this.grid.set(k, (l = []));
      l.push(b);
    }
    this.cache = new Map();
    this.cells = new Map();
    this.last = null;
    this.ready = false;
    loadKit().then((lib) => {
      if (this.disposed) return;
      this.lib = lib;
      this.mat = createKitMaterial(lib.atlas, lib.manifest.atlas.grid, this.uNight);
      // the building boxes already cast the shadows; thin bars in the shadow map only flicker
      this.batch = new Batch(lib, this.mat, this.group, false);
      this.ready = true;
    }).catch((e) => console.warn('kit failed to load', e));
    this._fwd = new THREE.Vector3();
  }

  _placements(b) {
    let c = this.cache.get(b);
    if (!c) {
      const style = KIT_STYLE[b.style];
      const pal = ACCENTS[style] || [GREY];
      const acc = pal[Math.floor(b.seed * 977) % pal.length];
      c = { style, acc, list: assembleBuilding(b), roof: assembleRoof(b, roofRise(b)) };
      if (this.cache.size > 4000) this.cache.clear();
      this.cache.set(b, c);
    }
    return c;
  }

  _street(i, j) {
    const k = i + ',' + j;
    let c = this.cells.get(k);
    if (!c) {
      c = assembleStreet(this.layout, i, j);
      if (this.cells.size > 3000) this.cells.clear();
      this.cells.set(k, c);
    }
    return c;
  }

  // is a building hidden behind others? Marches two sight lines (to the
  // nearest point of its footprint at eye height and to its roof centre)
  // through the building grid.
  _occluded(b, cp) {
    const hx = b.w / 2, hz = b.d / 2;
    const nx = Math.max(b.x - hx, Math.min(b.x + hx, cp.x));
    const nz = Math.max(b.z - hz, Math.min(b.z + hz, cp.z));
    const top = b.y0 + b.h;
    const ny = Math.max(b.y0 + 2, Math.min(top - 1, cp.y));
    return this._blocked(cp, nx, ny, nz, b) && this._blocked(cp, b.x, top + 0.5, b.z, b) && this._blocked(cp, nx, top - 0.5, nz, b);
  }

  _blocked(cp, tx, ty, tz, self) {
    const dx = tx - cp.x, dy = ty - cp.y, dz = tz - cp.z;
    const L = Math.hypot(dx, dy, dz);
    const n = Math.floor(L / 5);
    for (let i = 1; i < n; i++) {
      const t = i / n;
      const x = cp.x + dx * t, y = cp.y + dy * t, z = cp.z + dz * t;
      const l = this.grid.get(Math.floor(x / this.G) + ',' + Math.floor(z / this.G));
      if (!l) continue;
      for (const o of l) {
        if (o === self) continue;
        if (y < o.y0 + o.h - 0.5 && Math.abs(x - o.x) < o.w / 2 - 0.4 && Math.abs(z - o.z) < o.d / 2 - 0.4) return true;
      }
    }
    return false;
  }

  update(camera) {
    if (!this.ready) return;
    const cp = camera.position;
    camera.getWorldDirection(this._fwd);
    const fx = this._fwd.x, fy = this._fwd.y, fz = this._fwd.z;
    const now = performance.now();
    if (this.last) {
      const moved = Math.hypot(cp.x - this.last.x, cp.y - this.last.y, cp.z - this.last.z);
      const turned = 1 - (fx * this.last.fx + fy * this.last.fy + fz * this.last.fz);
      if (moved < 4 && turned < 0.01 && now - this.last.t < 1000) return;
      if (now - this.last.t < 90 && moved < 25) return;
    }
    this.last = { x: cp.x, y: cp.y, z: cp.z, fx, fy, fz, t: now };
    const L = this.layout;
    // nothing to do far above the town
    const ground = L.map.base(cp.x, cp.z);
    const agl = cp.y - ground;
    const batch = this.batch;
    batch.begin();
    let count = 0;
    if (agl < this.R1 * 1.2) {
      let R0 = this.R0, R1 = this.R1;
      const cosHalf = Math.cos(Math.min(1.5, ((camera.fov || 60) * Math.PI) / 180 * 0.5 * Math.max(1, camera.aspect || 1.6) * 0.75 + 0.35));
      const G = this.G;
      const g0x = Math.floor((cp.x - R1) / G), g1x = Math.floor((cp.x + R1) / G);
      const g0z = Math.floor((cp.z - R1) / G), g1z = Math.floor((cp.z + R1) / G);
      const near = [];
      for (let gz = g0z; gz <= g1z; gz++) for (let gx = g0x; gx <= g1x; gx++) {
        const l = this.grid.get(gx + ',' + gz);
        if (!l) continue;
        for (const b of l) {
          const dx = b.x - cp.x, dz = b.z - cp.z;
          const rad = Math.max(b.w, b.d) * 0.6;
          const dy = Math.max(0, Math.abs(b.y0 + b.h * 0.5 - cp.y) - b.h * 0.5);
          const d = Math.max(0, Math.hypot(dx, dz, dy) - rad);
          if (d > R1) continue;
          // in front of the camera (with a wide margin), or close by
          if (d > 30) {
            const dd = Math.hypot(dx, b.y0 + b.h * 0.5 - cp.y, dz) || 1;
            const cos = (dx * fx + (b.y0 + b.h * 0.5 - cp.y) * fy + dz * fz) / dd;
            const ang = Math.atan2(rad + b.h * 0.5, dd);
            if (Math.acos(Math.max(-1, Math.min(1, cos))) - ang > Math.acos(cosHalf)) continue;
          }
          if (d > 20 && this._occluded(b, cp)) continue;
          near.push(d, b);
        }
      }
      // nearest first so the budget trims the far edge
      const order = [];
      for (let i = 0; i < near.length; i += 2) order.push(i);
      order.sort((a, b) => near[a] - near[b]);
      for (const oi of order) {
        const b = near[oi + 1];
        const c = this._placements(b);
        const tint = b.tint || WHITE;
        for (const p of c.list) {
          // the module faces out along -Z rotated by ry
          const nx = -Math.sin(p.ry), nz = -Math.cos(p.ry);
          const vx = cp.x - p.x, vy = cp.y - p.y, vz = cp.z - p.z;
          if (vx * nx + vz * nz < -3) continue;
          const d = Math.hypot(vx, vy, vz);
          if (d > R1) continue;
          const style = p.m.startsWith('roof_') ? 'props' : c.style;
          if (batch.add(`${style}__${p.m}__L${d < R0 ? 0 : 1}`, p, tint, c.acc)) count++;
        }
        for (const p of c.roof) {
          const d = Math.hypot(cp.x - p.x, cp.y - p.y, cp.z - p.z);
          if (d < R1 && batch.add(`props__${p.m}__L0`, p, WHITE, c.acc)) count++;
        }
        if (count > this.budget) break;
      }
      // street furniture
      const Rp = this.Rprops;
      if (agl < Rp) {
        const i0 = Math.floor((cp.x - Rp - L.x0) / L.cell), i1 = Math.floor((cp.x + Rp - L.x0) / L.cell);
        const j0 = Math.floor((cp.z - Rp - L.z0) / L.cell), j1 = Math.floor((cp.z + Rp - L.z0) / L.cell);
        for (let j = Math.max(0, j0); j <= Math.min(L.N - 1, j1); j++) {
          for (let i = Math.max(0, i0); i <= Math.min(L.N - 1, i1); i++) {
            for (const p of this._street(i, j)) {
              const vx = p.x - cp.x, vz = p.z - cp.z;
              const d = Math.hypot(vx, p.y - cp.y, vz);
              if (d > Rp) continue;
              if (d > 40 && (vx * fx + vz * fz) / Math.max(1, Math.hypot(vx, vz)) < -0.2) continue;
              let col = WHITE;
              if (p.tint !== undefined) {
                const k = p.tint;
                col = k < 0.25 ? [0.85, 0.85, 0.85] : k < 0.45 ? [0.05, 0.05, 0.06] : k < 0.6 ? [0.45, 0.46, 0.48] : k < 0.72 ? [0.5, 0.06, 0.05] : k < 0.84 ? [0.08, 0.16, 0.35] : [0.6, 0.55, 0.45];
              }
              if (batch.add(`props__${p.m}__L0`, p, col, col)) count++;
            }
          }
        }
      }
    }
    const st = batch.end();
    this.stats = { ...st, instances: count };
  }

  dispose() {
    this.disposed = true;
    this.batch?.dispose();
    this.mat?.dispose();
    this.group.parent?.remove(this.group);
  }
}

// ------------------------------------------------------------ castle
// The castle is a landmark seen from far away: all of it is drawn, LOD1 past
// 450 m and LOD0 nearer, from static placements.
export class CastleRenderer {
  constructor(castle, quality, uNight) {
    this.castle = castle;
    this.group = new THREE.Group();
    this.group.name = 'castle';
    this.uNight = uNight || { value: 0 };
    this.shadows = !!quality.shadows;
    this.lod = -1;
    this.place = assembleCastle(castle);
    loadKit().then((lib) => {
      if (this.disposed) return;
      this.lib = lib;
      this.mat = createKitMaterial(lib.atlas, lib.manifest.atlas.grid, this.uNight);
      this.batches = [0, 1].map(() => new Batch(lib, this.mat, this.group, this.shadows));
      this.batches.forEach((bt, lod) => {
        bt.begin();
        for (const p of this.place) bt.add(`castle__${p.m}__L${lod}`, p, WHITE, WHITE);
        this.tris = bt.end().tris;
      });
      this._setLod(1);
    }).catch((e) => console.warn('castle kit failed', e));
  }
  _setLod(l) {
    if (l === this.lod || !this.batches) return;
    this.lod = l;
    this.batches.forEach((bt, k) => { for (const s of bt.sets.values()) if (s.mesh) s.mesh.visible = k === l && s.mesh.count > 0; });
  }
  update(camera) {
    if (!this.batches) return;
    const d = Math.hypot(camera.position.x - this.castle.x, camera.position.y - this.castle.wallTop, camera.position.z - this.castle.z);
    this._setLod(d < 450 ? 0 : 1);
  }
  dispose() {
    this.disposed = true;
    this.batches?.forEach((b) => b.dispose());
    this.mat?.dispose();
  }
}
