-- migrate:up

-- Billing. The payer, the member and the unit are three separate records. The keys still
-- connect a payer to a member's unit, so the API must refuse a payer who asks for a
-- member's documents, messages or location.
create schema billing;

create table billing.payer (
  id uuid primary key default gen_random_uuid(),
  -- Emptied when the person is deleted; payment records stay without a person.
  account_id uuid unique references person.account on delete set null,
  billing_country text not null check (billing_country ~ '^[A-Z]{2}$')
);

create table billing.plan (
  id uuid primary key default gen_random_uuid(),
  code text not null unique,
  kind text not null check (kind in ('individual', 'family', 'business')),
  available boolean not null default false
);

-- Amounts are whole numbers in the currency's smallest unit. No price is seeded.
create table billing.price (
  id uuid primary key default gen_random_uuid(),
  plan_id uuid not null references billing.plan,
  country text not null check (country ~ '^[A-Z]{2}$'),
  component text not null check (component in ('base', 'member', 'property')),
  period text not null check (period in ('month', 'year')),
  currency text not null check (currency ~ '^[A-Z]{3}$'),
  amount_minor bigint not null check (amount_minor >= 0),
  valid_from timestamptz not null,
  unique (plan_id, country, component, period, valid_from)
);

create table billing.country_multiplier (
  country text not null check (country ~ '^[A-Z]{2}$'),
  multiplier numeric(8, 4) not null check (multiplier > 0),
  valid_from timestamptz not null,
  primary key (country, valid_from)
);

create table billing.exchange_rate (
  base_currency text not null check (base_currency ~ '^[A-Z]{3}$'),
  quote_currency text not null check (quote_currency ~ '^[A-Z]{3}$'),
  rate numeric(18, 8) not null check (rate > 0),
  valid_from timestamptz not null,
  primary key (base_currency, quote_currency, valid_from),
  check (base_currency <> quote_currency)
);

create table billing.family_plan (
  id uuid primary key default gen_random_uuid(),
  payer_id uuid not null references billing.payer,
  plan_id uuid not null references billing.plan,
  created_at timestamptz not null default now()
);

create table billing.family_member (
  family_plan_id uuid not null references billing.family_plan,
  account_id uuid not null references person.account on delete cascade,
  joined_at timestamptz not null default now(),
  primary key (family_plan_id, account_id)
);
create index family_member_account on billing.family_member (account_id);

create table billing.subscription (
  id uuid primary key default gen_random_uuid(),
  payer_id uuid not null references billing.payer,
  plan_id uuid not null references billing.plan,
  family_plan_id uuid references billing.family_plan,
  unit_id uuid not null references place.unit,
  occupancy_id uuid references person.occupancy on delete set null,
  origin text not null check (origin in ('payment', 'trial', 'promotion')),
  period_start timestamptz not null,
  period_end timestamptz not null,
  cancelled_at timestamptz,
  check (period_end > period_start)
);
create index subscription_occupancy on billing.subscription (occupancy_id);
create index subscription_end on billing.subscription (period_end);

create table billing.payment (
  id uuid primary key default gen_random_uuid(),
  subscription_id uuid not null references billing.subscription,
  provider text not null,
  -- The provider's transaction reference. A wallet or telephone number is never stored.
  provider_ref text not null,
  status text not null check (status in ('pending', 'succeeded', 'refused', 'expired', 'refunded')),
  currency text not null check (currency ~ '^[A-Z]{3}$'),
  amount_minor bigint not null check (amount_minor >= 0),
  created_at timestamptz not null default now(),
  settled_at timestamptz,
  constraint payment_once unique (provider, provider_ref)
);

grant usage on schema billing to navmap_platform_app;
grant select on all tables in schema billing to navmap_platform_app;
grant insert, update on billing.payer, billing.family_plan, billing.family_member,
  billing.subscription, billing.payment to navmap_platform_app;
-- Plans, prices, multipliers and rates are read-only for services. The functions that change
-- them, each with its audit event, come with pricing (M7).
grant delete on billing.family_member to navmap_platform_app;

-- migrate:down

drop schema billing cascade;
