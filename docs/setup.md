# Setup guide

Everything ShotSpot uses is free and needs no credit card.

## 1. Tools on your machine

```bash
brew install uv gh node git-lfs gitleaks
uv python install 3.11
make setup
```

Docker Desktop is optional. It's used to run the API locally and to test the database migrations.

## 2. Free accounts

| Service | What to create | Where the key goes |
|---|---|---|
| Supabase | A project, then enable the `postgis` and `vector` extensions | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_URL` |
| Google Cloud | A project with billing linked (the free tier covers ShotSpot; a budget alert is set up for you) | `GCP_PROJECT` |
| DagsHub | Connect this GitHub repo (gives MLflow + DVC storage) | `MLFLOW_TRACKING_*` |
| Kaggle | Verify your phone number to unlock free GPUs | Kaggle notebook only |
| Groq | An API key | `GROQ_API_KEY` |
| TMDB | A developer API key | `TMDB_API_KEY` |
| Google Cloud | YouTube Data API v3 key, restricted to that API | `YOUTUBE_API_KEY` |
| Mapillary | A client token | `MAPILLARY_TOKEN` |
| Vercel | Connect your GitHub account | Set in the Vercel dashboard |

Wikidata, Commons and Nominatim need no key. The pipeline sends a descriptive User-Agent, as they ask.

## 3. Where keys live

- **On your machine:** in `.env` (copy `.env.example`). Git ignores this file.
- **In CI:** GitHub → Settings → Secrets and variables → Actions.
- **On the API:** Google Secret Manager (`make gcp-secrets`). GitHub needs no keys at all.
- **On the web app:** Vercel → Project → Environment Variables. Only the anon key goes here.

Never paste a key into a file that git tracks. The pre-commit secret scanner will block the commit if you do.

## 4. Create the database

```bash
make db-migrate
```

## 5. Experiments and data versioning (DagsHub)

1. Sign in to [DagsHub](https://dagshub.com) with GitHub and connect the `shotspot` repo.
2. From the repo's **Remote** button, copy the MLflow tracking URL and your token.
3. Put them in `.env`:
   ```
   MLFLOW_TRACKING_URI=https://dagshub.com/<you>/shotspot.mlflow
   MLFLOW_TRACKING_USERNAME=<you>
   MLFLOW_TRACKING_PASSWORD=<your DagsHub token>
   ```
4. Point DVC at the DagsHub storage. Credentials go in `.dvc/config.local`, which git ignores:
   ```bash
   alias dvc='uvx --from "dvc[s3]==3.67.1" dvc'   # DVC runs as its own tool
   dvc remote add -d origin s3://dvc
   dvc remote modify origin endpointurl https://dagshub.com/<you>/shotspot.s3
   dvc remote modify --local origin access_key_id <your DagsHub token>
   dvc remote modify --local origin secret_access_key <your DagsHub token>
   dvc push            # or: make data-push
   ```
