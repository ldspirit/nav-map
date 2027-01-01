-- migrate:up

-- Walls, fences and hedges. Where a mapper drew one round a compound, it says which
-- buildings belong together (ADR 0010).
create table osm.barrier (
  extract_id bigint not null references osm.extract on delete cascade,
  way_id bigint not null,
  kind text not null check (kind in ('wall', 'fence', 'hedge')),
  line geometry(LineString, 4326) not null,
  primary key (extract_id, way_id)
);
create index barrier_line on osm.barrier using gist (line);

grant select on osm.barrier to navmap_osm_app, navmap_osm_import;
grant insert on osm.barrier to navmap_osm_import;

-- migrate:down

drop table osm.barrier;
