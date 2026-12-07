"""Release helpers for the Hugging Face Space and the private store (no network)."""

import tarfile
from pathlib import Path

import pytest

from api import release


def _state(root: Path) -> None:
    for rel in ("processed/feed/a.json", "processed/aliked/big.npy", "cache/http/x.json"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("1")


def test_state_round_trip_skips_experiment_files(tmp_path, monkeypatch):
    src, dst = tmp_path / "src", tmp_path / "dst"
    _state(src)
    saved = {}

    class FakeHub:
        def upload_file(self, *, path_or_fileobj, **_):
            saved["bytes"] = Path(path_or_fileobj).read_bytes()

        def super_squash_history(self, *_, **__):
            saved["squashed"] = True

    monkeypatch.setenv("SHOTSPOT_HF_STORE", "me/shotspot-store")
    monkeypatch.setattr(release, "_hub", FakeHub)
    release.push_state(src)
    assert saved["squashed"]

    archive = tmp_path / "state.tar.gz"
    archive.write_bytes(saved["bytes"])
    monkeypatch.setattr("huggingface_hub.hf_hub_download", lambda *a, **k: str(archive))
    release.pull_state(dst)
    assert (dst / "processed/feed/a.json").is_file()
    assert (dst / "cache/http/x.json").is_file()
    assert not (dst / "processed/aliked").exists()


def test_pull_state_refuses_paths_outside_data(tmp_path, monkeypatch):
    evil = tmp_path / "evil.tar.gz"
    payload = tmp_path / "p.txt"
    payload.write_text("x")
    with tarfile.open(evil, "w:gz") as tar:
        tar.add(payload, arcname="../escaped.txt")
    monkeypatch.setenv("SHOTSPOT_HF_STORE", "me/shotspot-store")
    monkeypatch.setattr("huggingface_hub.hf_hub_download", lambda *a, **k: str(evil))
    with pytest.raises(tarfile.TarError):
        release.pull_state(tmp_path / "data")
    assert not (tmp_path / "escaped.txt").exists()
