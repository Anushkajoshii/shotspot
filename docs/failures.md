# Failure gallery

Where the model goes wrong, with real photos from the place-held-out test
set. Knowing *how* a model fails tells you more than its Recall@1.

- **Model:** `dinov2-small-ft-film` with the calibrated "not a known spot"
  threshold, the version live on the site.
- **Test set:** 632 photos: 431 of 125 places the model never saw in
  training, plus 201 of places that aren't in the database at all.
- **Made by:** `uv run python -m evals.failures`, which writes every case to
  [evals/results/dinov2-small-ft-film-failures.json](../evals/results/dinov2-small-ft-film-failures.json).

Photos are shown straight from Wikimedia Commons with their credit, never
copied into this repository ([ADR-011](adr/0011-link-dont-copy.md)).

## The mistakes in numbers

| What happened | Photos | What the visitor sees |
|---|---|---|
| Answered with the wrong place | 12 | A wrong spot (the worst case) |
| A place not in the database, answered anyway | 11 | A wrong spot |
| Right place not in the top 5, and it held back | 205 | "Not a known spot" (honest, but not helpful) |

ShotSpot gave 116 answers on test and 23 were wrong, so **80% of its answers
are right**, the target it was calibrated for.

- **22 of the 23 wrong answers were in the right city**, and 16 were within
  10 km of the true spot.
- **11 of the 23 were one Seoul metro station mistaken for another.** Seoul
  has 203 of the 431 test photos, and its stations are built to a shared
  design.
- Of the 205 held-back photos, 110 are in Seoul (92 of them metro stations)
  and 69 in Los Angeles. Jaipur had just one.

## 1. Places built to one design

The model learns what a place *looks like*. When places are built from the
same plan, there's nothing visual to tell them apart.

#### Donong Station → Yongsan Station (96% sure, 19 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Donong_Station_20221228_004.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Donong_Station_20221228_004.jpg">Mobius6</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Yongsan_Station_20230408_002.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Yongsan_Station_20230408_002.jpg">Mobius6</a>, CC BY-SA 4.0</sub> |

Same sign family, same colours, same layout; only the station name differs.
The model can't read, so it's confident and wrong. **Fix to try:** read the
text in the photo (OCR) and use it as one more signal.

#### Saejeol Station → Jeungsan Station (81% sure, 0.9 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/%EC%83%88%EC%A0%88%EC%97%AD_%EB%B4%89%ED%99%94%EC%82%B0%ED%96%89_%EC%8A%B9%EA%B0%95%EC%9E%A5-2.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:%EC%83%88%EC%A0%88%EC%97%AD_%EB%B4%89%ED%99%94%EC%82%B0%ED%96%89_%EC%8A%B9%EA%B0%95%EC%9E%A5-2.jpg">이경준</a>, CC BY-SA 3.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/%EC%A6%9D%EC%82%B0%EC%97%AD_%EC%8A%B9%EA%B0%95%EC%9E%A5_%28old%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:%EC%A6%9D%EC%82%B0%EC%97%AD_%EC%8A%B9%EA%B0%95%EC%9E%A5_%28old%29.jpg">이경준</a>, CC BY-SA 3.0</sub> |

Neighbouring stations on the same line, with the same tiles, pillars and
screen doors. Even a person would struggle. **Fix to try:** with GPS,
ShotSpot already limits the search to about 2 km
([ADR-005](adr/0005-gps-narrows-vision-decides.md)), which removes most mix-ups
like this. Without GPS, two stations this alike should be shown as "one of
these".

#### Mumbai Central → Bandra Terminus (81% sure, 10 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/12921_Flying_Ranee_at_Mumbai_Central.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:12921_Flying_Ranee_at_Mumbai_Central.jpg">Superfast1111</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Bandra_Terminus_Delhi_Sarai_Rohilla_Express_at_Borivali.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Bandra_Terminus_Delhi_Sarai_Rohilla_Express_at_Borivali.jpg">Superfast1111</a>, CC BY-SA 3.0</sub> |

Mumbai Central isn't in the database, and the photo shows the train, not the
station. Indian Railways coaches look the same at every station. **Fix to
try:** leave out reference photos that are mostly a vehicle.

#### Warner Bros. Studios → Paramount Pictures Studios (83% sure, 7 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Vattentornet_vid_Warner_Bros.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Vattentornet_vid_Warner_Bros.jpg">David Castor</a>, CC0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Paramount_Filmstudios_Hollywood_%28125512435%29.jpeg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Paramount_Filmstudios_Hollywood_%28125512435%29.jpeg">Dronepicr</a>, CC BY 3.0</sub> |

A real lookalike: both studio lots have a water tower beside low brick
buildings.

## 2. Photos that aren't really of the place

Commons categories sometimes hold photos *about* a place that don't show
it. The model then learns the wrong thing.

#### Hollywood Burbank Airport → Long Beach Airport (83% sure, 47 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Ford_B1782_NLGRF_photo_contact_sheet_%281976-10-08%29%28Gerald_Ford_Library%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Ford_B1782_NLGRF_photo_contact_sheet_%281976-10-08%29%28Gerald_Ford_Library%29.jpg">White House Photographic Office (WHPO) - Thomas</a>, Public domain</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Ford_B1961_NLGRF_photo_contact_sheet_%281976-10-19%29%28Gerald_Ford_Library%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Ford_B1961_NLGRF_photo_contact_sheet_%281976-10-19%29%28Gerald_Ford_Library%29.jpg">White House Photographic Office (WHPO) - Schumacher</a>, Public domain</sub> |

Neither photo shows an airport: both are scanned contact sheets from a
presidential photo archive, so the model matched "contact sheet" to
"contact sheet". **Fix to try:** filter out scans, documents and contact
sheets when collecting reference photos.

#### Church of Our Lady of the Rosary → Se Cathedral (83% sure, 0.8 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/The_placard_outside_Church_of_Lady_of_Rosary.JPG?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:The_placard_outside_Church_of_Lady_of_Rosary.JPG">Aakash.gautam</a>, CC BY-SA 3.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Plaque_outside_Se_Cathedral%2C_Old_Goa%2C_Goa.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Plaque_outside_Se_Cathedral%2C_Old_Goa%2C_Goa.jpg">RoyenFernandes</a>, CC BY-SA 4.0</sub> |

The church isn't in the database, and both photos are history plaques. One
text plaque looks like any other. **Fix to try:** the same filter, for
photos that are mostly text.

## 3. Places inside places

#### Man Sagar Lake → Jal Mahal (99% sure, 0.3 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Jaipur-Man_Sagar_Lake-20131017.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Jaipur-Man_Sagar_Lake-20131017.jpg">Daniel VILLAFRUELA</a>, CC BY-SA 3.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/A_historical_monument_on_a_lake%2C_India_%282015%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:A_historical_monument_on_a_lake%2C_India_%282015%29.jpg">Nayan Jyoti Nath</a>, CC BY-SA 4.0</sub> |

Arguably not wrong: Jal Mahal is the palace standing in the middle of Man
Sagar Lake, and the photo shows it. The test labels say "Man Sagar Lake"
only because of the Commons category the photo came from. Cases like this
make the 80% figure slightly pessimistic.

## 4. Where holding back worked

Confidence was low for these, so the visitor saw "not a known spot" instead
of a wrong guess.

#### Mani Bhavan, Mumbai → Los Angeles Central Library (44% sure, held back)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Mani_Bhavan_02.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Mani_Bhavan_02.jpg">KenWalker</a>, CC BY-SA 3.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Central_Library_Commemoration_Plaque.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Central_Library_Commemoration_Plaque.jpg">Visitor7</a>, CC BY-SA 3.0</sub> |

A plaque matched to a plaque on the other side of the world. The threshold
did its job: a guess 14,000 km off never reached the visitor.

#### Fatorda Stadium, Goa → Incheon Munhak Stadium (34% sure, held back)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Fatorda_Stadium%2C_Margao%2C_Goa.png?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Fatorda_Stadium%2C_Margao%2C_Goa.png">Ramit.mukherjee.1994</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Munhak_Stadium_Corner.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Munhak_Stadium_Corner.jpg">주전자 (Korean Wikipedia)</a>, CC BY-SA 2.5</sub> |

Floodlit stadiums at night look alike everywhere. Low confidence correctly
turned this into "not a known spot".

## What this changes

1. **Clean the reference photos.** Leave out contact sheets, documents,
   plaques and vehicle close-ups: they teach the model the wrong thing (§2).
2. **Read the text in the photo.** Station signs and plaques carry the
   answer as text; OCR would fix many cases in §1 and §2.
3. **Group lookalikes.** When the top places are close together and look
   alike (stations on one line), say "one of these" instead of picking one.
4. **Link places inside places.** Treat Jal Mahal and Man Sagar Lake as
   connected, so neither answer counts as wrong (§3).

The live report ([evals/live_report.py](../evals/live_report.py)) looks for the
same kinds of failures in real uploads, without keeping any photo.
