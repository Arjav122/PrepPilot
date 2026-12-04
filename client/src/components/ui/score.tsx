import { scoreTone } from "@/lib/format";

const strokes = { good: "stroke-good", fair: "stroke-fair", weak: "stroke-weak" };
const fills = { good: "bg-good", fair: "bg-fair", weak: "bg-weak" };

/** A score from 0 to 100 as a ring. */
export function ScoreRing({
  score,
  label,
  size = 112,
}: {
  score: number;
  label: string;
  size?: number;
}) {
  const radius = 44;
  const length = 2 * Math.PI * radius;
  return (
    <div
      role="img"
      aria-label={`${label}: ${Math.round(score)} of 100`}
      className="relative shrink-0"
      style={{ width: size, height: size }}
    >
      <svg viewBox="0 0 100 100" className="-rotate-90">
        <circle cx="50" cy="50" r={radius} fill="none" strokeWidth="8" className="stroke-border" />
        <circle
          cx="50"
          cy="50"
          r={radius}
          fill="none"
          strokeWidth="8"
          strokeLinecap={score > 0 ? "round" : "butt"} // a round cap would show a dot for 0
          className={strokes[scoreTone(score)]}
          strokeDasharray={`${(length * score) / 100} ${length}`}
        />
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center">
        <span className="text-2xl font-semibold tabular-nums">{Math.round(score)}</span>
        <span className="text-xs text-muted">of 100</span>
      </div>
    </div>
  );
}

/** One labelled bar. `value` and `max` are shown as text too, so colour carries no information alone. */
export function ScoreBar({ label, value, max }: { label: string; value: number; max: number }) {
  const percent = (value / max) * 100;
  return (
    <div className="space-y-1.5">
      <div className="flex justify-between gap-3 text-sm">
        <span>{label}</span>
        <span className="text-muted tabular-nums">
          {value}
          <span className="sr-only"> of {max}</span>
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-border/70" aria-hidden>
        <div
          className={`h-full rounded-full ${fills[scoreTone(percent)]}`}
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  );
}
