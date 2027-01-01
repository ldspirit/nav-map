-- migrate:up

-- People. Every table here disappears with the account it belongs to.
create schema person;

create table person.account (
  id uuid primary key default gen_random_uuid(),
  email text,
  phone text,
  display_name text,
  residence_country text check (residence_country ~ '^[A-Z]{2}$'),
  created_at timestamptz not null default now(),
  check (email is not null or phone is not null)
);
create unique index account_email on person.account (lower(email));
create unique index account_phone on person.account (phone);

create table person.device (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references person.account on delete cascade,
  label text,
  registered_at timestamptz not null default now(),
  revoked_at timestamptz
);
create index device_account on person.device (account_id);

-- The only link between a person and a place.
create table person.occupancy (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references person.account on delete cascade,
  property_id uuid not null,
  p_number text not null,
  valid_from timestamptz not null default now(),
  valid_to timestamptz,
  constraint occupancy_one_per_p_number unique (property_id, p_number),
  constraint occupancy_p_number foreign key (property_id, p_number)
    references place.p_number (property_id, value),
  check (valid_to > valid_from)
);
create index occupancy_account on person.occupancy (account_id);

create function person.keep_occupancy_holder() returns trigger
language plpgsql as $$
begin
  if tg_op = 'UPDATE' then
    if (new.id, new.account_id, new.property_id, new.p_number) is distinct from
       (old.id, old.account_id, old.property_id, old.p_number) then
      raise exception 'a P-number is never given to another person' using errcode = 'check_violation';
    end if;
  elsif exists (select 1 from place.p_number as n
      where n.property_id = new.property_id and n.value = new.p_number
        and n.holder_deleted_at is not null) then
    raise exception 'a P-number is never given to another person' using errcode = 'check_violation';
  end if;
  return null;
end
$$;
-- After the change, not before: an insert that waited for a deletion then sees its result.
create trigger occupancy_holder_permanent after insert or update on person.occupancy
  for each row execute function person.keep_occupancy_holder();

create table person.contribution_author (
  contribution_id uuid primary key references place.contribution,
  account_id uuid not null references person.account on delete cascade
);
create index contribution_author_account on person.contribution_author (account_id);

-- Identity, residence and ownership are separate facts; a badge never turns one into
-- another.
create table person.verification (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references person.account on delete cascade,
  kind text not null check (kind in ('identity', 'residential', 'ownership', 'business')),
  badge text not null check (badge in ('basic', 'gold', 'business', 'platinum')),
  unit_id uuid references place.unit,
  property_id uuid references place.property,
  status text not null default 'pending'
    check (status in ('pending', 'approved', 'rejected', 'expired')),
  decided_at timestamptz,
  expires_at timestamptz,
  check (badge <> 'basic' or kind = 'identity'),
  check (badge <> 'gold' or kind in ('residential', 'ownership')),
  check (badge <> 'business' or kind = 'business'),
  check (kind <> 'residential' or unit_id is not null),
  check (kind <> 'ownership' or property_id is not null),
  check (status <> 'approved' or expires_at is not null)
);
create index verification_account on person.verification (account_id);

-- Has no P-number, unit or property on purpose: a temporary address never becomes a
-- permanent one. Only a hash of the link token is stored.
create table person.temporary_share (
  id uuid primary key default gen_random_uuid(),
  account_id uuid not null references person.account on delete cascade,
  token_hash bytea not null unique check (octet_length(token_hash) = 32),
  label text not null,
  location geometry(Point, 4326) not null,
  starts_at timestamptz not null default now(),
  expires_at timestamptz not null,
  check (expires_at > starts_at)
);
create index temporary_share_account on person.temporary_share (account_id);

revoke execute on all functions in schema person from public;
grant usage on schema person to navmap_platform_app, navmap_platform_state;
grant select, insert, update on all tables in schema person to navmap_platform_app;
grant delete on person.device, person.temporary_share to navmap_platform_app;
grant select, insert, update on person.occupancy to navmap_platform_state;

-- migrate:down

drop schema person cascade;
