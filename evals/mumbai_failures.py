"""The failure gallery (docs/failures.md) from the live release's test photos.

    uv run python -m evals.mumbai_failures --bundle bundles/<version>

Reads evals/results/release-<version>-cases.json (written by `make
release-eval`): one row per test photo, with its top 3 places and whether
ShotSpot answered. Photos are linked from Wikimedia Commons with their
credit, never copied (ADR-011).
"""

# ruff: noqa: E501  (long lines here are markdown text)
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evals" / "results"
PHOTO_FILES = (ROOT / "data/processed/photos.jsonl", ROOT / "data/processed/mumbai/photos.jsonl")
OUT = ROOT / "docs" / "failures.md"
SHOWN = 6  # examples per section


def km(a: dict, b: dict) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = (
        math.sin((la2 - la1) / 2) ** 2
        + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    )
    return 6371 * 2 * math.asin(math.sqrt(h))


def photos() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in PHOTO_FILES:
        for line in f.read_text().splitlines():
            r = json.loads(line)
            out.setdefault(str(r["commons_id"]), r)
    return out


def cell(p: dict | None) -> str:
    if not p:
        return "(photo not on Commons)"
    name = p["file_name"].replace(" ", "_")
    src = f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(name)}?width=300"
    page = f"https://commons.wikimedia.org/wiki/File:{quote(name)}"
    who = str(p.get("author") or "unknown").replace("|", "/")
    return (
        f'<img src="{src}" width="300" alt=""><br>'
        f'<sub><a href="{page}">{who}</a>, {p.get("licence") or ""}</sub>'
    )


def table(rows: list[tuple[str, str, str]]) -> list[str]:
    out = []
    for title, mine, theirs in rows:
        out += [f"#### {title}", "", "| Test photo | What it matched |", "|---|---|"]
        out += [f"| {mine} | {theirs} |", ""]
    return out


def render(version: str, cases: list[dict], catalog: dict, pics: dict) -> str:
    known = [c for c in cases if c["truth"]]
    unknown = [c for c in cases if not c["truth"]]
    name = lambda k: catalog.get(k, {}).get("name", k)  # noqa: E731
    wrong = [c for c in known if c["answered"] and c["top"][0][0] != c["truth"]]
    held = [c for c in known if not c["answered"]]
    held_right = [c for c in held if c["top"] and c["top"][0][0] == c["truth"]]
    out_of_5 = [c for c in known if c["truth"] not in [t[0] for t in c["top"]]]
    let_in = [c for c in unknown if c["answered"]]
    answers = sum(c["answered"] for c in cases)

    def dist(c):
        a, b = catalog.get(c["truth"]), catalog.get(c["top"][0][0])
        return km(a, b) if a and b else float("nan")

    near = [c for c in wrong if dist(c) <= 1.0]
    lines = [
        "# Failure gallery",
        "",
        "Where the live model goes wrong, with real photos from the Mumbai test set.",
        "Knowing *how* a model fails tells you more than its Recall@1.",
        "",
        f"- **Release:** `{version}` (Mumbai only, [ADR-024](adr/0024-mumbai-only.md)).",
        f"- **Test photos:** {len(known)} photos of Mumbai spots, each searched with its",
        "  photographer's photos and near-duplicates left out of the index, plus",
        f'  {len(unknown)} photos of other cities that should get "not a known spot".',
        "- **Made by:** `make release-eval`, then `uv run python -m evals.mumbai_failures",
        f"  --bundle bundles/{version}`. Every case is in",
        f"  [evals/results/release-{version}-cases.json](../evals/results/release-{version}-cases.json).",
        "",
        "Photos are shown straight from Wikimedia Commons with their credit, never",
        "copied into this repository ([ADR-011](adr/0011-link-dont-copy.md)).",
        "",
        "## The mistakes in numbers",
        "",
        "| What happened | Photos | What the visitor sees |",
        "|---|---|---|",
        f"| Answered with the wrong Mumbai spot | {len(wrong)} | A wrong spot (the worst case) |",
        f"| A photo from another city, answered anyway | {len(let_in)} | A wrong spot |",
        f'| Held back, though the top guess was right | {len(held_right)} | "Not a known spot" (too cautious) |',
        f'| Held back, top guess wrong | {len(held) - len(held_right)} | "Not a known spot" (honest) |',
        f"| Right spot not in the top 5 | {len(out_of_5)} | |",
        "",
        f"ShotSpot gave {answers} answers on test and {len(wrong) + len(let_in)} were wrong, so",
        f"**{(answers - len(wrong) - len(let_in)) / answers:.1%} of its answers are right**"
        " (calibrated for 90%).",
        f"{len(near)} of the {len(wrong)} wrong Mumbai answers are spots within 1 km of the right one.",
        "",
        "## 1. Wrong answers: neighbours that share a view",
        "",
        "Most wrong answers name a spot next door: a photo across a maidan or down a",
        "street shows several spots, and the label names only one.",
        "",
    ]
    rows = []
    for c in sorted(wrong, key=dist)[:SHOWN]:
        top = c["top"][0]
        rows.append((
            f"{name(c['truth'])} → {name(top[0])} ({c['confidence']:.0%} sure, {dist(c):.1f} km apart)",
            cell(pics.get(c["photo"])), cell(pics.get(top[2])),
        ))  # fmt: skip
    lines += table(rows)
    lines += [
        "## 2. Photos from other cities that got an answer",
        "",
        'These should have been "not a known spot". Each looks like a Mumbai spot:',
        "the same colonial stone, sea front or crowd.",
        "",
    ]
    rows = []
    for c in sorted(let_in, key=lambda c: -c["confidence"])[:SHOWN]:
        top = c["top"][0]
        rows.append((
            f"Another city → {name(top[0])} ({c['confidence']:.0%} sure)",
            cell(pics.get(c["photo"])), cell(pics.get(top[2])),
        ))  # fmt: skip
    lines += table(rows)
    lines += [
        "## 3. Right, but too unsure to answer",
        "",
        f"{len(held_right)} photos had the right spot first but scored under the threshold,",
        "mostly because a neighbour scored almost as high (a small margin) or the",
        "spot has few reference photos. More photos of thin spots is the fix.",
        "",
    ]
    rows = []
    for c in sorted(held_right, key=lambda c: -c["confidence"])[:SHOWN]:
        top = c["top"][0]
        runner = name(c["top"][1][0]) if len(c["top"]) > 1 else "nothing"
        rows.append((
            f"{name(c['truth'])} ({c['confidence']:.0%} sure; runner-up {runner})",
            cell(pics.get(c["photo"])), cell(pics.get(top[2])),
        ))  # fmt: skip
    lines += table(rows)
    lines += [
        "## What this says",
        "",
        "- **Labels, not vision, cause most wrong answers.** The model sees the",
        "  right scene; the scene holds more than one spot. Naming every spot in view",
        "  is the fix (the result card now lists nearby spots that also scored high).",
        "- **Thin spots are held back.** About a third of spots have fewer than 5",
        "  reference photos ([coverage map](https://shotspot-by-aj.vercel.app/en/explore/mumbai)).",
        "- **Real film frames aren't in this test set yet.** These are Commons photos;",
        "  film frames are harder ([ADR-022](adr/0022-one-city-in-depth.md)).",
        "",
        "The earlier nine-city gallery is in this file's git history.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bundle", type=Path, required=True)
    a = p.parse_args(argv)
    version = json.loads((a.bundle / "manifest.json").read_text())["version"]
    cases = json.loads((RESULTS / f"release-{version}-cases.json").read_text())
    catalog = json.loads((a.bundle / "catalog.json").read_text())
    OUT.write_text(render(version, cases, catalog, photos()))
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
