-- Households, logins, zone details, settings history and metered gallons.
-- Run once in the Supabase SQL Editor, after schema.sql. The previous
-- collector keeps working after this, so run it before merging the new one.

begin;

-- Households own controllers, and controllers own zones ----------------------

create table public.households (
  id         bigint generated always as identity primary key,
  name       text not null,
  created_at timestamptz not null default now()
);

-- People are matched by sign-in email, so they can be added before they first
-- sign in. Use only sign-in methods that verify the email, such as Google.
create table public.household_members (
  household_id bigint not null references public.households (id),
  email        text not null check (email = lower(email)),
  primary key (household_id, email)
);

create table public.controllers (
  id           bigint primary key,  -- Hydrawise controller ID
  household_id bigint references public.households (id),  -- null: nobody can see it
  name         text not null,
  time_zone    text not null default 'America/Los_Angeles'
);

insert into public.controllers (id, name)
select distinct on (controller_id) controller_id, controller_name
from public.zones order by controller_id;

with home as (insert into public.households (name) values ('Home') returning id)
update public.controllers set household_id = home.id from home;

alter table public.zones
  add foreign key (controller_id) references public.controllers (id);

-- Facts about each zone, entered by hand -------------------------------------

create table public.zone_details (
  zone_id        bigint primary key references public.zones (id),
  plant_type     text check (plant_type in ('lawn', 'shrubs', 'hedge', 'trees', 'other')),
  area_sq_ft     numeric check (area_sq_ft > 0),
  sprinkler_type text check (sprinkler_type in ('spray', 'rotor', 'drip', 'bubbler', 'other')),
  soil_type      text check (soil_type in ('sand', 'loam', 'clay', 'other')),
  sun            text check (sun in ('full', 'part', 'shade')),
  slope          text check (slope in ('flat', 'slight', 'steep')),
  notes          text
);

-- Start with what the zone names suggest. Everything else is left empty.
insert into public.zone_details (zone_id, plant_type, sprinkler_type)
select id,
  case
    when name ~* 'hedge|boxwood' then 'hedge'  -- before lawn: "boxwood edge of lawn"
    when name ~* 'lawn' then 'lawn'
    when name ~* 'shrub' then 'shrubs'
    when name ~* 'tree' then 'trees'
  end,
  case when name ~* 'drip' then 'drip' end
from public.zones;

-- Hydrawise settings, one row each time they change --------------------------

create table public.zone_settings_history (
  zone_id        bigint not null references public.zones (id),
  effective_from timestamptz not null,  -- when the change was first seen
  settings       jsonb not null,        -- as sent by Hydrawise
  primary key (zone_id, effective_from)
);

create table public.controller_settings_history (
  controller_id  bigint not null references public.controllers (id),
  effective_from timestamptz not null,
  settings       jsonb not null,
  primary key (controller_id, effective_from)
);

-- Flow meter readings --------------------------------------------------------

-- Null: Hydrawise gave no reading for the run.
alter table public.runs add column metered_gallons numeric check (metered_gallons >= 0);

-- "gallons" is the best figure for each run: the meter's, or the estimate when
-- the meter has nothing or reads zero.
create or replace view public.zone_daily_usage with (security_invoker = true) as
select
  (r.started_at at time zone c.time_zone)::date as day,
  z.id as zone_id,
  z.number as zone_number,
  z.name as zone_name,
  count(*) as runs,
  round(sum(r.duration_seconds) / 60.0, 2) as minutes,
  sum(r.estimated_gallons) as estimated_gallons,
  sum(r.metered_gallons) as metered_gallons,
  count(nullif(r.metered_gallons, 0)) as metered_runs,
  sum(coalesce(nullif(r.metered_gallons, 0), r.estimated_gallons)) as gallons
from public.runs r
join public.zones z on z.id = r.zone_id
join public.controllers c on c.id = z.controller_id
group by 1, 2, 3, 4;

-- Access: signed-in members can read their own household, and nothing else ---

create schema if not exists private;
revoke all on schema private from public;
grant usage on schema private to authenticated;

create function private.my_household_ids() returns setof bigint
language sql stable security definer set search_path = ''
as $$
  select household_id from public.household_members
  where email = lower(auth.jwt() ->> 'email')
$$;

create function private.my_zone_ids() returns setof bigint
language sql stable security definer set search_path = ''
as $$
  select z.id from public.zones z
  join public.controllers c on c.id = z.controller_id
  where c.household_id in (select private.my_household_ids())
$$;

revoke all on function private.my_household_ids(), private.my_zone_ids() from public;
grant execute on function private.my_household_ids(), private.my_zone_ids() to authenticated;

alter table public.households enable row level security;
alter table public.household_members enable row level security;
alter table public.controllers enable row level security;
alter table public.zone_details enable row level security;
alter table public.zone_settings_history enable row level security;
alter table public.controller_settings_history enable row level security;

create policy "members read" on public.households for select to authenticated
  using (id in (select private.my_household_ids()));
create policy "members read" on public.household_members for select to authenticated
  using (household_id in (select private.my_household_ids()));
create policy "members read" on public.controllers for select to authenticated
  using (household_id in (select private.my_household_ids()));
create policy "members read" on public.controller_settings_history for select to authenticated
  using (controller_id in (
    select id from public.controllers
    where household_id in (select private.my_household_ids())));
create policy "members read" on public.zones for select to authenticated
  using (id in (select private.my_zone_ids()));
create policy "members read" on public.zone_details for select to authenticated
  using (zone_id in (select private.my_zone_ids()));
create policy "members read" on public.zone_settings_history for select to authenticated
  using (zone_id in (select private.my_zone_ids()));
create policy "members read" on public.zone_gpm_history for select to authenticated
  using (zone_id in (select private.my_zone_ids()));
create policy "members read" on public.runs for select to authenticated
  using (zone_id in (select private.my_zone_ids()));

revoke all on public.households, public.household_members, public.controllers,
  public.zone_details, public.zone_settings_history,
  public.controller_settings_history from anon, authenticated;
grant select on public.households, public.household_members, public.controllers,
  public.zones, public.zone_details, public.zone_gpm_history,
  public.zone_settings_history, public.controller_settings_history,
  public.runs, public.zone_daily_usage to authenticated;
grant select, insert, update on public.controllers, public.zone_settings_history,
  public.controller_settings_history to service_role;
grant select on public.households, public.household_members, public.zone_details
  to service_role;

commit;
