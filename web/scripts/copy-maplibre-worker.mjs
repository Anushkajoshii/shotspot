// MapLibre 6 finds its worker relative to its own script, which breaks once the
// app is bundled. We serve the worker ourselves from /vendor/ and tell MapLibre
// where it is (setWorkerUrl in src/components/SpotMap.tsx). Runs before dev/build,
// so the copy always matches the installed version.
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const dist = dirname(require.resolve("maplibre-gl/dist/maplibre-gl.mjs"));
mkdirSync("public/vendor", { recursive: true });
copyFileSync(join(dist, "maplibre-gl-worker.mjs"), "public/vendor/maplibre-gl-worker.mjs");
console.log("Copied MapLibre worker to public/vendor/");
