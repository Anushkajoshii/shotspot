# ADR-025: No login by default

**Status:** accepted, 12 December 2026.

## Context

Everything a visitor does once should work without an account (build plan,
"Login policy"). Checking the site: recognise, explore, ask, add a spot,
thumbs up or down, donating a photo and deleting it again already worked
signed out. The one wall was the bucket list: "Save" on a place sent people
to the sign-in page, and the header's only personal link was "Sign in".

Supabase's anonymous sign-ins would give every visitor a silent account,
but that needs a dashboard setting, adds a user row per visitor, and a
browser-only list does the same job for someone on one device.

## Decision

- **Save works signed out.** The bucket list lives in the browser
  (`localStorage`, `web/src/lib/localSaves.ts`), at most 500 places, never
  sent to us. Anything malformed in storage is dropped on read.
- **Accounts are optional and only sync.** "My ShotSpot" shows the browser's
  list to everyone, with "keep it on every device" as an offer. On sign-in
  the browser's list moves into the account once (visited kept), then the
  browser copy is cleared. A place removed since falls back to one-by-one
  saves, so one bad row can't strand the rest.
- **The header links to My ShotSpot, not to sign-in.**
- **Following** films, stars and cities still needs an account: it exists to
  send news later, which needs a way to reach the person.
- **Turnstile on writes waits for go-live.** It needs a Cloudflare account in
  the owner's name. Until then, Add a spot keeps its honeypot field, per-IP
  limits and the review queue, and nothing a visitor writes is shown before
  review.

## Consequences

- A visitor's bucket list is lost if they clear their browser and never
  signed in; the page says it's kept in this browser only.
- No new personal data is collected for the bucket list.
