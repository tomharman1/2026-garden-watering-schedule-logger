# Garden watering logger

Saves Hydrawise watering history to a Supabase database every day, with
estimated gallons based on the GPM in each zone's name. It only reads from
Hydrawise; it never starts, stops or suspends watering.

| File | Purpose |
|---|---|
| `collector.py` | Fetches recent runs and saves new ones to Supabase |
| `supabase/schema.sql` | Creates the tables and the daily totals view |
| `supabase/002_foundation.sql` | Adds households, logins, zone details, settings history and meter readings |
| `.github/workflows/collect.yml` | Runs the collector daily |
| `hydrawise_poc.py` | Exports history to CSV by hand |

## Setup

1. Create a project at [supabase.com](https://supabase.com).
2. In its **SQL Editor**, paste and run `supabase/schema.sql`, then
   `supabase/002_foundation.sql`. Run each one once.
3. In **Settings > API Keys**, copy a secret key (`sb_secret_...`). The older
   `service_role` key won't work. The project URL
   (`https://<project>.supabase.co`) is in the **Connect** dialog.
4. In the GitHub repo, go to **Settings > Secrets and variables > Actions** and
   add these repository secrets:
   - `HYDRAWISE_USER`
   - `HYDRAWISE_PASSWORD`
   - `SUPABASE_URL`
   - `SUPABASE_SECRET_KEY`
5. Merge this to `main`. GitHub only runs schedules from the default branch.
6. In **Actions > Collect watering history**, choose **Run workflow** and set
   days to `730` to load all the history Hydrawise still has.

It then runs daily at 19:17 UTC and re-reads the last 30 days, so a few missed
days are filled in automatically.

## Data notes

- Times are stored in UTC. The `zone_daily_usage` view groups by Pacific Time.
- Each run keeps the GPM in effect when it was saved. To change a zone's GPM,
  rename the zone in Hydrawise; earlier runs keep their old estimate.
- If a zone's name has no clear GPM, gallons are left empty.
- `metered_gallons` is the flow meter's reading for a run, if Hydrawise reports
  one. In the daily view, `gallons` uses the meter and falls back to the estimate.
- Zone settings and program start times are saved when they change. Controller-wide
  weather rules (such as rain delays) aren't saved yet.
- Signed-in people can read only their own household's data, matched by the email
  in `household_members`. Never put the secret key in a website.
- A new controller isn't visible to anyone until its `household_id` is set.
- Fill in `zone_details` by hand. Area matters most for judging plant health.
- There are no automatic backups on Supabase's free plan.
