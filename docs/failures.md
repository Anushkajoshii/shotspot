# Failure gallery

Where the live model goes wrong, with real photos from the Mumbai test set.
Knowing *how* a model fails tells you more than its Recall@1.

- **Release:** `dinov2-small-ft-people-20261210-mumbai-only` (Mumbai only, [ADR-024](adr/0024-mumbai-only.md)).
- **Test photos:** 276 photos of Mumbai spots, each searched with its
  photographer's photos and near-duplicates left out of the index, plus
  361 photos of other cities that should get "not a known spot".
- **Made by:** `make release-eval`, then `uv run python -m evals.mumbai_failures
  --bundle bundles/dinov2-small-ft-people-20261210-mumbai-only`. Every case is in
  [evals/results/release-dinov2-small-ft-people-20261210-mumbai-only-cases.json](../evals/results/release-dinov2-small-ft-people-20261210-mumbai-only-cases.json).

Photos are shown straight from Wikimedia Commons with their credit, never
copied into this repository ([ADR-011](adr/0011-link-dont-copy.md)).

## The mistakes in numbers

| What happened | Photos | What the visitor sees |
|---|---|---|
| Answered with the wrong Mumbai spot | 10 | A wrong spot (the worst case) |
| A photo from another city, answered anyway | 4 | A wrong spot |
| Held back, though the top guess was right | 36 | "Not a known spot" (too cautious) |
| Held back, top guess wrong | 14 | "Not a known spot" (honest) |
| Right spot not in the top 5 | 7 | |

ShotSpot gave 230 answers on test and 14 were wrong, so
**93.9% of its answers are right** (calibrated for 90%).
9 of the 10 wrong Mumbai answers are spots within 1 km of the right one.

## 1. Wrong answers: neighbours that share a view

Most wrong answers name a spot next door: a photo across a maidan or down a
street shows several spots, and the label names only one.

#### Flora Fountain → Hutatma Chowk (89% sure, 0.0 km apart)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Flora_Fountain%2CMumbai_-_panoramio_%284%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Flora_Fountain%2CMumbai_-_panoramio_%284%29.jpg">Udaykumar PR</a>, CC BY 3.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Hutatma_Chowk%2C_Mumbai_%281%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Hutatma_Chowk%2C_Mumbai_%281%29.jpg">Radosław Botev</a>, CC BY 3.0 pl</sub> |

#### Municipal Corporation Building, Mumbai → Chhatrapati Shivaji Maharaj Terminus (81% sure, 0.0 km apart)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/BMC_Building_Mumbai.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:BMC_Building_Mumbai.jpg">Zinematicc</a>, CC BY 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/BMC_and_TOI_building_from_CSMT_balcony.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:BMC_and_TOI_building_from_CSMT_balcony.jpg">DesiBoy101</a>, CC BY 4.0</sub> |

#### Municipal Corporation Building, Mumbai → Chhatrapati Shivaji Maharaj Terminus (99% sure, 0.0 km apart)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/%2A%22Municipal_Buildings%2C_Bombay%2C%22_an_architectural_drawing_from_%27The_Building_News%27%2C_1891.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:%2A%22Municipal_Buildings%2C_Bombay%2C%22_an_architectural_drawing_from_%27The_Building_News%27%2C_1891.jpg">The Building News</a>, Public domain</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/La_nuova_stazione_ferroviaria_di_Bombay_%28xilografia%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:La_nuova_stazione_ferroviaria_di_Bombay_%28xilografia%29.jpg">B. Console</a>, CC0</sub> |

#### Chhatrapati Shivaji Maharaj Terminus → Municipal Corporation Building, Mumbai (99% sure, 0.0 km apart)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Chhatrapati_Shivaji_Maharaj_Terminus_%283%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Chhatrapati_Shivaji_Maharaj_Terminus_%283%29.jpg">Radosław Botev</a>, CC BY 3.0 pl</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Views_from_BMC_building%2C_Mumbai_%2899199%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Views_from_BMC_building%2C_Mumbai_%2899199%29.jpg">DesiBoy101</a>, CC BY 4.0</sub> |

#### Municipal Corporation Building, Mumbai → Chhatrapati Shivaji Maharaj Terminus (95% sure, 0.0 km apart)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Views_from_BMC_building%2C_Mumbai_%2838554%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Views_from_BMC_building%2C_Mumbai_%2838554%29.jpg">DesiBoy101</a>, CC BY 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Chhatrapati_Shivaji_Maharaj_Terminus_%283%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Chhatrapati_Shivaji_Maharaj_Terminus_%283%29.jpg">Radosław Botev</a>, CC BY 3.0 pl</sub> |

#### Municipal Corporation Building, Mumbai → Chhatrapati Shivaji Maharaj Terminus (99% sure, 0.0 km apart)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Views_from_BMC_building%2C_Mumbai_%2899199%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Views_from_BMC_building%2C_Mumbai_%2899199%29.jpg">DesiBoy101</a>, CC BY 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Chhatrapati_Shivaji_Maharaj_Terminus_%283%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Chhatrapati_Shivaji_Maharaj_Terminus_%283%29.jpg">Radosław Botev</a>, CC BY 3.0 pl</sub> |

## 2. Photos from other cities that got an answer

These should have been "not a known spot". Each looks like a Mumbai spot:
the same colonial stone, sea front or crowd.

#### Another city → Asiatic Society of Mumbai (92% sure)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/British_Residency_of_Hyderabad_2.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:British_Residency_of_Hyderabad_2.jpg">Rangan Datta Wiki</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Asiatic_Society_of_Mumbai.JPG?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Asiatic_Society_of_Mumbai.JPG">AKS.9955</a>, CC BY-SA 4.0</sub> |

#### Another city → Malanggad (85% sure)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Doodh_sagar_water_falls_as_seen_on_august_15th_2013.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Doodh_sagar_water_falls_as_seen_on_august_15th_2013.jpg">Harshavrdhn333</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Malanggad_Hill_Side.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Malanggad_Hill_Side.jpg">Pradeep717</a>, CC BY-SA 4.0</sub> |

#### Another city → Brabourne Stadium (78% sure)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Carson_Banner.png?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Carson_Banner.png">https://flickr.com/people/10088550@N00</a>, CC BY 2.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/IPL_Eliminator_2014.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:IPL_Eliminator_2014.jpg">AroundTheGlobe</a>, CC BY-SA 3.0</sub> |

#### Another city → Shiv Mandir, Ambarnath (52% sure)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Frises_sculpt%C3%A9es_%28Jagdish_Temple%29_-_03.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Frises_sculpt%C3%A9es_%28Jagdish_Temple%29_-_03.jpg">Thérèse Gaigé</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Ambareshwar_6.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Ambareshwar_6.jpg">Abhijit.dalvi29</a>, CC BY-SA 4.0</sub> |

## 3. Right, but too unsure to answer

36 photos had the right spot first but scored under the threshold,
mostly because a neighbour scored almost as high (a small margin) or the
spot has few reference photos. More photos of thin spots is the fix.

#### Chhatrapati Shivaji Maharaj Terminus (33% sure; runner-up Municipal Corporation Building, Mumbai)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Chhatrapati_Shivaji_Maharaj_Terminus_%284%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Chhatrapati_Shivaji_Maharaj_Terminus_%284%29.jpg">Radosław Botev</a>, CC BY 3.0 pl</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Chhatrapati_Shivaji_Maharaj_Terminus_%2878166%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Chhatrapati_Shivaji_Maharaj_Terminus_%2878166%29.jpg">Manukrishnan80</a>, CC BY-SA 3.0</sub> |

#### Reserve Bank of India Mumbai (33% sure; runner-up Sir Cowasji Jehangir Public Hall)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Reserve_Bank_Of_India_-_RBI_Mumbai.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Reserve_Bank_Of_India_-_RBI_Mumbai.jpg">Anurag Vijay 03</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Mumbai%2C_reserve_bank_of_india_02.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Mumbai%2C_reserve_bank_of_india_02.jpg">Sailko</a>, CC BY 3.0</sub> |

#### Maharashtra Police Headquarters (29% sure; runner-up Bandra railway station)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Syama_Prasad_Mukherjee_Chowk%2C_Fort_%28Mumbai_precinct%29_%282%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Syama_Prasad_Mukherjee_Chowk%2C_Fort_%28Mumbai_precinct%29_%282%29.jpg">Radosław Botev</a>, CC BY 3.0 pl</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Maharashtra_Police_Headquarters_by_Gnoeee.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Maharashtra_Police_Headquarters_by_Gnoeee.jpg">Gnoeee</a>, CC BY-SA 4.0</sub> |

#### Hutatma Chowk (29% sure; runner-up Flora Fountain)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Hutatma_Chowk_from_across_the_street_03.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Hutatma_Chowk_from_across_the_street_03.jpg">Pratishkhedekar</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Hutatma_Chowk%2C_Mumbai_-_panoramio_%281%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Hutatma_Chowk%2C_Mumbai_-_panoramio_%281%29.jpg">Udaykumar PR</a>, CC BY 3.0</sub> |

#### Reserve Bank of India Mumbai (28% sure; runner-up Metro INOX)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Reserve_Bank_of_India%2C_Mumbai_HQ_in_September_2024.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Reserve_Bank_of_India%2C_Mumbai_HQ_in_September_2024.jpg">DesiBoy101</a>, CC BY 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Mumbai%2C_reserve_bank_of_india_02.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Mumbai%2C_reserve_bank_of_india_02.jpg">Sailko</a>, CC BY 3.0</sub> |

#### Horniman Circle Gardens (27% sure; runner-up Municipal Corporation Building, Mumbai)

| Test photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Horniman_Circle_Gardens_-_panoramio_%281%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Horniman_Circle_Gardens_-_panoramio_%281%29.jpg">Udaykumar PR</a>, CC BY 3.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/An_Office_Block_at_Horniman_Circle.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:An_Office_Block_at_Horniman_Circle.jpg">Kanad Sanyal</a>, CC BY-SA 4.0</sub> |

## What this says

- **Labels, not vision, cause most wrong answers.** The model sees the
  right scene; the scene holds more than one spot. Naming every spot in view
  is the fix (the result card now lists nearby spots that also scored high).
- **Thin spots are held back.** About a third of spots have fewer than 5
  reference photos ([coverage map](https://shotspot-by-aj.vercel.app/en/explore/mumbai)).
- **Real film frames aren't in this test set yet.** These are Commons photos;
  film frames are harder ([ADR-022](adr/0022-one-city-in-depth.md)).

The earlier nine-city gallery is in this file's git history.
