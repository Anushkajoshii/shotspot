# Contributing

Thanks for helping! Here's how work happens in this repo.

## Workflow
1. Create a branch from `main`.
2. Make small commits, one logical change each, using [Conventional Commits](https://www.conventionalcommits.org/):
   `feat:` `fix:` `data:` `train:` `eval:` `test:` `docs:` `ci:` `refactor:` `chore:`
3. Open a pull request. CI runs lint, tests, the migration check and the secret scan.
4. Link the issue it closes (`Closes #4`).

## Before you push

```bash
make lint
make test
```

The pre-commit hooks run ruff, gitleaks and a few file checks automatically.

## Big decisions
If you change something important (a model, a data source, how data is stored), add a short ADR in `docs/adr/`.

## Data
Only use data with a licence that allows it, and add it to `DATA_CREDITS.md`. Never commit film stills, downloaded videos or photos with NonCommercial or NoDerivatives licences.
