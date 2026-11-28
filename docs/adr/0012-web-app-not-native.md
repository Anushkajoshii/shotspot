# ADR-012: A web app, not a native app

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
A React PWA (installable web app) hosted on Vercel.

## Why
The browser can use the camera, GPS and motion sensors, which is everything the camera view needs. It installs from the browser, works on iPhone and Android, and deploys for free with no app-store review.

## What it costs us
No notifications while the app is closed, and iOS asks for motion-sensor permission on every visit.
