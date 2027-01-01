import "server-only";
import { createClient } from "./supabase/server";
import type { DailyUsage } from "./usage";

export type Run = {
  id: string;
  zone_id: number;
  started_at: string;
  ended_at: string;
  duration_seconds: number;
  status: string;
  gpm: number | null;
  estimated_gallons: number | null;
  metered_gallons: number | null;
};
export type Zone = { id: number; number: number; name: string; controller_id: number };

const PAGE = 1000; // Supabase returns at most this many rows per request

type Page<T> = PromiseLike<{ data: T[] | null; error: { message: string } | null }>;

async function all<T>(page: (from: number, to: number) => Page<T>): Promise<T[]> {
  const rows: T[] = [];
  for (;;) {
    const { data, error } = await page(rows.length, rows.length + PAGE - 1);
    if (error) throw new Error(`Couldn't load data: ${error.message}`);
    rows.push(...(data ?? []));
    if (!data || data.length < PAGE) return rows;
  }
}

export async function getDailyUsage(zoneId?: number) {
  const supabase = await createClient();
  return all<DailyUsage>((from, to) => {
    let query = supabase
      .from("zone_daily_usage")
      .select("day,zone_id,zone_number,zone_name,runs,minutes,gallons,metered_gallons,metered_runs");
    if (zoneId !== undefined) query = query.eq("zone_id", zoneId);
    return query.order("day").order("zone_id").range(from, to);
  });
}

export async function getRuns(zoneId?: number) {
  const supabase = await createClient();
  return all<Run>((from, to) => {
    let query = supabase
      .from("runs")
      .select("id,zone_id,started_at,ended_at,duration_seconds,status,gpm,estimated_gallons,metered_gallons");
    if (zoneId !== undefined) query = query.eq("zone_id", zoneId);
    return query.order("started_at", { ascending: false }).order("id").range(from, to);
  });
}

export async function getZones() {
  const supabase = await createClient();
  return all<Zone>((from, to) =>
    supabase.from("zones").select("id,number,name,controller_id").order("number").order("id").range(from, to));
}

/** Time zone of each controller, by ID. Empty if this person has no household. */
export async function getTimeZones() {
  const supabase = await createClient();
  const rows = await all<{ id: number; time_zone: string }>((from, to) =>
    supabase.from("controllers").select("id,time_zone").order("id").range(from, to));
  return new Map(rows.map((c) => [c.id, c.time_zone]));
}

export const todayIn = (timeZone: string) =>
  new Intl.DateTimeFormat("en-CA", { timeZone }).format(new Date()); // YYYY-MM-DD
