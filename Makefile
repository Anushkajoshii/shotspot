# ShotSpot shortcuts. Run `make help` to see them all.
.DEFAULT_GOAL := help
.PHONY: help setup dev test lint format db-migrate wikidata moviescenemap commons data eval train index pipeline deploy

help: ## Show this list
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

setup: ## Install Python deps and git hooks
	uv sync
	uv run pre-commit install

dev: ## Run the API and web app locally (ready in a later part)
	@echo "The API and web app arrive in Parts 3 and 4."

test: ## Run the test suite
	uv run pytest

lint: ## Check code style
	uv run ruff check .
	uv run ruff format --check .

format: ## Fix code style
	uv run ruff check --fix .
	uv run ruff format .

db-migrate: ## Apply SQL migrations to Supabase (needs SUPABASE_DB_URL)
	@set -a; [ -f .env ] && . ./.env; set +a; \
	test -n "$$SUPABASE_DB_URL" || { echo "Set SUPABASE_DB_URL in .env first"; exit 1; }; \
	for f in db/migrations/*.sql; do echo "-> $$f"; psql "$$SUPABASE_DB_URL" -v ON_ERROR_STOP=1 -f $$f || exit 1; done

wikidata: ## Pull filming locations, productions and cast from Wikidata
	uv run python -m data_pipeline.wikidata

moviescenemap: ## Import a Movie Scene Map CC0 download from data/raw/moviescenemap/
	uv run python -m data_pipeline.moviescenemap

commons: ## Download reference photos (with author and licence) from Wikimedia Commons
	uv run python -m data_pipeline.commons

data: wikidata moviescenemap commons ## Run every data step

eval: ## Run the evaluation (ready in Part 2)
	@echo "Evaluation arrives in Part 2."

train: ## Fine-tune the embedding model (ready in Part 5)
	@echo "Training arrives in Part 5."

index: ## Build the FAISS index (ready in Part 2)
	@echo "Index building arrives in Part 2."

pipeline: ## Run the weekly update pipeline (ready in Part 6)
	@echo "The weekly pipeline arrives in Part 6."

deploy: ## Deploy the model API (ready in Part 3)
	@echo "Deploy arrives in Part 3."
