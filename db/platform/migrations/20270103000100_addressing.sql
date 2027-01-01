-- migrate:up

-- One building of a dataset is stored once, however often its file is loaded.
create unique index provenance_dataset_object on place.provenance (source, source_ref)
  where source in ('open_buildings', 'satellite_dataset', 'government');

create index street_label on place.street using gist (label_point);
create index street_ways on place.street using gin (osm_way_ids);

-- A road can grow at the end where its numbers start. A property there lies before that
-- start, so its distance along the street is below zero (ADR 0013).
alter table place.address_number drop constraint address_number_distance_m_check;

-- Work that the automatic rules leave to an administrator (ADR 0013). There is one task for
-- each kind and subject. A street whose road changes again gets its task opened again.
create table place.review_task (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('number_before_first', 'suffixes_used_up', 'numbering_problem',
    'street_without_road', 'street_road_changed', 'street_named_in_openstreetmap',
    'street_has_existing_numbers', 'no_name_left')),
  country text not null check (country ~ '^[A-Z]{2}$'),
  subject text not null check (subject ~ '^(property|street|way):[0-9a-f-]+$'),
  street_id uuid references place.street,
  property_id uuid references place.property,
  location geometry(Point, 4326) not null,
  details jsonb not null default '{}',
  status text not null default 'open' check (status in ('open', 'done')),
  decision text,
  created_at timestamptz not null default now(),
  decided_at timestamptz,
  constraint review_task_once unique (kind, subject),
  check ((status = 'done') = (decided_at is not null)),
  check (status <> 'done' or decision is not null)
);
create index review_task_open on place.review_task (kind) where status = 'open';

-- The only house numbers that anything public may show: those of a property where
-- somebody's address is active or in its grace period. A reserved number is not in it.
create view place.public_house_number as
  select n.id, n.street_id, n.property_id, n.number, n.suffix, p.location
    from place.address_number as n
    join place.property as p on p.id = n.property_id
    where n.superseded_at is null
      and exists (select 1 from place.unit as u
                    where u.property_id = n.property_id and u.state in ('active', 'grace'));

-- An address that somebody activated must survive every merge, split and correction, also
-- while it is inactive or suspended: its holder may come back to it.
create function place.has_activated_unit(p_property uuid) returns boolean
language sql stable set search_path = pg_catalog, place, pg_temp as $$
  select exists (select 1 from place.unit
                   where property_id = p_property
                     and state in ('active', 'grace', 'inactive', 'suspended'))
$$;

-- Two candidates turn out to be one compound. The merged one stays as a record. Its units
-- and P-numbers are not touched, and its house number goes on working while one of its
-- addresses was activated. No number is ever moved to another property.
create function place.merge_properties(
  p_keep uuid, p_merge uuid, p_actor_kind text, p_actor_ref uuid, p_reason text
) returns void
language plpgsql security definer set search_path = pg_catalog, ops, place, pg_temp as $$
declare
  v_keep record;
  v_merge record;
  v_moved integer;
  v_number record;
begin
  perform 1 from place.property where id in (p_keep, p_merge) order by id for update;
  select * into v_keep from place.property where id = p_keep;
  select * into v_merge from place.property where id = p_merge;
  if v_keep.id is null or v_merge.id is null then
    raise exception 'property not found' using errcode = 'no_data_found';
  end if;
  if p_keep = p_merge or v_keep.merged_into is not null or v_merge.merged_into is not null
     or v_keep.country <> v_merge.country then
    raise exception 'these two properties cannot be merged' using errcode = 'check_violation';
  end if;
  select * into v_number from place.address_number
    where property_id = p_merge and superseded_at is null;
  if v_number.id is not null and not exists (select 1 from place.address_number
      where property_id = p_keep and superseded_at is null) then
    raise exception 'keep the property that has the house number' using errcode = 'check_violation';
  end if;

  update place.footprint set property_id = p_keep where property_id = p_merge;
  get diagnostics v_moved = row_count;
  update place.property set merged_into = p_keep where id = p_merge;
  update place.property set confidence = 1,
      location = coalesce((select public.st_centroid(public.st_collect(outline))
                             from place.footprint where property_id = p_keep), location)
    where id = p_keep;
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'property.merge', 'property', p_keep, p_reason,
    null, jsonb_build_object('footprints', v_moved));
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'property.merge_into_another', 'property', p_merge,
    p_reason, null, null);

  if v_number.id is not null and not place.has_activated_unit(p_merge) then
    update place.address_number set superseded_at = now() where id = v_number.id;
    perform ops.write_audit(p_actor_kind, p_actor_ref, 'address_number.withdraw', 'address_number',
      v_number.id, p_reason,
      jsonb_build_object('number', v_number.number, 'suffix', v_number.suffix, 'side', v_number.side), null);
  end if;
end
$$;

-- One candidate turns out to be two compounds. The buildings named go to a new property.
-- The old one keeps its number, units and P-numbers; the new one is numbered by the next
-- numbering run, as a property that arrived later.
create function place.split_property(
  p_property uuid, p_footprints uuid[], p_actor_kind text, p_actor_ref uuid, p_reason text
) returns uuid
language plpgsql security definer set search_path = pg_catalog, ops, place, pg_temp as $$
declare
  v_old record;
  v_new uuid;
  v_provenance bigint;
  v_all integer;
  v_chosen integer;
begin
  select * into v_old from place.property where id = p_property for update;
  if v_old.id is null then
    raise exception 'property not found' using errcode = 'no_data_found';
  end if;
  select count(*), count(*) filter (where id = any (p_footprints)) into v_all, v_chosen
    from place.footprint where property_id = p_property;
  if v_old.merged_into is not null or v_chosen = 0 or v_chosen = v_all
     or v_chosen <> cardinality(array(select distinct unnest(p_footprints))) then
    raise exception 'name some, and not all, of the buildings of this property'
      using errcode = 'check_violation';
  end if;

  insert into place.provenance (source, licence, obtained_on, source_ref)
    values (case p_actor_kind when 'administrator' then 'administrator'
                              when 'account' then 'user_contribution'
                              else 'platform_processing' end,
            'Proprietary', current_date, 'split of a property')
    returning id into v_provenance;
  insert into place.property (country, location, confidence, provenance_id)
    select v_old.country, public.st_centroid(public.st_collect(outline)), 1, v_provenance
      from place.footprint where id = any (p_footprints)
    returning id into v_new;
  update place.footprint set property_id = v_new where id = any (p_footprints);
  update place.property set confidence = 1,
      location = (select public.st_centroid(public.st_collect(outline))
                    from place.footprint where property_id = p_property)
    where id = p_property;
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'property.split', 'property', p_property, p_reason,
    jsonb_build_object('footprints', v_all), jsonb_build_object('footprints', v_all - v_chosen));
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'property.create_by_split', 'property', v_new,
    p_reason, null, jsonb_build_object('footprints', v_chosen));
  return v_new;
end
$$;

-- A property is at another place, or its entrance is now known. Its number stays.
create function place.correct_property(
  p_property uuid, p_location public.geometry, p_entrance public.geometry,
  p_actor_kind text, p_actor_ref uuid, p_reason text
) returns void
language plpgsql security definer set search_path = pg_catalog, ops, place, pg_temp as $$
declare
  v_old record;
begin
  select * into v_old from place.property where id = p_property for update;
  if v_old.id is null then
    raise exception 'property not found' using errcode = 'no_data_found';
  end if;
  if v_old.merged_into is not null or (p_location is null and p_entrance is null) then
    raise exception 'nothing to correct at this property' using errcode = 'check_violation';
  end if;
  update place.property
    set location = coalesce(p_location, location), entrance = coalesce(p_entrance, entrance)
    where id = p_property;
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'property.correct', 'property', p_property, p_reason,
    null, jsonb_build_object(
      'moved_m', round(public.st_distance(v_old.location::public.geography,
                                          coalesce(p_location, v_old.location)::public.geography)::numeric, 1),
      'entrance', p_entrance is not null));
end
$$;

-- A house number was wrong. It is withdrawn and stays used up for ever; the next numbering
-- run gives the property a new one. An activated address is not changed here: its holder
-- has to be told first, and that comes with the notices of a later milestone.
create function place.withdraw_number(
  p_property uuid, p_actor_kind text, p_actor_ref uuid, p_reason text
) returns void
language plpgsql security definer set search_path = pg_catalog, ops, place, pg_temp as $$
declare
  v_number record;
begin
  perform 1 from place.property where id = p_property for update;
  select * into v_number from place.address_number
    where property_id = p_property and superseded_at is null for update;
  if v_number.id is null then
    raise exception 'this property has no house number' using errcode = 'no_data_found';
  end if;
  if place.has_activated_unit(p_property) then
    raise exception 'an activated address cannot be changed here' using errcode = 'check_violation';
  end if;
  update place.address_number set superseded_at = now() where id = v_number.id;
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'address_number.withdraw', 'address_number',
    v_number.id, p_reason,
    jsonb_build_object('number', v_number.number, 'suffix', v_number.suffix, 'side', v_number.side), null);
end
$$;

insert into ops.audit_visible_field (entity, field) values
  ('property', 'footprints'), ('property', 'moved_m'), ('property', 'entrance'),
  ('addressing_run', 'district'), ('addressing_run', 'footprints'), ('addressing_run', 'properties'),
  ('addressing_run', 'streets'), ('addressing_run', 'numbers'), ('addressing_run', 'tasks');

-- From here on a property, its buildings and its house number change only through the
-- functions above, which write the audit event. The services keep the right to add new
-- ones, and to put a building that has no property yet into one.
revoke update on place.property, place.address_number, place.footprint from navmap_platform_app;
grant update (property_id) on place.footprint to navmap_platform_app;

create function place.keep_footprint_property() returns trigger
language plpgsql as $$
begin
  if old.property_id is not null and new.property_id is distinct from old.property_id
     and not has_table_privilege(current_user, 'place.property', 'update') then
    raise exception 'a building changes its property only through a recorded merge or split'
      using errcode = 'check_violation';
  end if;
  return new;
end
$$;
create trigger footprint_property_kept before update on place.footprint
  for each row execute function place.keep_footprint_property();

revoke execute on all functions in schema place from public;
grant select on place.review_task, place.public_house_number to navmap_platform_app, navmap_platform_state;
grant insert on place.review_task to navmap_platform_app;
grant update (status, decision, decided_at, details) on place.review_task to navmap_platform_app;
grant execute on function place.has_activated_unit(uuid) to navmap_platform_app, navmap_platform_state;
grant execute on function
  place.merge_properties(uuid, uuid, text, uuid, text),
  place.split_property(uuid, uuid[], text, uuid, text),
  place.correct_property(uuid, public.geometry, public.geometry, text, uuid, text),
  place.withdraw_number(uuid, text, uuid, text)
  to navmap_platform_app;

-- migrate:down

drop trigger footprint_property_kept on place.footprint;
drop function place.keep_footprint_property();
revoke update (property_id) on place.footprint from navmap_platform_app;
grant update on place.property, place.address_number, place.footprint to navmap_platform_app;
delete from ops.audit_visible_field
  where entity = 'addressing_run' or (entity = 'property' and field in ('footprints', 'moved_m', 'entrance'));
drop function place.withdraw_number(uuid, text, uuid, text);
drop function place.correct_property(uuid, public.geometry, public.geometry, text, uuid, text);
drop function place.split_property(uuid, uuid[], text, uuid, text);
drop function place.merge_properties(uuid, uuid, text, uuid, text);
drop function place.has_activated_unit(uuid);
drop view place.public_house_number;
drop table place.review_task;
alter table place.address_number
  add constraint address_number_distance_m_check check (distance_m >= 0);
drop index place.street_ways;
drop index place.street_label;
drop index place.provenance_dataset_object;
