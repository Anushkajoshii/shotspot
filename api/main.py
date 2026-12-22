"""ShotSpot model API.

    POST /recognise   photo (+ optional lat/lon) -> spot, productions, or "not a known spot"
    POST /ask         a question about filming locations, answered only from the database
    POST /submit      suggest a filming spot (waits for review)
    POST /feedback    thumbs up / down on a result
    POST /forget      delete a photo the person chose to give us (api/kept.py)
    POST /hint        the person says where a photo they gave us really is
    GET  /health      model and index versions, places indexed

Run locally:  uv run --group api uvicorn api.main:app --reload --port 7860
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.ask import Asker, AskIn, AskOut, AskUnavailableError
from api.body_limit import BodyLimit
from api.frame_links import FrameFilmIn, FrameLinkStore, RecentAnswers
from api.kept import KEEP_TERMS, KeptPhotos, clean_jpeg
from api.ratelimit import RateLimiter
from api.recognise import Recogniser
from api.settings import Settings, get_settings
from api.submissions import (
    SubmissionIn,
    SubmissionOut,
    SubmissionStore,
    SubmissionsUnavailableError,
)
from api.turnstile import HEADER as TURNSTILE_HEADER
from api.turnstile import Turnstile
from api.upload_log import UploadLog
from ml.preprocess import BadImageError, open_image

log = logging.getLogger("shotspot.api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Resource-Policy": "same-site",
    "Cache-Control": "no-store",
}


# ---- Response shapes ---------------------------------------------------------


class Credit(BaseModel):
    url: str
    author: str
    licence: str
    licence_url: str | None = None
    source_url: str


class ProductionOut(BaseModel):
    title: str
    type: str
    year: int | None = None
    wikidata_qid: str | None = None
    imdb_id: str | None = None


class PlaceOut(BaseModel):
    key: str
    name: str
    city: str
    country: str
    lat: float
    lon: float
    precision: str
    wikidata_qid: str | None = None
    photo: Credit | None = None


class Alternative(BaseModel):
    place: PlaceOut
    similarity: float = Field(description="Cosine similarity of this place's best photo")
    in_view: bool = Field(
        default=False,
        description="Next to the answer and nearly as similar: likely in the photo too",
    )


class RecogniseOut(BaseModel):
    status: Literal["match", "not_known"]
    upload_id: str
    model_version: str
    place: PlaceOut | None = None
    confidence: float = Field(
        description="Probability the answer is right (calibrated on val), 0 to 1"
    )
    alternatives: list[Alternative] = []
    productions: list[ProductionOut] = []
    productions_total: int = 0
    used_gps: bool = False
    latency_ms: int
    kept: bool = Field(default=False, description="The person gave us this photo for training")


class FeedbackIn(BaseModel):
    upload_id: uuid.UUID
    correct: bool


class ForgetIn(BaseModel):
    upload_id: uuid.UUID


class HintIn(BaseModel):
    upload_id: uuid.UUID
    place: str = Field(min_length=2, max_length=120, description="Where the photo really is")


class HealthOut(BaseModel):
    status: str
    model_version: str
    index_version: str
    places_indexed: int
    photos_indexed: int
    places_in_catalog: int
    # The git commit this server was built from (Render sets RENDER_GIT_COMMIT),
    # so a deploy can check the NEW version is the one answering.
    commit: str | None = None
    # The release's test-set numbers, from its manifest (evals/mumbai_release.py),
    # shown on the website's model card.
    evaluation: dict[str, float | int | str] | None = None


def release_numbers(manifest: dict) -> dict[str, float | int | str] | None:
    """The manifest's eval block plus the precision it was calibrated for."""
    ev = manifest.get("eval")
    if not isinstance(ev, dict):
        return None
    out = {k: v for k, v in ev.items() if isinstance(v, (int, float, str))}
    target = (manifest.get("calibration") or {}).get("target_precision")
    if isinstance(target, (int, float)):
        out["target_precision"] = target
    return out


def client_address(forwarded_for: str | None, peer: str | None, proxy_hops: int) -> str:
    """The address to rate-limit on.

    Trusted proxies append to X-Forwarded-For, so with N proxies the client is
    the N-th entry from the right. Anything further left came from the client
    and is ignored, so it can't be used to dodge the rate limit.
    """
    if proxy_hops and forwarded_for:
        hops = [h.strip() for h in forwarded_for.split(",") if h.strip()]
        if len(hops) >= proxy_hops:
            return hops[-proxy_hops]
    return peer or "unknown"


# ---- App ------------------------------------------------------------------------


def create_app(
    settings: Settings | None = None,
    recogniser: Recogniser | None = None,
    upload_log: UploadLog | None = None,
    asker: Asker | None = None,
    submissions: SubmissionStore | None = None,
    kept: KeptPhotos | None = None,
    frame_links: FrameLinkStore | None = None,
    turnstile: Turnstile | None = None,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if recogniser is None:
            recogniser_ = Recogniser.from_bundle(
                settings.bundle_dir, settings.gps_radius_m, threads=settings.model_threads
            )
            # Before taking traffic: a start (and so a keep-warm ping that
            # starts a server) ends with the model ready to answer at full speed.
            await asyncio.to_thread(recogniser_.warm_up)
            app.state.recogniser = recogniser_
        else:
            app.state.recogniser = recogniser
        app.state.upload_log = upload_log or UploadLog(
            settings.supabase_url, settings.supabase_service_role_key
        )
        app.state.kept = kept or KeptPhotos(
            settings.supabase_url, settings.supabase_service_role_key
        )
        # Old kept photos go on every start (the Space restarts after it sleeps), in the background.
        app.state.prune_task = asyncio.create_task(app.state.kept.prune())
        app.state.limiter = RateLimiter(settings.rate_limit_per_minute)
        app.state.ask_limiter = RateLimiter(settings.ask_per_minute)
        # 3 suggestions every 10 minutes per visitor.
        app.state.submit_limiter = RateLimiter(3, window_s=600)
        app.state.submissions = submissions or SubmissionStore(
            settings.supabase_url, settings.supabase_service_role_key
        )
        app.state.recent_answers = RecentAnswers()
        app.state.turnstile = turnstile or Turnstile(settings.turnstile_secret_key)
        app.state.frame_links = frame_links or FrameLinkStore(
            settings.supabase_url, settings.supabase_service_role_key
        )
        app.state.asker = asker or Asker(
            settings.groq_api_key,
            settings.supabase_url,
            settings.supabase_anon_key,
            daily_cap=settings.ask_daily_cap,
        )
        log.info(
            "Ready: model %s, %d places indexed, upload log %s",
            app.state.recogniser.version,
            app.state.recogniser.index.n_places,
            "on" if app.state.upload_log.enabled else "off",
        )
        yield
        app.state.prune_task.cancel()
        await app.state.kept.close()
        await app.state.upload_log.close()
        await app.state.asker.close()
        await app.state.submissions.close()
        await app.state.frame_links.close()
        await app.state.turnstile.close()

    app = FastAPI(
        title="ShotSpot API",
        version="0.3.0",
        summary="Find the real-world filming spot in a photo or film frame.",
        lifespan=lifespan,
    )
    # Added first, so it runs inside CORS and the header step: a 413 is readable
    # by the website and carries the same headers as every other answer.
    app.add_middleware(BodyLimit, max_upload_bytes=settings.max_upload_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_origin_regex=settings.allowed_origin_regex or None,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", TURNSTILE_HEADER],
        max_age=600,
    )

    @app.middleware("http")
    async def headers_and_request_id(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        start = time.perf_counter()
        response = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        response.headers["X-Request-ID"] = request_id
        log.info(
            "%s %s %s %.0fms id=%s",
            request.method,
            request.url.path,
            response.status_code,
            1000 * (time.perf_counter() - start),
            request_id,
        )
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException):
        # One error shape everywhere: {"error": "<code>"}
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.detail},
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def bad_request(_: Request, exc: RequestValidationError):
        fields = sorted({".".join(str(x) for x in e["loc"][1:]) for e in exc.errors()})
        return JSONResponse(status_code=422, content={"error": "invalid_request", "fields": fields})

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception):
        log.exception("Unhandled error: %s", type(exc).__name__)
        return JSONResponse(status_code=500, content={"error": "internal_error"})

    def client_id(request: Request) -> str:
        if settings.client_ip_header:
            edge = (request.headers.get(settings.client_ip_header) or "").strip()
            if edge:
                return edge
        return client_address(
            request.headers.get("x-forwarded-for"),
            request.client.host if request.client else None,
            settings.proxy_hops,
        )

    def enforce_rate_limit(request: Request) -> None:
        ok, retry = request.app.state.limiter.check(client_id(request))
        if not ok:
            raise HTTPException(
                status_code=429, detail="too_many_requests", headers={"Retry-After": str(retry)}
            )

    async def enforce_human(request: Request) -> None:
        """Turnstile, when it's on: 403 unless Cloudflare accepts the token."""
        if not await request.app.state.turnstile.passes(
            request.headers.get(TURNSTILE_HEADER), client_id(request)
        ):
            raise HTTPException(status_code=403, detail="challenge_failed")

    def place_out(r: Recogniser, key: str) -> PlaceOut:
        p = r.catalog[key]
        return PlaceOut(
            key=key,
            name=p["name"],
            city=p["city"],
            country=p["country"],
            lat=p["lat"],
            lon=p["lon"],
            precision=p["precision"],
            wikidata_qid=p.get("wikidata_qid"),
            photo=Credit(**p["photo"]) if p.get("photo") else None,
        )

    @app.get("/health", response_model=HealthOut)
    async def health(request: Request) -> HealthOut:
        r: Recogniser = request.app.state.recogniser
        return HealthOut(
            status="ok",
            model_version=r.version,
            index_version=r.index.manifest.get("version", r.version),
            places_indexed=r.index.n_places,
            photos_indexed=r.index.size,
            places_in_catalog=len(r.catalog),
            commit=(os.environ.get("RENDER_GIT_COMMIT") or "")[:12] or None,
            evaluation=release_numbers(r.index.manifest),
        )

    @app.post("/recognise", response_model=RecogniseOut)
    async def recognise(
        request: Request,
        image: Annotated[UploadFile, File(description="JPEG, PNG or WebP, up to 8 MB")],
        lat: Annotated[float | None, Form(ge=-90, le=90)] = None,
        lon: Annotated[float | None, Form(ge=-180, le=180)] = None,
        keep: Annotated[bool, Form(description="Give us this photo to train the model")] = False,
    ) -> RecogniseOut:
        enforce_rate_limit(request)
        started = time.perf_counter()

        data = await image.read(settings.max_upload_bytes + 1)
        await image.close()
        if len(data) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail="image_too_large")
        if not data:
            raise HTTPException(status_code=400, detail="empty_upload")

        try:
            img = await run_in_threadpool(open_image, data)
        except BadImageError as err:
            raise HTTPException(status_code=400, detail="not_an_image") from err
        finally:
            del data  # the uploaded file itself is never written anywhere (ADR-010)

        r: Recogniser = request.app.state.recogniser
        result = await run_in_threadpool(r.recognise, img, lat, lon)
        upload_id = str(uuid.uuid4())
        # Only with the person's tick: a fresh JPEG of the pixels, no EXIF or GPS.
        kept = False
        if keep and request.app.state.kept.enabled:
            jpeg = await run_in_threadpool(clean_jpeg, img)
            kept = await request.app.state.kept.save(upload_id, jpeg)
        img.close()

        latency_ms = int(1000 * (time.perf_counter() - started))
        await request.app.state.upload_log.record(
            upload_id,
            r.version,
            result.place_key,
            result.score,
            abstained=result.status == "not_known",
            latency_ms=latency_ms,
            kept=kept,
            keep_terms=KEEP_TERMS if kept else None,
        )

        out = RecogniseOut(
            status=result.status,
            upload_id=upload_id,
            model_version=r.version,
            confidence=round(result.score, 4),
            used_gps=result.used_gps,
            latency_ms=latency_ms,
            kept=kept,
        )
        if result.place_key:
            request.app.state.recent_answers.add(
                upload_id, result.place_key, result.score, r.version, result.embedding
            )
            entry = r.catalog[result.place_key]
            out.place = place_out(r, result.place_key)
            out.productions = [ProductionOut(**p) for p in entry.get("productions", [])]
            out.productions_total = entry.get("productions_total", 0)
            out.alternatives = [
                Alternative(
                    place=place_out(r, h.place_key),
                    similarity=round(h.score, 4),
                    in_view=h.place_key in result.in_view,
                )
                for h in result.alternatives
                if h.place_key in r.catalog
            ]
        return out

    @app.post("/ask", response_model=AskOut)
    async def ask(request: Request, body: AskIn) -> AskOut:
        """A question about filming locations, answered only from the database."""
        enforce_rate_limit(request)
        ok, retry = request.app.state.ask_limiter.check(client_id(request))
        if not ok:
            raise HTTPException(
                status_code=429, detail="too_many_requests", headers={"Retry-After": str(retry)}
            )
        await enforce_human(request)
        try:
            return await request.app.state.asker.ask(body.question)
        except AskUnavailableError as err:
            log.info("ask unavailable: %s", err)
            raise HTTPException(status_code=503, detail="ask_unavailable") from err

    @app.post("/submit", response_model=SubmissionOut, status_code=201)
    async def submit(request: Request, body: SubmissionIn) -> SubmissionOut:
        """Suggest a filming spot. It waits for review before anything is shown."""
        enforce_rate_limit(request)
        ok, retry = request.app.state.submit_limiter.check(client_id(request))
        if not ok:
            raise HTTPException(
                status_code=429, detail="too_many_requests", headers={"Retry-After": str(retry)}
            )
        await enforce_human(request)
        try:
            await request.app.state.submissions.add(body)
        except SubmissionsUnavailableError as err:
            log.info("submit unavailable: %s", err)
            raise HTTPException(status_code=503, detail="submit_unavailable") from err
        return SubmissionOut()

    @app.post("/feedback", status_code=204)
    async def feedback(request: Request, body: FeedbackIn) -> None:
        enforce_rate_limit(request)
        ok = await request.app.state.upload_log.feedback(str(body.upload_id), body.correct)
        if not ok and request.app.state.upload_log.enabled:
            raise HTTPException(status_code=404, detail="unknown_upload")

    @app.post("/forget", status_code=204)
    async def forget(request: Request, body: ForgetIn) -> None:
        """Delete a kept photo. Only the person's browser knows the random id.
        Always 204, so nobody can probe which ids exist."""
        enforce_rate_limit(request)
        upload_id = str(body.upload_id)
        if await request.app.state.kept.forget([upload_id]):
            await request.app.state.upload_log.unkeep(upload_id)

    @app.post("/hint", status_code=204)
    async def hint(request: Request, body: HintIn) -> None:
        """Only for a photo the person gave us, once. Always 204."""
        enforce_rate_limit(request)
        text = " ".join("".join(ch for ch in body.place if ch.isprintable()).split())
        if len(text) >= 2:
            await request.app.state.upload_log.hint(str(body.upload_id), text)

    @app.post("/frame-film", status_code=204)
    async def frame_film(request: Request, body: FrameFilmIn) -> None:
        """ "This frame is from <film>", after a confident answer. It becomes a
        proposal for review, never a live link (ADR-031). Always 204."""
        enforce_rate_limit(request)
        ok, retry = request.app.state.submit_limiter.check(client_id(request))
        if not ok:
            raise HTTPException(
                status_code=429, detail="too_many_requests", headers={"Retry-After": str(retry)}
            )
        if body.website and body.website.strip():
            return  # a bot filled in the field people never see
        await enforce_human(request)
        upload_id = str(body.upload_id)
        waiting = request.app.state.recent_answers.take(upload_id)
        if waiting is not None:
            await request.app.state.frame_links.propose(upload_id, waiting, body.title)

    return app


app = create_app()
