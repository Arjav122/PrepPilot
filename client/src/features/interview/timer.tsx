import { Clock } from "lucide-react";
import { useEffect, useState } from "react";
import { cn, formatSeconds } from "@/lib/format";

/** When the question was first shown. A reload must not restart the clock. */
function startedAt(turnId: string): number {
  const key = `preppilot.started.${turnId}`;
  const stored = sessionStorage.getItem(key);
  if (stored !== null) return Number(stored);
  const now = Date.now();
  sessionStorage.setItem(key, String(now));
  return now;
}

/** Counts down, then up. Running out of time is feedback for the user and stops nothing. */
export function Timer({ turnId, seconds }: { turnId: string; seconds: number }) {
  const [start] = useState(() => startedAt(turnId));
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const interval = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(interval);
  }, []);
  const left = seconds - Math.floor((now - start) / 1000);
  return (
    <span
      role="timer"
      aria-label={left >= 0 ? "Time left" : "Over time"}
      className={cn(
        "inline-flex items-center gap-1.5 text-sm text-muted tabular-nums",
        left < 0 && "font-medium text-fair",
      )}
    >
      <Clock className="size-4" aria-hidden />
      {left >= 0 ? formatSeconds(left) : `+${formatSeconds(-left)}`}
    </span>
  );
}
