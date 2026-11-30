"""Build and release the ShotSpot API on Google Cloud Run.

    stage           put Dockerfile, code, requirements and a bundle in build/space/
    upload-bundle   copy a tested model bundle to the private bundles bucket
    fetch-bundle    download the bundle named in api/BUNDLE_VERSION (what CI does)

Releasing a model:
    1. make bundle                  (after the evaluation looks good)
    2. make upload-bundle           (copies it to the private bucket)
    3. edit api/BUNDLE_VERSION, open a PR. When it merges, CI builds and deploys it.

So every deploy is a git commit: which code AND which model are live is always
recorded in the repo's history (ADR-014, ADR-015).

Settings come from the environment: GCP_PROJECT, GCP_REGION, GCP_BUNDLES_BUCKET.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGE = ROOT / "build" / "space"
CODE_DIRS = ("data_pipeline", "ml", "api")
VERSION_FILE = ROOT / "api" / "BUNDLE_VERSION"


def bundle_version() -> str:
    return VERSION_FILE.read_text().strip()


def bucket() -> str:
    name = os.environ.get("GCP_BUNDLES_BUCKET")
    if not name:
        project = os.environ.get("GCP_PROJECT")
        if not project:
            raise SystemExit("Set GCP_PROJECT (and optionally GCP_BUNDLES_BUCKET) in .env")
        name = f"{project}-shotspot-bundles"
    return name


def export_requirements(dest: Path) -> None:
    """Exact versions with hashes, from uv.lock: main dependencies + the api group."""
    subprocess.run(
        [
            "uv",
            "export",
            "--frozen",
            "--no-dev",
            "--group",
            "api",
            "--no-emit-project",
            "--format",
            "requirements-txt",
            "--no-header",
            "-o",
            str(dest),
        ],
        check=True,
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
    )


def stage(bundle: Path | None, out: Path = STAGE) -> Path:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for d in CODE_DIRS:
        shutil.copytree(
            ROOT / d, out / d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "Dockerfile")
        )
    shutil.copy2(ROOT / "api" / "Dockerfile", out / "Dockerfile")
    export_requirements(out / "requirements.txt")
    if bundle:
        shutil.copytree(bundle, out / "bundle")
    return out


def _gcloud(*args: str) -> None:
    subprocess.run(["gcloud", *args], check=True)


def upload_bundle(path: Path) -> None:
    from api.recognise import verify_bundle

    manifest = verify_bundle(path)  # never upload a damaged bundle
    dest = f"gs://{bucket()}/bundles/{manifest['version']}/"
    _gcloud("storage", "cp", "--recursive", f"{path}/*", dest)
    print(f"Uploaded {manifest['version']} to {dest}")
    print(f"To release it: set api/BUNDLE_VERSION to '{manifest['version']}' and open a PR.")


def fetch_bundle(out: Path) -> Path:
    from api.recognise import verify_bundle

    version = bundle_version()
    out.mkdir(parents=True, exist_ok=True)
    _gcloud("storage", "cp", "--recursive", f"gs://{bucket()}/bundles/{version}/*", str(out))
    manifest = verify_bundle(out)
    if manifest["version"] != version:
        raise SystemExit(f"Bundle says {manifest['version']}, BUNDLE_VERSION says {version}")
    print(f"Fetched and verified bundle {version}")
    return out


def store_secret() -> None:
    """Send the Supabase service key (and the Groq key for /ask) from .env to Secret Manager
    over stdin (never printed)."""
    from dotenv import dotenv_values

    key = dotenv_values(ROOT / ".env").get("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not key:
        raise SystemExit("SUPABASE_SERVICE_ROLE_KEY is empty in .env")
    subprocess.run(
        ["gcloud", "secrets", "versions", "add", "shotspot-supabase-service-key", "--data-file=-"],
        input=key.encode(),
        check=True,
        capture_output=True,
    )
    print("Stored a new version of the Supabase service key in Secret Manager.")
    groq = dotenv_values(ROOT / ".env").get("GROQ_API_KEY") or ""
    if groq:
        subprocess.run(
            ["gcloud", "secrets", "versions", "add", "shotspot-api-groq-key", "--data-file=-"],
            input=groq.encode(),
            check=True,
            capture_output=True,
        )
        print("Stored a new version of the Groq key for /ask in Secret Manager.")


# .env name -> Secret Manager secret the weekly job reads (infra/gcp_setup.sh
# lets ONLY the weekly identity read these, and only from the main branch).
WEEKLY_SECRETS = {
    "SUPABASE_DB_URL": "shotspot-weekly-db-url",
    "TMDB_API_KEY": "shotspot-weekly-tmdb-token",
    "GROQ_API_KEY": "shotspot-weekly-groq-key",
}


def store_weekly_secrets() -> None:
    """Send the weekly job's three keys from .env to Secret Manager over stdin (never printed)."""
    from dotenv import dotenv_values

    env = dotenv_values(ROOT / ".env")
    missing = [name for name in WEEKLY_SECRETS if not env.get(name)]
    if missing:
        raise SystemExit(f"Empty in .env: {', '.join(missing)}")
    for name, secret in WEEKLY_SECRETS.items():
        subprocess.run(
            ["gcloud", "secrets", "versions", "add", secret, "--data-file=-"],
            input=(env[name] or "").encode(),
            check=True,
            capture_output=True,
        )
        print(f"Stored a new version of {secret} (from {name}).")


def main(argv: Sequence[str] | None = None) -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stage")
    s.add_argument("--bundle", type=Path)
    u = sub.add_parser("upload-bundle")
    u.add_argument("--bundle", type=Path, required=True)
    sub.add_parser("store-secret")
    sub.add_parser("store-weekly-secrets")
    sub.add_parser("project", help="print GCP_PROJECT from .env")
    f = sub.add_parser("fetch-bundle")
    f.add_argument("--out", type=Path, default=ROOT / "build" / "bundle")
    args = parser.parse_args(argv)
    if args.cmd == "stage":
        print("Staged at", stage(args.bundle))
    elif args.cmd == "store-secret":
        store_secret()
    elif args.cmd == "store-weekly-secrets":
        store_weekly_secrets()
    elif args.cmd == "project":
        print(os.environ.get("GCP_PROJECT", ""))
    elif args.cmd == "upload-bundle":
        upload_bundle(args.bundle)
    else:
        fetch_bundle(args.out)


if __name__ == "__main__":
    main()
