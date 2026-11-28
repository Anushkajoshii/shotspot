"""Build and deploy the API to a Hugging Face Space.

    stage          put Dockerfile, code, requirements and a bundle in build/space/
    deploy-code    upload only the code (what CI does on every merge to main)
    release-model  upload a model bundle (a deliberate step, after evaluation)

The Space token is read from the HF_TOKEN environment variable (never from
a file in the repo). The Space name comes from HF_SPACE, e.g. you/shotspot-api.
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
CODE_FILES = {"api/Dockerfile": "Dockerfile", "api/SPACE_README.md": "README.md"}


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
            ROOT / d,
            out / d,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "Dockerfile", "SPACE_README.md"),
        )
    for src, dst in CODE_FILES.items():
        shutil.copy2(ROOT / src, out / dst)
    export_requirements(out / "requirements.txt")
    if bundle:
        shutil.copytree(bundle, out / "bundle")
    return out


def _api():
    from huggingface_hub import HfApi

    token = os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("Set HF_TOKEN (a Hugging Face write token) in .env or the environment.")
    space = os.environ.get("HF_SPACE")
    if not space:
        raise SystemExit("Set HF_SPACE, for example: yourname/shotspot-api")
    return HfApi(token=token), space


def deploy_code() -> None:
    api, space = _api()
    api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True)
    folder = stage(bundle=None)
    api.upload_folder(
        repo_id=space,
        repo_type="space",
        folder_path=str(folder),
        commit_message="Deploy API code",
        delete_patterns=[f"{d}/**" for d in CODE_DIRS],  # remove files deleted from the repo
    )
    print(f"Code deployed to https://huggingface.co/spaces/{space}")


def release_model(bundle: Path) -> None:
    api, space = _api()
    api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True)
    api.upload_folder(
        repo_id=space,
        repo_type="space",
        folder_path=str(bundle),
        path_in_repo="bundle",
        commit_message=f"Release model bundle {bundle.name}",
        delete_patterns=["bundle/**"],
    )
    print(f"Model bundle {bundle.name} released to https://huggingface.co/spaces/{space}")


def configure(origins: str) -> None:
    """Set the Space's settings and secrets from the environment (values never printed)."""
    api, space = _api()
    api.add_space_variable(space, "SHOTSPOT_ALLOWED_ORIGINS", origins)
    for name in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"):
        if os.environ.get(name):
            api.add_space_secret(space, name, os.environ[name])
            print(f"Set secret {name}")


def main(argv: Sequence[str] | None = None) -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stage")
    s.add_argument("--bundle", type=Path)
    sub.add_parser("deploy-code")
    r = sub.add_parser("release-model")
    r.add_argument("--bundle", type=Path, required=True)
    c = sub.add_parser("configure")
    c.add_argument("--origins", required=True)
    args = parser.parse_args(argv)
    if args.cmd == "stage":
        print("Staged at", stage(args.bundle))
    elif args.cmd == "deploy-code":
        deploy_code()
    elif args.cmd == "release-model":
        release_model(args.bundle)
    else:
        configure(args.origins)


if __name__ == "__main__":
    main()
