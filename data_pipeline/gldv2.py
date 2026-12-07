"""Landmark photos from Google Landmarks Dataset v2 (GLDv2), to train our own model.

GLDv2 (Weyand et al., CVPR 2020; github.com/cvdfoundation/google-landmark) is
4.1 million Wikimedia Commons photos of 200,000 landmarks. Google's labels are
CC BY 4.0; every training image is CC BY or freer, credited in
train_attribution.csv. We use only the photos and labels: no model trained
by someone else.

What this step does, six archives (~1 GB each) at a time, streamed, never saved:
  1. reads the "clean" label list (train_clean.csv: landmark -> image ids,
     with the noisy matches removed);
  2. streams images_NNN.tar from the dataset's S3 bucket and checks its MD5;
  3. keeps only clean images, re-encoded from pixels at most 512 px (so no
     file from the archive is ever written as is, and no path inside the
     archive is ever used);
  4. at the end, keeps the attribution rows (author, licence) of the images
     it kept, for DATA_CREDITS.

Disk: about 50 KB per kept image. Network: about 1.07 GB per archive.

Run it:  uv run --group ml python -m data_pipeline.gldv2 --shards 19
Output:  data/raw/gldv2/{images/<landmark>/<id>.jpg, photos.jsonl,
         attribution.csv, categories.csv, done.txt}
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import logging
import re
import shutil
import tarfile
import threading
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx
from PIL import Image

from data_pipeline.config import RAW_DIR

log = logging.getLogger(__name__)

BASE = "https://s3.amazonaws.com/google-landmark"
OUT = RAW_DIR / "gldv2"
MAX_SIDE = 512
QUALITY = 90
MAX_MEMBER_BYTES = 25 * 1024 * 1024
MAX_PIXELS = 60_000_000
ID = re.compile(r"^[0-9a-f]{16}$")
PARALLEL = 6  # one S3 stream gets ~0.5 MB/s from here; several add up
_write_lock = threading.Lock()


def _get(client: httpx.Client, path: str, dest: Path) -> Path:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        with client.stream("GET", f"{BASE}/{path}") as r:
            r.raise_for_status()
            with tmp.open("wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    f.write(chunk)
        tmp.rename(dest)
    return dest


def clean_labels(path: Path) -> dict[str, int]:
    """image id -> landmark id, for the clean subset."""
    label: dict[str, int] = {}
    with path.open() as f:
        for row in csv.DictReader(f):
            lm = int(row["landmark_id"])
            for i in row["images"].split():
                if ID.match(i):
                    label[i] = lm
    return label


class _Hashing(io.RawIOBase):
    """A readable stream that MD5-hashes everything read through it."""

    def __init__(self, chunks: Iterator[bytes]):
        self._chunks = chunks
        self._buf = b""
        self.md5 = hashlib.md5(usedforsecurity=False)

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        while not self._buf:
            try:
                self._buf = next(self._chunks)
            except StopIteration:
                return 0
            self.md5.update(self._buf)
        n = min(len(b), len(self._buf))
        b[:n] = self._buf[:n]
        self._buf = self._buf[n:]
        return n


def small_jpeg(data: bytes) -> bytes | None:
    """Pixels only, at most MAX_SIDE, as JPEG; None if it isn't a sane image."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format != "JPEG" or im.width * im.height > MAX_PIXELS:
                return None
            im.draft("RGB", (MAX_SIDE, MAX_SIDE))  # fast JPEG downscale while decoding
            rgb = im.convert("RGB")
        rgb.thumbnail((MAX_SIDE, MAX_SIDE))
        bare = Image.frombytes("RGB", rgb.size, rgb.tobytes())
        buf = io.BytesIO()
        bare.save(buf, "JPEG", quality=QUALITY)
        return buf.getvalue()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None


def resumable_bytes(client: httpx.Client, url: str, tries: int = 6) -> Iterator[bytes]:
    """The file's bytes; a dropped connection carries on from where it stopped
    (HTTP Range) instead of downloading the whole archive again."""
    got, failures = 0, 0
    while True:
        headers = {"Range": f"bytes={got}-"} if got else {}
        try:
            with client.stream("GET", url, headers=headers) as r:
                r.raise_for_status()
                if got and r.status_code != 206:
                    raise httpx.HTTPError(f"{url}: server ignored the resume request")
                for chunk in r.iter_bytes():  # as received, so `got` is exact
                    got += len(chunk)
                    yield chunk
            return
        except httpx.TransportError as err:
            failures += 1
            if failures >= tries:
                raise
            log.info("%s: connection dropped at %.0f MB, resuming (%s)", url, got / 1e6, err)
            time.sleep(5 * failures)


def keep_from_tar(
    stream, label: dict[str, int], out: Path, shard: int, kept: list[dict] | None = None
) -> list[dict]:
    """Clean images from a streamed tar, written under out/images/<landmark>/.
    Pass `kept` to see what was written even if the stream fails part way."""
    kept = [] if kept is None else kept
    with tarfile.open(fileobj=stream, mode="r|") as tar:
        for m in tar:
            if not m.isfile() or m.size > MAX_MEMBER_BYTES:
                continue
            stem = Path(m.name).name.removesuffix(".jpg")
            if not ID.match(stem) or stem not in label:
                continue
            f = tar.extractfile(m)
            jpeg = small_jpeg(f.read()) if f else None
            if not jpeg:
                continue
            lm = label[stem]
            dest = out / "images" / str(lm) / f"{stem}.jpg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(jpeg)
            kept.append({"id": stem, "landmark_id": lm, "shard": shard,
                         "path": str(dest.relative_to(out))})  # fmt: skip
    return kept


def run_shard(client: httpx.Client, shard: int, label: dict[str, int], out: Path) -> int:
    name = f"images_{shard:03d}.tar"
    md5_line = client.get(f"{BASE}/md5sum/train/md5.images_{shard:03d}.txt").raise_for_status()
    want = md5_line.text.split()[0]
    stream = _Hashing(resumable_bytes(client, f"{BASE}/train/{name}"))
    kept: list[dict] = []
    try:
        keep_from_tar(io.BufferedReader(stream, 1 << 20), label, out, shard, kept)
        for _ in iter(lambda: stream.read(1 << 20), b""):  # hash any trailing bytes
            pass
        if stream.md5.hexdigest() != want:
            raise ValueError(f"{name}: MD5 mismatch")
    except BaseException:
        for k in kept:  # a failed archive leaves nothing behind
            (out / k["path"]).unlink(missing_ok=True)
        raise
    with _write_lock:
        with (out / "photos.jsonl").open("a") as f:
            f.writelines(json.dumps(k) + "\n" for k in kept)
        with (out / "done.txt").open("a") as f:
            f.write(f"{shard}\n")
    return len(kept)


def keep_attribution(client: httpx.Client, out: Path) -> int:
    """Author and licence of every kept image, streamed from the 1 GB file."""
    ids = {json.loads(line)["id"] for line in (out / "photos.jsonl").open()}
    n = 0
    with client.stream("GET", f"{BASE}/metadata/train_attribution.csv") as r:
        r.raise_for_status()
        rows = csv.DictReader(r.iter_lines())
        with (out / "attribution.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["id", "url", "author", "license", "title"])
            w.writeheader()
            for row in rows:
                if row.get("id") in ids:
                    w.writerow({k: row.get(k, "") for k in w.fieldnames})
                    n += 1
    return n


def remove_unlisted(out: Path) -> int:
    """Delete images no finished archive listed (left by an interrupted run)."""
    manifest = out / "photos.jsonl"
    listed = {json.loads(line)["path"] for line in manifest.open()} if manifest.exists() else set()
    n = 0
    for p in (out / "images").glob("*/*.jpg") if (out / "images").exists() else []:
        if str(p.relative_to(out)) not in listed:
            p.unlink()
            n += 1
    return n


def run(
    shards: Sequence[int], out: Path = OUT, min_free_gb: float = 15.0, parallel: int = PARALLEL
) -> dict[str, int]:
    out.mkdir(parents=True, exist_ok=True)
    marks = out / "done.txt"
    done = {int(x) for x in marks.read_text().split()} if marks.exists() else set()
    removed = remove_unlisted(out)
    if removed:
        log.info("Removed %d images left by an archive that failed earlier", removed)
    limits = httpx.Limits(max_connections=parallel + 2)
    timeout = httpx.Timeout(60, read=300)
    with httpx.Client(timeout=timeout, limits=limits, follow_redirects=True) as client:
        meta = out / "metadata"
        label = clean_labels(_get(client, "metadata/train_clean.csv", meta / "train_clean.csv"))
        _get(client, "metadata/train_label_to_category.csv", out / "categories.csv")
        log.info("%d clean images of %d landmarks", len(label), len(set(label.values())))
        todo = [s for s in shards if s not in done]
        stop = threading.Event()

        def one(s: int) -> int:
            free = shutil.disk_usage(out).free / 1e9
            if stop.is_set() or free < min_free_gb:
                stop.set()
                log.warning("Only %.0f GB free: skipping shard %d", free, s)
                return 0
            n = run_shard(client, s, label, out)
            log.info("shard %03d: kept %d clean images (%.0f GB free)", s, n, free)
            return n

        total, failed = 0, []
        with ThreadPoolExecutor(parallel) as pool:
            futures = {pool.submit(one, s): s for s in todo}
            for f in as_completed(futures):
                try:
                    total += f.result()
                except (httpx.HTTPError, ValueError, tarfile.TarError, OSError) as err:
                    failed.append(futures[f])  # run again later: done.txt skips finished ones
                    log.warning("shard %03d failed: %s", futures[f], err)
        credited = keep_attribution(client, out) if (out / "photos.jsonl").exists() else 0
    return {"kept_this_run": total, "failed_shards": len(failed), "credited": credited}


def main(argv: Sequence[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--shards", type=int, default=19, help="Archives 0..N-1 (about 1.07 GB each).")
    p.add_argument("--min-free-gb", type=float, default=15.0)
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    print(run(range(a.shards), min_free_gb=a.min_free_gb))


if __name__ == "__main__":
    main()
