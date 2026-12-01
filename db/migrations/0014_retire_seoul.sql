-- ShotSpot focuses on India (plus Los Angeles). Seoul is retired.
--
-- Removes, in order:
--   1. titles whose only filming places are in Seoul (their credits, shots
--      and follows go with them, by foreign key);
--   2. every Seoul place (its shots, photos, events and saves go with it;
--      upload_log keeps its rows, pointing nowhere);
--   3. follows of the city itself;
--   4. people no longer credited on anything and with no public events.
-- Safe to run twice: the second run finds nothing to remove.

delete from productions pr
where exists (
        select 1 from shots s join places p on p.id = s.place_id
        where s.production_id = pr.id and p.city = 'Seoul')
  and not exists (
        select 1 from shots s join places p on p.id = s.place_id
        where s.production_id = pr.id and p.city <> 'Seoul');

delete from places where city = 'Seoul';

delete from follows where city = 'Seoul';

delete from people pe
where not exists (select 1 from production_people pp where pp.person_id = pe.id)
  and not exists (select 1 from public_events e where e.person_id = pe.id);
