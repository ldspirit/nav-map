-- migrate:up

alter table osm.extract
  add column roads integer,
  add column places integer,
  add column buildings integer,
  add column addresses integer,
  add constraint extract_current_is_counted
    check (not is_current or num_nulls(roads, places, buildings, addresses) = 0);

-- Other spellings and languages, and older names, separated by semicolons.
alter table osm.road add column other_names text not null default '';
alter table osm.place add column other_names text not null default '';

-- The import has its own role. The services keep reading only.
grant usage on schema ops, osm to navmap_osm_import;
grant select on ops.environment to navmap_osm_import;
grant select, insert, update, delete on osm.extract to navmap_osm_import;
grant select, insert on osm.road, osm.place, osm.building, osm.address to navmap_osm_import;

-- migrate:down

revoke all on all tables in schema ops, osm from navmap_osm_import;
revoke all on schema ops, osm from navmap_osm_import;
alter table osm.place drop column other_names;
alter table osm.road drop column other_names;
alter table osm.extract drop constraint extract_current_is_counted,
  drop column roads, drop column places, drop column buildings, drop column addresses;
