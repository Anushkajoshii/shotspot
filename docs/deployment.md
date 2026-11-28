# Deployment

ShotSpot's API runs as a Docker container on a free Hugging Face Space (2 vCPU, 16 GB RAM, no GPU).

## How releases work

Code and model are released separately:

| What | How | When |
|---|---|---|
| **API code** | `.github/workflows/deploy.yml` uploads it to the Space | Automatically, after CI passes on `main` |
| **Model bundle** (model + index + catalog) | `make release-model` | By hand, after the evaluation looks good |

The bundle's model and index always travel together and are checked against their checksums when the API starts (ADR-006, ADR-014).

## One-time setup

1. **Hugging Face token.** At huggingface.co, go to Settings → Access Tokens and create a **Write** token. Put it in `.env` as `HF_TOKEN=`.
2. **Space name.** In `.env`, set `HF_SPACE=<your-username>/shotspot-api`.
3. **First release.** This creates the Space and uploads code and model:
   ```bash
   make deploy
   make release-model
   ```
4. **Settings on the Space.** Set the allowed web origins, plus the Supabase secrets if you have them:
   ```bash
   uv run --group deploy python -m api.space configure --origins https://<your-app>.vercel.app
   ```
5. **Automatic deploys from GitHub.** Add the token as a repository secret and the Space name as a variable. Run these yourself, so the token never appears in a chat or a file:
   ```bash
   gh secret set HF_TOKEN
   gh variable set HF_SPACE --body "<your-username>/shotspot-api"
   ```
   `gh secret set` asks you to paste the token, and nothing is echoed.

## Checking a release

```bash
curl https://<your-username>-shotspot-api.hf.space/health
```

`model_version` should match the bundle you released.

## Running it locally like production

```bash
make api-run        # same image, limited to 2 CPUs like the free Space
```

## Performance on 2 CPUs

Measured with 40 real photos, one at a time, in the production image limited to 2 CPUs:

| | p50 | p95 |
|---|---|---|
| Inside the API (decode + embed + search) | 218 ms | 697 ms |

Two things mattered:
- **ONNX instead of PyTorch** makes the image about 490 MB instead of about 2 GB.
- **Capping model threads at the real CPU count** (`SHOTSPOT_MODEL_THREADS=2`). Leaving the default made p50 three times slower (about 700 ms), because the threads fought over 2 CPUs.

## Rolling back

Every upload to the Space is a git commit there. To roll back, run `make release-model BUNDLE=bundles/<older-version>`, or revert the commit in the Space's Files tab.
