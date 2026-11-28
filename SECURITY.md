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

## If a secret does leak
1. Revoke or rotate it with the provider **first**. Removing it from git isn't enough.
2. Remove it from the code and rewrite the history of any branch that has it.
3. Resolve the alert in GitGuardian / GitHub, noting what was rotated.

## Personal data
- Commits use a GitHub no-reply email.
- Uploaded photos are deleted after each search. No image or GPS is ever logged.
  See [ADR-010](docs/adr/0010-privacy-by-default.md).
