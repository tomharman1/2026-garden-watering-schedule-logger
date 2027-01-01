import { getRuns, getZones } from "@/lib/data";

const COLUMNS = [
  "run_id", "zone_number", "zone", "started_at", "ended_at",
  "minutes", "gpm", "estimated_gallons", "metered_gallons", "status",
];

const cell = (value: string | number | null | undefined) => {
  const text = String(value ?? "");
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
};

// proxy.ts requires sign-in, and the database only returns the person's own runs.
export async function GET() {
  const [runs, zones] = await Promise.all([getRuns(), getZones()]);
  const byId = new Map(zones.map((z) => [z.id, z]));
  const lines = runs.map((r) => [
    r.id, byId.get(r.zone_id)?.number, byId.get(r.zone_id)?.name, r.started_at, r.ended_at,
    Math.round(r.duration_seconds / 0.6) / 100, r.gpm, r.estimated_gallons, r.metered_gallons, r.status,
  ].map(cell).join(","));
  return new Response([COLUMNS.join(","), ...lines].join("\r\n") + "\r\n", {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": 'attachment; filename="watering-runs.csv"',
      "Cache-Control": "private, no-store",
    },
  });
}
