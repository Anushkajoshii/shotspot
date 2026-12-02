from data_pipeline.commons import (
    clean_author,
    clean_html,
    licence_allowed,
    parse_pages,
    shows_the_place,
    strip_tracking,
)


def page(pid, licence, mime="image/jpeg", w=2000, h=1500, artist="<a href='x'>Jane</a>"):
    return {
        "pageid": pid,
        "title": f"File:Photo {pid}.jpg",
        "imageinfo": [
            {
                "url": f"https://upload.wikimedia.org/{pid}.jpg",
                "thumburl": f"https://upload.wikimedia.org/thumb/{pid}.jpg",
                "mime": mime,
                "width": w,
                "height": h,
                "extmetadata": {
                    "LicenseShortName": {"value": licence},
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"},
                    "Artist": {"value": artist},
                },
            }
        ],
    }


def test_only_free_licences_pass():
    for ok in ["CC BY-SA 4.0", "CC BY 2.0", "CC0", "Public domain", "PD-self"]:
        assert licence_allowed(ok), ok
    for bad in ["CC BY-NC 2.0", "CC BY-NC-SA 3.0", "CC BY-ND 4.0", "", "Fair use"]:
        assert not licence_allowed(bad), bad


def test_clean_html_strips_links():
    assert clean_html("<a href='u'>Jane &amp; Co</a>") == "Jane & Co"


def test_parse_pages_filters_and_records_credit():
    pages = [
        page(1, "CC BY-SA 4.0"),
        page(2, "CC BY-NC 2.0"),  # non-commercial -> out
        page(3, "CC0", mime="image/svg+xml"),  # not a photo -> out
        page(4, "CC0", w=300, h=200),  # too small -> out
        {"pageid": 5, "title": "File:missing.jpg"},  # no imageinfo -> out
    ]
    photos = parse_pages(pages, "Q200")
    assert [p.commons_id for p in photos] == [1]
    assert photos[0].author == "Jane"
    assert photos[0].url.endswith("/thumb/1.jpg")
    assert photos[0].file_name == "Photo 1.jpg"


def test_tracking_params_are_removed():
    url = "https://upload.wikimedia.org/a.jpg?utm_source=commons&utm_campaign=x&width=5"
    assert strip_tracking(url) == "https://upload.wikimedia.org/a.jpg?width=5"


def test_clean_author_never_repeats_an_email():
    assert clean_author("KenWalker kgw@lunar.ca") == "KenWalker"
    assert clean_author("Gary B. Edstrom <gedstrom@pacbell.net>") == "Gary B. Edstrom"
    assert "@" not in clean_author("Frederick Noronha fredericknoronha1@gmail.com from Goa, India")


def test_clean_author_tidies_commons_wording():
    assert clean_author("Ranga27 ( talk )") == "Ranga27"
    assumed = "No machine-readable author provided. Aam422~commonswiki assumed"
    assert clean_author(f"{assumed} (based on copyright claims).") == "Aam422"
    long = clean_author("This image was produced by me, David Castor. " + "word " * 60)
    assert (
        len(long) <= 121 and long.endswith("…") and long.startswith("This image was produced by me")
    )
    assert clean_author("Jane Doe") == "Jane Doe"


def test_files_that_dont_show_the_place_are_left_out():
    for name in ("File:Plaque outside Se Cathedral, Old Goa.jpg",
                 "File:Ford B1961 NLGRF photo contact sheet (1976).jpg",
                 "File:Map of Marine Drive.png", "File:Ticket to the Taj Mahal.jpg"):  # fmt: skip
        assert not shows_the_place(name), name
    for name in ("File:Gateway of India at dusk.jpg", "File:Marine Drive skyline.jpg",
                 "File:Staircase inside Mehrangarh.jpg"):  # fmt: skip
        assert shows_the_place(name), name


class FakeCommons:
    """Answers categoryinfo and subcategory queries from a dict of categories."""

    def __init__(self, cats: dict[str, tuple[int, list[str]]]):
        self.cats = cats

    def get_json(self, url, params):
        if params.get("prop") == "categoryinfo":
            pages = []
            for t in params["titles"].split("|"):
                name = t.removeprefix("Category:")
                if name in self.cats:
                    files, subs = self.cats[name]
                    pages.append(
                        {"title": t, "categoryinfo": {"files": files, "subcats": len(subs)}}
                    )
                else:
                    pages.append({"title": t, "missing": True})
            return {"query": {"pages": pages}}
        name = params["cmtitle"].removeprefix("Category:")
        subs = self.cats[name][1]
        return {"query": {"categorymembers": [{"title": f"Category:{s}"} for s in subs]}}


def _place(cat):
    from data_pipeline.models import Place

    return Place(name="Marine Drive", city="Mumbai", country="India", lat=0, lon=0,
                 precision="spot", commons_category=cat, wikidata_qid="Q1", source="t")  # fmt: skip


def test_an_empty_wikidata_category_falls_back_to_name_and_city():
    from data_pipeline.commons import categories_for

    fake = FakeCommons({"Marine Drive": (0, []), "Marine Drive, Mumbai": (169, ["Sunsets at it"])})
    assert categories_for(fake, _place("Marine Drive"), need=20) == ["Marine Drive, Mumbai"]


def test_few_files_add_subcategories_about_the_place_only():
    from data_pipeline.commons import categories_for

    subs = [
        "Marine Drive at night", "Replicas of Marine Drive", "Maps of Marine Drive", "Sunsets",
        "James Caan", "Burials at Marine Drive", "Events at Marine Drive",
    ]  # fmt: skip
    fake = FakeCommons({"Marine Drive": (3, subs)})
    # Not replicas or maps, not a person or burials or events filed there, and
    # not a subcategory that doesn't name the place at all.
    assert categories_for(fake, _place("Marine Drive"), need=20) == [
        "Marine Drive", "Marine Drive at night"
    ]  # fmt: skip


def test_no_category_at_all_gives_nothing():
    from data_pipeline.commons import categories_for

    assert categories_for(FakeCommons({}), _place(None), need=20) == []


def test_the_home_page_samples_are_never_reference_photos():
    from data_pipeline.commons import SAMPLE_IDS

    assert len(SAMPLE_IDS) >= 3
    sample = next(iter(SAMPLE_IDS))
    assert [p.commons_id for p in parse_pages([page(sample, "CC0"), page(1, "CC0")], "Q1")] == [1]
