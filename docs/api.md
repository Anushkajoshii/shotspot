# API reference

The model API runs on Google Cloud Run. Interactive docs are at `/docs` on the live API.

Base URL: shown in the README once deployed (`https://shotspot-api-<id>.asia-south1.run.app`).

## `POST /recognise`

Find the filming spot in a photo.

**Request:** `multipart/form-data`

| Field | Required | Notes |
|---|---|---|
| `image` | yes | JPEG, PNG or WebP, up to 8 MB |
| `lat`, `lon` | no | Where the photo was taken. Narrows the search to places within about 2 km |

```bash
curl -F image=@gateway.jpg -F lat=18.922 -F lon=72.835 $SHOTSPOT_API/recognise
```

**Response:**

```json
{
  "status": "match",
  "upload_id": "1f0c6b5e-...",
  "model_version": "dinov2-small-20261128",
  "place": {
    "key": "Q864862", "name": "Gateway of India", "city": "Mumbai", "country": "India",
    "lat": 18.9218, "lon": 72.8347, "precision": "spot", "wikidata_qid": "Q864862",
    "photo": {"url": "...", "author": "...", "licence": "CC BY-SA 4.0", "source_url": "..."}
  },
  "confidence": 0.84,
  "alternatives": [{"place": {"...": "..."}, "similarity": 0.78}],
  "productions": [{"title": "...", "type": "film", "year": 2004, "wikidata_qid": "..."}],
  "productions_total": 12,
  "used_gps": true,
  "latency_ms": 230
}
```

`confidence` is the **probability that the answer is right**, calibrated on held-out photos (ml/calibrate.py). ShotSpot only answers when it's at least as high as the threshold chosen for 80% right answers. `similarity` on alternatives is the raw image similarity, not a probability.

When the photo doesn't look like any known spot, `status` is `"not_known"`, and `place`, `alternatives` and `productions` are empty. ShotSpot never guesses where an unknown photo was taken (ADR-004).

## `POST /ask`

A question about filming locations, answered **only from the database**.

```json
{"question": "Where was Squid Game shot?"}
```

```json
{
  "status": "answered",
  "understood": {"production": "Squid Game", "person": null, "place": null, "city": null, "type": "series"},
  "results": [
    {"production_id": 7, "title": "Squid Game", "type": "series", "year": 2021,
     "place_id": 3, "place_name": "Seoul", "city": "Seoul", "country": "South Korea",
     "lat": 37.5, "lon": 126.9, "precision": "city", "scene_note": null,
     "person_name": null, "source_url": "https://www.wikidata.org/wiki/..."}
  ]
}
```

`status` is `not_in_shotspot` (with no results) when nothing matches.

How it works (ADR-009):

1. A Groq model (`openai/gpt-oss-20b`) turns the question into filters: a
   title, a person, a place, one of the five cities and a type. The question
   is sent as quoted data, and the answer must match a strict JSON schema;
   links and markup are dropped. The model never writes the answer and never
   sees any data, so it can't invent a location or leak anything.
2. `ask_search` in Supabase (`db/migrations/0009`) finds matching **live**
   spots. The API calls it with the **public** key, so Row Level Security
   applies, exactly as for a website visitor.

Limits: a question is 3 to 200 characters; each visitor may ask 6 a minute
(`SHOTSPOT_ASK_PER_MINUTE`) on top of the general limit; at most 1,000
questions a day go to the model (`SHOTSPOT_ASK_DAILY_CAP`); repeated questions
are answered from memory. When `/ask` isn't set up, the cap is reached or a
service is down, it answers `503 {"error": "ask_unavailable"}`.

## `POST /submit`

A visitor suggests a filming spot. It waits for review (`make review`) and
appears only once a person approves it.

```json
{"production": "Kantaar", "place": "Palolem Beach", "city": "Goa",
 "link": "https://example.org/story", "note": "The beach song.", "website": ""}
```

Answer: `201 {"status": "received"}`.

- `production` and `place` are required (2 to 200 characters); `city` up to
  60; `note` up to 1,000; `link` must start with `https://`. Plain text only:
  markup is refused, control characters are removed.
- `website` is a hidden decoy field. People never see it; bots fill it in,
  and their suggestions get the same reply but are never stored.
- Each visitor may send 3 every 10 minutes; at most 300 are accepted a day.
  The database refuses direct inserts with the public key (migration 0011),
  so these limits can't be skipped.
- Stored: the suggestion and when it arrived. Never a name or IP address.

## `POST /feedback`

Thumbs up or down on a result. Each result can be rated once.

```json
{"upload_id": "1f0c6b5e-...", "correct": true}
```

Returns `204` on success.

## `GET /health`

```json
{"status": "ok", "model_version": "...", "index_version": "...", "places_indexed": 322,
 "photos_indexed": 2556, "places_in_catalog": 925}
```

## Errors

Every error has the same shape: `{"error": "<code>"}`.

| Status | `error` | Meaning |
|---|---|---|
| 400 | `not_an_image`, `empty_upload` | The file isn't a usable photo |
| 413 | `image_too_large` | Over 8 MB, or too many pixels |
| 422 | `invalid_request` | A field is missing or out of range (also lists `fields`) |
| 429 | `too_many_requests` | More than 20 searches a minute. Check `Retry-After` |
| 500 | `internal_error` | Something broke. No details are shown, on purpose |

## Privacy and security

- The photo is read into memory, searched and dropped. It's never written to disk or logged.
- The upload log keeps only the model version, top answer, confidence, latency and thumbs up/down. No image, no GPS, no IP address.
- The rate limiter keeps only a salted hash of the client address, in memory.
- Only the web app's own address can call the API from a browser (CORS allowlist).
- Responses carry security headers (`nosniff`, `DENY` framing, `no-referrer`, `no-store`).
