import { Badge } from "@/components/ui/card";
import type { Schemas } from "@/lib/api";
import { cn, formatSeconds } from "@/lib/format";

/** The pace bands of services/delivery.py, in words per minute. */
const SLOW = 110;
const FAST = 160;

interface Props {
  delivery: Schemas["Delivery"];
  title: string;
  heading?: "h2" | "h3";
  className?: string;
}

/** Pace, filler words and pauses of spoken answers, with tips. */
export function Speaking({ delivery, title, heading: Heading = "h3", className }: Props) {
  const pace = delivery.words_per_minute;
  const fillers = Object.entries(delivery.fillers);
  const fillerCount = fillers.reduce((sum, [, count]) => sum + count, 0);
  return (
    <div className={cn("rounded-lg border bg-surface p-4 text-sm", className)}>
      <Heading className="font-medium">{title}</Heading>
      <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
        <Fact
          label="Pace"
          value={pace === null ? "–" : `${pace} words/min`}
          note={
            pace === null ? "Not measured" : pace < SLOW ? "Slow" : pace > FAST ? "Fast" : "Good"
          }
        />
        <Fact
          label="Filler words"
          value={
            delivery.fillers_per_minute === null
              ? String(fillerCount)
              : `${delivery.fillers_per_minute}/min`
          }
        />
        <Fact label="Longest pause" value={`${delivery.longest_pause_s} s`} />
        <Fact label="Speaking time" value={formatSeconds(Math.round(delivery.duration_s))} />
      </dl>
      {fillers.length > 0 && (
        <p className="mt-3 flex flex-wrap items-center gap-1.5 text-muted">
          Said most:
          {fillers.slice(0, 3).map(([word, count]) => (
            <Badge key={word} className="bg-background">
              “{word}” × {count}
            </Badge>
          ))}
        </p>
      )}
      {delivery.tips.length > 0 && (
        <ul className="mt-3 list-disc space-y-1 pl-4 text-muted">
          {delivery.tips.map((tip) => (
            <li key={tip}>{tip}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Fact({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 font-medium tabular-nums">{value}</dd>
      {note && <dd className="text-xs text-muted">{note}</dd>}
    </div>
  );
}
