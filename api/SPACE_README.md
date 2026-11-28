---
title: ShotSpot API
emoji: 🎬
colorFrom: indigo
colorTo: pink
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Find the real-world filming spot in a photo or film frame
---

# ShotSpot API

The model service behind [ShotSpot](https://github.com/Anushkajoshii/shotspot). Upload a photo, reel screenshot or film frame and get back the real-world spot and what was filmed there, or "not a known spot".

- `POST /recognise`: photo (+ optional `lat`, `lon`)
- `POST /feedback`: thumbs up or down on a result
- `GET /health`: model version and places indexed
- `GET /docs`: interactive API docs

Uploaded photos are never stored. Source code, docs and licences: https://github.com/Anushkajoshii/shotspot
