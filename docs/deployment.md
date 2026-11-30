# Deployment

The model API runs as a Docker container on **Google Cloud Run** in Mumbai (`asia-south1`): 2 vCPU, scales to zero, deployed from GitHub with no keys. ADR-015 explains why.

## How releases work

| What | How | When |
|---|---|---|
| **API code** | `.github/workflows/deploy.yml` builds, deploys and health-checks | Automatically after CI passes on `main` |
| **Model** | `make bundle-release`, `make upload-bundle`, then **`make promote`** (full-eval and smoke gates, registers it in MLflow, sets `api/BUNDLE_VERSION`), then a PR | When a new model passes the gates |

Each deploy bakes the code and the bundle named in `api/BUNDLE_VERSION` into one image, and checks that `/health` reports that model. So which code and which model are live is always recorded in git (ADR-014).

**Release bundles index every photo.** The evaluation index holds test photos back so scores stay honest. A release bundle (`make bundle-release`, or `--all-photos`) indexes every photo of every place, because users should get them all. Its manifest says which kind it is (`"index": "all photos (production)"`).

## One-time setup

You do steps 1–3 (they need your Google sign-in and card). The rest is scripted.

1. **Create a project.** At https://console.cloud.google.com, click **Select a project → New project**, name it `shotspot` and note its **Project ID**.
2. **Link billing.** Go to **Billing → Link a billing account** (new accounts get free trial credit). ShotSpot stays inside the free tier, and the setup adds a budget alert.
3. **Sign in from the terminal:**
   ```bash
   gcloud auth login
   ```
   Then put the Project ID in `.env` as `GCP_PROJECT=`.
4. **Run the setup** (creates the registry, private bucket, accounts, keyless GitHub access and budget):
   ```bash
   make gcp-setup
   ```
   At the end it prints `gh variable set ...` lines. Run them. They aren't secrets.
5. **Store the Supabase service key** in Secret Manager (it's read from `.env` and never printed):
   ```bash
   make gcp-secrets
   ```
   Then run:
   ```bash
   gh variable set SUPABASE_URL --body "<your Supabase URL>"
   ```
6. **Upload the first model and deploy:**
   ```bash
   make upload-bundle
   make deploy
   ```

## Checking a release

The deploy job checks `/health` itself and writes the live URL in the run summary. To check by hand, run:

```bash
curl "$(gcloud run services describe shotspot-api --region asia-south1 --format 'value(status.url)')/health"
```

## Running it locally like production

```bash
make api-run        # same image, limited to 2 CPUs
```

## Performance on 2 CPUs

Measured with 40 real photos, one at a time, in the production image limited to 2 CPUs:

| | p50 | p95 |
|---|---|---|
| Inside the API (decode + embed + search) | 218 ms | 697 ms |

- **ONNX instead of PyTorch** makes the image about 490 MB instead of about 2 GB.
- **Model threads capped at the real CPU count** (`SHOTSPOT_MODEL_THREADS=2`). The default made p50 three times slower.
- After the API has been idle, the first request also pays a cold start of a few seconds (startup CPU boost is on).

## The website (Vercel)

The web app (`web/`) runs on Vercel's free tier, with its server code in Mumbai (`bom1`, set in `web/vercel.json`).
- **Production:** every merge to `main` deploys `https://<project>.vercel.app`.
- **Previews:** every pull request gets its own preview website. Vercel posts the link on the PR.

### One-time setup
1. At https://vercel.com, sign up or log in **with GitHub**.
2. **Add New → Project**, pick `Anushkajoshii/shotspot`, then **Import**.
3. **Root Directory:** `web`. Vercel detects Next.js.
4. **Environment Variables:** add these, for Production and Preview:
   - `NEXT_PUBLIC_SHOTSPOT_API` = the API's address (`https://shotspot-api-….asia-south1.run.app`)
   - `NEXT_PUBLIC_SITE_URL` = the site's own address, e.g. `https://shotspot-by-aj.vercel.app` (fill it in after the first deploy and redeploy once)
   - `NEXT_PUBLIC_SUPABASE_URL` = the same value as `SUPABASE_URL` in your `.env`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY` = the same value as `SUPABASE_ANON_KEY` in your `.env` (the **publishable** key, `sb_publishable_…`; never the secret or service-role key)

   All are public values (anything named `NEXT_PUBLIC_…` reaches the browser). Never add a secret here.
5. **Deploy.**
6. Let the API accept calls from the site:
   ```bash
   gh variable set SHOTSPOT_ALLOWED_ORIGINS --body "https://<your-site>.vercel.app,http://localhost:3000"
   gh variable set SHOTSPOT_ALLOWED_ORIGIN_REGEX --body '^https://shotspot-[a-z0-9-]+-<your-team-slug>\.vercel\.app$'
   gh workflow run deploy.yml --ref main
   ```
   The pattern lets your preview sites call the API. It must be anchored (`^…$`) and include your team slug, so nobody else's `.vercel.app` site matches.

## Faster model option (int8)

An int8 version of the live model is built and uploaded: `dinov2-small-ft-film-int8-20261130-cal-all`. It's 1.8× faster, uses half the memory, and costs about one point of accuracy (ADR-007). To switch, set it in `api/BUNDLE_VERSION` in a PR. To make a new one: `make quantize`, `make index eval MODEL=<model>-int8`, then `make bundle-release MODEL=<model>-int8`.

## Costs and guardrails

- Scale-to-zero, at most 3 instances, 30 s timeout.
- The image registry keeps only the 5 newest images.
- A monthly budget with email alerts at 50%, 90% and 100% (default ₹1,000; change it with `BUDGET="500 INR" make gcp-setup`).

## Rolling back

- **Code:** revert the commit on `main`. CI redeploys the previous version.
- **Model:** change `api/BUNDLE_VERSION` back in a PR.
- **Instantly, without a deploy:** Cloud Run console → `shotspot-api` → **Revisions** → send 100% of traffic to an earlier revision.
