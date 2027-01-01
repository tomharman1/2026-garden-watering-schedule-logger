"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { addDays, dayLabel, whole, type Bucket, type Grain } from "@/lib/usage";

const bucketLabel = (start: string, grain: Grain) =>
  grain === "week"
    ? `${dayLabel(start)} – ${dayLabel(addDays(start, 6), "day", true)}`
    : dayLabel(start, grain, true);

function Key({ color, children }: { color: string; children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span aria-hidden className={`size-2.5 rounded-sm ${color}`} />
      {children}
    </span>
  );
}

export function UsageChart({ buckets, grain }: { buckets: Bucket[]; grain: Grain }) {
  const tick = { fill: "var(--muted)", fontSize: 12 };
  return (
    <>
      <div className="mb-3 flex gap-4 text-sm text-muted">
        <Key color="bg-measured">Measured by meter</Key>
        <Key color="bg-estimated">Estimated from GPM</Key>
      </div>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={buckets} margin={{ top: 4, right: 0, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--line)" />
            <XAxis dataKey="start" tickFormatter={(s: string) => dayLabel(s, grain)} tick={tick}
              tickLine={false} axisLine={{ stroke: "var(--line)" }} minTickGap={24} />
            <YAxis tickFormatter={whole} tick={tick} tickLine={false} axisLine={false} width={48} />
            <Tooltip
              cursor={{ fill: "var(--line)", opacity: 0.5 }}
              isAnimationActive={false}
              content={({ active, payload }) => {
                const b = active ? (payload?.[0]?.payload as Bucket | undefined) : undefined;
                if (!b) return null;
                return (
                  <div className="rounded-lg border border-line bg-card px-3 py-2 text-sm shadow-sm">
                    <div className="text-muted">{bucketLabel(b.start, grain)}</div>
                    <div className="font-semibold">{whole(b.total)} gal</div>
                    {b.measured > 0 && <div>{whole(b.measured)} measured</div>}
                    {b.estimated > 0 && <div>{whole(b.estimated)} estimated</div>}
                  </div>
                );
              }}
            />
            <Bar dataKey="measured" stackId="g" fill="var(--measured)" stroke="var(--card)" strokeWidth={1}
              maxBarSize={24} isAnimationActive={false} />
            <Bar dataKey="estimated" stackId="g" fill="var(--estimated)" stroke="var(--card)" strokeWidth={1}
              maxBarSize={24} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <details className="mt-3 text-sm">
        <summary className="min-h-8 cursor-pointer text-muted">Show as table</summary>
        <table className="mt-2 w-full tabular-nums">
          <thead className="text-left text-muted">
            <tr>
              <th className="py-1 font-normal">Period</th>
              <th className="text-right font-normal">Measured</th>
              <th className="text-right font-normal">Estimated</th>
              <th className="text-right font-normal">Total gal</th>
            </tr>
          </thead>
          <tbody>
            {[...buckets].reverse().map((b) => (
              <tr key={b.start} className="border-t border-line">
                <td className="py-1">{bucketLabel(b.start, grain)}</td>
                <td className="text-right">{whole(b.measured)}</td>
                <td className="text-right">{whole(b.estimated)}</td>
                <td className="text-right">{whole(b.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  );
}
