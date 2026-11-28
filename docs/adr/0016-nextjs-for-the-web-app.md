# ADR-016: Next.js for the web app

**Status:** Accepted · **Date:** 2026-11-29 · Refines ADR-012 (still a web app, not native)

## The problem
The plan named React + Vite. Since then ShotSpot gained requirements a plain single-page app handles badly:
- **Shareable spot pages** (`/en/spot/gateway-of-india`) need real HTML for WhatsApp, Instagram and Google to read titles and preview images.
- **English and Hindi**, with each language at its own address so search engines index both.
- **A strict Content-Security-Policy** with a fresh nonce on every request, which needs a server.

## What we chose
Next.js (App Router) with React and Tailwind, deployed on Vercel's free tier.
- Language routing in `src/proxy.ts` (`/` → `/en` or `/hi` from the browser's language), with dictionaries in `src/i18n/`. No extra i18n library.
- The same proxy sets a per-request nonce CSP: only ShotSpot's own scripts can run, the page can't be framed, and connections are limited to the API and map tiles.
- MapLibre with free OpenStreetMap tiles (OpenFreeMap), loaded only when a result is shown. Its worker file is served from `/vendor/`.
- Photos are shrunk in the browser (max 1280 px, JPEG) before upload, which also strips EXIF metadata.
- `agentRules: false` stops `next dev` from writing AI-agent files into the repo.

## What it costs us
Pages render per request (needed for the nonce), so they aren't served as static files. This is fine at our scale on Vercel. Spot pages can use caching later.
