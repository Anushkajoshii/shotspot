"""Films and series shot at a place, read from the place's own Wikipedia article.

Film articles usually name a city ("shot in Mumbai"), rarely the exact spot.
The spot's own article often does: the Gateway of India article says
"Several films, such as Don (1978) ... have been shot at the Gateway of
India". This step reads those sentences, with no LLM:

  1. for each Indian place (most-known first), fetch its English article;
  2. keep sentences that say something was shot, filmed or picturised there,
     and that link to an italic title (films are written in italics);
  3. turn each linked title into a Wikidata item and keep it only if it is a
     film or series;
  4. save one Shot per (title, place) with the sentence as its quote.

Each spot is quoted and tied to a known place, so it goes live (ADR-009).

Run it:  uv run python -m data_pipeline.place_films --limit 700
Output:  data/processed/place_films/{shots,productions,done}.jsonl
"""

from __future__ import annotations

import argparse
import logging
import re
from collections.abc import Iterable, Sequence

from data_pipeline.config import PROCESSED_DIR
from data_pipeline.http import PoliteClient
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.models import Production, Shot

log = logging.getLogger(__name__)

OUT_DIR = PROCESSED_DIR / "place_films"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
SOURCE = "wikipedia"
CONFIDENCE = 0.9
MAX_NOTE = 300
SAVE_EVERY = 10  # places

# Wikidata classes that count as a film or a series.
FILM_CLASSES = {
    "Q11424": "film",  # film
    "Q24869": "film",  # feature film
    "Q202866": "film",  # animated film
    "Q506240": "film",  # television film
    "Q93204": "film",  # documentary film
    "Q24862": "film",  # short film
    "Q5398426": "series",  # television series
    "Q1259759": "series",  # miniseries
    "Q63952888": "series",  # web series
}

FILMED = re.compile(
    r"\b(shot|filmed|filming|picturi[sz]ed|shooting location|location for|backdrop)\b", re.I
)
# "shot" also means gunfire; those sentences are about events, not films.
# Gunfire ("shot dead"), and filming that didn't happen here.
NOT_HERE = re.compile(
    r"\b(shot (dead|and killed|at by|by)|gunshot|shot down|shootout|denied|refused|"
    r"not (allowed|permitted)|instead|recreated|replica|set (was )?built)\b",
    re.I,
)
# ''[[Title]]'', ''[[Title (film)|Title]],'' or [[Title (film)|''Title'']]
ITALIC_LINK = re.compile(
    r"''\s*\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\][,.;:]?\s*''"
    r"|\[\[([^\]|#]+)(?:#[^\]|]*)?\|\s*''[^\]]+''\s*\]\]"
)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'\[\x00])")
LINK = re.compile(r"\[\[[^\[\]]*\]\]")
ABBREVIATION = re.compile(r"\b(Mr|Mrs|Ms|Dr|St|Mt|Jr|Sr|Lt|Col|Gen|Prof|No|vs|ca|c)\.$")


def split_sentences(para: str) -> list[str]:
    """Sentences of a paragraph, never split inside a [[link]] or after "Mr."."""
    links: list[str] = []

    def hide(m: re.Match) -> str:
        links.append(m.group(0))
        return f"\x00{len(links) - 1}\x00"

    pieces: list[str] = []
    for piece in SENTENCE_END.split(LINK.sub(hide, para)):
        if pieces and ABBREVIATION.search(pieces[-1]):
            pieces[-1] += " " + piece
        else:
            pieces.append(piece)
    return [re.sub(r"\x00(\d+)\x00", lambda m: links[int(m.group(1))], p) for p in pieces]


def clean_wikitext(text: str) -> str:
    """Drop references, comments, templates and tables; keep sentences and links."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<ref[^>/]*/>", "", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.S)
    for _ in range(3):  # nested templates, innermost first
        text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\{\|.*?\|\}", "", text, flags=re.S)
    return re.sub(r"<[^>]+>", "", text)


def plain(sentence: str) -> str:
    """Wikitext sentence -> readable text."""
    s = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", sentence)
    s = re.sub(r"'{2,}", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= MAX_NOTE else s[: MAX_NOTE - 1].rsplit(" ", 1)[0] + "…"


def filming_sentences(wikitext: str) -> list[tuple[str, list[str]]]:
    """(sentence, linked italic titles) for sentences that say something was shot here."""
    out = []
    for para in clean_wikitext(wikitext).split("\n"):
        para = para.strip().lstrip("*#:; ")
        if not para or para.startswith(("==", "[[File:", "[[Image:", "|", "!")):
            continue
        for sentence in (c for s in split_sentences(para) for c in s.split(";")):
            # Clause by clause: "filmed here for X; represented in Y, though
            # permission to film was denied" keeps X and drops Y.
            if not FILMED.search(sentence) or NOT_HERE.search(sentence):
                continue
            titles = [(a or b).strip() for a, b in ITALIC_LINK.findall(sentence)]
            if titles:
                out.append((sentence, list(dict.fromkeys(titles))))
    return out


def _chunks(items: Sequence[str], n: int) -> Iterable[Sequence[str]]:
    for i in range(0, len(items), n):
        yield items[i : i + n]


def resolve_titles(client: PoliteClient, titles: Sequence[str]) -> dict[str, str]:
    """Wikipedia title -> Wikidata QID (following redirects)."""
    out: dict[str, str] = {}
    for chunk in _chunks(list(titles), 50):
        answer = client.get_json(
            WIKIPEDIA_API,
            {"action": "query", "titles": "|".join(chunk), "prop": "pageprops",
             "ppprop": "wikibase_item", "redirects": 1, "format": "json", "formatversion": 2},
        )  # fmt: skip
        q = answer.get("query", {})
        alias = {}
        for step in (q.get("normalized") or []) + (q.get("redirects") or []):
            alias[step["from"]] = step["to"]
        by_title = {
            p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in q.get("pages") or []
        }
        for t in chunk:
            final = t
            for _ in range(3):
                final = alias.get(final, final)
            if item := by_title.get(final):
                out[t] = item
    return out


def productions_for(client: PoliteClient, qids: Sequence[str]) -> dict[str, Production]:
    """QID -> Production, only for films and series."""
    out: dict[str, Production] = {}
    for chunk in _chunks(sorted(set(qids)), 50):
        answer = client.get_json(
            WIKIDATA_API,
            {"action": "wbgetentities", "ids": "|".join(chunk), "props": "labels|claims",
             "languages": "en|mul", "format": "json"},
        )  # fmt: skip
        for qid, ent in (answer.get("entities") or {}).items():
            production = parse_entity(qid, ent)
            if production:
                out[qid] = production
    return out


def _claim_values(ent: dict, prop: str) -> list:
    vals = []
    for c in (ent.get("claims") or {}).get(prop, []):
        v = (c.get("mainsnak") or {}).get("datavalue", {}).get("value")
        if v is not None:
            vals.append(v)
    return vals


def parse_entity(qid: str, ent: dict) -> Production | None:
    classes = [v.get("id") for v in _claim_values(ent, "P31") if isinstance(v, dict)]
    kinds = [FILM_CLASSES[c] for c in classes if c in FILM_CLASSES]
    labels = ent.get("labels") or {}
    # Many well-known titles now only have a "mul" (all languages) label.
    title = (labels.get("en") or labels.get("mul") or {}).get("value")
    if not kinds or not title:
        return None
    years = [
        int(v["time"][1:5]) for v in _claim_values(ent, "P577")
        if isinstance(v, dict) and v.get("time", "")[1:5].isdigit()
    ]  # fmt: skip
    return Production(
        title=title,
        type="series" if "series" in kinds else "film",
        year=min(years) if years else None,
        wikidata_qid=qid,
        source="wikidata",
        source_url=f"https://www.wikidata.org/wiki/{qid}",
    )


def article_wikitext(client: PoliteClient, qid: str) -> tuple[str, str] | None:
    """(article title, wikitext) of a Wikidata item's English article."""
    answer = client.get_json(
        WIKIDATA_API,
        {"action": "wbgetentities", "ids": qid, "props": "sitelinks", "sitefilter": "enwiki",
         "format": "json"},
    )  # fmt: skip
    link = (answer.get("entities", {}).get(qid, {}).get("sitelinks") or {}).get("enwiki")
    if not link:
        return None
    page = client.get_json(
        WIKIPEDIA_API,
        {"action": "parse", "page": link["title"], "prop": "wikitext", "redirects": 1,
         "format": "json", "formatversion": 2},
    )  # fmt: skip
    text = (page.get("parse") or {}).get("wikitext") or ""
    return link["title"], text


def shots_for_place(client: PoliteClient, place: dict) -> tuple[list[Shot], dict[str, Production]]:
    got = article_wikitext(client, place["wikidata_qid"])
    if not got:
        return [], {}
    title, text = got
    found = filming_sentences(text)
    if not found:
        return [], {}
    links = resolve_titles(client, sorted({t for _, ts in found for t in ts}))
    prods = productions_for(client, list(links.values()))
    url = "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")
    shots: dict[str, Shot] = {}
    for sentence, titles in found:
        for t in titles:
            q = links.get(t)
            if q in prods and q not in shots:
                shots[q] = Shot(
                    production_qid=q,
                    place_key=place["wikidata_qid"],
                    # A sentence naming several titles is the source, not a scene.
                    scene_note=plain(sentence) if len(titles) == 1 else None,
                    confidence=CONFIDENCE,
                    status="live",
                    source=SOURCE,
                    source_url=url,
                )
    return list(shots.values()), {q: prods[q] for q in shots}


def run(limit: int, countries: Sequence[str] = ("India",)) -> tuple[int, int]:
    done_path = OUT_DIR / "done.jsonl"
    done = {r["place_key"] for r in read_jsonl(done_path)} if done_path.exists() else set()
    places = [
        p for p in read_jsonl(PROCESSED_DIR / "places_merged.jsonl")
        if p.get("country") in countries and p.get("wikidata_qid")
        and p.get("precision") != "city" and p["wikidata_qid"] not in done
    ]  # fmt: skip
    places.sort(key=lambda p: -(p.get("popularity") or 0))
    batch = places[:limit]

    found = 0
    shots: list[dict] = []
    prods: dict[str, dict] = {}
    finished: list[dict] = []
    with PoliteClient(min_interval_s=1.0) as client:
        for i, place in enumerate(batch, 1):
            try:
                got, titles = shots_for_place(client, place)
            except Exception as err:  # one bad article must not stop the batch
                log.warning("Skipped %s: %s", place["name"], type(err).__name__)
                continue
            shots += [s.model_dump() for s in got]
            prods.update({q: p.model_dump() for q, p in titles.items()})
            finished.append({"place_key": place["wikidata_qid"], "shots": len(got)})
            found += len(got)
            if got:
                log.info("  %d/%d %s: %d titles", i, len(batch), place["name"], len(got))
            if len(finished) >= SAVE_EVERY:  # a long run can stop without losing work
                save(shots, prods, finished)
                shots, prods, finished = [], {}, []
    save(shots, prods, finished)
    return i if batch else 0, found


def save(shots: list[dict], prods: dict[str, dict], finished: list[dict]) -> None:
    """Add this run's finds to the output files, then mark the places done."""
    if not finished:
        return
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def old(name: str) -> list[dict]:
        path = OUT_DIR / name
        return list(read_jsonl(path)) if path.exists() else []

    write_jsonl(OUT_DIR / "shots.jsonl", [*old("shots.jsonl"), *shots])
    known = {p["wikidata_qid"]: p for p in old("productions.jsonl")}
    write_jsonl(OUT_DIR / "productions.jsonl", list({**prods, **known}.values()))
    write_jsonl(OUT_DIR / "done.jsonl", [*old("done.jsonl"), *finished])


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--limit", type=int, default=700, help="places to read this run")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    read, found = run(args.limit)
    print(f"Read {read} place articles: {found} filming spots found.")


if __name__ == "__main__":
    main()
