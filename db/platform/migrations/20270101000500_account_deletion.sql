-- migrate:up

-- Deletes a person and keeps the place: the property, its units, its reserved number and
-- the list of P-numbers already used there.
create function person.delete_account(
  p_account uuid, p_actor_kind text, p_actor_ref uuid, p_reason text
) returns void
language plpgsql security definer set search_path = pg_catalog, ops, person, place, pg_temp as $$
declare
  v_units uuid[];
begin
  perform 1 from person.account where id = p_account for update;
  if not found then
    raise exception 'account not found' using errcode = 'no_data_found';
  end if;

  with retired as (
    update place.p_number as n set state = 'retired', state_changed_at = now()
      from person.occupancy as o
      where o.account_id = p_account and n.property_id = o.property_id and n.value = o.p_number
      returning n.unit_id
  )
  select coalesce(array_agg(distinct unit_id), '{}') into v_units from retired;

  -- A unit stays active only while another occupant's P-number still resolves.
  update place.unit as u set state = 'inactive', state_changed_at = now()
    where u.id = any (v_units) and u.state in ('active', 'grace')
      and not exists (select 1 from place.p_number as n
        where n.unit_id = u.id and n.state in ('active', 'grace'));

  delete from person.account where id = p_account;
  perform ops.write_audit(p_actor_kind, p_actor_ref, 'account.delete', 'account',
    p_account::text, p_reason, null, null);
end
$$;

revoke execute on function person.delete_account(uuid, text, uuid, text) from public;
grant execute on function person.delete_account(uuid, text, uuid, text) to navmap_platform_app;

-- migrate:down

drop function person.delete_account(uuid, text, uuid, text);
