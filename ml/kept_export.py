"""Download the photos people gave us, with labels, for review before training.

Reads upload_log rows with kept = true and fetches each photo from the
private kept_uploads bucket with the server's service key (read from .env by
api.settings, never printed). Writes:

    data/kept/<upload_id>.jpg
    data/kept/labels.jsonl   one row per photo: what the model answered,
                             thumbs up/down, and where the person says it is

data/kept/ is git-ignored. Check every photo by hand before it joins training:
a hint is someone's word, and a photo can show a person.

Run it:  uv run --group api python -m ml.kept_export
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from api.kept import BUCKET
from api.settings import ROOT, get_settings
from api.upload_log import auth_headers

OUT = ROOT / "data" / "kept"
COLUMNS = "id,created_at,model_version,top1_place_key,confidence,abstained,feedback,place_hint"


def main(out: Path = OUT) -> int:
    s = get_settings()
    if not (s.supabase_url and s.supabase_service_role_key):
        raise SystemExit("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are needed (in .env).")
    base = s.supabase_url.rstrip("/")
    out.mkdir(parents=True, exist_ok=True)
    with httpx.Client(headers=auth_headers(s.supabase_service_role_key), timeout=30) as c:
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
                r = c.get(f"{base}/storage/v1/object/{BUCKET}/{row['id']}.jpg")
                if r.status_code != 200:
                    continue  # deleted by the person or by retention
                path.write_bytes(r.content)
            saved.append(row)
    (out / "labels.jsonl").write_text("".join(json.dumps(r) + "\n" for r in saved))
    print(f"{len(saved)} kept photos in {out}")
    return len(saved)


if __name__ == "__main__":
    main()
