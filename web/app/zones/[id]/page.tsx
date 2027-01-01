import Link from "next/link";
import { notFound } from "next/navigation";
import { UsageView } from "@/components/usage-view";
import { getDailyUsage, getRuns, getTimeZones, getZones, todayIn } from "@/lib/data";
import { shortName } from "@/lib/usage";

const SHOWN = 100;

export default async function ZonePage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  if (!Number.isSafeInteger(id)) notFound();

  const [zones, timeZones, rows, runs] = await Promise.all([
    getZones(), getTimeZones(), getDailyUsage(id), getRuns(id),
  ]);
  const zone = zones.find((z) => z.id === id);
  const timeZone = zone && timeZones.get(zone.controller_id);
  if (!zone || !timeZone) notFound();

  const when = new Intl.DateTimeFormat("en-US", {
    timeZone, month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
  });
  const gallons = (n: number | null) => (n === null ? "–" : n.toFixed(1));

  return (
    <main>
      <Link href="/" className="inline-block py-2 text-sm text-muted underline">All zones</Link>
      <h1 className="mb-5 text-xl font-semibold">{shortName(zone.name)}</h1>
      <UsageView rows={rows} today={todayIn(timeZone)} showZones={false} />

      <section className="mt-4 rounded-xl border border-line bg-card p-4">
        <h2 className="font-semibold">Runs, in gallons</h2>
        {runs.length > SHOWN && (
          <p className="text-sm text-muted">Latest {SHOWN} of {runs.length}. Export CSV has them all.</p>
        )}
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-sm tabular-nums">
            <thead className="text-left text-muted">
              <tr>
                <th className="py-2 pr-4 font-normal">Started</th>
                <th className="pr-4 text-right font-normal">Min</th>
                <th className="pr-4 text-right font-normal">Measured</th>
                <th className="pr-4 text-right font-normal">Estimated</th>
                <th className="font-normal">Status</th>
              </tr>
            </thead>
            <tbody>
              {runs.slice(0, SHOWN).map((r) => (
                <tr key={r.id} className="border-t border-line">
                  <td className="py-2 pr-4 whitespace-nowrap">{when.format(new Date(r.started_at))}</td>
                  <td className="pr-4 text-right">{(r.duration_seconds / 60).toFixed(1)}</td>
                  <td className="pr-4 text-right">{gallons(r.metered_gallons)}</td>
                  <td className="pr-4 text-right">{gallons(r.estimated_gallons)}</td>
                  <td className="min-w-48">{r.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
