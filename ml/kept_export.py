"""Download the photos people gave us, with labels, for review or self-labelling.

Reads upload_log rows with kept = true and fetches each photo from the
private kept_uploads bucket with the server's service key (read from .env by
api.settings, never printed). Writes:

    data/kept/<upload_id>.jpg
    data/kept/labels.jsonl   one row per photo: what the model answered,
                             thumbs up/down, where the person says it is, and
                             which consent wording it was kept under

data/kept/ is git-ignored. A local copy whose photo is no longer kept (the
person deleted it, or it passed its 6 months) is deleted here too, so this
folder never holds more than the bucket does.

The self-labelling loop (ml/self_label.py) uses this; for a look by hand:

    uv run --group api python -m ml.kept_export
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from api.kept import BUCKET
from api.settings import ROOT, get_settings
from api.upload_log import auth_headers

OUT = ROOT / "data" / "kept"
COLUMNS = (
    "id,created_at,model_version,top1_place_key,confidence,abstained,feedback,place_hint,keep_terms"
)


def forget_local(out: Path, keep: set[str]) -> int:
    """Delete local copies of photos that are no longer kept."""
    gone = 0
    for path in out.glob("*.jpg"):
        if path.stem not in keep:
            path.unlink()
            gone += 1
    return gone


def fetch(out: Path = OUT, client: httpx.Client | None = None, min_terms: int = 1) -> list[dict]:
    """Kept photos and their rows. Only photos kept under consent wording
    min_terms or later are downloaded (null means the first wording)."""
    s = get_settings()
    if client is None and not (s.supabase_url and s.supabase_service_role_key):
        raise SystemExit("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are needed (in .env).")
    base = s.supabase_url.rstrip("/") if client is None else ""
    out.mkdir(parents=True, exist_ok=True)
    c = client or httpx.Client(headers=auth_headers(s.supabase_service_role_key), timeout=30)
    try:
        rows = (
            c.get(
                f"{base}/rest/v1/upload_log",
                params={"select": COLUMNS, "kept": "is.true", "order": "created_at"},
            )
            .raise_for_status()
            .json()
        )
        saved = []
        for row in rows:
            path = out / f"{row['id']}.jpg"
            if not path.exists():
                if (row.get("keep_terms") or 1) < min_terms:
                    continue
                r = c.get(f"{base}/storage/v1/object/{BUCKET}/{row['id']}.jpg")
                if r.status_code != 200:
                    continue  # deleted by the person or by retention
                path.write_bytes(r.content)
            saved.append(row)
    finally:
        if client is None:
            c.close()
    gone = forget_local(out, {r["id"] for r in saved})
    (out / "labels.jsonl").write_text("".join(json.dumps(r) + "\n" for r in saved))
    note = f", {gone} deleted copies removed" if gone else ""
    print(f"{len(saved)} kept photos in {out}{note}")
    return saved


def main(out: Path = OUT) -> int:
    return len(fetch(out))


if __name__ == "__main__":
    main()
