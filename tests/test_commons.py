from data_pipeline.commons import clean_html, licence_allowed, parse_pages, strip_tracking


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
