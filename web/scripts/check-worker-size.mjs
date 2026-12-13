// Fails if the Cloudflare worker is too big for the free plan (ADR-036).
// Run after `npm run cf:build`. A dry run bundles the worker exactly as a
// deploy would, without logging in or uploading anything.
import { execFileSync } from "node:child_process";

const LIMIT_KIB = 3 * 1024; // Workers free plan: 3 MiB after compression
const out = execFileSync("npx", ["wrangler", "deploy", "--dry-run"], {
  encoding: "utf8",
  stdio: ["ignore", "pipe", "pipe"],
});
const match = out.match(/gzip:\s*([\d.]+)\s*KiB/);
if (!match) {
  console.error("Couldn't read the worker size from wrangler's output:\n" + out);
  process.exit(1);
}
const kib = Number(match[1]);
console.log(`Worker: ${kib.toFixed(0)} KiB compressed, limit ${LIMIT_KIB} KiB`);
if (kib > LIMIT_KIB) process.exit(1);
