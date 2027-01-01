-- migrate:up

-- Operational tables: environment marker, settings and audit log.
create schema ops;

-- One row, written by the migration runner. Services refuse a database whose marker
-- is not their own environment.
create table ops.environment (
  only_row boolean primary key default true check (only_row),
  name text not null check (name in ('development', 'testing', 'production')),
  kind text not null check (kind = 'platform')
);

create function ops.refuse_change() returns trigger
language plpgsql as $$
begin
  raise exception '% on %.% is not allowed', tg_op, tg_table_schema, tg_table_name
    using errcode = 'insufficient_privilege';
end
$$;

-- Audit log. Nobody updates or deletes an event; retention is added with the admin
-- dashboard (M10) as its own migration.
create table ops.audit_event (
  id bigint generated always as identity primary key,
  occurred_at timestamptz not null default clock_timestamp(),
  actor_kind text not null check (actor_kind in ('account', 'administrator', 'system')),
  actor_ref uuid,
  -- Plain names without digits, so no identifier fits in them.
  action text not null check (action ~ '^[a-z_]+([.][a-z_]+)*$'),
  entity text not null check (entity ~ '^[a-z_]+$'),
  -- A row id and nothing else. An address, P-number or contact detail is not a UUID.
  entity_ref uuid,
  reason text,
  before_value jsonb,
  after_value jsonb,
  network cidr,
  check (actor_kind = 'system' or actor_ref is not null)
);
create index audit_event_entity on ops.audit_event (entity, entity_ref, occurred_at);
create index audit_event_time on ops.audit_event (occurred_at);

create trigger audit_event_permanent before update or delete on ops.audit_event
  for each row execute function ops.refuse_change();
create trigger audit_event_no_truncate before truncate on ops.audit_event
  for each statement execute function ops.refuse_change();

-- Only the fields listed here are written in clear. Everything else is redacted, so a
-- new column is hidden until somebody decides otherwise.
create table ops.audit_visible_field (
  entity text not null,
  field text not null,
  primary key (entity, field)
);

create function ops.redact_value(p_entity text, p_value jsonb) returns jsonb
language sql stable as $$
  select case
    when p_value is null then null
    when jsonb_typeof(p_value) <> 'object' then '"[redacted]"'::jsonb
    else coalesce((
      select jsonb_object_agg(case when e.key ~ '^[a-z_]+$' then e.key else '[redacted]' end, case
        when v.field is not null and jsonb_typeof(e.value) not in ('object', 'array') then e.value
        else '"[redacted]"'::jsonb
      end)
      from jsonb_each(p_value) as e
      left join ops.audit_visible_field as v on v.entity = p_entity and v.field = e.key
    ), '{}'::jsonb)
  end
$$;

-- Free text cannot be fully redacted. This removes e-mail addresses, P-numbers and long
-- digit runs such as telephone or document numbers.
create function ops.redact_text(p_text text) returns text
language sql immutable as $$
  select regexp_replace(regexp_replace(regexp_replace(p_text,
    '[[:alnum:]._%+-]+@[[:alnum:].-]+', '[redacted]', 'g'),
    '\mP[0-9]{4,}\M', '[redacted]', 'gi'),
    '\+?[0-9]([ .-]?[0-9]){6,}', '[redacted]', 'g')
$$;

create function ops.write_audit(
  p_actor_kind text, p_actor_ref uuid, p_action text, p_entity text, p_entity_ref uuid,
  p_reason text, p_before jsonb, p_after jsonb, p_address inet default null
) returns bigint
language sql security definer set search_path = pg_catalog, ops, pg_temp as $$
  insert into ops.audit_event
    (actor_kind, actor_ref, action, entity, entity_ref, reason, before_value, after_value, network)
  values (
    p_actor_kind, p_actor_ref, p_action, p_entity, p_entity_ref,
    ops.redact_text(p_reason),
    ops.redact_value(p_entity, p_before),
    ops.redact_value(p_entity, p_after),
    -- Only the network part of an address is kept: /24 for IPv4, /48 for IPv6.
    network(set_masklen(p_address, case family(p_address) when 4 then 24 else 48 end))::cidr
  )
  returning id
$$;

-- Settings. Definitions say what exists; values are entered by an administrator. There
-- are deliberately no default values: a missing one is an error, never a guess.
create table ops.setting_definition (
  key text primary key check (key ~ '^[a-z][a-z0-9_]*$'),
  value_type text not null check (value_type in ('integer', 'decimal', 'boolean', 'text')),
  unit text,
  per_country boolean not null,
  description text not null
);

create table ops.setting (
  id bigint generated always as identity primary key,
  key text not null references ops.setting_definition,
  country text check (country ~ '^[A-Z]{2}$'),
  value jsonb not null,
  updated_at timestamptz not null default now(),
  constraint setting_once_per_country unique nulls not distinct (key, country)
);

create function ops.check_setting() returns trigger
language plpgsql as $$
declare
  d record;
  ok boolean;
begin
  select * into strict d from ops.setting_definition where key = new.key;
  if new.country is not null and not d.per_country then
    raise exception 'setting % is not set per country', new.key using errcode = 'check_violation';
  end if;
  ok := case d.value_type
    when 'integer' then jsonb_typeof(new.value) = 'number' and new.value::text ~ '^-?[0-9]+$'
    when 'decimal' then jsonb_typeof(new.value) = 'number'
    when 'boolean' then jsonb_typeof(new.value) = 'boolean'
    else jsonb_typeof(new.value) = 'string'
  end;
  if not ok then
    raise exception 'setting % needs a value of type %', new.key, d.value_type
      using errcode = 'check_violation';
  end if;
  return new;
end
$$;
create trigger setting_checked before insert or update on ops.setting
  for each row execute function ops.check_setting();

-- The only way a service changes a setting: the value and its audit event together.
create function ops.change_setting(
  p_key text, p_country text, p_value jsonb, p_actor_kind text, p_actor_ref uuid, p_reason text
) returns void
language plpgsql security definer set search_path = pg_catalog, ops, pg_temp as $$
declare
  v_old jsonb;
begin
  select value into v_old from ops.setting
    where key = p_key and country is not distinct from p_country for update;
  insert into ops.setting (key, country, value) values (p_key, p_country, p_value)
    on conflict on constraint setting_once_per_country
    do update set value = excluded.value, updated_at = now();
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'setting.change', 'setting', null, p_reason,
    jsonb_build_object('key', p_key, 'country', p_country, 'value', v_old),
    jsonb_build_object('key', p_key, 'country', p_country, 'value', p_value));
end
$$;

insert into ops.audit_visible_field (entity, field) values
  ('setting', 'key'), ('setting', 'country'), ('setting', 'value'),
  ('unit', 'state'), ('unit', 'kind'),
  ('p_number', 'state'),
  ('address_number', 'number'), ('address_number', 'suffix'), ('address_number', 'side'),
  ('price', 'amount_minor'), ('price', 'currency');

insert into ops.setting_definition (key, value_type, unit, per_country, description) values
  ('grace_period', 'integer', 'days', true, 'Time an address still resolves after a missed renewal'),
  ('trial_length', 'integer', 'days', true, 'Length of a free trial'),
  ('offline_address_validity', 'integer', 'days', true, 'Time a cached address resolves without synchronization'),
  ('offline_sync_interval', 'integer', 'hours', true, 'How often a connected device refreshes cached addresses'),
  ('on_site_radius', 'integer', 'metres', true, 'Distance from the unit accepted by the on-site activation check'),
  ('failed_lookups_per_property', 'integer', 'per hour', true, 'Failed P-number lookups at a property before sign-in is required'),
  ('server_routes_per_device', 'integer', 'per day', true, 'Free server-side routes for one device'),
  ('street_attach_distance', 'integer', 'metres', true, 'Farthest a property may be from its street and still be numbered'),
  ('compound_confidence', 'decimal', 'share', true, 'Lowest confidence at which a compound is numbered without review');

revoke execute on all functions in schema ops from public;
grant usage on schema ops to navmap_platform_app, navmap_platform_state;
grant select on ops.environment, ops.setting, ops.setting_definition
  to navmap_platform_app, navmap_platform_state;
grant execute on function
  ops.write_audit(text, uuid, text, text, uuid, text, jsonb, jsonb, inet)
  to navmap_platform_app, navmap_platform_state;
grant execute on function ops.change_setting(text, text, jsonb, text, uuid, text)
  to navmap_platform_app;

-- migrate:down

drop schema ops cascade;
