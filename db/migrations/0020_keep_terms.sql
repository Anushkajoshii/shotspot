-- Which wording of "Help improve ShotSpot" a kept photo was given under
-- (ADR-023).
--
-- Terms 1 (every photo kept before this migration, left null here) said the
-- photo is kept "only to train the model". Terms 2 also say that, once
-- keypoints confirm which spot it shows, its search fingerprint may join the
-- photo search. The self-labelling loop (ml/self_label.py) only ever uses
-- photos kept under terms 2 or later, so nobody's photo is used for something
-- they weren't told about.

alter table upload_log add column if not exists keep_terms smallint
    check (keep_terms is null or keep_terms >= 1);
