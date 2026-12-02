"""Photos people choose to give us: opt-in, no metadata, private, deletable."""

import io
import json
from datetime import UTC, datetime

import httpx
import pytest
from PIL import Image

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from api.kept import BUCKET, KeptPhotos, clean_jpeg
from api.main import create_app
from api.settings import Settings
from api.upload_log import UploadLog
from tests.test_api import CENTRES, make_recogniser


def photo_with_gps() -> bytes:
    img = Image.new("RGB", (3000, 2000), (10, 120, 200))
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"  # camera make
    exif[0x8825] = {2: (18.0, 56.0, 0.0), 4: (72.0, 49.0, 0.0)}  # GPS block
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def test_kept_photo_has_no_exif_or_gps_and_is_small():
    with Image.open(io.BytesIO(photo_with_gps())) as original:
        assert original.getexif()  # the upload carries metadata...
        out = clean_jpeg(original)
    with Image.open(io.BytesIO(out)) as kept:
        assert not kept.getexif() and "exif" not in kept.info  # ...the kept copy doesn't
        assert max(kept.size) == 1280


class FakeStorage:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.calls: list[tuple[str, str]] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append((req.method, req.url.path))
        assert req.headers["apikey"] == "sb_secret_x"
        prefix = f"/storage/v1/object/{BUCKET}"
        if req.method == "POST" and req.url.path.startswith(prefix + "/"):
            self.objects[req.url.path.removeprefix(prefix + "/")] = req.content
            return httpx.Response(200, json={"Key": "ok"})
        if req.method == "DELETE" and req.url.path == prefix:
            for name in json.loads(req.content)["prefixes"]:
                self.objects.pop(name, None)
            return httpx.Response(200, json=[])
        if req.method == "POST" and req.url.path == f"/storage/v1/object/list/{BUCKET}":
            return httpx.Response(200, json=[
                {"name": "old.jpg", "created_at": "2026-01-01T00:00:00Z"},
                {"name": "new.jpg", "created_at": "2026-11-30T00:00:00Z"},
            ])  # fmt: skip
        return httpx.Response(404)


class FakeLog(UploadLog):
    def __init__(self):
        super().__init__("", "")
        self.rows: dict[str, dict] = {}

    async def record(self, upload_id, *args, kept=False, **kw):
        self.rows[upload_id] = {"kept": kept}

    async def hint(self, upload_id, place):
        self.rows[upload_id]["hint"] = place

    async def unkeep(self, upload_id):
        if upload_id in self.rows:
            self.rows[upload_id]["kept"] = False


@pytest.fixture
def setup():
    storage = FakeStorage()
    kept = KeptPhotos("https://db.example", "sb_secret_x", transport=httpx.MockTransport(storage))
    ul = FakeLog()
    settings = Settings(
        SUPABASE_URL="", SUPABASE_SERVICE_ROLE_KEY="", SHOTSPOT_RATE_LIMIT_PER_MINUTE=50
    )
    app = create_app(
        settings, recogniser=make_recogniser(lambda: CENTRES[[0]]), upload_log=ul, kept=kept
    )
    with TestClient(app) as c:
        yield c, storage, ul


def post(c, **form):
    return c.post("/recognise", files={"image": ("a.jpg", photo_with_gps(), "image/jpeg")},
                  data={k: str(v).lower() for k, v in form.items()})  # fmt: skip


def test_nothing_is_kept_without_the_tick(setup):
    c, storage, ul = setup
    body = post(c).json()
    assert body["kept"] is False and storage.objects == {}
    assert ul.rows[body["upload_id"]] == {"kept": False}


def test_a_ticked_photo_is_kept_clean_and_can_be_forgotten(setup):
    c, storage, ul = setup
    body = post(c, keep=True).json()
    uid = body["upload_id"]
    assert body["kept"] is True and ul.rows[uid] == {"kept": True}
    with Image.open(io.BytesIO(storage.objects[f"{uid}.jpg"])) as kept:
        assert not kept.getexif()

    assert c.post("/forget", json={"upload_id": uid}).status_code == 204
    assert storage.objects == {} and ul.rows[uid] == {"kept": False}
    # Unknown ids get the same answer, so nobody can probe which exist.
    assert (
        c.post("/forget", json={"upload_id": "0" * 8 + "-0000-4000-8000-" + "0" * 12}).status_code
        == 204
    )
    assert (
        c.post("/forget", json={"upload_id": "../other"}).status_code == 422
    )  # not a uuid: refused


@pytest.mark.anyio
async def test_old_photos_are_deleted_after_the_retention_period():
    storage = FakeStorage()
    storage.objects = {"old.jpg": b"x", "new.jpg": b"y"}
    kept = KeptPhotos("https://db.example", "sb_secret_x", transport=httpx.MockTransport(storage))
    assert await kept.prune(now=datetime(2026, 12, 2, tzinfo=UTC)) == 1
    assert list(storage.objects) == ["new.jpg"]
    await kept.close()


def test_off_without_a_storage_key():
    assert KeptPhotos("", "").enabled is False


def test_a_hint_is_cleaned_and_bounded(setup):
    c, _, ul = setup
    uid = post(c, keep=True).json()["upload_id"]
    assert (
        c.post(
            "/hint", json={"upload_id": uid, "place": "  Marine\x00 Drive,\n Mumbai "}
        ).status_code
        == 204
    )
    assert ul.rows[uid]["hint"] == "Marine Drive, Mumbai"
    assert c.post("/hint", json={"upload_id": uid, "place": "x" * 121}).status_code == 422
