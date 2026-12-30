-- Watering history tables. Run once in the Supabase SQL Editor.
-- Times are stored in UTC; the daily view groups by Pacific Time.

begin;

create table public.zones (
  id              bigint primary key,  -- Hydrawise zone ID
  controller_id   bigint not null,
  controller_name text not null,
  number          integer not null,
  name            text not null,
  updated_at      timestamptz not null default now()
);

-- One row each time a zone's GPM changes. Null means its name has no clear GPM.
create table public.zone_gpm_history (
  zone_id        bigint not null references public.zones (id),
  effective_from timestamptz not null,
  gpm            numeric check (gpm >= 0),
  primary key (zone_id, effective_from)
);

create table public.runs (
  id                text primary key,  -- Hydrawise run ID
  zone_id           bigint not null references public.zones (id),
  started_at        timestamptz not null,
  ended_at          timestamptz not null,
  duration_seconds  integer not null check (duration_seconds >= 0),
  status            text not null,
  gpm               numeric check (gpm >= 0),  -- as it was when the run was saved
  estimated_gallons numeric generated always as
                      (round(duration_seconds * gpm / 60, 2)) stored,
  created_at        timestamptz not null default now()
);

create index runs_zone_started_idx on public.runs (zone_id, started_at);
create index runs_started_idx on public.runs (started_at);

-- Ready-made totals for charts. security_invoker makes the view obey the
-- tables' Row Level Security instead of bypassing it.
create view public.zone_daily_usage with (security_invoker = true) as
select
  (r.started_at at time zone 'America/Los_Angeles')::date as day,
  z.id as zone_id,
  z.number as zone_number,
  z.name as zone_name,
  count(*) as runs,
  round(sum(r.duration_seconds) / 60.0, 2) as minutes,
  sum(r.estimated_gallons) as estimated_gallons
from public.runs r
join public.zones z on z.id = r.zone_id
group by 1, 2, 3, 4;

-- Row Level Security is on with no policies, so nobody can read this from a
-- website yet, signed in or not. Add grants and policies when building the app.
alter table public.zones enable row level security;
alter table public.zone_gpm_history enable row level security;
alter table public.runs enable row level security;

revoke all on public.zones, public.zone_gpm_history, public.runs,
  public.zone_daily_usage from anon, authenticated;

-- The collector uses the secret key, which acts as service_role.
grant select, insert, update on public.zones, public.zone_gpm_history, public.runs
  to service_role;
grant select on public.zone_daily_usage to service_role;

commit;
