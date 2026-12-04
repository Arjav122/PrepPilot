import type { ComponentProps } from "react";
import { cn } from "@/lib/format";

export function Card({ className, ...props }: ComponentProps<"section">) {
  return (
    <section className={cn("rounded-xl border bg-background p-5 sm:p-6", className)} {...props} />
  );
}

const tones = {
  neutral: "bg-surface text-muted",
  accent: "bg-accent-soft text-accent",
  good: "bg-good-soft text-good",
  fair: "bg-fair-soft text-fair",
  weak: "bg-weak-soft text-weak",
};

export type Tone = keyof typeof tones;

/** A small label. Also used as a skill chip. */
export function Badge({
  tone = "neutral",
  className,
  ...props
}: ComponentProps<"span"> & { tone?: Tone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium [&_svg]:size-3",
        tones[tone],
        className,
      )}
      {...props}
    />
  );
}
