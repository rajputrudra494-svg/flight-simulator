// Architectural vocabulary for the procedural cities and towns.
//
// Each building profile describes how a facade is laid out (storey height,
// window bay width and proportions, ground floor type, wall material) and
// which modular parts it gets near the camera (sills, hoods, balconies,
// shutters, cornices, roof furniture). The facade shader in City.js and the
// near-camera detail builder in BuildingDetail.js read the same numbers, so
// the painted windows and the modelled sills and balconies line up.
//
// Each map picks a city "flavour": which profiles it builds, how wide the
// plots are, how many storeys each zone gets and what stands in the street.
// Pure data (no three.js) so the layout also runs in Node.

// Profile ids continue the facade STYLE enum in cityLayout.js (0-6 are the
// original glass/office/residential/gulf/gold/warehouse/euro facades).
export const ARCH = {
  TROPICAL: 7, ADOBE: 8, CHALET: 9, NORDIC: 10, STONE: 11, INDIAN: 12,
  BROWNSTONE: 13, HAUSSMANN: 14, DECO: 15, ARABIC: 16, KEEP: 17,
};

// wall materials painted by the shader
export const WALL = { PLASTER: 0, BRICK: 1, ASHLAR: 2, BOARDS_V: 3, CHALET: 4, ADOBE: 5, WEATHERED: 6 };
// ground floor treatments
export const GROUND = { NONE: 0, SHOPS: 1, ARCADE: 2, DOORS: 3 };

// floorH, groundH: storey heights (m); colW: nominal window bay width (m);
// winW / winH: window size as a fraction of the bay / storey; winB: sill height
// as a fraction of the storey. parts: which modular details get modelled.
export const PROFILES = {
  [ARCH.TROPICAL]: {
    name: 'tropical', floorH: 3.2, groundH: 3.5, colW: 3.0, winW: 0.42, winH: 0.52, winB: 0.26,
    wall: WALL.PLASTER, ground: GROUND.DOORS,
    walls: [[0.95, 0.93, 0.88], [0.93, 0.72, 0.62], [0.72, 0.86, 0.78], [0.96, 0.86, 0.58], [0.66, 0.8, 0.9], [0.98, 0.97, 0.95]],
    trim: [0.97, 0.96, 0.94], shutters: [[0.16, 0.45, 0.42], [0.2, 0.36, 0.55], [0.95, 0.95, 0.92], [0.42, 0.6, 0.3]],
    roof: 'hip', roofCols: [[0.62, 0.3, 0.2], [0.2, 0.45, 0.45], [0.7, 0.36, 0.24], [0.85, 0.85, 0.82]], overhang: 0.9, pitch: 0.42,
    parts: { sill: 1, shutters: 1, verandah: 1 },
  },
  [ARCH.ADOBE]: {
    name: 'adobe', floorH: 3.0, groundH: 3.2, colW: 3.4, winW: 0.32, winH: 0.42, winB: 0.32,
    wall: WALL.ADOBE, ground: GROUND.DOORS,
    walls: [[0.72, 0.52, 0.38], [0.78, 0.6, 0.44], [0.66, 0.46, 0.34], [0.82, 0.68, 0.52], [0.7, 0.56, 0.44]],
    trim: [0.32, 0.22, 0.14], shutters: [[0.22, 0.4, 0.52], [0.35, 0.22, 0.14]],
    roof: 'flat', parapet: 0.7,
    parts: { vigas: 1, lintel: 1, portal: 1, canales: 1 },
  },
  [ARCH.CHALET]: {
    name: 'chalet', floorH: 2.8, groundH: 3.0, colW: 2.6, winW: 0.46, winH: 0.54, winB: 0.24,
    wall: WALL.CHALET, ground: GROUND.DOORS,
    walls: [[0.62, 0.42, 0.26], [0.55, 0.36, 0.22], [0.68, 0.48, 0.3], [0.48, 0.32, 0.2]],
    trim: [0.92, 0.9, 0.84], shutters: [[0.18, 0.38, 0.22], [0.6, 0.18, 0.12], [0.75, 0.6, 0.3]],
    roof: 'chalet', roofCols: [[0.26, 0.24, 0.22], [0.36, 0.3, 0.26], [0.42, 0.4, 0.38]], overhang: 1.6, pitch: 0.32,
    parts: { sill: 1, shutters: 1, woodBalcony: 1, flowers: 1, rafters: 1 },
  },
  [ARCH.NORDIC]: {
    name: 'nordic', floorH: 2.9, groundH: 3.0, colW: 2.7, winW: 0.4, winH: 0.5, winB: 0.28,
    wall: WALL.BOARDS_V, ground: GROUND.DOORS,
    walls: [[0.55, 0.12, 0.08], [0.85, 0.62, 0.22], [0.92, 0.91, 0.88], [0.34, 0.42, 0.48], [0.24, 0.34, 0.26], [0.6, 0.14, 0.1]],
    trim: [0.95, 0.95, 0.93],
    roof: 'steep', roofCols: [[0.12, 0.12, 0.13], [0.2, 0.2, 0.21], [0.42, 0.12, 0.1]], overhang: 0.5, pitch: 0.95,
    parts: { sill: 1, cornerBoards: 1, chimney: 1 },
  },
  [ARCH.STONE]: {
    name: 'stone', floorH: 3.1, groundH: 3.3, colW: 2.9, winW: 0.38, winH: 0.56, winB: 0.22,
    wall: WALL.ASHLAR, ground: GROUND.DOORS,
    walls: [[0.56, 0.55, 0.52], [0.62, 0.6, 0.56], [0.5, 0.5, 0.49], [0.66, 0.6, 0.52], [0.58, 0.52, 0.46]],
    trim: [0.92, 0.92, 0.9],
    roof: 'steep', roofCols: [[0.22, 0.24, 0.27], [0.27, 0.28, 0.31], [0.32, 0.32, 0.34]], overhang: 0.3, pitch: 0.85,
    parts: { sill: 1, lintel: 1, chimney: 2, doorHood: 1 },
  },
  [ARCH.INDIAN]: {
    name: 'indian', floorH: 3.0, groundH: 3.8, colW: 3.1, winW: 0.5, winH: 0.46, winB: 0.3,
    wall: WALL.WEATHERED, ground: GROUND.SHOPS,
    walls: [[0.78, 0.66, 0.45], [0.75, 0.52, 0.42], [0.55, 0.62, 0.68], [0.72, 0.72, 0.66], [0.8, 0.62, 0.6], [0.62, 0.66, 0.52], [0.68, 0.6, 0.5], [0.82, 0.8, 0.74]],
    trim: [0.8, 0.79, 0.75],
    roof: 'flat', parapet: 1.0,
    parts: { chajja: 1, balcony: 1, grille: 1, ac: 1, tanks: 1, signs: 1 },
  },
  [ARCH.BROWNSTONE]: {
    name: 'brownstone', floorH: 3.4, groundH: 3.6, colW: 2.4, winW: 0.52, winH: 0.58, winB: 0.2,
    wall: WALL.BRICK, ground: GROUND.DOORS,
    walls: [[0.52, 0.27, 0.2], [0.45, 0.24, 0.18], [0.6, 0.34, 0.24], [0.38, 0.22, 0.17], [0.62, 0.42, 0.3]],
    trim: [0.82, 0.78, 0.7],
    roof: 'flat', parapet: 0.6,
    parts: { sill: 1, lintel: 1, cornice: 2, stoop: 1, fireEscape: 1 },
  },
  [ARCH.HAUSSMANN]: {
    name: 'haussmann', floorH: 3.2, groundH: 4.6, colW: 2.9, winW: 0.46, winH: 0.66, winB: 0.1,
    wall: WALL.ASHLAR, ground: GROUND.SHOPS,
    walls: [[0.88, 0.83, 0.72], [0.85, 0.8, 0.7], [0.9, 0.86, 0.76], [0.82, 0.76, 0.66]],
    trim: [0.9, 0.86, 0.78],
    roof: 'mansard', roofCols: [[0.4, 0.43, 0.46], [0.34, 0.37, 0.4]], overhang: 0.2,
    parts: { sill: 1, band: 1, cornice: 1, ironBalcony: 1, dormers: 1, chimney: 1 },
  },
  [ARCH.DECO]: {
    name: 'deco', floorH: 3.6, groundH: 5.0, colW: 2.2, winW: 0.62, winH: 0.62, winB: 0.2,
    wall: WALL.ASHLAR, ground: GROUND.SHOPS,
    walls: [[0.78, 0.72, 0.6], [0.7, 0.66, 0.6], [0.82, 0.78, 0.7], [0.62, 0.56, 0.5]],
    trim: [0.3, 0.3, 0.3],
    roof: 'flat', parapet: 1.2,
    parts: { piers: 1, cornice: 1 },
  },
  [ARCH.ARABIC]: {
    name: 'arabic', floorH: 3.4, groundH: 4.2, colW: 3.6, winW: 0.34, winH: 0.5, winB: 0.28,
    wall: WALL.PLASTER, ground: GROUND.ARCADE,
    walls: [[0.9, 0.84, 0.72], [0.86, 0.78, 0.64], [0.94, 0.9, 0.82], [0.82, 0.74, 0.62]],
    trim: [0.95, 0.92, 0.85],
    roof: 'flat', parapet: 1.1,
    parts: { mashrabiya: 1, crenel: 1, windTower: 1, lintel: 1 },
  },
  [ARCH.KEEP]: {
    name: 'keep', floorH: 4.5, groundH: 6.0, colW: 4.5, winW: 0.16, winH: 0.4, winB: 0.3,
    wall: WALL.ASHLAR, ground: GROUND.NONE,
    walls: [[0.55, 0.53, 0.5], [0.6, 0.57, 0.52]],
    trim: [0.4, 0.4, 0.4],
    roof: 'flat', parapet: 0,
    parts: { crenel: 2 },
  },
};

// City / town flavours, selected by a map's city.style.
//   low / mid: profile ids (weighted lists) for low-rise and mid-rise zones
//   attached: terraced street frontage (true) or detached houses on plots
//   plot / depth: frontage plot width and building depth ranges (m)
//   floors: [min, max] storeys in the low zone; midFloors in the mid zone
//   mid: 'perimeter' (courtyard blocks) or 'slabs' (residential towers in a compound)
//   lamp: street light type; trees: street tree type; pave: sidewalk colour
export const FLAVORS = {
  tropical: {
    low: [ARCH.TROPICAL], mid: [ARCH.TROPICAL], attached: false, core: 0.35,
    plot: [9, 14], depth: [8, 12], house: [8, 12], floors: [1, 3], midFloors: [3, 4],
    vary: 0.35, lamp: 'simple', trees: 'palm', pave: [0.78, 0.74, 0.66], cars: 0.25, walls: 0,
  },
  adobe: {
    low: [ARCH.ADOBE], mid: [ARCH.ADOBE], attached: false, core: 0.45,
    plot: [10, 16], depth: [9, 14], house: [9, 15], floors: [1, 2], midFloors: [2, 3],
    vary: 0.35, lamp: 'simple', trees: 'desert', pave: [0.66, 0.5, 0.38], cars: 0.2, walls: 1, stepped: 0.6,
  },
  alpine: {
    low: [ARCH.CHALET], mid: [ARCH.CHALET], attached: false, core: 0.3,
    plot: [10, 14], depth: [10, 13], house: [10, 13], floors: [2, 3], midFloors: [3, 4],
    vary: 0.35, lamp: 'lantern', trees: 'conifer', pave: [0.55, 0.54, 0.52], cars: 0.25, walls: 0,
  },
  nordic: {
    low: [ARCH.NORDIC], mid: [ARCH.NORDIC], attached: false, core: 0.3,
    plot: [8, 12], depth: [8, 11], house: [8, 11], floors: [1, 3], midFloors: [3, 4],
    vary: 0.35, lamp: 'simple', trees: 'birch', pave: [0.5, 0.5, 0.5], cars: 0.25, walls: 0,
  },
  highland: {
    low: [ARCH.STONE], mid: [ARCH.STONE], attached: true, core: 0.5,
    plot: [6, 10], depth: [9, 12], house: [8, 11], floors: [2, 3], midFloors: [3, 4],
    vary: 0.35, lamp: 'lantern', trees: 'broadleaf', pave: [0.46, 0.46, 0.47], cars: 0.3, walls: 0,
  },
  indian: {
    low: [ARCH.INDIAN], mid: [ARCH.INDIAN], attached: true, core: 1,
    plot: [9, 16], depth: [12, 18], house: [12, 16], floors: [3, 6], midFloors: [10, 22],
    vary: 0.45, midMode: 'slabs', lamp: 'tall', trees: 'broadleaf', pave: [0.5, 0.48, 0.45], cars: 0.7, walls: 1,
  },
  american: {
    low: [ARCH.BROWNSTONE], mid: [ARCH.DECO, ARCH.DECO, ARCH.BROWNSTONE], attached: true, core: 1,
    plot: [7, 11], depth: [13, 17], house: [8, 11], floors: [3, 5], midFloors: [7, 16],
    vary: 0.18, lamp: 'cobra', trees: 'broadleaf', pave: [0.58, 0.57, 0.55], cars: 0.6, walls: 0,
  },
  euro: {
    low: [ARCH.HAUSSMANN, ARCH.HAUSSMANN, 6], mid: [ARCH.HAUSSMANN], attached: true, core: 1,
    plot: [16, 26], depth: [13, 17], house: [10, 14], floors: [5, 6], midFloors: [6, 7],
    vary: 0.35, lamp: 'ornate', trees: 'plane', pave: [0.62, 0.6, 0.56], cars: 0.6, walls: 0,
  },
  gulf: {
    low: [ARCH.ARABIC], mid: [ARCH.ARABIC], attached: false, core: 0.45,
    plot: [20, 30], depth: [14, 18], house: [14, 22], floors: [1, 3], midFloors: [5, 9],
    vary: 0.35, lamp: 'tall', trees: 'palm', pave: [0.78, 0.7, 0.58], cars: 0.5, walls: 1,
  },
};

// a profile's facade numbers in the order the shader expects (see City.js)
export function profileOf(id) {
  return PROFILES[id] || null;
}

// Window bay layout on one face, shared by the shader and the detail builder:
// bays fill the face exactly, leaving 0.4 m at each corner.
export function bayLayout(faceW, colW) {
  const usable = Math.max(0.5, faceW - 0.8);
  const n = Math.max(1, Math.floor(usable / colW));
  return { n, w: usable / n, start: -faceW / 2 + 0.4 };
}

// storeys above the ground floor that get windows
export function upperFloors(h, prof) {
  const top = (prof.parapet ?? 0.5) + 0.4;
  return Math.max(0, Math.floor((h - prof.groundH - top) / prof.floorH + 0.0001));
}
