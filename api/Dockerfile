# ShotSpot model API. Runs on Render's free plan (ADR-015). Build context: the repo root.
#
#   Render (production): the model bundle named in api/BUNDLE_VERSION comes from
#     the private store on Hugging Face, read with a READ-only token that Render
#     passes as the secret file "hf_token". It never ends up in an image layer.
#   CI and local tests:  docker build --build-arg BUNDLE_FROM=local -f api/Dockerfile .
#     uses whatever bundle is in build/bundle (CI puts a tiny stand-in model there).
ARG BUNDLE_FROM=hub

# Exact versions with hashes, from uv.lock (so the image matches what CI tested).
FROM ghcr.io/astral-sh/uv:0.9.5@sha256:f459f6f73a8c4ef5d69f4e6fbbdb8af751d6fa40ec34b39a1ab469acd6e289b7 AS uv
FROM python:3.11-slim-bookworm AS reqs
COPY --from=uv /uv /bin/uv
WORKDIR /src
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-dev --group api --no-emit-project --format requirements-txt --no-header -o /api.txt \
 && uv export --frozen --no-dev --only-group release --no-emit-project --format requirements-txt --no-header -o /release.txt

FROM python:3.11-slim-bookworm AS bundle-hub
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
ARG SHOTSPOT_HF_STORE
COPY --from=reqs /release.txt /tmp/release.txt
RUN pip install --require-hashes --no-deps -r /tmp/release.txt
COPY api/BUNDLE_VERSION /BUNDLE_VERSION
RUN --mount=type=secret,id=hf_token,required=true \
    test -n "$SHOTSPOT_HF_STORE" \
 && HF_TOKEN="$(cat /run/secrets/hf_token)" python -c "\
import pathlib, shutil, sys; \
from huggingface_hub import snapshot_download; \
v = pathlib.Path('/BUNDLE_VERSION').read_text().strip(); \
d = snapshot_download(sys.argv[1], repo_type='dataset', allow_patterns=[f'bundles/{v}/*'], local_dir='/dl'); \
shutil.copytree(pathlib.Path(d, 'bundles', v), '/bundle')" "$SHOTSPOT_HF_STORE" \
 && rm -rf /dl

FROM scratch AS bundle-local
COPY build/bundle/ /bundle/

FROM bundle-${BUNDLE_FROM} AS bundle

FROM python:3.11-slim-bookworm
ARG BUNDLE_FROM
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SHOTSPOT_BUNDLE_DIR=/app/bundle \
    OMP_NUM_THREADS=1 \
    SHOTSPOT_MODEL_THREADS=1

# Never run as root.
RUN useradd --create-home --uid 1000 app
WORKDIR /app

# Every package is pinned by hash, so a tampered download fails the build.
COPY --from=reqs /api.txt requirements.txt
RUN pip install --require-hashes --no-deps -r requirements.txt

COPY --chown=app:app data_pipeline/ data_pipeline/
COPY --chown=app:app ml/ ml/
COPY --chown=app:app api/ api/
COPY --chown=app:app --from=bundle /bundle/ bundle/

# A damaged bundle, or (in production) not the one api/BUNDLE_VERSION names, fails the build.
RUN python -c "\
import pathlib, sys; \
from api.recognise import verify_bundle; \
m = verify_bundle(pathlib.Path('bundle')); \
want = pathlib.Path('api/BUNDLE_VERSION').read_text().strip(); \
sys.exit(f'bundle is {m[\"version\"]}, BUNDLE_VERSION says {want}') if sys.argv[1] == 'hub' and m['version'] != want else None" "$BUNDLE_FROM"

USER app
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/health', timeout=4)"

# X-Forwarded-For is handled by the app itself (see client_address in api/main.py).
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "7860", "--workers", "1", \
     "--no-proxy-headers", "--no-server-header"]
