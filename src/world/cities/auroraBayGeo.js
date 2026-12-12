// Aurora Bay geography. The city model is built in Blender by
// blender/aurora_bay_city.py from these same functions, so the coastline,
// river and city outline here must stay identical to the Python versions.
// Game coordinates: x east, z south, metres.
import { smoothstep } from '../noise.js';

export const CITY_Y = 6;
export const ISLAND = { x: 600, z: 3700, r: 320, top: 12 };

const sstep = smoothstep;

export function coastZ(x) {
  return 2300 - 650 * Math.exp(-(((x - 700) / 2000) ** 2)) + 180 * Math.sin(x / 1300 + 0.4);
}
function coastDz(x) {
  return 650 * Math.exp(-(((x - 700) / 2000) ** 2)) * 2 * (x - 700) / 4e6 + (180 / 1300) * Math.cos(x / 1300 + 0.4);
}
export function riverX(z) {
  return 1350 + 220 * Math.sin(z / 1400) + 90 * Math.sin(z / 520 + 1.0);
}
function riverDx(z) {
  return (220 / 1400) * Math.cos(z / 1400) + (90 / 520) * Math.cos(z / 520 + 1.0);
}
export function riverHW(z) {
  return 62 + 55 * sstep(600, 1900, z);
}

const OCX = 400, OCZ = -500, ORX = 4300, ORZ = 3100;
// > 0 inside the city outline (roughly metres to its edge)
export function outlineSD(x, z) {
  const u = Math.abs((x - OCX) / ORX), v = Math.abs((z - OCZ) / ORZ);
  return (1 - Math.cbrt(u * u * u + v * v * v)) * 3100;
}
export function coastSD(x, z) {
  const d = coastDz(x);
  return (coastZ(x) - z) / Math.sqrt(1 + d * d);
}
export function riverSD(x, z) {
  const d = riverDx(z);
  return (Math.abs(x - riverX(z)) - riverHW(z)) / Math.sqrt(1 + d * d);
}
// Aurora Bay Airport stands on reclaimed land in the bay, on the downtown
// waterfront: a rounded rectangle, > 0 inside. Runway 09/27 at (-1600, 2750).
export const AIRPORT = { x: -1600, z: 2750, heading: 90 };
const LF = { cx: -1600, cz: 2560, hx: 1950, hz: 710, r: 150 };
export function landfillSD(x, z) {
  const qx = Math.abs(x - LF.cx) - LF.hx + LF.r, qz = Math.abs(z - LF.cz) - LF.hz + LF.r;
  return -(Math.hypot(Math.max(qx, 0), Math.max(qz, 0)) + Math.min(Math.max(qx, qz), 0) - LF.r);
}
// > 0 on land, < 0 in the bay or the river
export function waterSD(x, z) {
  return Math.max(Math.min(coastSD(x, z), riverSD(x, z)), landfillSD(x, z));
}
// > 0 inside the city (its outline or the airport land)
export function citySD(x, z) {
  return Math.max(outlineSD(x, z), landfillSD(x, z));
}
export function inAirport(x, z, margin = 0) {
  return landfillSD(x, z) > -margin && z > 1880 - margin;
}

// Terrain: the city sits on a dead-flat plain at CITY_Y with stone quays,
// farmland and woods roll away from it, mountains rise in the far north and
// the river runs down out of them into the bay.
export function auroraHeight(n, n2) {
  return (x, z) => {
    const o = citySD(x, z);
    // the river rises in the northern hills
    const rf = sstep(-15000, -11500, z);
    const w = Math.max(Math.min(coastSD(x, z), riverSD(x, z) + (1 - rf) * 5000), landfillSD(x, z));
    const rural = sstep(0, 1800, -o);
    let land = CITY_Y + rural * (5 + n.fbm(x / 4500, z / 4500, 4) * 38 + n2.fbm(x / 1200, z / 1200, 2) * 4);
    const north = sstep(-7000, -15000, z + n2.noise(x / 7000, 2.2) * 2000);
    land += north * (120 + n.ridged(x / 6000, z / 6000, 5) * 1300);
    // quay walls inside the city, natural banks outside it
    const q = sstep(-150, 0, o);
    const bank = (1 - q) * sstep(-60, 50, w) + q * sstep(-2, 8, w);
    const bed = -10 - sstep(0, 900, -w) * 25;
    let h = bed + (land - bed) * bank;
    const d = Math.hypot(x - ISLAND.x, z - ISLAND.z) / ISLAND.r;
    if (d < 1) h = Math.max(h, -12 + (ISLAND.top + 12) * sstep(1, 0.5, d) + (d > 0.5 ? n2.fbm(x / 80, z / 80, 2) * 3 : 0));
    return h;
  };
}
