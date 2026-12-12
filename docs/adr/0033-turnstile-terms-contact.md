# ADR-033: Turnstile on writes, terms of use, and one contact line

**Status:** accepted, 12 December 2026. Go-live checklist, free routes only.

## Context

The go-live checklist (`docs/go-live.md`) was approved for its free routes
only. Free things that make ShotSpot safer to open up: a bot check on the
writes strangers can make, terms of use, and a place to send grievances and
takedowns, which India's DPDP Act expects.

## Decision

- **Cloudflare Turnstile** on `/submit`, `/frame-film` and `/ask`: the three
  that store a stranger's text or spend a free quota. Turnstile is free on any
  Cloudflare plan and works on the vercel.app address, so it needs no domain.
  - API: with `TURNSTILE_SECRET_KEY` set, those routes need an
    `X-Turnstile-Token` header that Cloudflare's siteverify accepts, else 403
    `challenge_failed`. They fail closed when Cloudflare can't be reached.
    Rate limits run first, so a flood doesn't become a flood of siteverify calls.
  - Web: with `NEXT_PUBLIC_TURNSTILE_SITE_KEY` set, Cloudflare's script loads
    only when one of those is sent, never on page load. It's invisible unless
    Cloudflare wants a click. The CSP lets Cloudflare's frame in only then.
    The privacy page gains a point about it only then.
  - `/recognise`, `/feedback`, `/hint` and `/forget` stay as they were: a
    challenge on every search would slow the main thing people come for, and
    the other three only touch an upload the browser already holds.
- **Terms of use** at `/terms`: acceptable use, what you send us, sources and
  licences, no guarantees (check before you go, never trespass), removal,
  Indian law. Written plainly; a lawyer should read it before the site earns.
- **One contact line**, used by the terms and privacy pages: the address in
  `NEXT_PUBLIC_CONTACT_EMAIL` when set, GitHub issues until then.

## Consequences

- Nothing changes on the live site until the keys and address are set.
  Turning Turnstile on is two environment variables and a redeploy.
- Paid items in the checklist (a domain, commercial hosting plans, backups)
  stay open; with free plans only, Vercel Hobby still rules out earning.
