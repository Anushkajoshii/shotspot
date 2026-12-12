# ADR-030: Day trips, map filters and an Atom changelog

**Status:** accepted, 12 December 2026.

## Context

Build plan M20 asks for day trips, scenes, filters, the work list (done in
ADR-028) and a changelog feed, each working signed out on a phone.

## Decision

- **Day trips** (`/trips`, `web/src/lib/trips.ts`). Pick a start spot and 1
  to 4 hours; get a walk of up to 6 spots. Greedy and explainable: from where
  you stand, go to the spot with the best value for the walk (films shot there
  count double, then fame), with no leg over 2.5 km. Walking time is the
  straight line times 1.3 for real streets at 4.5 km/h, plus 20 minutes a
  stop. One link opens the whole walk in Google Maps. The plan's "spots like
  ones you liked" ranking needs session signals and is left for later.
- **Map filters** on a city: kind of title, decade, and how well photo search
  knows the spot. A spot passes when one title matches kind and decade
  together. Only choices that leave something on the map are offered.
- **Atom feed** (`/feed.xml`, linked from every page's head): the last 30 days
  of additions from the existing feed function, every name XML-escaped.
- **Scenes wait for M21.** Browsing scenes needs scene-to-spot links that frame
  matching proposes and review confirms; only a handful exist today.

## Consequences

- Everything runs in the browser or from public catalogue data: no account,
  nothing new stored.
- `fill` and `CoverageKey` moved out of `ExploreParts`, so client components no
  longer pull the header and footer into the browser bundle.
