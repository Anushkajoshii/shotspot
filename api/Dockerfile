# ShotSpot model API. Runs on Google Cloud Run (2 vCPU, scales to zero).
# Build context is the staged folder made by `python -m api.release stage`.
FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SHOTSPOT_BUNDLE_DIR=/app/bundle \
    OMP_NUM_THREADS=2 \
    SHOTSPOT_MODEL_THREADS=2

# Never run as root.
RUN useradd --create-home --uid 1000 app
WORKDIR /app

# Every package is pinned by hash, so a tampered download fails the build.
COPY requirements.txt .
RUN pip install --require-hashes --no-deps -r requirements.txt

COPY --chown=app:app data_pipeline/ data_pipeline/
COPY --chown=app:app ml/ ml/
COPY --chown=app:app api/ api/
COPY --chown=app:app bundle/ bundle/

USER app
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/health', timeout=4)"

# X-Forwarded-For is handled by the app itself (see client_address in api/main.py).
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "7860", "--workers", "1", \
     "--no-proxy-headers", "--no-server-header"]
