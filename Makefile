# ShotSpot shortcuts. Run `make help` to see them all.
.DEFAULT_GOAL := help
MODEL ?= dinov2-small
# DVC runs as its own pinned tool, not a project dependency (keeps the
# project's dependency tree free of DVC's transitive packages).
DVC := uvx --from "dvc[s3]==3.67.1" dvc
BUNDLE ?= bundles/$(shell cat api/BUNDLE_VERSION)
.PHONY: city city-gate film-frames licence-check drift release-eval self-label self-label-sim coverage promote smoke-check smoke-baseline quantize bundle-release rerank-eval data-push data-pull web scan-staged export-onnx bundle api-image api-run weekly-secrets weekly-seed upload-bundle baseline help setup dev test lint format scan db-migrate db-load tmdb extract review live-report wikidata landmarks places commons data splits embed index eval train pipeline deploy

help: ## Show this list
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

setup: ## Install Python deps (including ML and DVC) and git hooks
	uv sync --group ml --group api
	uv run pre-commit install

web: ## Run the web app on http://localhost:3000 (start `make dev` first for the API)
	cd web && npm run dev

dev: ## Run the API locally on http://localhost:7860 (docs at /docs)
	SHOTSPOT_BUNDLE_DIR=$(BUNDLE) uv run --group api uvicorn api.main:app --reload --port 7860

test: ## Run the test suite
	uv run pytest

lint: ## Check code style
	uv run ruff check .
	uv run ruff format --check .

scan: ## Scan the whole git history for secrets (values always masked)
	gitleaks git --config .gitleaks.toml --redact --no-banner .

scan-staged: ## Scan only what is about to be committed (values always masked)
	gitleaks git --config .gitleaks.toml --redact --no-banner --staged .

format: ## Fix code style
	uv run ruff check --fix .
	uv run ruff format .

db-migrate: ## Apply new SQL migrations to Supabase (safe to run any time)
	uv run --group db python db/migrate.py

coverage: ## Write each place's photo count in the live index to Supabase (ARGS=--dry-run to check)
	uv run --group db python -m data_pipeline.coverage $(ARGS)

self-label: ## Label and verify photos visitors gave us; accepted ones join the next bundle-release (ARGS=--dry-run)
	uv run --group api --group ml python -m ml.self_label $(ARGS)

self-label-sim: ## Measure the self-labelling loop on held-out Mumbai test photos
	uv run --group ml python -m evals.self_label_sim $(ARGS)

db-load: ## Load or refresh the catalogue in Supabase (safe to run any time; ARGS=--dry-run to check)
	uv run --group db python -m data_pipeline.load $(ARGS)

film-frames: ## Score the private real film-frame set (data/private/film_frames/) on the live bundle
	uv run --group api --group release python -m evals.film_frames $(ARGS)

licence-check: ## Fail on any photo or record without a licence a business may reuse (ARGS=--committed for CI)
	uv run python -m data_pipeline.licence_check $(ARGS)

drift: ## Is the live model getting worse on this week's photos? (last 7 days vs the 4 weeks before)
	uv run --group db python -m evals.drift

live-report: ## Live numbers from real uploads, failed queries and retraining priorities (build/live/)
	uv run --group db python -m evals.live_report $(ARGS)

review: ## Go through suggested filming spots and approve or reject them (ARGS=list to just look)
	uv run --group db python -m data_pipeline.review $(ARGS)

extract: ## Find filming spots in Wikipedia articles with Groq (needs GROQ_API_KEY; ARGS="--limit 10")
	uv run python -m data_pipeline.extract $(ARGS)

tmdb: ## Posters, cast and new releases from TMDB (needs TMDB_API_KEY, the read access token)
	uv run python -m data_pipeline.tmdb

wikidata: ## Pull filming locations, productions and cast from Wikidata
	uv run python -m data_pipeline.wikidata

landmarks: ## Pull notable public landmarks for each city
	uv run python -m data_pipeline.landmarks

moviescenemap: ## Check a Movie Scene Map download in data/raw/moviescenemap/
	uv run python -m data_pipeline.moviescenemap

places: ## Merge filming places, landmarks and Movie Scene Map into one list
	uv run python -m data_pipeline.merge

commons: ## Download reference photos (with author and licence) from Wikimedia Commons
	uv run python -m data_pipeline.commons --max-per-place 20

data: wikidata landmarks places commons ## Run every data step

splits: ## Make place-held-out train / val / test / unknown splits
	uv run python -m ml.datasets

embed: ## Embed every photo with the off-the-shelf model
	uv run --group ml python -m ml.embed --model $(MODEL)

index: ## Build the FAISS index for a model
	uv run python -m ml.index --model $(MODEL)

eval: ## Evaluate a model on the held-out test set (logs to MLflow)
	uv run --group ml python -m evals.run_eval --model $(MODEL)

baseline: splits embed index eval ## Splits -> embed -> index -> eval, in one go

train: ## Fine-tune the embedding model (laptop GPU/CPU)
	uv run --group ml python -m ml.train

pipeline: ## Run the weekly update (Wikidata, TMDB, articles, Supabase load, index check)
	uv run --group db python -m data_pipeline.weekly --catalog $(BUNDLE)/catalog.json $(ARGS)

export-onnx: ## Export the model to ONNX and check it matches PyTorch
	uv run --group ml python -m ml.export_onnx --model $(MODEL)

city: ## Build a wave-2 city's spots, Commons, street and search photos in data/processed/<city>/ (CITY=hyderabad)
	@test -n "$(CITY)" || (echo "Say which city: make city CITY=hyderabad" && exit 1)
	uv run python -m data_pipeline.landmarks --city $(CITY) --out data/processed/$(CITY)/landmarks.jsonl
	uv run python -m data_pipeline.wikidata --city $(CITY) --no-credits --out data/processed/$(CITY)/wikidata
	uv run python -m data_pipeline.mumbai --city $(CITY)
	uv run python -m data_pipeline.commons --places data/processed/$(CITY)/places.jsonl --out data/processed/$(CITY)/photos.jsonl
	uv run python -m data_pipeline.mapillary --city $(CITY)
	uv run python -m data_pipeline.mumbai_search --city $(CITY)

CITY_BUNDLE = bundles/dinov2-small-ft-people-$(CITY)-wave2
# A city re-frozen after it grows gets a new version: TESTSET=hyderabad-v1.1
TESTSET ?= $(CITY)-v1
city-gate: ## Label a wave-2 city's photos, freeze its test set, bundle it and judge it on its own gate (CITY=hyderabad)
	@test -n "$(CITY)" || (echo "Say which city: make city-gate CITY=hyderabad" && exit 1)
	SHOTSPOT_CITY=$(CITY) uv run --group ml python -m evals.mumbai_labels embed
	SHOTSPOT_CITY=$(CITY) uv run --group ml python -m evals.scene_filter
	SHOTSPOT_CITY=$(CITY) uv run --group ml python -m evals.mumbai_labels verify-commons
	test ! -f data/processed/$(CITY)/mapillary.jsonl || SHOTSPOT_CITY=$(CITY) uv run --group ml python -m evals.mumbai_labels verify-street
	test ! -f data/processed/$(CITY)/search.jsonl || SHOTSPOT_CITY=$(CITY) uv run --group ml python -m evals.mumbai_labels verify-search
	test -f evals/testset/$(TESTSET).json || SHOTSPOT_CITY=$(CITY) uv run --group ml python -m evals.mumbai_eval --freeze evals/testset/$(TESTSET).json --version $(TESTSET)
	SHOTSPOT_CITY=$(CITY) uv run --group ml python -m evals.mumbai_eval --export-index
	uv run python -m ml.city_bundle --city $(CITY) --version $(notdir $(CITY_BUNDLE))
	SHOTSPOT_CITY=$(CITY) SHOTSPOT_TESTSET=$(TESTSET) uv run --group ml python -m evals.mumbai_release --bundle $(CITY_BUNDLE) --prepare
	SHOTSPOT_CITY=$(CITY) SHOTSPOT_TESTSET=$(TESTSET) uv run --group ml python -m evals.mumbai_release --bundle $(CITY_BUNDLE) --calibration-from $(BUNDLE)

release-eval: ## Judge a Mumbai bundle on the Mumbai test set, fit its "not a known spot" threshold (BUNDLE=)
	uv run --group ml python -m evals.mumbai_release --bundle $(BUNDLE)

promote: ## Licence, full-eval and smoke gates, then register in MLflow and set api/BUNDLE_VERSION
	uv run python -m data_pipeline.licence_check --bundle $(BUNDLE)
	uv run --group ml python -m ml.registry --bundle $(BUNDLE)

smoke-check: ## Quick quality gate on 60 held-out photos (what CI runs)
	uv run --group api python -m evals.smoke check --bundle $(BUNDLE)

smoke-baseline: ## Record the smoke numbers of a bundle as the new baseline
	uv run --group api python -m evals.smoke baseline --bundle $(BUNDLE)

quantize: ## Make an int8 copy of a model, with a speed and accuracy report
	uv run --group ml python -m ml.quantize --model $(MODEL)

bundle-release: ## Pack a production bundle that indexes every photo
	uv run python -m ml.bundle --model $(MODEL) --all-photos

rerank-eval: ## Measure keypoint re-ranking (ALIKED + LightGlue) on top of a model
	uv run --group ml python -m evals.run_rerank --model $(MODEL)

bundle: ## Pack model + index + catalog into bundles/<version>/
	uv run python -m ml.bundle --model $(MODEL)

api-image: ## Build the API Docker image with the latest bundle (Render builds the same file)
	rm -rf build/bundle && mkdir -p build && cp -R $(BUNDLE) build/bundle
	docker build --build-arg BUNDLE_FROM=local -f api/Dockerfile -t shotspot-api:local .

api-run: api-image ## Run the API image like production (Render free: 0.1 CPU, 512 MB) on port 7860
	docker run --rm --cpus=0.1 --memory=512m -p 7860:7860 shotspot-api:local

weekly-secrets: ## Copy the weekly job's keys (Supabase DB URL, TMDB, Groq) from .env to GitHub (never printed)
	uv run --group release python -m api.release store-weekly-secrets

weekly-seed: ## One time: upload this computer's data and caches as the weekly job's starting point
	uv run --group release python -m api.release push-state

upload-bundle: ## Copy a tested model bundle to the private store on Hugging Face
	uv run --group release python -m api.release upload-bundle --bundle $(BUNDLE)

data-push: ## Upload data, models and indexes to the DagsHub DVC remote
	$(DVC) push

data-pull: ## Download data, models and indexes from the DagsHub DVC remote
	$(DVC) pull

deploy: ## Deploy now through GitHub Actions (normally automatic after a merge to main)
	gh workflow run deploy.yml --ref main
