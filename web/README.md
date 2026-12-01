# ShotSpot web app

The website people use: upload a photo, get the filming spot, its productions and a map. Built with Next.js, React, Tailwind and MapLibre, in English and Hindi.

## Run it

You need Node 22+. Start the model API first (`make dev` from the repo root), then run:

```bash
cd web
npm install
npm run dev          # http://localhost:3000
```

Settings live in `web/.env.local` (git ignores it):

| Name | What | Local value |
|---|---|---|
| `NEXT_PUBLIC_SHOTSPOT_API` | The model API's address | `http://localhost:7860` |
| `NEXT_PUBLIC_SITE_URL` | This site's address (for links and previews) | `http://localhost:3000` |
| `NEXT_PUBLIC_SUPABASE_URL` | Your Supabase project's address (feed, Explore) | none: the feed says it's unavailable |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase's **publishable** key (`sb_publishable_…`), never the secret one | none |

All are public: anything named `NEXT_PUBLIC_…` is visible in the browser. Never put a secret key in one. The Supabase publishable key is made to be public; Row Level Security decides what it can read.

## Checks

```bash
npm run lint
npm run typecheck
npm test
npm run build
```

CI runs all of these, plus a dependency audit, on every pull request.

## How it's put together

| Path | What it does |
|---|---|
| `src/proxy.ts` | Sends `/` to `/en` or `/hi`, and sets a strict Content-Security-Policy with a fresh nonce per request |
| `src/i18n/` | Language config and the English and Hindi texts (a test checks both have the same keys) |
| `src/app/[lang]/` | Pages: home (upload, result and the "New on ShotSpot" feed) and privacy |
| `src/app/[lang]/explore/` | Explore: all cities, then one city's spots on a map (`/en/explore/mumbai`) |
| `src/app/[lang]/place/`, `title/`, `star/` | A place, a film or series, and a person's filming trail. Addresses look like `/en/place/12-gateway-of-india`; only the number matters |
| `src/app/[lang]/near/`, `src/app/api/nearby/` | Near me: asks for location only when tapped (or a city instead); the server rounds it to about 100 m, searches once and stores nothing |
| `src/app/[lang]/camera/`, `src/lib/compass.ts` | Camera view: labels over the live camera for exact spots in the direction you face. Compass readings are smoothed as unit vectors (so 359° and 1° average to 0°); a figure-8 tip appears when iOS says the compass is unsure. The picture never leaves the phone |
| `src/app/[lang]/wrapped/`, `src/lib/wrapped.ts` | Filmy Travel Wrapped: photo locations and dates read on the device (`readPhotoDetails`), matched in the browser against the public spot list (`/api/wrapped-places`), and a text-only card drawn on a canvas. Nothing about the photos is uploaded |
| `src/app/sitemap.ts`, `robots.ts` | Search engine files; the sitemap lists every place and title in both languages |
| `src/lib/supabase.ts` | Server-only calls to the database functions in [docs/database.md](../docs/database.md), cached for 5 to 60 minutes |
| `src/lib/feed.ts`, `src/lib/explore.ts` | Data shapes, page addresses, city order and link safety (only `https` links render) |
| `src/components/TrailMap.tsx` | A map with many pins; pin labels are built from text, never HTML |
| `src/components/Recognise.tsx` | The upload → search → result flow |
| `src/lib/image.ts` | Shrinks photos in the browser and strips their hidden metadata |
| `src/lib/exif.ts` | Reads a photo's location on the device, only if the person asks |
| `src/lib/api.ts` | Typed client for the model API, with friendly error codes |

Why Next.js: see [ADR-016](../docs/adr/0016-nextjs-for-the-web-app.md).
