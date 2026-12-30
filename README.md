# Garden watering logger

Saves Hydrawise watering history to a Supabase database every day, with
estimated gallons based on the GPM in each zone's name. It only reads from
Hydrawise; it never starts, stops or suspends watering.

| File | Purpose |
|---|---|
| `collector.py` | Fetches recent runs and saves new ones to Supabase |
| `supabase/schema.sql` | Creates the tables and the daily totals view |
| `.github/workflows/collect.yml` | Runs the collector daily |
| `hydrawise_poc.py` | Exports history to CSV by hand |

## Setup

1. Create a project at [supabase.com](https://supabase.com).
2. In its **SQL Editor**, paste and run `supabase/schema.sql`.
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
- Row Level Security is on with no policies, so a website can't read the data
  until you add some. Never put the secret key in a website.
- There are no automatic backups on Supabase's free plan.
