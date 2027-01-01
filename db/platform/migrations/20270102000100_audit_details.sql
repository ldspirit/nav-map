-- migrate:up

-- A field shown in clear can still receive a wrong value from a caller, so its text is
-- cleaned like a reason.
create or replace function ops.redact_value(p_entity text, p_value jsonb) returns jsonb
language sql stable as $$
  select case
    when p_value is null then null
    when jsonb_typeof(p_value) <> 'object' then '"[redacted]"'::jsonb
    else coalesce((
      select jsonb_object_agg(case when e.key ~ '^[a-z_]+$' then e.key else '[redacted]' end, case
        when v.field is not null and jsonb_typeof(e.value) not in ('object', 'array') then
          case jsonb_typeof(e.value)
            when 'string' then to_jsonb(ops.redact_text(e.value #>> '{}'))
            else e.value
          end
        else '"[redacted]"'::jsonb
      end)
      from jsonb_each(p_value) as e
      left join ops.audit_visible_field as v on v.entity = p_entity and v.field = e.key
    ), '{}'::jsonb)
  end
$$;

-- A P-number that was already retired keeps its date and gets no second event.
create or replace function person.delete_account(
  p_account uuid, p_actor_kind text, p_actor_ref uuid, p_reason text
) returns void
language plpgsql security definer set search_path = pg_catalog, ops, person, place, pg_temp as $$
declare
  v_units uuid[] := '{}';
  v_row record;
begin
  perform 1 from person.account where id = p_account for update;
  if not found then
    raise exception 'account not found' using errcode = 'no_data_found';
  end if;

  for v_row in
    select n.id, n.unit_id, n.state from place.p_number as n
      join person.occupancy as o on o.property_id = n.property_id and o.p_number = n.value
      where o.account_id = p_account order by n.id for update of n
  loop
    update place.p_number set holder_deleted_at = now(), state = 'retired',
        state_changed_at = case when state = 'retired' then state_changed_at else now() end
      where id = v_row.id;
    continue when v_row.state = 'retired'; -- nothing changed for anybody who looks it up
    v_units := v_units || v_row.unit_id;
    perform ops.write_audit(p_actor_kind, p_actor_ref, 'p_number.state', 'p_number', v_row.id,
      p_reason, jsonb_build_object('state', v_row.state), jsonb_build_object('state', 'retired'));
  end loop;

  -- A unit stays active only while another occupant's P-number still resolves.
  for v_row in
    select u.id, u.state from place.unit as u
      where u.id = any (v_units) and u.state in ('active', 'grace') order by u.id for update
  loop
    if not exists (select 1 from place.p_number as n
        where n.unit_id = v_row.id and n.state in ('active', 'grace')) then
      update place.unit set state = 'inactive', state_changed_at = now() where id = v_row.id;
      perform ops.write_audit(p_actor_kind, p_actor_ref, 'unit.state', 'unit', v_row.id,
        p_reason, jsonb_build_object('state', v_row.state), jsonb_build_object('state', 'inactive'));
    end if;
  end loop;

  delete from person.account where id = p_account;
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'account.delete', 'account',
    p_account, p_reason, null, null);
end
$$;

-- migrate:down

create or replace function person.delete_account(
  p_account uuid, p_actor_kind text, p_actor_ref uuid, p_reason text
) returns void
language plpgsql security definer set search_path = pg_catalog, ops, person, place, pg_temp as $$
declare
  v_units uuid[] := '{}';
  v_row record;
begin
  perform 1 from person.account where id = p_account for update;
  if not found then
    raise exception 'account not found' using errcode = 'no_data_found';
  end if;

  for v_row in
    select n.id, n.unit_id, n.state from place.p_number as n
      join person.occupancy as o on o.property_id = n.property_id and o.p_number = n.value
      where o.account_id = p_account order by n.id for update of n
  loop
    update place.p_number set state = 'retired', state_changed_at = now(), holder_deleted_at = now()
      where id = v_row.id;
    v_units := v_units || v_row.unit_id;
    perform ops.write_audit(p_actor_kind, p_actor_ref, 'p_number.state', 'p_number', v_row.id,
      p_reason, jsonb_build_object('state', v_row.state), jsonb_build_object('state', 'retired'));
  end loop;

  -- A unit stays active only while another occupant's P-number still resolves.
  for v_row in
    select u.id, u.state from place.unit as u
      where u.id = any (v_units) and u.state in ('active', 'grace') order by u.id for update
  loop
    if not exists (select 1 from place.p_number as n
        where n.unit_id = v_row.id and n.state in ('active', 'grace')) then
      update place.unit set state = 'inactive', state_changed_at = now() where id = v_row.id;
      perform ops.write_audit(p_actor_kind, p_actor_ref, 'unit.state', 'unit', v_row.id,
        p_reason, jsonb_build_object('state', v_row.state), jsonb_build_object('state', 'inactive'));
    end if;
  end loop;

  delete from person.account where id = p_account;
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'account.delete', 'account',
    p_account, p_reason, null, null);
end
$$;

create or replace function ops.redact_value(p_entity text, p_value jsonb) returns jsonb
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
