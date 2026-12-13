import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    // Copied third-party file (see scripts/copy-maplibre-worker.mjs).
    "public/vendor/**",
    // Cloudflare Workers build output (ADR-036).
    ".open-next/**",
    ".wrangler/**",
  ]),
]);

export default eslintConfig;
