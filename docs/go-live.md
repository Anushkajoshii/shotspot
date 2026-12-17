# Going live and earning: the checklist (build plan M22)

Status on 12 December 2026. **Decision (12 December 2026): free routes only.** No domain, no paid plans, no card. The free items are built (ADR-033); the paid ones stay open.
Every paid item has a free way to start, and every account must be opened by
you: Claude never signs up, pays or accepts terms for you.

Prices are rough guides from memory: check each provider's pricing page before deciding.

Legend: **Done** = shipped. **Ready** = built, waiting for a switch you
approve. **You** = needs your account, money or decision.

## 1. Blockers before the site earns anything

| # | Item | Status | What's needed | Cost |
|---|---|---|---|---|
| 1.1 | TMDB posters and cast | **Ready** | Either email TMDB for a commercial licence, or set `NEXT_PUBLIC_TMDB_IMAGES=off` on Vercel; posters then fall back to none. TMDB images were already taken out of training and evaluation (ADR-026). | Free |
| 1.2 | Hosting plans allow commercial use | **Done** (website) / **You** | **Vercel Hobby is for non-commercial use only.** The website now runs on Cloudflare Workers' free plan, which allows commercial use, at https://shotspot-web.anushkajoshi020503.workers.dev (ADR-036, [cloudflare.md](cloudflare.md)); Vercel stays as a backup. Still yours to decide: Render free sleeps and is slow on the first search (an always-on instance costs money); Supabase free has no daily backups; check Groq's free-tier terms for commercial use. | Cloudflare Workers free: $0. Paid routes: Render Starter ≈ $7/mo; Supabase Pro ≈ $25/mo |
| 1.3 | Own domain behind Cloudflare | **You** | Buy a domain (e.g. shotspot.in); point it at Vercel; put Cloudflare (free plan) in front. Then set `NEXT_PUBLIC_SITE_URL`. Sitemap, canonical links and share cards follow on their own. | ≈ ₹800/yr for a .in |
| 1.4 | Privacy policy | **Done** (draft) | `/privacy` describes exactly what is kept and for how long, including frame-to-film proposals. Before earning, have it checked for India's DPDP Act and for EU visitors (GDPR). | A lawyer's review |
| 1.5 | Terms of use | **Done** (draft) | `/terms`: acceptable use, what visitors send, sources and licences, no guarantees, removal, Indian law. Have a lawyer read it before earning. | A lawyer's review |
| 1.6 | Data credits page | **Done** | `DATA_CREDITS.md`; credits shown next to every photo and in the footer. | — |
| 1.7 | Grievance / contact email | **Ready** | The terms and privacy pages show GitHub issues today. Set `NEXT_PUBLIC_CONTACT_EMAIL` on Vercel to an address you're happy to publish (a new one, not your personal Gmail) and redeploy. | Free |
| 1.8 | Takedowns | **Done** | `/terms#contact` says how to ask for removal and where to write (the address from 1.7, GitHub issues until then). | Free |

## 2. Infrastructure when going live

| Piece | Today | Live | Status |
|---|---|---|---|
| Web | Vercel Hobby | Vercel Pro, own domain; static spot and film pages, sitemap, structured data, share cards | Pages: **Done** (M18). Plan: **You** |
| Model API | Render free (sleeps; keep-warm ping) | Always-on, near India, 2 CPUs, health checks | **You** |
| Database | Supabase free | Paid tier with daily backups | **You** |
| Abuse | Rate limits, honeypots, daily caps | Turnstile on suggestions, frame-to-film and ask (ADR-033); Cloudflare WAF needs a domain | Turnstile **Ready**: built and tested, off until the keys are set (below) |
| Monitoring | Weekly report and drift report | Uptime alerts (e.g. UptimeRobot free), error tracking (e.g. Sentry free) | **You** (accounts) |
| Analytics | None | Cookie-less analytics (Vercel Web Analytics or Plausible) | **You** |

## 3. Registering to earn in India

Confirm each with a chartered accountant; this is not legal or tax advice.

- [ ] PAN and a bank account in your name for payouts.
- [ ] Optional: free Udyam (MSME) registration as a sole proprietor.
- [ ] GST registration when turnover nears the threshold, or earlier if a partner asks.
- [ ] Tax details in each ad and affiliate dashboard.

## 4. Ways to earn, in the order they become possible

| Stream | When | Ready in the code? |
|---|---|---|
| Donations (Buy Me a Coffee or similar) | Day one | A footer link, once you open the account |
| Affiliate links (Mumbai film tours, hotels) | Day one, on spot pages and day trips | Day trips and spot pages exist (M18, M20); links need your affiliate accounts and a "contains affiliate links" note |
| AdSense or a low-minimum network | After steady traffic | Needs the domain, terms and a cookie banner if ads set cookies |
| Premium ad partners | At large scale only | — |
| B2B: recognition API and verified spot data | After Phase A (R@1 ≥ 95%) | API keys and usage limits not built yet |
| Sponsored day trips, printed posters | After wave 2 | — |

## 5. Getting traffic

ShotGuessr (`/guess`) is live with a shareable result grid; the Atom feed
(`/feed.xml`) and share cards are in place. Next: a Show HN, Indian film
communities, Mumbai and film press, and an open dataset of Bollywood spots.
The open dataset needs a licence decision: Wikidata-sourced links can be CC0,
but Wikipedia-derived ones must stay CC BY-SA. That's your call (licence
change).

## What I need from you to finish M22

1. A yes or no on each **You** row in sections 1 and 2, with the plan or
   provider you prefer. The free routes are listed.
2. A contact address to publish (1.7).
3. Whether to switch TMDB images off now (1.1), or after emailing TMDB.

## Switching on the free pieces

Each takes a free account you open yourself, then an environment variable.

1. **Turnstile.** Make a free Cloudflare account, then add a Turnstile widget
   for `shotspot-by-aj.vercel.app` (mode: Managed). Put the **secret key** on
   Render as `TURNSTILE_SECRET_KEY` and let the API redeploy **first**. Then
   put the **site key** on Vercel as `NEXT_PUBLIC_TURNSTILE_SITE_KEY` and
   redeploy the website. In that order: a website that sends the token to an
   API that doesn't know it yet would have its suggestions blocked by the
   browser.
2. **Contact address.** `NEXT_PUBLIC_CONTACT_EMAIL` on Vercel, then redeploy.
3. **Uptime alerts** (optional): a free UptimeRobot check on
   `https://shotspot-api.onrender.com/health`.

With free plans only, the site can't earn while it runs on Vercel Hobby
(non-commercial use only). The website is ready to move to Cloudflare
Workers, free with commercial use allowed: [cloudflare.md](cloudflare.md).
