# ADR-015: Google Cloud Run for the model API

**Status:** Superseded by [ADR-021](0021-render-free-for-the-api.md) (no card, no monthly charge) · **Date:** 2026-11-29 · Replaces the Hugging Face Spaces part of the original stack

## The problem
The plan was to host the API on a free Hugging Face Docker Space. When we deployed, Hugging Face answered `402 Payment Required`: Docker Spaces now need a PRO subscription. Only static Spaces are still free.

## Options considered
| Option | Cost | Speed per photo | Notes |
|---|---|---|---|
| Hugging Face PRO | $9/month | ~0.2 s | No code changes |
| **Google Cloud Run** | Free tier (about 2M requests, 180k vCPU-seconds a month) | ~0.2 s on 2 vCPU | Scales to zero, keyless deploys, needs a billing account |
| Render free | Free, no card | ~3-5 s (0.1 CPU) | Sleeps after 15 idle minutes |
| AWS Lambda | Free tier | ~0.3-0.5 s after a cold start | Container images up to 10 GB |

## What we chose
Cloud Run in `asia-south1` (Mumbai), close to the India-first users.
- 2 vCPU, 2 GiB memory, startup CPU boost
- 0 to 3 instances, 4 requests per instance
- 30 s timeout

## Guardrails
- **No keys anywhere.** GitHub Actions proves its identity to Google with Workload Identity Federation, and Google only accepts it from this repo's `main` branch.
- **Least privilege.** The deployer can only deploy this service, push images and read bundles. The runtime account can read exactly one secret.
- **Secrets in Secret Manager.** The Supabase service key is never a plain setting, never in logs, never in GitHub.
- **Cost caps.** Scale-to-zero, at most 3 instances, an image cleanup policy keeping the 5 newest, and a monthly budget with email alerts at 50%, 90% and 100%.

## What it costs us
A card on the Google Cloud billing account (no charge within the free tier), and a cold start of a few seconds when the API has been idle.
