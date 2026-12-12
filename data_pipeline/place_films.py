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

Hindi, Marathi and Gujarati articles (build plan M17, ADR-032) are read the
same way, with each language's own filming words and sentence ends. Titles
there are rarely in italics, so any link in a filming sentence counts, but
only if Wikidata says it's a film or series: that also matches names across
scripts. Those spots wait for review ("pending_review") until the keyword
lists have been checked by native speakers.

Run it:  uv run python -m data_pipeline.place_films --limit 700 [--lang hi]
Output:  data/processed/place_films[_<lang>]/{shots,productions,done}.jsonl
"""

from __future__ import annotations

import argparse
import logging
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from data_pipeline.config import PROCESSED_DIR, city_dir
from data_pipeline.http import PoliteClient
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.models import Production, Shot

log = logging.getLogger(__name__)

OUT_DIR = PROCESSED_DIR / "place_films"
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


@dataclass(frozen=True)
class Lang:
    code: str
    filmed: re.Pattern
    not_here: re.Pattern
    live: bool  # English spots go live (ADR-009); the others wait for review


# Hindi and Marathi share Devanagari; Gujarati has its own script. Sentences end
# with the danda (।) or a full stop. Words: filmed / filming / shooting / pictured.
LANGS: dict[str, Lang] = {
    "en": Lang("en", FILMED, NOT_HERE, live=True),
    "hi": Lang(
        "hi",
        re.compile(
            r"फ़िल्मा(या|ए|ई|ने|ंकन)|फिल्मा(या|ए|ई|ने|ंकन)|शूटिंग|शूट (किया|की|किए|हुई|हुआ)|"
            r"चित्रित|चित्रांकन|लोकेशन"
        ),
        re.compile(r"गोली|हत्या|रद्द|अनुमति नहीं|मना कर|सेट बनाया|प्रतिकृति"),
        live=False,
    ),
    "mr": Lang(
        "mr",
        re.compile(r"चित्रीकरण|चित्रिकरण|चित्रित|शूटिंग|शुटिंग|चित्रण"),
        re.compile(r"गोळी|हत्या|रद्द|परवानगी नाकार|सेट उभार|प्रतिकृती"),
        live=False,
    ),
    "gu": Lang(
        "gu",
        re.compile(r"ફિલ્માંકન|ફિલ્માવ|શૂટિંગ|શુટિંગ|ચિત્રીકરણ|ચિત્રાંકન"),
        re.compile(r"ગોળી|હત્યા|રદ|પરવાનગી નકાર|સેટ બનાવ|પ્રતિકૃતિ"),
        live=False,
    ),
    # Wave-2 cities (ADR-035): Hyderabad's Telugu, Chennai's Tamil.
    "te": Lang(
        "te",
        re.compile(r"చిత్రీకరణ|చిత్రీకరించ|చిత్రీకరిం|షూటింగ్|షూట్ చేశ"),
        re.compile(r"హత్య|కాల్పు|రద్దు|అనుమతి నిరాకరి|సెట్ వేశ|సెట్ నిర్మి|ప్రతిరూప"),
        live=False,
    ),
    "ta": Lang(
        "ta",
        re.compile(r"படமாக்க|படம்பிடிக்க|படப்பிடிப்பு|ஷூட்டிங்"),
        re.compile(r"கொலை|துப்பாக்கி|ரத்து|அனுமதி மறு|செட் அமை|செட் போட"),
        live=False,
    ),
}
INDIC_SENTENCE_END = re.compile(r"(?<=[।॥.!?])\s+")
ANY_LINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
NOT_AN_ARTICLE = re.compile(
    r"^\s*(file|image|category|चित्र|श्रेणी|वर्ग|ચિત્ર|શ્રેણી|దస్త్రం|వర్గం|బొమ్మ|படிமம்|பகுப்பு)\s*:",
    re.I,
)


def wikipedia_api(lang: str) -> str:
    return f"https://{lang}.wikipedia.org/w/api.php"


def split_sentences(para: str, end: re.Pattern = SENTENCE_END) -> list[str]:
    """Sentences of a paragraph, never split inside a [[link]] or after "Mr."."""
    links: list[str] = []

    def hide(m: re.Match) -> str:
        links.append(m.group(0))
        return f"\x00{len(links) - 1}\x00"

    pieces: list[str] = []
    for piece in end.split(LINK.sub(hide, para)):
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


def filming_sentences(wikitext: str, lang: str = "en") -> list[tuple[str, list[str]]]:
    """(sentence, linked titles) for sentences that say something was shot here.

    English: italic links only (films are written in italics). Other languages:
    any article link; Wikidata decides later whether it is a film or series."""
    rules = LANGS[lang]
    end = SENTENCE_END if lang == "en" else INDIC_SENTENCE_END
    out = []
    for para in clean_wikitext(wikitext).split("\n"):
        para = para.strip().lstrip("*#:; ")
        if not para or para.startswith(("==", "[[File:", "[[Image:", "|", "!")):
            continue
        for sentence in (c for s in split_sentences(para, end) for c in s.split(";")):
            # Clause by clause: "filmed here for X; represented in Y, though
            # permission to film was denied" keeps X and drops Y.
            if not rules.filmed.search(sentence) or rules.not_here.search(sentence):
                continue
            if lang == "en":
                titles = [(a or b).strip() for a, b in ITALIC_LINK.findall(sentence)]
            else:
                titles = [
                    t.strip() for t in ANY_LINK.findall(sentence) if not NOT_AN_ARTICLE.match(t)
                ]
            if titles:
                out.append((sentence, list(dict.fromkeys(titles))))
    return out


def _chunks(items: Sequence[str], n: int) -> Iterable[Sequence[str]]:
    for i in range(0, len(items), n):
        yield items[i : i + n]


def resolve_titles(client: PoliteClient, titles: Sequence[str], lang: str = "en") -> dict[str, str]:
    """Wikipedia title -> Wikidata QID (following redirects)."""
    out: dict[str, str] = {}
    for chunk in _chunks(list(titles), 50):
        answer = client.get_json(
            wikipedia_api(lang),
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
             "languages": "en|mul|hi|mr|gu", "format": "json"},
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


def article_wikitext(client: PoliteClient, qid: str, lang: str = "en") -> tuple[str, str] | None:
    """(article title, wikitext) of a Wikidata item's article in one language."""
    site = f"{lang}wiki"
    answer = client.get_json(
        WIKIDATA_API,
        {"action": "wbgetentities", "ids": qid, "props": "sitelinks", "sitefilter": site,
         "format": "json"},
    )  # fmt: skip
    link = (answer.get("entities", {}).get(qid, {}).get("sitelinks") or {}).get(site)
    if not link:
        return None
    page = client.get_json(
        wikipedia_api(lang),
        {"action": "parse", "page": link["title"], "prop": "wikitext", "redirects": 1,
         "format": "json", "formatversion": 2},
    )  # fmt: skip
    text = (page.get("parse") or {}).get("wikitext") or ""
    return link["title"], text


def shots_for_place(
    client: PoliteClient, place: dict, lang: str = "en"
) -> tuple[list[Shot], dict[str, Production]]:
    rules = LANGS[lang]
    got = article_wikitext(client, place["wikidata_qid"], lang)
    if not got:
        return [], {}
    title, text = got
    found = filming_sentences(text, lang)
    if not found:
        return [], {}
    links = resolve_titles(client, sorted({t for _, ts in found for t in ts}), lang)
    prods = productions_for(client, list(links.values()))
    url = f"https://{lang}.wikipedia.org/wiki/" + title.replace(" ", "_")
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
                    confidence=CONFIDENCE if rules.live else 0.7,
                    status="live" if rules.live else "pending_review",
                    source=SOURCE if lang == "en" else f"{SOURCE}-{lang}",
                    source_url=url,
                )
    return list(shots.values()), {q: prods[q] for q in shots}


def out_dir(lang: str = "en", city: str | None = None):
    """Mumbai's finds sit beside the catalogue; a wave-2 city's in its own folder."""
    base = OUT_DIR if city in (None, "mumbai") else city_dir(city) / OUT_DIR.name
    return base if lang == "en" else base.with_name(f"place_films_{lang}")


def run(
    limit: int, countries: Sequence[str] = ("India",), lang: str = "en", city: str | None = None
) -> tuple[int, int]:
    folder = out_dir(lang, city)
    done_path = folder / "done.jsonl"
    done = {r["place_key"] for r in read_jsonl(done_path)} if done_path.exists() else set()
    source = (
        PROCESSED_DIR / "places_merged.jsonl"
        if city in (None, "mumbai")
        else city_dir(city) / "places.jsonl"
    )
    places = [
        p for p in read_jsonl(source)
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
                got, titles = shots_for_place(client, place, lang)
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
                save(shots, prods, finished, folder)
                shots, prods, finished = [], {}, []
    save(shots, prods, finished, folder)
    return i if batch else 0, found


def save(shots: list[dict], prods: dict[str, dict], finished: list[dict], folder=OUT_DIR) -> None:
    """Add this run's finds to the output files, then mark the places done."""
    if not finished:
        return
    folder.mkdir(parents=True, exist_ok=True)

    def old(name: str) -> list[dict]:
        path = folder / name
        return list(read_jsonl(path)) if path.exists() else []

    write_jsonl(folder / "shots.jsonl", [*old("shots.jsonl"), *shots])
    known = {p["wikidata_qid"]: p for p in old("productions.jsonl")}
    write_jsonl(folder / "productions.jsonl", list({**prods, **known}.values()))
    write_jsonl(folder / "done.jsonl", [*old("done.jsonl"), *finished])


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--limit", type=int, default=700, help="places to read this run")
    parser.add_argument("--lang", choices=sorted(LANGS), default="en")
    parser.add_argument("--city", help="a wave-2 city's spots (default: the catalogue)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    read, found = run(args.limit, lang=args.lang, city=args.city)
    print(f"Read {read} {args.lang} place articles: {found} filming spots found.")


if __name__ == "__main__":
    main()
