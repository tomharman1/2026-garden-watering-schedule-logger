/** One zone's total for one day, from the zone_daily_usage view. */
export type DailyUsage = {
  day: string; // YYYY-MM-DD in the controller's time zone
  zone_id: number;
  zone_number: number;
  zone_name: string;
  runs: number;
  minutes: number;
  gallons: number | null; // metered where possible, otherwise estimated
  metered_gallons: number | null;
  metered_runs: number;
};

export type Grain = "day" | "week" | "month";
export type Bucket = { start: string; measured: number; estimated: number; total: number };

const DAY_MS = 86_400_000;

// Days are plain calendar dates, so do the arithmetic in UTC to avoid shifts.
const toDate = (day: string) => new Date(`${day}T00:00:00Z`);
const toDay = (date: Date) => date.toISOString().slice(0, 10);

export const addDays = (day: string, n: number) =>
  toDay(new Date(toDate(day).getTime() + n * DAY_MS));

/** First day of the week (Monday) or month that a day falls in. */
export function bucketStart(day: string, grain: Grain): string {
  if (grain === "month") return `${day.slice(0, 7)}-01`;
  if (grain === "week") return addDays(day, -((toDate(day).getUTCDay() + 6) % 7));
  return day;
}

function nextBucket(start: string, grain: Grain): string {
  if (grain === "month") return bucketStart(addDays(start, 31), "month");
  return addDays(start, grain === "week" ? 7 : 1);
}

/** Totals per day, week or month, including empty ones, so gaps are visible. */
export function bucketize(rows: DailyUsage[], grain: Grain, from: string, to: string): Bucket[] {
  const buckets = new Map<string, Bucket>();
  for (let s = bucketStart(from, grain); s <= to; s = nextBucket(s, grain)) {
    buckets.set(s, { start: s, measured: 0, estimated: 0, total: 0 });
  }
  for (const row of rows) {
    const bucket = buckets.get(bucketStart(row.day, grain));
    if (!bucket) continue;
    const total = row.gallons ?? 0;
    const measured = Math.min(row.metered_gallons ?? 0, total);
    bucket.measured += measured;
    bucket.estimated += total - measured;
    bucket.total += total;
  }
  return [...buckets.values()];
}

export const inRange = (rows: DailyUsage[], from: string, to: string) =>
  rows.filter((r) => r.day >= from && r.day <= to);

export const sum = <T,>(rows: T[], pick: (row: T) => number | null) =>
  rows.reduce((total, row) => total + (pick(row) ?? 0), 0);

export type ZoneTotal = { id: number; name: string; gallons: number; minutes: number; runs: number };

/** Totals per zone, thirstiest first. */
export function byZone(rows: DailyUsage[]): ZoneTotal[] {
  const zones = new Map<number, ZoneTotal>();
  for (const r of rows) {
    const z = zones.get(r.zone_id) ?? { id: r.zone_id, name: r.zone_name, gallons: 0, minutes: 0, runs: 0 };
    z.gallons += r.gallons ?? 0;
    z.minutes += r.minutes;
    z.runs += r.runs;
    zones.set(r.zone_id, z);
  }
  return [...zones.values()].sort((a, b) => b.gallons - a.gallons);
}

/** "#9 SY Shrubs (9.2 GPM )" -> "#9 SY Shrubs" */
export const shortName = (name: string) =>
  name.replace(/\(\s*[\d.]+\s*GPM\s*\)/i, "").replace(/\s+/g, " ").trim();

export const whole = (n: number) => Math.round(n).toLocaleString("en-US");

export function dayLabel(day: string, grain: Grain = "day", year = false): string {
  return toDate(day).toLocaleDateString("en-US", {
    timeZone: "UTC",
    month: "short",
    day: grain === "month" ? undefined : "numeric",
    year: year || grain === "month" ? "numeric" : undefined,
  });
}
