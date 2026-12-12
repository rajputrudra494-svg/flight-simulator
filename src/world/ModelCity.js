// Renders a city modelled in Blender (Aurora Bay): the Draco-compressed GLB
// exported by blender/aurora_bay_city.py, split into tiles per layer
//   sky_*    towers and landmarks - always drawn (the skyline)
//   low_*    low-rise buildings   - drawn within the city draw distance
//   ground_* streets, kerbs, parks - drawn closer in; beyond that the terrain
//            shader paints the city ground
// plus instanced trees, lamp posts and boats, street-light glow at night,
// blinking obstruction lights and moving traffic.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { getGlowTexture } from '../aircraft/jetTextures.js';
import { mulberry32 } from './noise.js';
import { decodeBase64 } from './modelCityLayout.js';

const MODEL_URL = './cities/aurora-bay.glb';
const EXTRA_URL = './cities/aurora-bay.json';

// ground overlays sit centimetres above the terrain: pull them forward in depth
const DEPTH_LAYER = { g_sidewalk: 1, g_road: 2, g_avenue: 2, g_asphalt: 2, g_quay: 1, g_crosswalk: 3, g_grass: 3, g_plaza: 3, m_water: 4 };
// how bright each emissive material gets at full night
const NIGHT_GLOW = { f_shop: 1.6, m_crown: 3.0, m_crown_warm: 3.0, m_lamp: 3.0 };

export class ModelCityRenderer {
  constructor(layout, quality, scene) {
    this.layout = layout;
    this.quality = quality;
    this.scene = scene;
    this.group = new THREE.Group();
    this.group.name = 'city:aurora';
    scene.add(this.group);
    this.night = 0;
    this.time = 0;
    this.tiles = [];
    this.treeTiles = [];
    this.glowMats = [];
    this.textures = new Set();
    this.materials = new Set();
    this.drawDist = quality.viewDistance >= 50000 ? 9000 : quality.viewDistance >= 40000 ? 7000 : quality.viewDistance >= 32000 ? 5500 : 4000;
    this.ready = this._load().catch((err) => console.error('[city] Aurora Bay failed to load', err));
  }

  async _load() {
    const draco = new DRACOLoader();
    draco.setDecoderPath('./draco/');
    const loader = new GLTFLoader();
    loader.setDRACOLoader(draco);
    const [gltf, extra] = await Promise.all([
      loader.loadAsync(MODEL_URL),
      fetch(EXTRA_URL).then((r) => r.json()),
    ]);
    draco.dispose();
    if (this.disposed) {
      gltf.scene.traverse((o) => { if (o.isMesh) { o.geometry.dispose(); } });
      return;
    }
    const shadows = !!this.quality.shadows;
    const T = extra.tile;
    const tiles = new Map();
    const protos = {};
    const meshes = [];
    gltf.scene.traverse((o) => { if (o.isMesh) meshes.push(o); });
    for (const o of meshes) {
      const name = o.name || '';
      if (name.startsWith('proto_')) {
        protos[name] = o;
        continue;
      }
      const m = /^(sky|low|ground)_(-?\d+)_(-?\d+)__(.+?)(?:_\d+)?$/.exec(name);
      const layer = m ? m[1] : 'low';
      this._setupMaterial(o.material);
      o.castShadow = shadows && layer !== 'ground';
      o.receiveShadow = shadows;
      this.group.add(o);
      o.updateMatrixWorld(true);
      o.matrixAutoUpdate = false;
      if (layer === 'sky') continue;
      // Blender tile (i, j) covers x in [i, i+1)*T and Blender y in [j, j+1)*T, i.e. game z in (-(j+1), -j]*T
      const ti = m ? +m[2] : 0, tj = m ? +m[3] : 0;
      const key = layer + ti + ',' + tj;
      let t = tiles.get(key);
      if (!t) tiles.set(key, (t = { layer, cx: (ti + 0.5) * T, cz: -(tj + 0.5) * T, meshes: [] }));
      t.meshes.push(o);
    }
    this.tiles = [...tiles.values()];
    this._trees(extra, protos);
    this._lamps(extra, protos);
    this._boats(extra, protos);
    this._beacons(extra);
    this._traffic(extra);
    for (const p of Object.values(protos)) p.geometry.dispose();
    this.setNight(this.night);
  }

  _setupMaterial(mat) {
    if (!mat || this.materials.has(mat)) return;
    this.materials.add(mat);
    const name = mat.name || '';
    for (const key of ['map', 'metalnessMap', 'roughnessMap', 'emissiveMap']) {
      const tex = mat[key];
      if (tex) {
        tex.anisotropy = 8;
        this.textures.add(tex);
      }
    }
    const layer = DEPTH_LAYER[name];
    if (layer) {
      mat.polygonOffset = true;
      mat.polygonOffsetFactor = -layer;
      mat.polygonOffsetUnits = -layer * 2;
    }
    if (mat.emissiveMap || (mat.emissive && mat.emissive.getHex() !== 0)) {
      mat.userData.glow = NIGHT_GLOW[name] ?? 1.25;
      mat.emissiveIntensity = 0;
      this.glowMats.push(mat);
    }
  }

  // ------------------------------------------------------------ instancing
  _instanced(proto, count, name) {
    const mat = proto.material.clone();
    mat.vertexColors = !!proto.geometry.attributes.color;
    this.materials.add(mat);
    const mesh = new THREE.InstancedMesh(proto.geometry.clone(), mat, count);
    mesh.name = name;
    mesh.frustumCulled = false;
    return mesh;
  }

  _trees(extra, protos) {
    const t = decodeBase64(extra.trees, Int16Array);
    const q = this.quality.trees;
    const keep = q === 0 ? 0.3 : q < 1 ? 0.6 : q < 1.5 ? 0.85 : 1;
    const kinds = ['proto_tree_round', 'proto_tree_cone', 'proto_palm'];
    // bucket into 1100 m tiles so distant ones can be skipped
    const T = 1100;
    const buckets = new Map();
    const rand = mulberry32(7);
    for (let k = 0; k < t.length; k += 6) {
      if (rand() > keep) continue;
      const kind = t[k + 4];
      const key = Math.floor(t[k] / T) + ',' + Math.floor(t[k + 1] / T);
      let b = buckets.get(key);
      if (!b) buckets.set(key, (b = { cx: (Math.floor(t[k] / T) + 0.5) * T, cz: (Math.floor(t[k + 1] / T) + 0.5) * T, lists: [[], [], []] }));
      b.lists[kind].push(k);
    }
    const m4 = new THREE.Matrix4(), qt = new THREE.Quaternion(), pos = new THREE.Vector3(), scl = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
    const col = new THREE.Color();
    for (const b of buckets.values()) {
      const meshes = [];
      b.lists.forEach((list, kind) => {
        const proto = protos[kinds[kind]];
        if (!proto || !list.length) return;
        const mesh = this._instanced(proto, list.length, 'trees');
        list.forEach((k, i) => {
          const s = t[k + 3] / 100;
          qt.setFromAxisAngle(up, t[k + 5] / 100);
          m4.compose(pos.set(t[k], t[k + 2] / 10, t[k + 1]), qt, scl.set(s, s * (0.9 + rand() * 0.25), s));
          mesh.setMatrixAt(i, m4);
          const v = 0.8 + rand() * 0.35;
          col.setRGB(v * (0.9 + rand() * 0.15), v, v * (0.85 + rand() * 0.2));
          mesh.setColorAt(i, col);
        });
        mesh.castShadow = false;
        mesh.receiveShadow = !!this.quality.shadows;
        this.group.add(mesh);
        meshes.push(mesh);
      });
      this.treeTiles.push({ cx: b.cx, cz: b.cz, meshes });
    }
  }

  _lamps(extra, protos) {
    const l = decodeBase64(extra.lamps, Int16Array);
    const glow = [];
    const posts = [];
    for (let k = 0; k < l.length; k += 4) {
      glow.push(l[k], l[k + 2] / 10, l[k + 1]);
      if (l[k + 3]) posts.push(k);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(glow, 3));
    this.lampMat = new THREE.PointsMaterial({ color: new THREE.Color(2.6, 1.7, 0.85), size: 7, map: getGlowTexture(), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0, sizeAttenuation: true });
    this.materials.add(this.lampMat);
    this.lampPoints = new THREE.Points(g, this.lampMat);
    this.lampPoints.frustumCulled = false;
    this.lampPoints.visible = false;
    this.group.add(this.lampPoints);
    const proto = protos.proto_lamp;
    if (proto && posts.length && this.quality.trees > 0) {
      const mesh = this._instanced(proto, posts.length, 'lamp-posts');
      const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3(1, 1, 1);
      const up = new THREE.Vector3(0, 1, 0);
      const ground = this.layout.cityY;
      posts.forEach((k, i) => {
        q.setFromAxisAngle(up, (((l[k] * 7 + l[k + 1] * 13) % 4) + 4) % 4 * (Math.PI / 2));
        m4.compose(p.set(l[k], ground, l[k + 1]), q, s);
        mesh.setMatrixAt(i, m4);
      });
      this.group.add(mesh);
      this.lampPosts = mesh;
    }
  }

  _boats(extra, protos) {
    const b = decodeBase64(extra.boats, Float32Array);
    const proto = protos.proto_boat;
    if (!proto || !b.length) return;
    const n = b.length / 5;
    const mesh = this._instanced(proto, n, 'boats');
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), p = new THREE.Vector3(), s = new THREE.Vector3();
    const up = new THREE.Vector3(0, 1, 0);
    const col = new THREE.Color();
    const rand = mulberry32(31);
    for (let i = 0; i < n; i++) {
      const k = i * 5;
      const big = b[k + 4] > 0.5;
      const sc = b[k + 3] * (big ? 3.2 : 1);
      q.setFromAxisAngle(up, -b[k + 2]);
      m4.compose(p.set(b[k], this.layout.map.waterLevel + 0.1, b[k + 1]), q, s.set(sc, sc, sc));
      mesh.setMatrixAt(i, m4);
      const v = 0.85 + rand() * 0.15;
      mesh.setColorAt(i, col.setRGB(v, v, v));
    }
    this.boatMesh = mesh;
    this.group.add(mesh);
  }

  _beacons(extra) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(extra.beacons, 3));
    this.aviationMat = new THREE.PointsMaterial({ color: new THREE.Color(4, 0.35, 0.2), size: 9, map: getGlowTexture(), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, sizeAttenuation: true });
    this.materials.add(this.aviationMat);
    this.aviation = new THREE.Points(g, this.aviationMat);
    this.aviation.frustumCulled = false;
    this.group.add(this.aviation);
  }

  // ---------------------------------------------------------------- traffic
  // Cars run up and down each street run in their lanes, entirely on the GPU;
  // head and tail lights glow at night.
  _traffic(extra) {
    const runs = decodeBase64(extra.runs, Float32Array);
    const q = this.quality.trees;
    const budget = q === 0 ? 1200 : q < 1 ? 3000 : q < 1.5 ? 6000 : 9000;
    const rand = mulberry32(911);
    const cars = [];
    for (let k = 0; k < runs.length; k += 7) {
      const [x0, z0, dx, dz, len, kind, y] = runs.subarray(k, k + 7);
      const lanes = kind > 0.5 ? [6, 10, 14] : [1.9, 5.4];
      for (const dir of [1, -1]) {
        for (const lane of lanes) {
          const n = Math.max(1, Math.round((len / 70) * (0.5 + rand())));
          for (let c = 0; c < n; c++) {
            const sx = dir > 0 ? x0 : x0 + dx * len, sz = dir > 0 ? z0 : z0 + dz * len;
            cars.push([sx, sz, dx * dir, dz * dir, len, rand(), 8 + rand() * 7, lane, y, rand()]);
          }
        }
      }
    }
    const keep = cars.length > budget ? cars.filter((_, i) => (i * budget) % cars.length < budget) : cars;
    const n = keep.length;
    if (!n) return;
    const seg = new Float32Array(n * 4), run = new Float32Array(n * 4), ys = new Float32Array(n), colors = new Float32Array(n * 3);
    const palette = [[0.85, 0.85, 0.86], [0.08, 0.08, 0.09], [0.55, 0.56, 0.58], [0.6, 0.08, 0.06], [0.12, 0.2, 0.45], [0.9, 0.9, 0.88], [0.3, 0.32, 0.34], [0.95, 0.75, 0.1], [0.2, 0.3, 0.22]];
    keep.forEach((c, i) => {
      seg.set([c[0], c[1], c[2], c[3]], i * 4);
      run.set([c[4], c[5], c[6], c[7]], i * 4);
      ys[i] = c[8];
      colors.set(palette[Math.floor(c[9] * palette.length)], i * 3);
    });
    const body = new THREE.BoxGeometry(1.8, 0.7, 4.4).translate(0, 0.6, 0).toNonIndexed();
    const cabin = new THREE.BoxGeometry(1.6, 0.6, 2.3).translate(0, 1.22, 0.25).toNonIndexed();
    const geo = new THREE.BufferGeometry();
    for (const key of ['position', 'normal']) {
      const a = body.attributes[key].array, b = cabin.attributes[key].array;
      const arr = new Float32Array(a.length + b.length);
      arr.set(a); arr.set(b, a.length);
      geo.setAttribute(key, new THREE.BufferAttribute(arr, 3));
    }
    body.dispose(); cabin.dispose();
    geo.setAttribute('aSeg', new THREE.InstancedBufferAttribute(seg, 4));
    geo.setAttribute('aRun', new THREE.InstancedBufferAttribute(run, 4));
    geo.setAttribute('aY', new THREE.InstancedBufferAttribute(ys, 1));
    geo.setAttribute('aCol', new THREE.InstancedBufferAttribute(colors, 3));
    const uniforms = { uTime: { value: 0 }, uNight: { value: this.night } };
    this.trafficUniforms = uniforms;
    const mat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.35, metalness: 0.55 });
    mat.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, uniforms);
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', `#include <common>
          uniform float uTime;
          attribute vec4 aSeg;
          attribute vec4 aRun;
          attribute float aY;
          attribute vec3 aCol;
          varying vec3 vCarLocal;
          varying vec3 vCarCol;`)
        .replace('#include <beginnormal_vertex>', `
          vec3 cF = vec3( aSeg.z, 0.0, aSeg.w );
          vec3 cR = vec3( -aSeg.w, 0.0, aSeg.z );
          vec3 objectNormal = cR * normal.x + vec3( 0.0, normal.y, 0.0 ) - cF * normal.z;`)
        .replace('#include <begin_vertex>', `
          float cs = fract( aRun.y + uTime * aRun.z / aRun.x );
          vec3 cBase = vec3( aSeg.x, aY + 0.06, aSeg.y ) + cF * ( cs * aRun.x ) + cR * aRun.w;
          vec3 transformed = cBase + cR * position.x + vec3( 0.0, position.y, 0.0 ) - cF * position.z;
          vCarLocal = position;
          vCarCol = aCol;`);
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', `#include <common>
          uniform float uNight;
          varying vec3 vCarLocal;
          varying vec3 vCarCol;`)
        .replace('#include <color_fragment>', `#include <color_fragment>
          float glassBand = step( 0.95, vCarLocal.y );
          diffuseColor.rgb = mix( vCarCol, vec3( 0.04, 0.05, 0.06 ), glassBand * 0.85 );`)
        .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
          float lampRow = step( 0.45, vCarLocal.y ) * step( vCarLocal.y, 0.8 ) * step( 0.45, abs( vCarLocal.x ) );
          float head = lampRow * step( vCarLocal.z, -2.15 );
          float tail = lampRow * step( 2.15, vCarLocal.z );
          totalEmissiveRadiance += ( vec3( 3.0, 2.8, 2.4 ) * head + vec3( 2.6, 0.12, 0.08 ) * tail ) * ( 0.15 + 0.85 * uNight );`);
    };
    mat.customProgramCacheKey = () => 'model-city-traffic-v1';
    this.materials.add(mat);
    const mesh = new THREE.InstancedMesh(geo, mat, n);
    mesh.frustumCulled = false;
    this.group.add(mesh);
    this.trafficMesh = mesh;
  }

  setNight(n) {
    this.night = n;
    for (const m of this.glowMats) m.emissiveIntensity = n * m.userData.glow;
    if (this.lampMat) {
      this.lampMat.opacity = n;
      this.lampPoints.visible = n > 0.02;
    }
    if (this.trafficUniforms) this.trafficUniforms.uNight.value = n;
  }

  update(dt, camera) {
    this.time += dt;
    if (this.trafficUniforms) this.trafficUniforms.uTime.value = this.time;
    if (camera) {
      const cx = camera.position.x, cz = camera.position.z;
      const high = Math.max(0, camera.position.y - 1500);
      const dd = this.drawDist - Math.min(this.drawDist * 0.5, high * 0.6);
      for (const t of this.tiles) {
        const d = Math.hypot(t.cx - cx, t.cz - cz);
        const vis = t.layer === 'low' ? d < dd + 1600 : d < dd * 0.75 + 1600;
        for (const m of t.meshes) m.visible = vis;
      }
      const treeDist = Math.min(3200, dd * 0.6) + 800;
      for (const t of this.treeTiles) {
        const vis = Math.hypot(t.cx - cx, t.cz - cz) < treeDist;
        for (const m of t.meshes) m.visible = vis;
      }
      if (this.trafficMesh) this.trafficMesh.visible = camera.position.y < 4000;
    }
    if (this.aviationMat) {
      const on = this.time % 1.5 < 0.75;
      this.aviationMat.opacity = on ? 0.35 + 0.65 * this.night : 0.08 * this.night;
    }
  }

  dispose() {
    this.disposed = true;
    this.scene.remove(this.group);
    this.group.traverse((o) => { if (o.geometry) o.geometry.dispose(); });
    for (const m of this.materials) m.dispose();
    for (const t of this.textures) t.dispose();
  }
}
