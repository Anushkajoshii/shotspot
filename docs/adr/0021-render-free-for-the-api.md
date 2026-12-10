# ADR-021: Render's free plan for the model API, with no card

**Status:** Accepted · **Date:** 2026-12-07 · Replaces [ADR-015](0015-cloud-run-for-the-api.md)

## The problem
ShotSpot is a portfolio project, not a business. Cloud Run (ADR-015) cost
almost nothing, but Google needs a payment method with autopay on the billing
account. When the autopay was removed, billing closed and the API went down
(6 Dec 2026). The goal now is **no card and no monthly charge**, anywhere.

## Options considered (December 2026)
| Option | Card? | Search on our model | Notes |
|---|---|---|---|
| Cloud Run (as before) | Yes, with autopay | ~0.2 s | Free tier, but the card is what we're removing |
| Hugging Face Space | No card, but Docker/Gradio Spaces need PRO ($9/month) | n/a | Free accounts may only host static Spaces now |
| **Render free** | **No** | **8–10 s** estimated locally; **1.7 s** measured live | 512 MB, sleeps after 15 idle minutes, 750 hours a month |
| Model in the browser (ONNX Runtime Web) | No | ~1 s on a laptop | A rewrite of the API in TypeScript; too big before the freeze |

## What we chose
Render's free plan, Singapore region (the closest to India), defined in
[`render.yaml`](../../render.yaml):
- one Docker image built by Render from [`api/Dockerfile`](../../api/Dockerfile);
  the build downloads the bundle named in `api/BUNDLE_VERSION`, so every deploy
  is still a git commit (ADR-014);
- GitHub Actions asks Render to deploy a commit **only after CI passes**, then
  waits until `/health` reports that commit and model;
- model bundles, CI's smoke photos and the weekly job's working files live in a
  **private Hugging Face dataset repo** (free, no card), read with tokens;
- one thread for the model, since the server only has 0.1 CPU.

## Measured
In Docker on this laptop with Render's limits (0.1 CPU, 512 MB): memory about
330 MB after three searches, each search 8–10 s, start-up about 85 s. With 1 CPU
the same image answers in 0.15 s, so the limit is CPU, not memory.

## Guardrails
- **No card anywhere,** so nothing can ever be charged. If the free hours run
  out, Render pauses the service until the next month; it never bills.
- **Secrets:** the Supabase service key and the Groq key are Render environment
  secrets; the store token Render uses is READ-only and only exists during the
  build (a Docker secret mount, never in an image layer). GitHub holds only the
  deploy hook and the tokens its own jobs need, in environments limited to `main`.
- **Rate limits per real visitor:** Cloudflare sits in front of Render and
  sets `CF-Connecting-IP`, overwriting whatever a visitor sends, so the API
  counts on that. Measured live: X-Forwarded-For ends with a rotating edge
  address, so counting hops from the right let 24 of 25 requests through
  instead of 20.
- **Strict image context:** `.dockerignore` lets in only the code, the lockfile
  and the bundle, so `.env` or stray files can't end up in the image.

## What it costs us
Speed. Measured live on 9 December, a search takes about 1.7 s (p95 2.3 s)
instead of under a second; the model itself takes 1.1 s on the 0.1 CPU. The
local estimate of 8–10 s was too pessimistic. The first search after a quiet
spell waits for the server to wake: 25.5 s measured, and the page says so after
12 s. A keep-warm ping from the database during Indian daytime (08:30–22:30
IST, about 430 of the 750 free hours) keeps that wait away for most visitors.

## When to revisit
The int8 model (ADR-007) was measured on 8 December: 1.8× faster, but about
a point less accurate and weaker at "not a known spot" (78% right answers
against 81%). At 1.7 s a search that isn't worth it, so fp32 stays. For real speed at zero cost,
move recognition into the browser.
