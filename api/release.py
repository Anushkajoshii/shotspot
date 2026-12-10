"""Model bundles and the weekly job's files, kept in a private store on Hugging Face.

    upload-bundle       copy a tested model bundle to the private store
    fetch-bundle        download the bundle named in api/BUNDLE_VERSION
    upload-smoke        copy the smoke photos (build/smoke) to the private store
    fetch-smoke         download the held-out smoke photos (CI quality gate)
    fetch-catalog       the live bundle's catalogue (the weekly job's index check)
    pull-state / push-state   the weekly job's working files
    store-weekly-secrets      copy the weekly job's keys from .env to GitHub (never printed)

Releasing a model:
    1. make bundle                  (after the evaluation looks good)
    2. make upload-bundle           (copies it to the private store)
    3. edit api/BUNDLE_VERSION, open a PR. When it merges and CI passes, Render
       rebuilds the API image with that bundle (api/Dockerfile) and deploys it.

So every deploy is a git commit: which code AND which model are live is always
recorded in the repo's history (ADR-014, ADR-015).

The store is a PRIVATE Hugging Face dataset repo, named by SHOTSPOT_HF_STORE
(default <you>/shotspot-store). The token comes from HF_TOKEN or `hf auth login`.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "api" / "BUNDLE_VERSION"


def bundle_version() -> str:
    return VERSION_FILE.read_text().strip()


# The weekly job's model-experiment files (keypoints, film-look frames) aren't needed.
STATE_SKIP = ("aliked", "film_look", "views_eval")


def _hub():
    from huggingface_hub import HfApi

    return HfApi(token=os.environ.get("HF_TOKEN") or None)


def _repo(env: str, name: str) -> str:
    repo = os.environ.get(env)
    if repo:
        return repo
    return f"{_hub().whoami()['name']}/{name}"


def store() -> str:
    return _repo("SHOTSPOT_HF_STORE", "shotspot-store")


def _download(prefix: str, out: Path) -> Path:
    """Copy <prefix>/* from the private store into out/ (flat, like `cp -r prefix/* out`)."""
    import tempfile

    from huggingface_hub import snapshot_download

    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        snapshot_download(
            store(),
            repo_type="dataset",
            allow_patterns=[f"{prefix}/*"],
            local_dir=tmp,
            token=os.environ.get("HF_TOKEN") or None,
        )
        src = Path(tmp) / prefix
        if not src.is_dir():
            raise SystemExit(f"Nothing at {prefix}/ in the store {store()}")
        shutil.copytree(src, out, dirs_exist_ok=True)
    return out


def upload_bundle(path: Path) -> None:
    from api.recognise import verify_bundle

    manifest = verify_bundle(path)  # never upload a damaged bundle
    api = _hub()
    api.create_repo(store(), repo_type="dataset", private=True, exist_ok=True)
    api.upload_folder(
        repo_id=store(),
        repo_type="dataset",
        folder_path=path,
        path_in_repo=f"bundles/{manifest['version']}",
        commit_message=f"Bundle {manifest['version']}",
    )
    print(f"Uploaded {manifest['version']} to the private store {store()}")
    print(f"To release it: set api/BUNDLE_VERSION to '{manifest['version']}' and open a PR.")


def fetch_bundle(out: Path) -> Path:
    from api.recognise import verify_bundle

    version = bundle_version()
    _download(f"bundles/{version}", out)
    manifest = verify_bundle(out)
    if manifest["version"] != version:
        raise SystemExit(f"Bundle says {manifest['version']}, BUNDLE_VERSION says {version}")
    print(f"Fetched and verified bundle {version}")
    return out


# v3: 60 Mumbai test photos (ADR-024); v2 was 60 photos across nine cities.
SMOKE = "smoke/v3"


def upload_smoke(path: Path) -> None:
    api = _hub()
    api.upload_folder(
        repo_id=store(),
        repo_type="dataset",
        folder_path=path,
        path_in_repo=SMOKE,
        allow_patterns=["*.jpg"],
        commit_message=f"Smoke photos {SMOKE}",
    )
    print(f"Uploaded {sum(1 for _ in path.glob('*.jpg'))} smoke photos to {SMOKE}")


def fetch_smoke(out: Path) -> Path:
    _download(SMOKE, out)
    print(f"Fetched {sum(1 for _ in out.iterdir())} smoke photos")
    return out


def fetch_catalog(out: Path) -> Path:
    from huggingface_hub import hf_hub_download

    out.parent.mkdir(parents=True, exist_ok=True)
    got = hf_hub_download(
        store(),
        f"bundles/{bundle_version()}/catalog.json",
        repo_type="dataset",
        token=os.environ.get("HF_TOKEN") or None,
    )
    shutil.copy2(got, out)
    return out


def _skip_state(tarinfo):
    parts = Path(tarinfo.name).parts
    if len(parts) > 1 and parts[0] == "processed" and parts[1] in STATE_SKIP:
        return None
    return tarinfo


def push_state(data: Path = ROOT / "data") -> None:
    """Pack data/processed and data/cache into one archive and replace the store's copy.
    History is squashed afterwards, so old weeks don't pile up in storage."""
    import tarfile
    import tempfile

    api = _hub()
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "state.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            for part in ("processed", "cache"):
                if (data / part).is_dir():
                    tar.add(data / part, arcname=part, filter=_skip_state)
        api.upload_file(
            path_or_fileobj=str(archive),
            path_in_repo="state/state.tar.gz",
            repo_id=store(),
            repo_type="dataset",
            commit_message="Weekly working files",
        )
    api.super_squash_history(store(), repo_type="dataset")
    print("Saved the weekly working files to the store.")


def pull_state(data: Path = ROOT / "data") -> None:
    import tarfile

    from huggingface_hub import hf_hub_download

    got = hf_hub_download(
        store(),
        "state/state.tar.gz",
        repo_type="dataset",
        token=os.environ.get("HF_TOKEN") or None,
    )
    data.mkdir(parents=True, exist_ok=True)
    with tarfile.open(got) as tar:
        tar.extractall(data, filter="data")  # "data" refuses links and paths outside data/
    print("Restored the weekly working files.")


# .env names the weekly job needs, stored as secrets of the GitHub "weekly"
# environment (only the main branch may use it).
WEEKLY_SECRETS = ("SUPABASE_DB_URL", "TMDB_API_KEY", "GROQ_API_KEY")


def store_weekly_secrets() -> None:
    """Send the weekly job's keys from .env to GitHub over stdin (never printed)."""
    from dotenv import dotenv_values

    env = dotenv_values(ROOT / ".env")
    missing = [name for name in WEEKLY_SECRETS if not env.get(name)]
    if missing:
        raise SystemExit(f"Empty in .env: {', '.join(missing)}")
    for name in WEEKLY_SECRETS:
        subprocess.run(
            ["gh", "secret", "set", name, "--env", "weekly"],
            input=(env[name] or "").encode(),
            check=True,
            capture_output=True,
        )
        print(f"Stored {name} for the weekly job.")


def main(argv: Sequence[str] | None = None) -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("upload-bundle")
    u.add_argument("--bundle", type=Path, required=True)
    us = sub.add_parser("upload-smoke")
    us.add_argument("--images", type=Path, default=ROOT / "build" / "smoke")
    sub.add_parser("store-weekly-secrets")
    sub.add_parser("push-state")
    sub.add_parser("pull-state")
    for name, default in (
        ("fetch-bundle", ROOT / "build" / "bundle"),
        ("fetch-smoke", ROOT / "build" / "smoke"),
        ("fetch-catalog", ROOT / "build" / "catalog.json"),
    ):
        f = sub.add_parser(name)
        f.add_argument("--out", type=Path, default=default)
    args = parser.parse_args(argv)
    commands = {
        "upload-bundle": lambda: upload_bundle(args.bundle),
        "upload-smoke": lambda: upload_smoke(args.images),
        "store-weekly-secrets": store_weekly_secrets,
        "push-state": push_state,
        "pull-state": pull_state,
        "fetch-bundle": lambda: fetch_bundle(args.out),
        "fetch-smoke": lambda: fetch_smoke(args.out),
        "fetch-catalog": lambda: fetch_catalog(args.out),
    }
    commands[args.cmd]()


if __name__ == "__main__":
    main()
