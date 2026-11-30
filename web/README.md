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
| `src/app/[lang]/` | Pages: home (upload and result) and privacy |
| `src/components/Recognise.tsx` | The upload → search → result flow |
| `src/lib/image.ts` | Shrinks photos in the browser and strips their hidden metadata |
| `src/lib/exif.ts` | Reads a photo's location on the device, only if the person asks |
| `src/lib/api.ts` | Typed client for the model API, with friendly error codes |

Why Next.js: see [ADR-016](../docs/adr/0016-nextjs-for-the-web-app.md).
