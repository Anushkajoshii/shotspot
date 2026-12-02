# Security

## Reporting a problem
If you find a security issue, please don't open a public issue. Use GitHub's
**Report a vulnerability** button on the Security tab of this repo instead.

## How secrets are kept out of this repo
- **No secret is ever written in a file.** Real keys live only in GitHub Actions
  Secret Manager and Vercel environment variables. Deploys from GitHub use
  keyless federation, so no cloud key exists to leak. Locally
  they live in `.env`, which git ignores.
- **`.env.example` has names only, never values.**
- **Every commit is scanned** by gitleaks (`.gitleaks.toml`) before it is made,
  and every pull request is scanned again in CI across its whole history. The
  rules catch API keys, tokens, JWTs (Supabase keys), plain passwords and
  database URLs with passwords in them.
- **Test databases in CI use no password.** They exist only for one job and
  can't be reached from outside the runner.
- **The Supabase service-role key never reaches the browser.** The web app uses
  the anon key, and row-level security decides what it can see.

## Dependencies
- **CI audits every dependency** on every pull request: `pip-audit` for Python and `npm audit` for the web app. What the API ships must have **no** known vulnerabilities, or the build fails.
- **Dependabot** checks weekly and opens small PRs with updates.

### No accepted risks
The audit runs with **no exceptions**. If a package has a known vulnerability, the build fails until it's updated or replaced.

**DVC runs as its own tool.** DVC (the data-versioning command) is used from the command line, not imported by our code, so it isn't a project dependency. It runs through `uvx --from "dvc[s3]==3.67.1" dvc` (see `make data-push`). This keeps its packages, such as `diskcache`, which has an unpatched advisory GHSA-w8v5-vhqr-4h9v, out of the project's dependency tree, out of the API image and out of CI.

## If a secret does leak
1. Revoke or rotate it with the provider **first**. Removing it from git isn't enough.
2. Remove it from the code and rewrite the history of any branch that has it.
3. Resolve the alert in GitGuardian / GitHub, noting what was rotated.

## Personal data
- Commits use a GitHub no-reply email.
- Uploaded photos are deleted after each search. No GPS or IP is ever logged. A photo is kept only if the person ticks "Help improve ShotSpot" for it: EXIF stripped, private bucket readable only by the service key, deletable via `/forget`, removed after 180 days (ADR-020).
  See [ADR-010](docs/adr/0010-privacy-by-default.md).
