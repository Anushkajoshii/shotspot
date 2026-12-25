import io
import json
import uuid

import httpx
import numpy as np
import pytest
from PIL import Image

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from api.main import create_app
from api.ratelimit import RateLimiter
from api.recognise import Recogniser
from api.settings import Settings
from api.upload_log import UploadLog
from ml.embedders import l2_normalise
from ml.index import Index, build_hnsw

DIM = 16
RNG = np.random.default_rng(0)
CENTRES = l2_normalise(RNG.normal(size=(3, DIM)))
# Gateway of India and Taj hotel area are ~150 m apart; Hawa Mahal is in Jaipur.
CATALOG = {
    "Q0": {
        "name": "Gateway of India",
        "city": "Mumbai",
        "country": "India",
        "lat": 18.9220,
        "lon": 72.8347,
        "precision": "spot",
        "wikidata_qid": "Q0",
        "photo": {
            "url": "https://x/a.jpg",
            "author": "Jane",
            "licence": "CC BY-SA 4.0",
            "licence_url": None,
            "source_url": "https://commons/x",
        },
        "productions": [
            {
                "title": "Film A",
                "type": "film",
                "year": 2004,
                "wikidata_qid": "Q100",
                "imdb_id": None,
            }
        ],
        "productions_total": 1,
    },
    "Q1": {
        "name": "Colaba Causeway",
        "city": "Mumbai",
        "country": "India",
        "lat": 18.9230,
        "lon": 72.8330,
        "precision": "spot",
        "wikidata_qid": "Q1",
        "photo": None,
        "productions": [],
        "productions_total": 0,
    },
    "Q2": {
        "name": "Hawa Mahal",
        "city": "Jaipur",
        "country": "India",
        "lat": 26.9239,
        "lon": 75.8267,
        "precision": "spot",
        "wikidata_qid": "Q2",
        "photo": None,
        "productions": [],
        "productions_total": 0,
    },
}


def make_recogniser(next_vector):
    vecs, ids, keys = [], [], []
    for p, c in enumerate(CENTRES):
        for i in range(3):
            vecs.append(c + 0.02 * RNG.normal(size=DIM))
            ids.append(p * 10 + i)
            keys.append(f"Q{p}")
    index = Index(build_hnsw(l2_normalise(np.array(vecs))), ids, keys, {"version": "test-v1"})
    return Recogniser(
        embed=lambda images: next_vector(),
        index=index,
        catalog=CATALOG,
        threshold=0.8,
        version="test-v1",
    )


def photo(size=(64, 48)):
    """Light at one side, dark at the other: one flat colour counts as blank."""
    return Image.linear_gradient("L").resize(size).convert("RGB")


def jpeg_bytes(size=(64, 48)):
    buf = io.BytesIO()
    photo(size).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def state():
    return {"vector": CENTRES[[0]]}


@pytest.fixture
def client(state):
    settings = Settings(
        SHOTSPOT_RATE_LIMIT_PER_MINUTE=5,
        SHOTSPOT_MAX_UPLOAD_MB=0.5,
        SHOTSPOT_ALLOWED_ORIGINS="https://shotspot.vercel.app",
        SUPABASE_URL="",
        SUPABASE_SERVICE_ROLE_KEY="",
    )
    app = create_app(
        settings, recogniser=make_recogniser(lambda: state["vector"]), upload_log=UploadLog("", "")
    )
    with TestClient(app) as c:
        yield c


def post_image(client, data=None, **form):
    return client.post(
        "/recognise",
        files={"image": ("a.jpg", data or jpeg_bytes(), "image/jpeg")},
        data={k: str(v) for k, v in form.items()},
    )


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["model_version"] == "test-v1"
    assert body["places_indexed"] == 3
    assert body["commit"] is None


def test_health_reports_the_release_numbers():
    from api.main import release_numbers

    manifest = {
        "eval": {"recall@1": 0.91, "test_photos": 276, "protocol": "p", "bad": [1]},
        "calibration": {"target_precision": 0.9, "bias": -6.5},
    }
    assert release_numbers(manifest) == {
        "recall@1": 0.91,
        "test_photos": 276,
        "protocol": "p",
        "target_precision": 0.9,
    }
    assert release_numbers({}) is None


def test_health_names_the_commit_render_built(client, monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "0123456789abcdef0123")
    assert client.get("/health").json()["commit"] == "0123456789ab"


def test_match_returns_place_productions_and_credit(client):
    r = post_image(client)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "match"
    assert body["place"]["name"] == "Gateway of India"
    assert body["place"]["photo"]["author"] == "Jane"
    assert body["productions"][0]["title"] == "Film A"
    assert uuid.UUID(body["upload_id"])
    assert body["confidence"] > 0.9


def test_unfamiliar_photo_is_not_a_known_spot(client, state):
    state["vector"] = l2_normalise(np.random.default_rng(5).normal(size=(1, DIM)))
    body = post_image(client).json()
    assert body["status"] == "not_known"
    assert body["place"] is None
    assert body["alternatives"] == []  # never hint at a location for unknown photos


def test_gps_is_used_when_a_nearby_place_matches(client, state):
    state["vector"] = CENTRES[[0]]  # looks like Gateway of India
    body = post_image(client, lat=18.9225, lon=72.8340).json()  # standing in Colaba
    assert body["status"] == "match"
    assert body["place"]["key"] == "Q0"
    assert body["used_gps"] is True


def test_gps_falls_back_to_full_search_when_nothing_nearby_matches(client, state):
    state["vector"] = CENTRES[[0]]  # looks like Gateway of India, but phone says Jaipur
    body = post_image(client, lat=26.9240, lon=75.8268).json()
    assert body["status"] == "match"
    assert body["place"]["key"] == "Q0"
    assert body["used_gps"] is False


def test_places_near_uses_the_radius():
    r = make_recogniser(lambda: None)
    assert r.places_near(18.9225, 72.8340) == {"Q0", "Q1"}
    assert r.places_near(26.9240, 75.8268) == {"Q2"}
    assert r.places_near(0.0, 0.0) == set()


def test_rejects_files_that_are_not_images(client):
    r = post_image(client, data=b"this is not an image at all")
    assert r.status_code == 400
    assert r.json() == {"error": "not_an_image"}


def test_rejects_oversized_uploads(client):
    big = jpeg_bytes() + b"\0" * 600_000
    r = post_image(client, data=big)
    assert r.status_code == 413


def test_an_oversized_upload_is_cut_off_while_it_arrives(client):
    """No length declared: the server must stop reading at the limit."""
    sent = 0

    def body():
        nonlocal sent
        yield b'--x\r\nContent-Disposition: form-data; name="image"; filename="a.jpg"\r\n\r\n'
        for _ in range(100):
            sent += 65_536
            yield b"\0" * 65_536

    r = client.post(
        "/recognise", content=body(), headers={"Content-Type": "multipart/form-data; boundary=x"}
    )
    assert (r.status_code, r.json()) == (413, {"error": "image_too_large"})


def test_a_413_can_be_read_by_the_website(client):
    r = client.post(
        "/ask",
        content=b"x" * 70_000,
        headers={"Origin": "https://shotspot.vercel.app", "Content-Type": "application/json"},
    )
    assert (r.status_code, r.json()) == (413, {"error": "body_too_large"})
    assert r.headers["access-control-allow-origin"] == "https://shotspot.vercel.app"
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("colour", [(0, 0, 0), (255, 255, 255), (120, 80, 40)])
def test_a_blank_photo_is_never_a_place(client, colour):
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), colour).save(buf, "PNG")
    body = post_image(client, data=buf.getvalue(), lat=18.922, lon=72.8347).json()
    assert (body["status"], body["place"], body["confidence"]) == ("not_known", None, 0)


def test_rejects_bad_coordinates(client):
    r = post_image(client, lat=123, lon=0)
    assert r.status_code == 422
    assert r.json()["error"] == "invalid_request"


def test_rate_limit(client):
    codes = [post_image(client).status_code for _ in range(7)]
    assert codes[:5] == [200] * 5
    assert codes[5] == 429


def test_security_headers_and_cors(client):
    r = client.get("/health", headers={"Origin": "https://shotspot.vercel.app"})
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["access-control-allow-origin"] == "https://shotspot.vercel.app"
    r2 = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r2.headers


def test_feedback_validates_id(client):
    assert client.post("/feedback", json={"upload_id": "nope", "correct": True}).status_code == 422
    ok = client.post("/feedback", json={"upload_id": str(uuid.uuid4()), "correct": True})
    assert ok.status_code == 204  # logging off locally: accepted, nothing stored


def test_rate_limiter_never_keeps_raw_ips():
    rl = RateLimiter(per_minute=2)
    rl.check("203.0.113.9", now=0)
    assert "203.0.113.9" not in str(rl._hits)
    assert rl.check("203.0.113.9", now=1)[0] is True
    assert rl.check("203.0.113.9", now=2) == (False, 59)
    assert rl.check("203.0.113.9", now=61)[0] is True


@pytest.mark.anyio
async def test_upload_log_sends_no_image_gps_or_ip():
    sent = []

    def handler(request):
        sent.append(request.read().decode())
        return httpx.Response(201)

    ul = UploadLog("https://db.example", "service-key", transport=httpx.MockTransport(handler))
    await ul.record("id-1", "v1", "Q0", 0.91, abstained=False, latency_ms=120)
    await ul.close()
    body = sent[0]
    assert '"top1_place_key": "Q0"' in body or '"top1_place_key":"Q0"' in body
    for banned in ("lat", "lon", "image", "ip"):
        assert f'"{banned}"' not in body


def test_client_address_ignores_spoofed_forwarded_for():
    from api.main import client_address

    # Client sent a fake header; the trusted front end appended the real address.
    assert client_address("1.2.3.4, 203.0.113.7", "10.0.0.1", 1) == "203.0.113.7"
    assert client_address("203.0.113.7", "10.0.0.1", 1) == "203.0.113.7"
    assert client_address(None, "10.0.0.1", 1) == "10.0.0.1"
    assert client_address("1.2.3.4", "198.51.100.2", 0) == "198.51.100.2"  # no proxy


def test_spoofing_forwarded_for_does_not_dodge_the_rate_limit(client):
    codes = [
        client.post(
            "/recognise",
            files={"image": ("a.jpg", jpeg_bytes(), "image/jpeg")},
            headers={"X-Forwarded-For": f"9.9.9.{i}, 203.0.113.7"},
        ).status_code
        for i in range(7)
    ]
    assert codes[5] == 429


def test_rate_limit_keys_on_the_edges_client_header(state):
    """Behind Cloudflare (Render): its header names the visitor, and a rotating
    edge address at the end of X-Forwarded-For must not split the count."""
    settings = Settings(
        SHOTSPOT_RATE_LIMIT_PER_MINUTE=5,
        SHOTSPOT_CLIENT_IP_HEADER="cf-connecting-ip",
        SUPABASE_URL="",
        SUPABASE_SERVICE_ROLE_KEY="",
    )
    app = create_app(
        settings, recogniser=make_recogniser(lambda: state["vector"]), upload_log=UploadLog("", "")
    )

    def forget(i, visitor):
        return c.post(
            "/forget",
            json={"upload_id": "00000000-0000-4000-8000-000000000000"},
            headers={"CF-Connecting-IP": visitor, "X-Forwarded-For": f"9.9.9.{i}, 172.68.0.{i}"},
        ).status_code

    with TestClient(app) as c:
        codes = [forget(i, "203.0.113.7") for i in range(6)]
        assert codes[:5] == [204] * 5 and codes[5] == 429
        assert forget(9, "198.51.100.2") == 204  # another visitor has their own count


def test_supabase_key_headers_match_key_type():
    from api.upload_log import auth_headers

    assert auth_headers("sb_secret_abc") == {"apikey": "sb_secret_abc"}
    legacy = "eyJhbGciOi.payload.sig"
    assert auth_headers(legacy) == {"apikey": legacy, "Authorization": f"Bearer {legacy}"}


def test_calibrated_confidence_is_a_probability_and_drives_the_answer():
    from ml.calibrate import Calibrator

    # Margin-heavy calibrator: a clear winner gets a high probability.
    cal = Calibrator(
        weights=[0.0, 5.0, 0.0],
        bias=0.0,
        mean=[0.0, 0.0, 0.0],
        std=[1.0, 1.0, 1.0],
        threshold=0.6,
        target_precision=0.8,
    )
    r = make_recogniser(lambda: CENTRES[[0]])
    r.calibrator, r.threshold = cal, cal.threshold
    out = r.recognise(photo((8, 8)))
    assert out.status == "match" and 0.6 <= out.score <= 1.0
    # A photo halfway between two places has no margin: probability ~0.5 -> not known.
    r.embed = lambda images: l2_normalise(CENTRES[[0]] + CENTRES[[1]])
    out = r.recognise(photo((8, 8)))
    assert out.status == "not_known" and out.score < 0.6


def test_alternatives_report_similarity_not_confidence(client):
    body = post_image(client).json()
    for alt in body["alternatives"]:
        assert "similarity" in alt and "confidence" not in alt


def test_calibrated_confidence_never_claims_certainty():
    from api.recognise import MAX_CONFIDENCE
    from ml.calibrate import Calibrator

    cal = Calibrator(
        weights=[0.0, 50.0, 0.0],
        bias=10.0,
        mean=[0.0] * 3,
        std=[1.0] * 3,
        threshold=0.5,
        target_precision=0.8,
    )
    r = make_recogniser(lambda: CENTRES[[0]])
    r.calibrator, r.threshold = cal, cal.threshold
    assert r.recognise(photo((8, 8))).score == MAX_CONFIDENCE


def test_cors_allows_only_your_own_preview_sites():
    settings = Settings(
        SHOTSPOT_ALLOWED_ORIGINS="https://shotspot.vercel.app",
        SHOTSPOT_ALLOWED_ORIGIN_REGEX=r"^https://shotspot-[a-z0-9-]+-myteam\.vercel\.app$",
        SUPABASE_URL="",
        SUPABASE_SERVICE_ROLE_KEY="",
    )
    app = create_app(
        settings, recogniser=make_recogniser(lambda: CENTRES[[0]]), upload_log=UploadLog("", "")
    )
    with TestClient(app) as c:

        def allowed(origin):
            r = c.get("/health", headers={"Origin": origin})
            return r.headers.get("access-control-allow-origin") == origin

        assert allowed("https://shotspot.vercel.app")
        assert allowed("https://shotspot-abc123-myteam.vercel.app")  # a preview
        assert not allowed("https://shotspot-abc123-otherteam.vercel.app")  # someone else's
        assert not allowed("https://evil.example/https://shotspot-x-myteam.vercel.app")
        assert not allowed("https://shotspot-x-myteam.vercel.app.evil.com")


def _collage(frames=5, w=300, fh=150):
    """Frames stacked with hard cuts between them, like a shared film collage."""
    img = Image.new("RGB", (w, frames * fh))
    for i in range(frames):
        img.paste((40 + 50 * (i % 2) * 3, 60, 200 - 30 * i), (0, i * fh, w, (i + 1) * fh))
    return img


def test_a_film_collage_is_searched_frame_by_frame():
    # Whole collage and the faces look like nothing; one frame is the Hawa Mahal.
    noise = l2_normalise(np.random.default_rng(7).normal(size=(5, DIM)))
    seen = []

    def embed(images):
        seen.append(len(images))
        return np.vstack([noise[:1], noise[1:3], CENTRES[[1]], noise[3:5]])

    r = make_recogniser(lambda: None)
    r.embed = embed
    out = r.recognise(_collage())
    assert seen == [6]  # the whole picture plus its five frames
    assert out.status == "match" and out.place_key == "Q1"


def test_an_ordinary_photo_is_searched_once():
    seen = []

    def embed(images):
        seen.append(len(images))
        return CENTRES[[0]]

    r = make_recogniser(lambda: None)
    r.embed = embed
    assert r.recognise(photo((640, 480))).place_key == "Q0"
    assert seen == [1]


def test_alternatives_stay_close_and_prefer_the_same_country():
    from api.recognise import ALT_FAR_GAP, ALT_MAX_GAP
    from ml.index import PlaceHit

    catalog = {
        **CATALOG,
        "Q9": {**CATALOG["Q2"], "name": "Cabrillo Beach", "city": "Los Angeles", "country": "USA"},
    }
    r = make_recogniser(lambda: CENTRES[[0]])
    r.catalog = catalog

    def hit(key, score):
        return PlaceHit(place_key=key, score=score, photo_id=0)

    top = 0.80
    hits = [
        hit("Q0", top),
        hit("Q9", top - ALT_FAR_GAP - 0.01),  # another continent, not a near tie: dropped
        hit("Q2", top - 0.05),  # same country, another city
        hit("Q1", top - 0.06),  # same city: listed first
        hit("Q8", top - ALT_MAX_GAP - 0.01),  # too far below the top: dropped
    ]
    assert [h.place_key for h in r.alternatives(hits)] == ["Q1", "Q2"]
    # A near tie abroad is still a fair second guess.
    hits[1] = hit("Q9", top - ALT_FAR_GAP + 0.01)
    assert [h.place_key for h in r.alternatives(hits)] == ["Q1", "Q2", "Q9"]


def test_a_spot_next_door_that_scored_nearly_as_high_is_in_view():
    from api.recognise import IN_VIEW_GAP
    from ml.index import PlaceHit

    r = make_recogniser(lambda: CENTRES[[0]])
    top = PlaceHit(place_key="Q0", score=0.80, photo_id=0)  # Gateway of India
    near = PlaceHit(place_key="Q1", score=0.80 - IN_VIEW_GAP + 0.01, photo_id=0)  # 200 m away
    assert r.in_view(top, near)
    assert not r.in_view(top, PlaceHit("Q1", 0.80 - IN_VIEW_GAP - 0.01, 0))  # not close in score
    assert not r.in_view(top, PlaceHit("Q2", 0.79, 0))  # Jaipur: not next door
    # In view comes first, before a higher-scoring second guess.
    far = PlaceHit(place_key="Q2", score=0.79, photo_id=0)
    r.catalog = {**r.catalog, "Q2": {**r.catalog["Q2"], "country": "India"}}
    assert [h.place_key for h in r.alternatives([top, far, near])] == ["Q1", "Q2"]


def test_warm_up_runs_one_search_without_logging_anything():
    calls = []

    def embed():
        calls.append(1)
        return CENTRES[[0]]

    r = make_recogniser(embed)
    r.warm_up()
    assert calls == [1]


def test_covers_replace_only_the_photo_of_spots_we_have():
    from api.recognise import COVERS, with_covers
    from data_pipeline.commons import licence_allowed

    covers = json.loads(COVERS.read_text())
    key = next(iter(covers))
    out = with_covers({key: {"name": "X", "photo": None}, "Q0": {"name": "Y", "photo": None}})
    assert out == {
        key: {"name": "X", "photo": covers[key]["photo"]},
        "Q0": {"name": "Y", "photo": None},
    }
    for c in covers.values():
        assert c["photo"]["url"].startswith(
            ("https://upload.wikimedia.org/", "https://thumb.wikimedia.org/")
        )
        assert licence_allowed(c["photo"]["licence"])
