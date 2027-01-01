"use client";

import Link from "next/link";
import { useState } from "react";
import {
  addDays, bucketize, byZone, dayLabel, inRange, shortName, sum, whole,
  type DailyUsage, type Grain,
} from "@/lib/usage";
import { UsageChart } from "./usage-chart";

const RANGES = { "30 days": 30, "90 days": 90, "1 year": 365, All: null } as const;
const GRAINS = { Day: "day", Week: "week", Month: "month" } as const;

function Choice<T extends string>({ label, options, value, onChange }: {
  label: string; options: T[]; value: T; onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex rounded-lg border border-line bg-card p-0.5 text-sm">
      {options.map((option) => (
        <button key={option} aria-pressed={option === value} onClick={() => onChange(option)}
          className={`min-h-10 rounded-md px-3 ${option === value ? "bg-ink text-card" : "text-muted"}`}>
          {option}
        </button>
      ))}
    </div>
  );
}

function Tile({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div className="rounded-xl border border-line bg-card p-4">
      <div className="text-sm text-muted">{label}</div>
      <div className="mt-1 text-2xl font-semibold">{value}</div>
      {note && <div className="mt-1 text-sm text-muted">{note}</div>}
    </div>
  );
}

/** Range controls, totals and chart. Lists zones too, unless it's for one zone. */
export function UsageView({ rows, today, showZones }: {
  rows: DailyUsage[]; today: string; showZones: boolean;
}) {
  const [range, setRange] = useState<keyof typeof RANGES>("90 days");
  const [grainName, setGrainName] = useState<keyof typeof GRAINS>("Week");
  const grain: Grain = GRAINS[grainName];

  if (rows.length === 0) return <p className="py-12 text-center text-muted">No watering recorded yet.</p>;

  const first = rows[0].day; // rows are sorted by day
  const last = rows[rows.length - 1].day;
  const days = RANGES[range];
  const start = days === null ? first : addDays(today, 1 - days);
  const from = start < first ? first : start; // don't draw time before records began
  const current = inRange(rows, from, today);
  const gallons = sum(current, (r) => r.gallons);
  const runs = sum(current, (r) => r.runs);
  const meteredRuns = sum(current, (r) => r.metered_runs);

  // Only compare with the previous period if records cover all of it.
  const previousStart = days === null ? null : addDays(start, -days);
  const previous = previousStart !== null && previousStart >= first
    ? sum(inRange(rows, previousStart, addDays(start, -1)), (r) => r.gallons) : 0;
  const change = Math.round((gallons / previous - 1) * 100);

  const zones = showZones ? byZone(current) : [];
  const most = zones[0]?.gallons || 1;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Choice label="Date range" options={Object.keys(RANGES) as (keyof typeof RANGES)[]} value={range} onChange={setRange} />
        <Choice label="Group by" options={Object.keys(GRAINS) as (keyof typeof GRAINS)[]} value={grainName} onChange={setGrainName} />
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Tile label="Water used" value={`${whole(gallons)} gal`}
          note={previous > 0 ? `${change > 0 ? "+" : ""}${change}% vs previous ${range}` : `Since ${dayLabel(from)}`} />
        <Tile label="Run time" value={`${(sum(current, (r) => r.minutes) / 60).toFixed(1)} hr`} note={`${whole(runs)} runs`} />
        <Tile label="Measured by meter" value={runs ? `${Math.round((meteredRuns / runs) * 100)}%` : "–"} note="of runs" />
        <Tile label="Last watered" value={dayLabel(last)}
          note={`${whole((Date.parse(today) - Date.parse(last)) / 86_400_000)} days ago`} />
      </div>

      <section className="rounded-xl border border-line bg-card p-4">
        <h2 className="mb-2 font-semibold">Gallons per {grain}</h2>
        <UsageChart buckets={bucketize(current, grain, from, today)} grain={grain} />
      </section>

      {showZones && (
        <section className="rounded-xl border border-line bg-card p-4">
          <h2 className="mb-2 font-semibold">Gallons by zone</h2>
          {zones.length === 0 && <p className="text-muted">No watering in this period.</p>}
          <ul>
            {zones.map((z) => (
              <li key={z.id}>
                <Link href={`/zones/${z.id}`} className="block rounded-md py-2 hover:bg-page">
                  <span className="flex justify-between gap-4 text-sm">
                    <span className="truncate">{shortName(z.name)}</span>
                    <span className="tabular-nums">{whole(z.gallons)}</span>
                  </span>
                  <span aria-hidden className="mt-1 block h-2 rounded-r-sm bg-measured"
                    style={{ width: `${(z.gallons / most) * 100}%` }} />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
