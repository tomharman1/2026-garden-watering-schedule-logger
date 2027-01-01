import { UsageView } from "@/components/usage-view";
import { getDailyUsage, getTimeZones, todayIn } from "@/lib/data";

export default async function Home() {
  const [rows, timeZones] = await Promise.all([getDailyUsage(), getTimeZones()]);
  const [timeZone] = timeZones.values();

  return (
    <main>
      <header className="mb-5 flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold">Garden watering</h1>
        <div className="flex items-center gap-4 text-sm text-muted">
          <a href="/export" download className="py-2 underline">Export CSV</a>
          <form action="/auth/signout" method="post">
            <button className="py-2 underline">Sign out</button>
          </form>
        </div>
      </header>
      {timeZone ? (
        <UsageView rows={rows} today={todayIn(timeZone)} showZones />
      ) : (
        <p className="py-12 text-center text-muted">
          Your Google account isn’t linked to a household yet. Add its email to household_members in Supabase.
        </p>
      )}
    </main>
  );
}
