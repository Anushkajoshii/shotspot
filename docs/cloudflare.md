# Moving the website to Cloudflare Workers (free, commercial use allowed)

Why: Vercel's free plan doesn't allow earning; Cloudflare's does
([ADR-036](adr/0036-cloudflare-workers-for-the-website.md)). The code is
ready and CI builds it on every pull request. These steps need your own
Cloudflare account, so only you can do them. Vercel keeps serving the site
until the last step.

## 1. Account and cache (once)

1. Open a free Cloudflare account (no card needed for Workers).
2. In `web/`, sign in and make the page cache:

   ```bash
   npx wrangler login
   npx wrangler kv namespace create NEXT_INC_CACHE_KV
   ```

   Paste the `id` it prints into `web/wrangler.jsonc` in place of
   `set-me-after-kv-namespace-create` (the id isn't secret; commit it).

## 2. Connect the repository (builds on every push to main)

Workers & Pages → Create → Import a repository → `shotspot`, then:

| Setting | Value |
|---|---|
| Project name | `shotspot-web` (must match `name` in `wrangler.jsonc`) |
| Root directory | `web` |
| Build command | `npx opennextjs-cloudflare build` |
| Deploy command | `npx opennextjs-cloudflare deploy` |

Build variables, the same values Vercel has today (all public, none secret):
`NEXT_PUBLIC_SHOTSPOT_API`, `NEXT_PUBLIC_SUPABASE_URL`,
`NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_SITE_URL` (the new address,
below), and any of `NEXT_PUBLIC_TURNSTILE_SITE_KEY`,
`NEXT_PUBLIC_CONTACT_EMAIL`, `NEXT_PUBLIC_TMDB_IMAGES`,
`NEXT_PUBLIC_AUTH_GOOGLE` you've set. Also `NODE_VERSION` = `22`.

The site appears at `https://shotspot-web.<your-account>.workers.dev`.

## 3. Let the new address in

1. **API:** add the new address to `SHOTSPOT_ALLOWED_ORIGINS` on Render
   (and in `render.yaml`), keeping the Vercel one until the switch is done.
2. **Supabase:** Authentication → URL configuration → add
   `https://shotspot-web.<your-account>.workers.dev/**` to the redirect URLs,
   or sign-in links won't come back to the site.
3. **Turnstile** (if on): add the new hostname to the widget.

## 4. Check, then switch

Open the new address and try a search, the map, sign-in and Add a spot.
When it all works, set `NEXT_PUBLIC_SITE_URL` to it (sitemap, canonical
links and share cards follow) and point people there. Vercel can stay as a
backup, or be removed later.

A domain of your own (item 1.3 in [go-live.md](go-live.md)) attaches to the
worker the same way, under Settings → Domains & Routes.

## Local check

```bash
npm --prefix web run cf:preview
```

Needs Node 22.19 or newer. It serves the Workers build on
http://localhost:8787 with a local copy of the cache.
