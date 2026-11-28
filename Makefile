# ShotSpot shortcuts. Run `make help` to see them all.
.DEFAULT_GOAL := help
MODEL ?= dinov2-small
.PHONY: baseline help setup dev test lint format scan db-migrate wikidata landmarks places commons data splits embed index eval train pipeline deploy

help: ## Show this list
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

setup: ## Install Python deps (including ML and DVC) and git hooks
	uv sync --group ml --group mlops
	uv run pre-commit install

dev: ## Run the API and web app locally (ready in a later part)
	@echo "The API and web app arrive in Parts 3 and 4."

test: ## Run the test suite
	uv run pytest

lint: ## Check code style
	uv run ruff check .
	uv run ruff format --check .

scan: ## Scan the whole git history for secrets
	gitleaks git --config .gitleaks.toml --redact .

format: ## Fix code style
	uv run ruff check --fix .
	uv run ruff format .

db-migrate: ## Apply SQL migrations to Supabase (needs SUPABASE_DB_URL)
	@set -a; [ -f .env ] && . ./.env; set +a; \
	test -n "$$SUPABASE_DB_URL" || { echo "Set SUPABASE_DB_URL in .env first"; exit 1; }; \
	for f in db/migrations/*.sql; do echo "-> $$f"; psql "$$SUPABASE_DB_URL" -v ON_ERROR_STOP=1 -f $$f || exit 1; done

wikidata: ## Pull filming locations, productions and cast from Wikidata
	uv run python -m data_pipeline.wikidata

landmarks: ## Pull notable public landmarks for each city
	uv run python -m data_pipeline.landmarks

moviescenemap: ## Check a Movie Scene Map download in data/raw/moviescenemap/
	uv run python -m data_pipeline.moviescenemap

places: ## Merge filming places, landmarks and Movie Scene Map into one list
	uv run python -m data_pipeline.merge

commons: ## Download reference photos (with author and licence) from Wikimedia Commons
	uv run python -m data_pipeline.commons --max-per-place 12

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

train: ## Fine-tune the embedding model (ready in Part 5)
	@echo "Training arrives in Part 5."

pipeline: ## Run the weekly update pipeline (ready in Part 6)
	@echo "The weekly pipeline arrives in Part 6."

deploy: ## Deploy the model API (ready in Part 3)
	@echo "Deploy arrives in Part 3."
