# ADR-036: The website can run on Cloudflare Workers, free and commercial

**Status:** accepted, 13 December 2026. Build plan "Going live and earning",
item 1.2, on the free routes only (no card, no monthly cost).

## Context

Vercel's free Hobby plan is for non-commercial use only, so the site can't
earn while it runs there, and Vercel Pro costs about $20 a month. Cloudflare
Workers' free plan allows commercial use and needs no card. Next.js runs on
Workers through the OpenNext adapter (`@opennextjs/cloudflare`).

## Decision

- **One codebase, two hosts.** `web/wrangler.jsonc` and
  `web/open-next.config.ts` add a Workers build next to the Vercel one;
  Vercel ignores both files, so the live site is unchanged until the switch.
  `npm run cf:build`, `cf:preview` and `cf:deploy` in `web/`.
- **Timed pages cache in Workers KV**, not R2: KV is free without a card,
  R2 asks for billing details. The sitemap refreshes hourly and the feed,
  `/model` and `/guess` data every 5 minutes, and only when someone visits:
  at most about 900 KV writes a day against the free 1,000. Past the limit a
  write fails and the page is simply rendered fresh, so nothing breaks.
- **CI builds it on every pull request** (`web-cloudflare` job) and fails if
  the worker outgrows the free plan's 3 MiB compressed limit
  (`web/scripts/check-worker-size.mjs`). It never deploys.
- **Nothing secret goes to Cloudflare.** Every setting the website reads is
  a `NEXT_PUBLIC_` value baked in at build time.

## Measured (13 December), local Workers runtime (`wrangler dev`)

- Worker: 2,254 KiB compressed of the 3,072 KiB allowed.
- Every route answers as on Vercel: home, explore, place, film and star
  pages, trips, work list, game, model page, legal pages, sitemap, feed,
  robots, manifest, share images, `/api/nearby`, and a 404 for a missing
  page. `/` and old `/hi/` links redirect to `/en`.
- Security headers are the same as on Vercel (HSTS, CSP, frame, referrer,
  permissions, COOP), and every response gets a fresh CSP nonce.
- The place page and its map load with no console or CSP errors.
- Lint, types, 162 web tests and `npm audit` (0 vulnerabilities) pass. The
  adapter brought an old `terser`; it is pinned to the fixed 5.51.4.

## Live (17 December)

Deployed from `main` by Cloudflare's Git builds to
`https://shotspot-web.anushkajoshi020503.workers.dev`. Every route above
answers there with the same headers and a fresh nonce per request; the
API allows the new address (`render.yaml`, `SHOTSPOT_ALLOWED_ORIGINS`).

Switched the same day: `NEXT_PUBLIC_SITE_URL` names the Cloudflare address,
so robots.txt, all 539 sitemap entries, the feed, canonical links and share
cards point there, and the API answers its browser calls. Vercel stays up as
a backup.

## Broken links and missing pages (22 December)

- The Worker starts in `web/cloudflare-worker.mjs`, a small check in front of
  the built site: an address with broken %-encoding gets a plain 400 page. The
  adapter can't decode it and answered with a bare "Internal Server Error".
- Place, title, star and city pages answer 404 when they don't exist. The
  loading screen used to go out first, with "200 OK", so it now covers only
  pages that always exist (`app/[lang]/(browse)`); list links show the same
  thin bar from the click instead (`ListLink`).

## Trade-offs

- The request proxy (`src/proxy.ts`: locale redirect and CSP nonce) runs as
  Node.js middleware, which OpenNext calls experimental on Cloudflare. It
  passed every check above; the Vercel build stays ready as the fallback.
- Building needs Node 22.19 or newer (Wrangler's floor).
- The free plan allows 100,000 requests a day. Past that, Workers Paid is
  $5 a month, still cheaper than Vercel Pro.

## Switching over

Steps that need your own Cloudflare account: [docs/cloudflare.md](../cloudflare.md).
