# ADR-004: Answer only for known public spots

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
If the confidence is below a calibrated threshold, ShotSpot says **"not a known spot"**. It never guesses where an unknown photo was taken.

## Why
- **Privacy.** A tool that can place any photo on a map can find people's homes, cafés and whereabouts. ShotSpot only recognises places already in its public database of filming locations.
- **Trust.** A confident wrong answer is worse than "I don't know".

The threshold is chosen on a validation set that includes photos of places not in the database. We report how often "not a known spot" is correct, and how often the model is wrong but confident.

## Update (milestone 18)
The threshold is now a calibrated probability, chosen on val for 80% right answers. On test: 80.2% of answers right, 94.5% of unknown places refused. See ADR-018.
