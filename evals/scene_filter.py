"""Does a photo show a place, or mostly people, posters, rooms and signs?

Matching keypoints between two close-ups of faces finds "consistent geometry"
just as happily as two photos of one building. Film backdrops are mostly
close-ups, and Commons spot categories hold portraits and event photos (a
judge's portrait under "Bombay High Court"). So before matching, every image
gets a zero-shot score from CLIP (OpenAI, MIT licence): the probability that
it matches a "place" prompt rather than a "not a place" prompt.

    uv run --group ml python -m evals.scene_filter
"""

from __future__ import annotations

import json
import logging

import numpy as np

from evals.mumbai_labels import ROOT, WORK, is_place

CLIP = "openai/clip-vit-base-patch32"
PLACE = [
    "a photo of a historic building",
    "a photo of a city street",
    "a photo of a famous landmark",
    "a photo of a beach or seafront promenade",
    "a photo of a monument or statue in a square",
    "a photo of a city skyline",
    "a photo of a temple, mosque or church",
    "a photo of a railway station building",
    "a photo of a park or garden",
]
NOT_PLACE = [
    "a close-up portrait of a person's face",
    "a photo of people posing for the camera",
    "a movie poster with text",
    "a photo of a crowd at an indoor event",
    "a photo of a room interior",
    "a painting",
    "a close-up of a sign with text",
    "a black and white portrait",
    "a photo of objects on a table",
]
OUT = WORK / "scene.json"

log = logging.getLogger("scene_filter")


def place_probability(logits: np.ndarray, n_place: int) -> np.ndarray:
    """Softmax over all prompts, then the share that went to place prompts."""
    z = logits - logits.max(axis=1, keepdims=True)
    p = np.exp(z) / np.exp(z).sum(axis=1, keepdims=True)
    return p[:, :n_place].sum(axis=1)


def _tensor(out):
    """transformers 5 wraps projected features in an output object."""
    return out if hasattr(out, "norm") else out.pooler_output


def score(paths: list[str], batch: int = 64) -> list[float]:
    import torch
    from PIL import Image, ImageOps
    from transformers import CLIPModel, CLIPProcessor

    from ml.embedders import best_device

    device = best_device()
    model = CLIPModel.from_pretrained(CLIP).to(device).eval()
    proc = CLIPProcessor.from_pretrained(CLIP)
    text = proc(text=PLACE + NOT_PLACE, return_tensors="pt", padding=True).to(device)
    out: list[float] = []
    with torch.inference_mode():
        t = _tensor(model.get_text_features(**text))
        t = t / t.norm(dim=-1, keepdim=True)
        for i in range(0, len(paths), batch):
            imgs = []
            for p in paths[i : i + batch]:
                with Image.open(ROOT / p) as im:
                    imgs.append(ImageOps.exif_transpose(im).convert("RGB"))
            x = proc(images=imgs, return_tensors="pt").to(device)
            v = _tensor(model.get_image_features(**x))
            v = v / v.norm(dim=-1, keepdim=True)
            logits = (model.logit_scale.exp() * v @ t.T).float().cpu().numpy()
            out += place_probability(logits, len(PLACE)).round(4).tolist()
            if (i // batch) % 20 == 0:
                log.info("%d/%d", i + len(imgs), len(paths))
    return out


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    refs = json.loads((WORK / "refs.json").read_text())
    stills = json.loads((WORK / "stills.json").read_text())
    scores = json.loads(OUT.read_text()) if OUT.exists() else {}
    paths = [r["path"] for r in refs] + [s["path"] for s in stills]
    todo = [p for p in dict.fromkeys(paths) if p not in scores]  # only new photos
    log.info("%d photos to score (%d scored before)", len(todo), len(scores))
    if todo:
        scores |= dict(zip(todo, score(todo), strict=True))
    OUT.write_text(json.dumps(scores))
    for name, rows in (("refs", refs), ("stills", stills)):
        kept = sum(is_place(scores, r["path"]) for r in rows)
        log.info("%s: %d of %d show a place", name, kept, len(rows))


if __name__ == "__main__":
    main()
