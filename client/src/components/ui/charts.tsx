/** Charts with one series each, so the title says what it is and no legend is needed. */
import type { ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from "recharts";

export interface Point {
  label: string; // on the axis
  title: string; // in the tooltip and the table
  value: number;
}

interface Props {
  name: string; // what the numbers are
  points: Point[];
  format?: (value: number) => string;
  /** The end of the axis. Left out, it fits the data. */
  max?: number;
}

const tick = { fill: "var(--muted)", fontSize: 12 };
const xAxis = { dataKey: "label", tick, tickLine: false, axisLine: false, minTickGap: 24 } as const;
const yAxis = { tick, tickLine: false, axisLine: false, width: 56 } as const;
const margin = { top: 8, right: 12, bottom: 0, left: 0 };
const grid = <CartesianGrid vertical={false} stroke="var(--border)" />;

/** How a value changed over time. */
export function TrendChart({ name, points, format = String, max }: Props) {
  return (
    <Frame name={name} points={points} format={format}>
      <LineChart data={points} margin={margin}>
        {grid}
        <XAxis {...xAxis} padding={{ left: 16, right: 16 }} />
        <YAxis {...yAxis} domain={[0, max ?? "auto"]} tickFormatter={format} />
        <Tooltip cursor={{ stroke: "var(--border-strong)" }} content={tip(format)} />
        <Line
          dataKey="value"
          stroke="var(--accent)"
          strokeWidth={2}
          dot={{ r: 4, fill: "var(--accent)", stroke: "var(--background)", strokeWidth: 2 }}
          activeDot={{ r: 6, fill: "var(--accent)", stroke: "var(--background)", strokeWidth: 2 }}
          isAnimationActive={false}
        />
      </LineChart>
    </Frame>
  );
}

/** One amount per day. */
export function DayChart({ name, points, format = String, max }: Props) {
  return (
    <Frame name={name} points={points} format={format}>
      <BarChart data={points} margin={margin}>
        {grid}
        <XAxis {...xAxis} />
        <YAxis {...yAxis} domain={[0, max ?? "auto"]} tickFormatter={format} />
        <Tooltip cursor={{ fill: "var(--surface)" }} content={tip(format)} />
        <Bar
          dataKey="value"
          fill="var(--accent)"
          radius={[4, 4, 0, 0]}
          maxBarSize={24}
          isAnimationActive={false}
        />
      </BarChart>
    </Frame>
  );
}

function tip(format: (value: number) => string) {
  return function Tip({ active, payload }: TooltipContentProps) {
    const point = payload[0]?.payload as Point | undefined;
    if (!active || !point) return null;
    return (
      <div className="rounded-lg border bg-background px-3 py-2 text-sm shadow-lg">
        <p className="text-muted">{point.title}</p>
        <p className="font-medium tabular-nums">{format(point.value)}</p>
      </div>
    );
  };
}

/** The chart, and the same numbers as a table for everyone who prefers to read them. */
function Frame({ name, points, format = String, children }: Props & { children: ReactNode }) {
  return (
    <figure>
      <div className="h-48" aria-hidden>
        <ResponsiveContainer width="100%" height="100%">
          {children}
        </ResponsiveContainer>
      </div>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-xs text-muted">Show as a table</summary>
        <div className="mt-2 max-h-60 overflow-auto">
          <table className="w-full">
            <caption className="sr-only">{name}</caption>
            <tbody className="divide-y">
              {points.map((point, index) => (
                <tr key={index}>
                  <th scope="row" className="py-1.5 pr-4 text-left font-normal">
                    {point.title}
                  </th>
                  <td className="py-1.5 text-right tabular-nums">{format(point.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
