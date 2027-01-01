-- migrate:up

-- Places. Nothing in this schema names or points to a person, so a deletion request
-- never has to touch a property or its reserved number.
create schema place;

-- Where each object came from. OpenStreetMap is not a possible source: its data lives in
-- the other database (ADR 0008).
create table place.provenance (
  id bigint generated always as identity primary key,
  source text not null check (source in ('user_contribution', 'field_survey', 'open_buildings',
    'satellite_dataset', 'own_imagery', 'government', 'platform_processing', 'administrator')),
  licence text not null,
  obtained_on date not null,
  source_ref text
);

create table place.street (
  id uuid primary key default gen_random_uuid(),
  country text not null check (country ~ '^[A-Z]{2}$'),
  name_source text not null check (name_source in ('generated', 'government', 'openstreetmap')),
  name text,
  street_type text check (street_type in ('street', 'road', 'avenue', 'close', 'lane', 'crescent')),
  numbering_start geometry(Point, 4326) not null,
  direction text not null check (direction in ('north_to_south', 'east_to_west')),
  label_point geometry(Point, 4326),
  osm_way_ids bigint[] not null default '{}',
  provenance_id bigint not null references place.provenance,
  created_at timestamptz not null default now(),
  -- A name that belongs to OpenStreetMap is not copied here, only referred to.
  check ((name_source = 'openstreetmap') = (name is null)),
  check (name_source <> 'openstreetmap' or cardinality(osm_way_ids) > 0),
  check (name_source <> 'generated' or (char_length(name) <= 50 and street_type is not null))
);
create index street_start on place.street using gist (numbering_start);

create table place.property (
  id uuid primary key default gen_random_uuid(),
  country text not null check (country ~ '^[A-Z]{2}$'),
  location geometry(Point, 4326) not null,
  entrance geometry(Point, 4326),
  confidence numeric(4, 3) check (confidence between 0 and 1),
  merged_into uuid references place.property,
  provenance_id bigint not null references place.provenance,
  created_at timestamptz not null default now(),
  check (merged_into <> id)
);
create index property_location on place.property using gist (location);

-- A footprint is a building, not a property (ADR 0010): one property can have several.
create table place.footprint (
  id uuid primary key default gen_random_uuid(),
  property_id uuid references place.property,
  outline geometry(MultiPolygon, 4326) not null,
  confidence numeric(4, 3) check (confidence between 0 and 1),
  provenance_id bigint not null references place.provenance
);
create index footprint_outline on place.footprint using gist (outline);
create index footprint_property on place.footprint (property_id);

create table place.address_number (
  id uuid primary key default gen_random_uuid(),
  street_id uuid not null references place.street,
  property_id uuid not null references place.property,
  source text not null check (source in ('platform', 'government')),
  number integer not null check (number > 0),
  suffix text not null default '' check (suffix ~ '^[A-Z]{0,2}$'),
  side text not null check (side in ('left', 'right')),
  distance_m double precision not null check (distance_m >= 0),
  assigned_at timestamptz not null default now(),
  superseded_at timestamptz,
  constraint address_number_never_shared unique (street_id, number, suffix),
  check (source <> 'platform' or (number % 2 = 1) = (side = 'left'))
);
create unique index address_number_one_current on place.address_number (property_id)
  where superseded_at is null;

create table place.unit (
  id uuid primary key default gen_random_uuid(),
  property_id uuid not null references place.property,
  designator text not null default '' check (char_length(designator) <= 30),
  kind text not null check (kind in ('residential', 'commercial')),
  state text not null default 'mapped' check (state in
    ('mapped', 'reserved', 'active', 'grace', 'inactive', 'suspended', 'retired')),
  state_changed_at timestamptz not null default now(),
  entrance geometry(Point, 4326),
  unique (property_id, designator),
  constraint unit_identity unique (id, property_id, kind)
);

-- Every P-number ever issued at a property. Rows stay after the occupant is gone, without
-- any link to that person, because a P-number is never issued twice at one property.
create table place.p_number (
  -- Used to refer to a P-number without writing it down, for example in the audit log.
  id uuid not null unique default gen_random_uuid(),
  property_id uuid not null,
  value text not null check (value ~ '^P[0-9]{4,12}$'),
  unit_id uuid not null,
  unit_kind text not null default 'residential' check (unit_kind = 'residential'),
  state text not null check (state in ('active', 'grace', 'inactive', 'suspended', 'retired')),
  state_changed_at timestamptz not null default now(),
  issued_at timestamptz not null default now(),
  -- Set when the holder's account is deleted. Nobody else can receive this P-number.
  holder_deleted_at timestamptz,
  check (holder_deleted_at is null or state = 'retired'),
  constraint p_number_never_reused primary key (property_id, value),
  constraint p_number_unit foreign key (unit_id, property_id, unit_kind)
    references place.unit (id, property_id, kind)
);
create index p_number_unit_idx on place.p_number (unit_id);

create table place.contribution (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('building', 'road', 'point_of_interest', 'correction')),
  geometry geometry(Geometry, 4326) not null,
  proposal jsonb not null default '{}',
  status text not null default 'pending' check (status in ('pending', 'accepted', 'rejected')),
  decision_reason text,
  property_id uuid references place.property,
  provenance_id bigint not null references place.provenance,
  created_at timestamptz not null default now(),
  decided_at timestamptz,
  check ((status = 'pending') = (decided_at is null)),
  check (status <> 'rejected' or decision_reason is not null)
);

-- What can never change once stored.
create function place.keep_street_identity() returns trigger
language plpgsql as $$
begin
  if (new.id, new.name_source, new.name, new.street_type, new.direction) is distinct from
     (old.id, old.name_source, old.name, old.street_type, old.direction)
     or not st_equals(new.numbering_start, old.numbering_start) then
    raise exception 'the name, type and numbering direction of a street are permanent'
      using errcode = 'check_violation';
  end if;
  return new;
end
$$;
create trigger street_permanent before update on place.street
  for each row execute function place.keep_street_identity();

create function place.keep_number_identity() returns trigger
language plpgsql as $$
begin
  if (new.id, new.street_id, new.property_id, new.number, new.suffix) is distinct from
     (old.id, old.street_id, old.property_id, old.number, old.suffix) then
    raise exception 'a stored house number is never changed or given to another property'
      using errcode = 'check_violation';
  end if;
  return new;
end
$$;
create trigger address_number_permanent before update on place.address_number
  for each row execute function place.keep_number_identity();

create trigger street_kept before delete on place.street
  for each row execute function ops.refuse_change();
create trigger property_kept before delete on place.property
  for each row execute function ops.refuse_change();
create trigger address_number_kept before delete on place.address_number
  for each row execute function ops.refuse_change();
create trigger p_number_kept before delete on place.p_number
  for each row execute function ops.refuse_change();

revoke execute on all functions in schema place from public;
grant usage on schema place to navmap_platform_app, navmap_platform_state;
grant select on all tables in schema place to navmap_platform_app, navmap_platform_state;
grant insert on place.provenance, place.street, place.property, place.footprint,
  place.address_number, place.contribution to navmap_platform_app;
grant update on place.street, place.property, place.footprint, place.address_number,
  place.contribution to navmap_platform_app;
-- States belong to one service (M5): other code can neither set nor change them.
grant insert (id, property_id, designator, kind, entrance), update (designator, entrance)
  on place.unit to navmap_platform_app;
grant update (state, state_changed_at) on place.unit, place.p_number to navmap_platform_state;
grant insert on place.p_number to navmap_platform_state;

-- migrate:down

drop schema place cascade;
