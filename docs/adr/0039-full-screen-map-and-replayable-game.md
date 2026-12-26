# ADR-039: A full-screen map to explore, and a game to replay

Date: 2026-12-25 · Status: accepted

## Context
The daily game could be played once a day, showed "123 points" without saying out
of how many, and scored harshly: a guess 5 km off got 82 of 1,000. There was no
single map of everything; the city page has a small one above a list.

## Decision
1. **One full-screen map, `/map`**, in the header in place of Explore. All 247
   exact spots, bigger dots for more films, search by film or place, a card with
   the credited photo and the films, and **Surprise me**: the camera pulls out over
   the city, dives to a random filming spot, then a card tells its story, as a place
   (what was shot there) or as a movie (where it was shot). The list stays at `/explore/mumbai` (Browse).
2. **Two ways to play** on the same map: Places (from a photo) and Movies (we name
   the film, the player finds the spot; any of its spots counts). Each lasts until three lives are gone and can be replayed at once.
   This replaced Daily and Endless on 26 December 2026: a once-a-day game made
   little sense here, and the names should say what you play.
   Surprise me sits beside them but opens the map: it shows, it doesn't quiz.
3. **Every score has its scale.** Rounds are out of 1,000 with a bar, the running
   total is out of the points possible, and the rules are one tap away. Points now
   halve about every 2.8 km (was 1.4 km). A round under 400 costs a life. A hint draws a 3 km circle for 250 points.
4. **Always dark.** The two map pages use the night colours in both colour schemes.
   The map is OpenFreeMap's dark style, repainted in the browser.
5. **All films, not 20.** `explore_city()` lists at most 20 films per place and Film
   City has 57. The map and the game read the public `shots` and `productions`
   tables through row-level security, so a right answer is never marked wrong.

## Consequences
- No new service, key, cost or database change. Best scores stay in the browser.
- Movies asks at most one film per spot in a game, so about 30 rounds.
- Dots on a canvas can't be reached with a keyboard. The search box and the list
  reach every spot instead, and the map's label says so.
- "Help wanted" is now called "Complete the map". The page is unchanged otherwise.
