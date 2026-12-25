"""Other names of the titles we have, so Ask finds a film by any of them.

People type "K3G", "DDLJ" or "कभी खुशी कभी ग़म". Our catalogue holds one title
per film, sometimes only the English translation ("Sometimes Happiness
Sometimes Sadness..."). Wikidata lists the others: this step asks for the
label and aliases in English and the languages of Mumbai's films, and for the
name of the English Wikipedia article.

That article name also replaces a title that is only a translation, i.e. when
Wikidata doesn't use the same words anywhere in the article's name (see
better_title). Wikidata is CC0; about one request per 50 titles.

Run it:  uv run python -m data_pipeline.aliases
Output:  data/processed/aliases/aliases.jsonl
"""

from __future__ import annotations

import argparse
import logging
import re
import unicodedata
from collections.abc import Iterable, Sequence

from data_pipeline.config import PROCESSED_DIR
from data_pipeline.http import PoliteClient
from data_pipeline.io import write_jsonl

log = logging.getLogger(__name__)

OUT = PROCESSED_DIR / "aliases" / "aliases.jsonl"
PLACES_OUT = OUT.with_name("places.jsonl")
# What people in Mumbai say, where Wikidata doesn't list it.
NICKNAMES = {
    "Chhatrapati Shivaji Maharaj Terminus": ["CST", "CSMT", "CSTM", "VT", "Victoria Terminus"],
    "Bandra\u2013Worli Sea Link": ["Sea Link", "Bandra Sea Link", "Worli Sea Link"],
    "Bandra Kurla Complex": ["BKC"],
    "Marine Drive": ["Queen's Necklace"],
    "Girgaum Chowpatty": ["Chowpatty", "Chowpatty Beach", "Girgaon Chowpatty"],
    "Bandstand Promenade": ["Bandstand", "Bandra Bandstand"],
    "Castella de Aguada": ["Bandra Fort"],
    "Chhatrapati Shivaji Maharaj Vastu Sangrahalaya": ["Prince of Wales Museum", "CSMVS"],
    "Film City": ["Goregaon Film City", "Dadasaheb Phalke Chitranagari", "Filmcity"],
    "Jijamata Udyaan": ["Byculla Zoo", "Rani Bagh", "Mumbai Zoo"],
    "Sanjay Gandhi National Park": ["SGNP", "Borivali National Park"],
    "Bombay Stock Exchange": ["BSE"],
    "Lokmanya Tilak Terminus": ["LTT", "Kurla Terminus"],
    "Haji Ali Dargah": ["Haji Ali"],
}
API = "https://www.wikidata.org/w/api.php"
LANGS = ("en", "hi", "mr", "gu", "ur", "ta", "te")
PER_REQUEST = 50  # the API's limit for one call
MAX_NAMES = 40
MAX_LENGTH = 200


def split_title(title: str) -> tuple[str, int | None]:
    """'Bala (2019 film)' -> ('Bala', 2019): Wikipedia adds the brackets to tell
    articles apart. Brackets that are part of a name stay."""
    m = re.fullmatch(r"(.+?)\s*\((?:(\d{4})\s+)?(?:\w+ )?(?:film|series|TV series)\)", title, re.I)
    return (m[1], int(m[2]) if m[2] else None) if m else (title, None)


def article_name(title: str) -> str:
    """'Don (2006 Hindi film)' -> 'Don'."""
    return re.sub(r"\s*\([^()]*\)$", "", title).strip()


def key(name: str) -> str:
    """Letters and digits only, as ask_key() in the database."""
    folded = unicodedata.normalize("NFKC", name).casefold().replace("\u093c", "")  # nukta
    return "".join(ch for ch in folded if ch.isalnum() or unicodedata.category(ch) in ("Mn", "Mc"))


def names_of(entity: dict) -> tuple[list[str], str | None]:
    """(every name, the English Wikipedia article's name)."""
    article = ((entity.get("sitelinks") or {}).get("enwiki") or {}).get("title")
    article = article_name(article) if article else None
    found = [article] if article else []
    for lang in LANGS:
        label = (entity.get("labels") or {}).get(lang)
        found += [label["value"]] if label else []
        found += [a["value"] for a in (entity.get("aliases") or {}).get(lang, [])]
    out: dict[str, str] = {}
    for name in (" ".join(n.split()) for n in found):
        if 2 <= len(name) <= MAX_LENGTH and key(name):
            out.setdefault(key(name), name)
    return list(out.values())[:MAX_NAMES], article


def better_title(title: str, article: str | None) -> str:
    """The article's name when our title shares no word with it (a translation)."""
    if not article:
        return title
    words = [set(re.findall(r"\w+", t.casefold())) for t in (title, article)]
    if words[0] & words[1] or key(title) == key(article):
        return title
    return article


def fetch(client: PoliteClient, qids: Sequence[str]) -> Iterable[dict]:
    for i in range(0, len(qids), PER_REQUEST):
        answer = client.get_json(
            API,
            {
                "action": "wbgetentities",
                "ids": "|".join(qids[i : i + PER_REQUEST]),
                "props": "labels|aliases|sitelinks",
                "languages": "|".join(LANGS),
                "sitefilter": "enwiki",
                "format": "json",
            },
        )
        for qid, entity in (answer.get("entities") or {}).items():
            names, article = names_of(entity)
            if names:
                yield {"wikidata_qid": qid, "names": names, "article": article}


def filmed_titles() -> list[str]:
    """The titles the next load will put on the website."""
    from data_pipeline.load import read_catalog  # load uses better_title from here

    return sorted(p.wikidata_qid for p in read_catalog().productions if p.wikidata_qid)


def our_places() -> list[str]:
    from data_pipeline.load import read_catalog

    return sorted(p.wikidata_qid for p in read_catalog().places if p.wikidata_qid)


def main(argv: Sequence[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    qids = filmed_titles()
    with PoliteClient(min_interval_s=1.0) as client:
        rows = list(fetch(client, qids))
        places = list(fetch(client, our_places()))
    if qids and not rows:
        print("Wikidata gave no names; keeping the ones we have.")
        return 1
    n = write_jsonl(OUT, rows)
    if places:  # an empty answer keeps the names we have
        write_jsonl(PLACES_OUT, places)
    print(f"Names for {n} of {len(qids)} titles and {len(places)} places")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
