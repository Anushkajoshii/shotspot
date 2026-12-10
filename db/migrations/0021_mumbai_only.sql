-- ShotSpot knows Mumbai only (ADR-024). Every other city is retired, as
-- Seoul was in 0014.
--
-- Removes, in order:
--   1. titles with no filming spot in Mumbai (their credits, shots and follows
--      go with them, by foreign key). This includes new releases that have no
--      spot at all;
--   2. every place outside Mumbai (its shots, photos, events and saves go
--      with it; upload_log keeps its rows, pointing nowhere);
--   3. follows of any other city;
--   4. people no longer credited on anything and with no public events.
-- Safe to run twice: the second run finds nothing to remove. The pipeline
-- only collects Mumbai now (data_pipeline/config.py), so nothing comes back.

delete from productions pr
where not exists (
        select 1 from shots s join places p on p.id = s.place_id
        where s.production_id = pr.id and p.city = 'Mumbai');

delete from places where city <> 'Mumbai';

delete from follows where city is not null and city <> 'Mumbai';

delete from people pe
where not exists (select 1 from production_people pp where pp.person_id = pe.id)
  and not exists (select 1 from public_events e where e.person_id = pe.id);
