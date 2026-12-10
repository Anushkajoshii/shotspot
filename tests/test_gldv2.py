import io
import tarfile

from PIL import Image

from data_pipeline import gldv2


def jpeg(size=(1200, 800)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (200, 100, 50)).save(buf, "JPEG")
    return buf.getvalue()


def tar_of(members: dict[str, bytes]) -> io.BytesIO:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    buf.seek(0)
    return buf


def test_keeps_only_clean_images_small_and_under_our_own_paths(tmp_path):
    good, noisy = "0123456789abcdef", "fedcba9876543210"
    stream = tar_of({
        f"0/1/2/{good}.jpg": jpeg(),
        f"f/e/d/{noisy}.jpg": jpeg(),                 # not in the clean list
        "../../evil/0000000000000000.jpg": jpeg(),    # path tricks are never used
        "0/1/2/abcdefabcdefabcd.jpg": b"not a jpeg",  # broken image
    })  # fmt: skip
    label = {good: 7, "0000000000000000": 9, "abcdefabcdefabcd": 9}
    kept = gldv2.keep_from_tar(stream, label, tmp_path, shard=3)
    ids = sorted(k["id"] for k in kept)
    assert ids == ["0000000000000000", good]
    for k in kept:
        p = tmp_path / k["path"]
        assert p.resolve().is_relative_to(tmp_path.resolve())
        with Image.open(p) as im:
            assert max(im.size) == 512 and not im.getexif()
    assert not (tmp_path.parent / "evil").exists()


def test_clean_label_file_is_read(tmp_path):
    p = tmp_path / "train_clean.csv"
    p.write_text("landmark_id,images\n1,0123456789abcdef 00000000000000ff\n2,bad-id\n")
    assert gldv2.clean_labels(p) == {"0123456789abcdef": 1, "00000000000000ff": 1}


def test_hashing_stream_hashes_everything():
    import hashlib

    s = gldv2._Hashing(iter([b"abc", b"def"]))
    assert io.BufferedReader(s).read() == b"abcdef"
    assert s.md5.hexdigest() == hashlib.md5(b"abcdef").hexdigest()


def test_a_dropped_connection_resumes_where_it_stopped(monkeypatch):
    import httpx

    data = bytes(range(256)) * 40
    calls = []

    class Broken(httpx.SyncByteStream):
        def __iter__(self):
            yield data[:5000]
            raise httpx.RemoteProtocolError("peer closed connection")

    class Flaky(httpx.BaseTransport):
        def handle_request(self, req):
            calls.append(req.headers.get("range"))
            if len(calls) == 1:  # first try: part of the file, then the line drops
                return httpx.Response(200, stream=Broken())
            start = int(req.headers["range"].split("=")[1].rstrip("-"))
            return httpx.Response(206, content=data[start:])

    monkeypatch.setattr(gldv2.time, "sleep", lambda s: None)
    with httpx.Client(transport=Flaky()) as c:
        got = b"".join(gldv2.resumable_bytes(c, "https://x/a.tar"))
    assert got == data and calls == [None, "bytes=5000-"]


def test_images_of_an_unfinished_archive_are_removed(tmp_path):
    import json

    keep = tmp_path / "images" / "1" / "0123456789abcdef.jpg"
    stray = tmp_path / "images" / "2" / "fedcba9876543210.jpg"
    for p in (keep, stray):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
    (tmp_path / "photos.jsonl").write_text(
        json.dumps({"path": "images/1/0123456789abcdef.jpg"}) + "\n"
    )
    assert gldv2.remove_unlisted(tmp_path) == 1
    assert keep.exists() and not stray.exists()
