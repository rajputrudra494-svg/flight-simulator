// Writes blender/kit_profiles.json from src/world/architecture.js so the
// Blender kit (blender/shkit) builds its modules to the same storey heights,
// bay widths and window proportions the game lays buildings out with.
import { writeFileSync } from 'node:fs';
import { PROFILES, FLAVORS, ARCH } from '../src/world/architecture.js';
const out = { ARCH, profiles: {}, flavors: FLAVORS };
for (const [id, p] of Object.entries(PROFILES)) out.profiles[p.name] = { id: +id, ...p };
writeFileSync(new URL('../blender/kit_profiles.json', import.meta.url), JSON.stringify(out, null, 1));
console.log('wrote blender/kit_profiles.json', Object.keys(out.profiles).join(', '));
