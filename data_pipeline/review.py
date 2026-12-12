"""The review queue: approve or reject suggested filming spots.

    make review                      # go through the queue, one item at a time
    make review ARGS=list            # just show what's waiting

What waits for review:
- visitor suggestions from the "Add a spot" page (POST /submit);
- filming spots found in articles that don't match a place we know;
- spots found in articles with less than 80% confidence (pending shots);
- frame-to-film proposals: a visitor said which film a frame is from, after
  the model named its spot with confidence (ADR-031). Accept one by picking
  the title; the spot is the one the model named.

Approving a suggestion needs a known title and a place. If the place is new,
create it right there with its coordinates (from OpenStreetMap or Google
Maps). Approved spots go live straight away (status 'live'); rejected ones
never appear. Nothing is ever deleted: each decision is recorded with a time
and an optional note.

Runs with SUPABASE_DB_URL (admin access), so it's for the project owner only.
Text from visitors is shown with control characters removed, so a suggestion
can't hide or fake anything in your terminal.

Scriptable commands (for one-off fixes):
    accept SUBMISSION_ID --production ID --place ID
    accept SUBMISSION_ID --production ID --new-place "Name" --lat 34.1 --lon -118.2
    reject SUBMISSION_ID [--note TEXT]
    approve-shot SHOT_ID / reject-shot SHOT_ID
    accept-frame FRAME_ID --production ID / reject-frame FRAME_ID [--note TEXT]
"""

from __future__ import annotations

import argparse
import os
import sys
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from data_pipeline.config import CITIES, ROOT

CITY_COUNTRY = {c.name: c.country for c in CITIES}


# Characters that reorder text on screen (they could make a suggestion look
# like something else), written as code points.
BIDI = {chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))}


def safe(text: object, max_len: int = 300) -> str:
    """Printable, single-line text: no control or text-direction characters."""
    s = "".join(
        " " if ch.isspace() else ch
        for ch in str(text)
        if ch.isspace() or (unicodedata.category(ch)[0] != "C" and ch not in BIDI)
    )
    s = " ".join(s.split())
    return s if len(s) <= max_len else s[: max_len - 1] + "…"


@dataclass
class Item:
    kind: str  # "submission", "shot" or "frame"
    id: int
    title: str
    place: str
    city: str | None
    origin: str
    link: str | None
    note: str | None
    added: str


def pending(conn) -> list[Item]:
    subs = conn.execute(
        """select id, production_text, place_text, city, origin, link, note, added_at::date::text
           from submissions where status = 'pending' order by added_at, id"""
    ).fetchall()
    shots = conn.execute(
        """select s.id, pr.title, p.name, p.city, s.source, s.source_url, s.scene_note,
                  s.added_at::date::text
           from shots s join productions pr on pr.id = s.production_id
           join places p on p.id = s.place_id
           where s.status = 'pending_review' order by s.added_at, s.id"""
    ).fetchall()
    frames = conn.execute(
        """select f.id, f.title_text, coalesce(p.name, f.place_key), p.city,
                  'visitor frame, model ' || round(f.confidence * 100) || '% sure ('
                    || f.model_version || ')',
                  null, null, f.created_at::date::text
           from frame_links f left join places p on p.wikidata_qid = f.place_key
           where f.status = 'pending' order by f.created_at, f.id"""
    ).fetchall()
    return (
        [Item("submission", *r) for r in subs]
        + [Item("shot", *r) for r in shots]
        + [Item("frame", *r) for r in frames]
    )


def like(text: str) -> str:
    """A LIKE pattern that matches `text` literally anywhere (% and _ escaped)."""
    escaped = text.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def candidates(conn, item: Item, limit: int = 5) -> tuple[list[tuple], list[tuple]]:
    """Titles and places that might be the ones a suggestion means."""
    titles = conn.execute(
        """select id, title, year, type from productions where lower(title) like %s
           order by (lower(title) = lower(%s)) desc, year desc nulls last limit %s""",
        (like(item.title), item.title, limit),
    ).fetchall()
    places = conn.execute(
        """select id, name, city from places where lower(name) like %s
             and (%s::text is null or lower(city) = lower(%s))
           order by (lower(name) = lower(%s)) desc, popularity desc limit %s""",
        (like(item.place), item.city, item.city, item.place, limit),
    ).fetchall()
    return titles, places


def create_place(
    conn, name: str, city: str, lat: float, lon: float, country: str | None = None
) -> int:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("lat must be -90..90 and lon -180..180")
    country = country or CITY_COUNTRY.get(city)
    if not country:
        raise ValueError(f"unknown country for {city!r}; pass --country")
    return conn.execute(
        """insert into places (name, city, country, geom, precision, source)
           values (%s, %s, %s, st_setsrid(st_makepoint(%s, %s), 4326)::geography, 'spot', 'review')
           returning id""",
        (safe(name, 200), safe(city, 60), country, lon, lat),
    ).fetchone()[0]


def accept(
    conn, submission_id: int, production_id: int, place_id: int, note: str | None = None
) -> int:
    """Approve a suggestion: its spot goes live. Returns the shot id."""
    row = conn.execute(
        "select origin, link, note from submissions where id = %s and status = 'pending'",
        (submission_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"no pending submission {submission_id}")
    origin, link, _ = row
    if not conn.execute("select 1 from productions where id = %s", (production_id,)).fetchone():
        raise ValueError(f"no production {production_id}")
    if not conn.execute("select 1 from places where id = %s", (place_id,)).fetchone():
        raise ValueError(f"no place {place_id}")
    source = "community" if origin == "visitor" else "wikipedia+groq"
    shot = conn.execute(
        """insert into shots (production_id, place_id, scene_note, confidence, status,
                              source, source_url)
           values (%s, %s, %s, 1.0, 'live', %s, %s)
           on conflict (production_id, place_id, episode, timestamp_s)
           do update set status = 'live'
           returning id""",
        (production_id, place_id, None, source, link),
    ).fetchone()[0]
    conn.execute(
        """update submissions set status = 'accepted', production_id = %s, place_id = %s,
                  reviewed_at = now(), review_note = %s where id = %s""",
        (production_id, place_id, note, submission_id),
    )
    return shot


def reject(conn, submission_id: int, note: str | None = None) -> None:
    done = conn.execute(
        """update submissions set status = 'rejected', reviewed_at = now(), review_note = %s
           where id = %s and status = 'pending' returning id""",
        (note, submission_id),
    ).fetchone()
    if done is None:
        raise ValueError(f"no pending submission {submission_id}")


def set_shot(conn, shot_id: int, status: str) -> None:
    done = conn.execute(
        "update shots set status = %s where id = %s and status = 'pending_review' returning id",
        (status, shot_id),
    ).fetchone()
    if done is None:
        raise ValueError(f"no pending shot {shot_id}")


def accept_frame(conn, frame_id: int, production_id: int, note: str | None = None) -> int:
    """A frame-to-film proposal is right: the film goes live at the spot the
    model named. Returns the shot id."""
    row = conn.execute(
        """select f.place_key, f.confidence, p.id from frame_links f
           left join places p on p.wikidata_qid = f.place_key
           where f.id = %s and f.status = 'pending'""",
        (frame_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"no pending frame proposal {frame_id}")
    place_key, confidence, place_id = row
    if place_id is None:
        raise ValueError(f"spot {place_key} isn't in the catalogue any more")
    if not conn.execute("select 1 from productions where id = %s", (production_id,)).fetchone():
        raise ValueError(f"no production {production_id}")
    shot = conn.execute(
        """insert into shots (production_id, place_id, scene_note, confidence, status, source)
           values (%s, %s, 'Matched from a visitor''s film frame, checked by a person',
                   %s, 'live', 'frame-match')
           on conflict (production_id, place_id, episode, timestamp_s)
           do update set status = 'live'
           returning id""",
        (production_id, place_id, round(float(confidence), 3)),
    ).fetchone()[0]
    conn.execute(
        """update frame_links set status = 'accepted', production_id = %s, shot_id = %s,
                  reviewed_at = now(), note = %s where id = %s""",
        (production_id, shot, note, frame_id),
    )
    return shot


def reject_frame(conn, frame_id: int, note: str | None = None) -> None:
    """Wrong film or wrong spot. The embedding goes: nothing more to learn from it."""
    done = conn.execute(
        """update frame_links set status = 'rejected', embedding = null, reviewed_at = now(),
                  note = %s where id = %s and status = 'pending' returning id""",
        (note, frame_id),
    ).fetchone()
    if done is None:
        raise ValueError(f"no pending frame proposal {frame_id}")


# ---- Terminal ---------------------------------------------------------------------------


def show(item: Item) -> str:
    lines = [
        f"[{item.kind} {item.id}] {safe(item.title, 120)} @ {safe(item.place, 120)}"
        + (f", {safe(item.city, 60)}" if item.city else ""),
        f"   from: {item.origin}, {item.added}",
    ]
    if item.link:
        lines.append(f"   link: {safe(item.link, 200)}")
    if item.note:
        lines.append(f"   note: {safe(item.note, 300)}")
    return "\n".join(lines)


def walk(
    conn, ask: Callable[[str], str] = input, say: Callable[[str], None] = print
) -> dict[str, int]:
    """Go through the queue. Each decision is saved immediately."""
    counts = {"accepted": 0, "rejected": 0, "skipped": 0}
    items = pending(conn)
    if not items:
        say("The queue is empty.")
        return counts
    say(f"{len(items)} waiting.\n")
    for item in items:
        say(show(item))
        if item.kind == "shot":
            answer = ask("   [a]pprove, [r]eject, [s]kip, [q]uit? ").strip().lower()
            if answer == "q":
                break
            if answer in ("a", "r"):
                with conn.transaction():
                    set_shot(conn, item.id, "live" if answer == "a" else "rejected")
                counts["accepted" if answer == "a" else "rejected"] += 1
            else:
                counts["skipped"] += 1
            continue
        if item.kind == "frame":
            titles, _ = candidates(conn, item)
            for i, t in enumerate(titles, 1):
                say(f"   title {i}: {safe(t[1], 100)} ({t[2] or '?'}, {t[3]}) #{t[0]}")
            answer = ask("   accept as title number, [r]eject, [s]kip, [q]uit? ").strip().lower()
            if answer == "q":
                break
            try:
                if answer == "r":
                    with conn.transaction():
                        reject_frame(conn, item.id, ask("   note (optional): ").strip() or None)
                    counts["rejected"] += 1
                elif answer.isdigit() and titles:
                    with conn.transaction():
                        accept_frame(conn, item.id, titles[int(answer) - 1][0])
                    counts["accepted"] += 1
                    say("   live.")
                else:
                    counts["skipped"] += 1
            except (ValueError, IndexError) as err:
                say(f"   not saved: {safe(err)}")
                counts["skipped"] += 1
            continue
        titles, places = candidates(conn, item)
        for i, t in enumerate(titles, 1):
            say(f"   title {i}: {safe(t[1], 100)} ({t[2] or '?'}, {t[3]}) #{t[0]}")
        for i, p in enumerate(places, 1):
            say(f"   place {i}: {safe(p[1], 100)}, {safe(p[2], 60)} #{p[0]}")
        answer = ask(
            "   accept as 'TITLE PLACE' numbers (e.g. 1 2), 'TITLE new LAT LON' for a new place,\n"
            "   [r]eject, [s]kip, [q]uit? "
        ).strip()
        if answer.lower() == "q":
            break
        if answer.lower() == "r":
            with conn.transaction():
                reject(conn, item.id, ask("   note (optional): ").strip() or None)
            counts["rejected"] += 1
            continue
        parts = answer.split()
        try:
            if len(parts) == 2 and titles and places:
                prod, place = titles[int(parts[0]) - 1][0], places[int(parts[1]) - 1][0]
                with conn.transaction():
                    accept(conn, item.id, prod, place)
            elif len(parts) == 4 and parts[1].lower() == "new" and titles:
                prod = titles[int(parts[0]) - 1][0]
                with conn.transaction():
                    place = create_place(
                        conn, item.place, item.city or "", float(parts[2]), float(parts[3])
                    )
                    accept(conn, item.id, prod, place)
            else:
                counts["skipped"] += 1
                continue
        except (ValueError, IndexError) as err:
            say(f"   not saved: {safe(err)}")
            counts["skipped"] += 1
            continue
        counts["accepted"] += 1
        say("   live.")
    say(
        f"\nDone: {counts['accepted']} accepted, {counts['rejected']} rejected, "
        f"{counts['skipped']} skipped."
    )
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("list")
    a = sub.add_parser("accept")
    a.add_argument("id", type=int)
    a.add_argument("--production", type=int, required=True)
    a.add_argument("--place", type=int)
    a.add_argument("--new-place")
    a.add_argument("--city")
    a.add_argument("--country")
    a.add_argument("--lat", type=float)
    a.add_argument("--lon", type=float)
    a.add_argument("--note")
    r = sub.add_parser("reject")
    r.add_argument("id", type=int)
    r.add_argument("--note")
    for name in ("approve-shot", "reject-shot"):
        sub.add_parser(name).add_argument("id", type=int)
    af = sub.add_parser("accept-frame")
    af.add_argument("id", type=int)
    af.add_argument("--production", type=int, required=True)
    af.add_argument("--note")
    rf = sub.add_parser("reject-frame")
    rf.add_argument("id", type=int)
    rf.add_argument("--note")
    args = parser.parse_args(argv)

    import psycopg
    from dotenv import dotenv_values

    url = os.environ.get("SUPABASE_DB_URL") or dotenv_values(ROOT / ".env").get("SUPABASE_DB_URL")
    if not url:
        print("Set SUPABASE_DB_URL in .env first.")
        return 1
    try:
        with psycopg.connect(url, connect_timeout=15) as conn:
            conn.autocommit = True  # each decision is its own transaction
            if args.cmd in (None, "review"):
                walk(conn)
            elif args.cmd == "list":
                items = pending(conn)
                print("\n".join(show(i) for i in items) or "The queue is empty.")
            elif args.cmd == "accept":
                with conn.transaction():
                    place = args.place
                    if place is None:
                        if args.new_place is None or args.lat is None or args.lon is None:
                            parser.error("give --place ID, or --new-place NAME --lat LAT --lon LON")
                        place = create_place(
                            conn, args.new_place, args.city or "", args.lat, args.lon, args.country
                        )
                    shot = accept(conn, args.id, args.production, place, args.note)
                print(f"Accepted: spot {shot} is live.")
            elif args.cmd == "accept-frame":
                with conn.transaction():
                    shot = accept_frame(conn, args.id, args.production, args.note)
                print(f"Accepted: link {shot} is live.")
            elif args.cmd == "reject-frame":
                with conn.transaction():
                    reject_frame(conn, args.id, args.note)
                print("Rejected.")
            elif args.cmd == "reject":
                with conn.transaction():
                    reject(conn, args.id, args.note)
                print("Rejected.")
            else:
                with conn.transaction():
                    set_shot(conn, args.id, "live" if args.cmd == "approve-shot" else "rejected")
                print("Done.")
    except ValueError as err:
        print(f"Not saved: {safe(err)}")
        return 1
    except psycopg.Error as err:
        print(f"Database error: {type(err).__name__}. Nothing was changed.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
