# Failure gallery

Where the model goes wrong, with real photos from the place-held-out test
set. Knowing *how* a model fails tells you more than its Recall@1.

- **Model:** `dinov2-small-ft-people` with the calibrated "not a known spot"
  threshold, the version live on the site.
- **Test set:** 672 photos: 424 of 133 places the model never saw in
  training, plus 248 of places that aren't in the database at all.
- **Made by:** `uv run python -m evals.failures`, which writes every case to
  [evals/results/dinov2-small-ft-people-failures.json](../evals/results/dinov2-small-ft-people-failures.json).

Photos are shown straight from Wikimedia Commons with their credit, never
copied into this repository ([ADR-011](adr/0011-link-dont-copy.md)).

## The mistakes in numbers

| What happened | Photos | What the visitor sees |
|---|---|---|
| Answered with the wrong place | 7 | A wrong spot (the worst case) |
| A place not in the database, answered anyway | 15 | A wrong spot |
| Right place not in the top 5, and it held back | 185 | "Not a known spot" (honest, but not helpful) |

ShotSpot gave 131 answers on test and 22 were wrong, so **83% of its answers
are right**, above the 80% it was calibrated for.

- **16 of the 19 wrong answers listed in the report were in the right
  city**, and 14 were within 10 km of the true spot.
- **Most wrong answers are near misses:** a place inside or beside the right
  one, or a building of the same style a few streets away.

## 1. Places inside places

The model is right about what it sees. The labels disagree.

#### Man Sagar Lake → Jal Mahal (71% sure, 0.3 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Jal_Mahal_004.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Jal_Mahal_004.jpg">Anupamg</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/JAIPUR_%287%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:JAIPUR_%287%29.jpg">Ajaydubedi</a>, CC BY-SA 3.0</sub> |

Jal Mahal stands in the middle of Man Sagar Lake, and this photo is filed
under the lake. Any photo of one shows the other.

#### Mehtab Bagh → Taj Mahal (77% sure, 0.5 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/A_chattri_on_the_Yamuna_Bank.JPG?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:A_chattri_on_the_Yamuna_Bank.JPG">Arpita Roy08</a>, CC BY-SA 3.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Mehtab_Bagh_on_the_river_bank_opposite_the_Taj_Mahal%2C_2011-12-28.JPG?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Mehtab_Bagh_on_the_river_bank_opposite_the_Taj_Mahal%2C_2011-12-28.JPG">Andrew Gray</a>, CC BY-SA 3.0</sub> |

Mehtab Bagh is the garden across the river from the Taj Mahal; you go there
to photograph the Taj. **Fix to try:** link places that contain or face each
other, so either answer counts as right.

#### Akbari Mahal → Jahangiri Mahal (93% sure, 0.3 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Akbari_Mahal.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Akbari_Mahal.jpg">Saumya Pareek</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Agra_Fort_05_%28Friar%27s_Balsam_Flickr%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Agra_Fort_05_%28Friar%27s_Balsam_Flickr%29.jpg">Christopher John SSF from Stroud, NSW, Australia</a>, CC BY 2.0</sub> |

Both palaces are inside Agra Fort, 300 m apart, in the same red sandstone.

## 2. Photos that aren't really of the place

Some Commons photos are filed under a place but show something else: a
person, an animal, a sign. They teach the model the wrong thing and make
some test answers impossible.

#### Annapurna Studios → Universal City (57% sure, 14,012 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Shruti_Haasan_-_TeachAIDS_Recording_Session.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Shruti_Haasan_-_TeachAIDS_Recording_Session.jpg">TeachAIDS</a>, CC BY-SA 2.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Photograph_of_Mrs._Reagan_speaking_at_a_%22Just_Say_No%22_Rally_in_Los_Angeles_-_NARA_-_198584.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Photograph_of_Mrs._Reagan_speaking_at_a_%22Just_Say_No%22_Rally_in_Los_Angeles_-_NARA_-_198584.jpg">Unknown author Unknown author or not provided</a>, Public domain</sub> |

A portrait at a recording session, filed under Annapurna Studios, matched a
photo of a speech in Los Angeles. People photos say nothing about the place
(that's why the model is now trained with people standing in front of
places, and why this answer is half-confident rather than certain).

#### Deer Park → Sajjangarh Biological Park (90% sure, 564 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Animal%28anshumaan%27s_photography%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Animal%28anshumaan%27s_photography%29.jpg">Anshumaan001</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Caged_deers.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Caged_deers.jpg">Manoj Malviya96</a>, CC BY-SA 4.0</sub> |

A deer at Delhi's Deer Park matched caged deer at a park in Udaipur.

#### Nahur railway station → Thane railway station (97% sure, 4.6 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Nahur_Station_Banner.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Nahur_Station_Banner.jpg">BhailalK</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Thane_Station_History_Board.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Thane_Station_History_Board.jpg">Feroze Ahmad 2</a>, CC BY-SA 4.0</sub> |

A station name board matched a history board at another station. The model
can't read, so all boards look alike. **Fix to try:** read the text in the
photo (OCR) and use it as one more signal.

## 3. Lookalikes

#### Mumba Devi Temple → Babulnath (100% sure, 2.8 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Indian_Folk_Cultural_Monument_%28211%29.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Indian_Folk_Cultural_Monument_%28211%29.jpg">AmanAgrahari01</a>, CC BY-SA 4.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Babulnath_Temple_in_Mumbai%2C_Maharashtra.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Babulnath_Temple_in_Mumbai%2C_Maharashtra.jpg">AmanAgrahari01</a>, CC BY-SA 4.0</sub> |

Two Mumbai temples 3 km apart, with the same white shikhara and saffron
flags. This was the most confident mistake on test (99.8%).

#### Zeenat-ul-Masajid → Jama Masjid, Delhi (60% sure, 1.2 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Zinat-ul-Masjid_-_22972474093.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Zinat-ul-Masjid_-_22972474093.jpg">Varun Shiv Kapur</a>, CC BY 2.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/After_so_long_time_at_jama_masjid%2C_Delhi.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:After_so_long_time_at_jama_masjid%2C_Delhi.jpg">Oye yogesh</a>, CC BY-SA 4.0</sub> |

Mughal mosques in Old Delhi share red sandstone, white marble domes and
the same plan.

#### Warner Bros. Studios, Burbank → Paramount Pictures Studios (76% sure, 7.2 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Vattentornet_vid_Warner_Bros.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Vattentornet_vid_Warner_Bros.jpg">This image was produced by me, David Castor ( user:dcastor ). The pictures I submit to the Wikipedia Project are…</a>, CC0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Paramount_Filmstudios_Hollywood_%28125512435%29.jpeg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Paramount_Filmstudios_Hollywood_%28125512435%29.jpeg">Dronepicr</a>, CC BY 3.0</sub> |

Hollywood studio lots have the same water towers and sound stages.

## 4. Where holding back worked

Confidence was low for these, so the visitor saw "not a known spot" instead
of a wrong guess.

#### Big Foot Museum → Birla Science Museum (31% sure, held back, 530 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Big_Foot_%28Meera_Sculpture%29_-_panoramio.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Big_Foot_%28Meera_Sculpture%29_-_panoramio.jpg">Deepak Patil</a>, CC BY-SA 3.0</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Birla_Science_Museum_Hyderabad_012.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Birla_Science_Museum_Hyderabad_012.jpg">balajijagadesh</a>, CC BY-SA 3.0</sub> |

A sculpture in Goa matched a museum in Hyderabad, 530 km away. The
threshold kept it from reaching the visitor.

#### Jaigarh Fort → Chhatrapati Shivaji Maharaj Vastu Sangrahalaya (27% sure, held back, 947 km apart)

| Your photo | What it matched |
|---|---|
| <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Dara_Shikoh_With_Mian_Mir_And_Mulla_Shah.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Dara_Shikoh_With_Mian_Mir_And_Mulla_Shah.jpg">Originally uploaded by Bhadani (Transferred by sridhar1000 )</a>, Public domain</sub> | <img src="https://commons.wikimedia.org/wiki/Special:FilePath/Bhishma_Pitamah%2C_lying_on_a_bed_of_arrows%2C_Razmnama_Illustration%2C_circa_1598_CE%2C_CSMVS%2C_Mumbai.jpg?width=300" width="300" alt=""><br><sub><a href="https://commons.wikimedia.org/wiki/File:Bhishma_Pitamah%2C_lying_on_a_bed_of_arrows%2C_Razmnama_Illustration%2C_circa_1598_CE%2C_CSMVS%2C_Mumbai.jpg">SpeakingArch</a>, CC BY-SA 4.0</sub> |

A miniature painting filed under Jaigarh Fort matched a painting in a
Mumbai museum. Paintings look like paintings everywhere; low confidence
correctly turned this into "not a known spot".

## What this changes

1. **Clean the reference photos.** This release already leaves out Commons
   files whose names say they show a map, plan, logo, ticket or document
   instead of the place. People, animals and boards still get through
   (§2).
2. **Read the text in the photo.** Station boards and plaques carry the
   answer as text; OCR would fix the cases in §2.
3. **Link places inside places.** Treat Jal Mahal and Man Sagar Lake, or
   Mehtab Bagh and the Taj Mahal, as connected, so neither answer counts as
   wrong (§1).
4. **Group lookalikes.** When the top places are close together and look
   alike, say "one of these" instead of picking one (§3).

The live report ([evals/live_report.py](../evals/live_report.py)) looks for the
same kinds of failures in real uploads, without keeping any photo.
