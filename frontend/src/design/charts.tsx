import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { number, severityLabel } from "@/lib/format";
import { SEVERITIES, type Severity, type TimelineBucket } from "@/lib/types";

import { FILL, SeverityMark } from "./badges";
import { cx } from "./cx";

const UPWARD: Severity[] = ["low", "medium", "high", "critical"];
const pad = (n: number) => String(n).padStart(2, "0");

function stamp(iso: string, days: boolean): string {
  const d = new Date(iso);
  const date = `${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  return days ? date : `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function SeverityLegend() {
  return (
    <ul className="flex gap-3">
      {SEVERITIES.map((s) => (
        <li key={s} className="flex items-center gap-1.5">
          <span aria-hidden="true" className={cx("size-2", FILL[s])} />
          {severityLabel[s]}
        </li>
      ))}
    </ul>
  );
}

interface TooltipProps {
  active?: boolean;
  payload?: readonly { payload?: TimelineBucket }[];
  minutes: number;
}

function BucketTooltip({ active, payload, minutes }: TooltipProps) {
  const bucket = payload?.[0]?.payload;
  if (!active || !bucket) return null;
  const end = new Date(Date.parse(bucket.at) + minutes * 60000).toISOString();
  const total = UPWARD.reduce((sum, s) => sum + bucket[s], 0);
  return (
    <div className="rounded border border-line-strong bg-surface px-3 py-2 text-label">
      <p className="num mb-1 text-ink-2">
        {stamp(bucket.at, true)} {stamp(bucket.at, false)}–{stamp(end, false)}
      </p>
      <table>
        <tbody>
          {SEVERITIES.map((s) => (
            <tr key={s}>
              <td className="pr-6">
                <span className="flex items-center gap-1.5">
                  <SeverityMark severity={s} className="size-2" />
                  {severityLabel[s]}
                </span>
              </td>
              <td className="num text-right">{number(bucket[s])}</td>
            </tr>
          ))}
          <tr className="font-medium">
            <td className="pt-1">Total</td>
            <td className="num pt-1 text-right">{number(total)}</td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

/** Events per interval, stacked by severity with the worst on top. */
export function EventsChart({
  buckets,
  minutes,
  onSelect,
}: {
  buckets: TimelineBucket[];
  minutes: number;
  onSelect: (from: string, to: string) => void;
}) {
  const days = buckets.length * minutes > 48 * 60;
  const ticks = buckets.filter((b) => {
    const d = new Date(b.at);
    return days ? d.getHours() < minutes / 60 && d.getMinutes() === 0 : d.getHours() % 3 === 0;
  });
  const last = buckets[buckets.length - 1];
  return (
    <div className="h-60" data-testid="events-chart">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={buckets}
          margin={{ top: 16, right: 4, bottom: 0, left: 0 }}
          barCategoryGap={2}
          accessibilityLayer
          onClick={(state) => {
            const at = state.activeLabel;
            if (typeof at !== "string") return;
            onSelect(at, new Date(Date.parse(at) + minutes * 60000).toISOString());
          }}
          className="cursor-pointer"
        >
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis
            dataKey="at"
            ticks={ticks.map((b) => b.at)}
            tickFormatter={(at: string) => stamp(at, days)}
            tick={{ fill: "var(--ink-2)", fontSize: 11, fontFamily: "var(--font-mono, IBM Plex Mono)" }}
            tickLine={false}
            axisLine={{ stroke: "var(--line-strong)" }}
            interval="preserveStartEnd"
            minTickGap={16}
          />
          <YAxis
            width={34}
            allowDecimals={false}
            tickCount={4}
            tick={{ fill: "var(--ink-2)", fontSize: 11 }}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            content={(p) => <BucketTooltip active={p.active} payload={p.payload as TooltipProps["payload"]} minutes={minutes} />}
            cursor={{ fill: "var(--hover)" }}
            isAnimationActive={false}
          />
          {last && (
            <ReferenceLine
              x={last.at}
              stroke="var(--ink-2)"
              strokeDasharray="2 3"
              label={{ value: "now", position: "top", fill: "var(--ink-2)", fontSize: 11 }}
            />
          )}
          {UPWARD.map((s) => (
            <Bar
              key={s}
              dataKey={s}
              stackId="severity"
              fill={`var(--fill-${s})`}
              stroke="var(--surface)"
              strokeWidth={0.75}
              maxBarSize={22}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function BucketTable({ buckets }: { buckets: TimelineBucket[] }) {
  return (
    <div className="h-60 overflow-y-auto">
      <table className="w-full text-label">
        <thead>
          <tr>
            <th className="th text-left">From</th>
            {SEVERITIES.map((s) => (
              <th key={s} className="th text-right">
                {severityLabel[s]}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {[...buckets].reverse().map((b) => (
            <tr key={b.at}>
              <td className="num py-0.5">
                {stamp(b.at, true)} {stamp(b.at, false)}
              </td>
              {SEVERITIES.map((s) => (
                <td key={s} className="num text-right">
                  {number(b[s])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Thin columns, newest at the right. Empty steps keep a hairline so gaps read as "nothing". */
export function Sparkline({ values, label, className }: { values: number[]; label: string; className?: string }) {
  const max = Math.max(1, ...values);
  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${String(values.length * 3)} 20`}
      preserveAspectRatio="none"
      className={cx("h-5 w-36 text-ink-2", className)}
    >
      {values.map((v, i) => {
        const height = v === 0 ? 0.75 : Math.max(1.5, (v / max) * 20);
        return <rect key={i} x={i * 3} y={20 - height} width={2} height={height} fill="currentColor" />;
      })}
    </svg>
  );
}

/** Columns with a value under the pointer, for one series over time. */
export function Columns({ points, noun }: { points: { at: string; count: number }[]; noun: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...points.map((p) => p.count));
  const point = hover === null ? undefined : points[hover];
  const first = points[0];
  const last = points[points.length - 1];
  return (
    <div>
      <div className="mb-1 flex h-4 justify-between text-label text-ink-2">
        <span>
          {point ? (
            <>
              <span className="num text-ink">{number(point.count)}</span> {noun} from{" "}
              <span className="num">
                {stamp(point.at, true)} {stamp(point.at, false)}
              </span>
            </>
          ) : (
            <>
              Peak <span className="num">{number(max)}</span>
            </>
          )}
        </span>
      </div>
      <div
        role="img"
        aria-label={`${noun} over time, peak ${String(max)}`}
        className="flex h-28 items-end gap-0.5 border-b border-line-strong"
        onMouseLeave={() => {
          setHover(null);
        }}
      >
        {points.map((p, i) => (
          <span
            key={p.at}
            className="flex h-full flex-1 items-end hover:bg-hover"
            onMouseEnter={() => {
              setHover(i);
            }}
          >
            <span className="w-full bg-fill-low" style={{ height: `${(p.count / max) * 100}%`, minHeight: p.count ? 2 : 0 }} />
          </span>
        ))}
      </div>
      <div className="num mt-1 flex justify-between text-th text-ink-2">
        <span>{first && `${stamp(first.at, true)} ${stamp(first.at, false)}`}</span>
        <span>{last && `${stamp(last.at, true)} ${stamp(last.at, false)}`}</span>
      </div>
    </div>
  );
}

/** One bar cut into shares, for a whole that is split into states. */
export function StackedBar({ parts, label }: { parts: { key: string; value: number; className: string }[]; label: string }) {
  const total = parts.reduce((sum, p) => sum + p.value, 0);
  return (
    <div role="img" aria-label={label} className="flex h-3 gap-0.5">
      {total === 0 && <span className="flex-1 bg-line" />}
      {parts
        .filter((p) => p.value > 0)
        .map((p) => (
          <span key={p.key} className={cx("min-w-1", p.className)} style={{ flexGrow: p.value, flexBasis: 0 }} />
        ))}
    </div>
  );
}
