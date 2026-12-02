-- A scene note says what was filmed at a place ("Climactic murder scene").
--
-- Some notes came from a sentence that lists many titles ("Several films,
-- such as Bhai-Bhai (1956), Don (1978) and Phantom (2015), have been shot at
-- the Gateway of India"), so the same long sentence showed under every one of
-- them. It is still the source (shots.source_url links to it), but it isn't a
-- note about any one scene. Clears notes that two or more titles share at the
-- same place. Safe to run twice.

update shots s
set scene_note = null
where s.scene_note is not null
  and exists (
        select 1 from shots o
        where o.place_id = s.place_id
          and o.scene_note = s.scene_note
          and o.id <> s.id);
