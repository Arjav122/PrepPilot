import { useId, type ComponentProps, type ReactNode } from "react";
import { cn } from "@/lib/format";

const box =
  "w-full rounded-lg border border-border-strong bg-background px-3 text-sm placeholder:text-muted disabled:bg-surface disabled:text-muted aria-invalid:border-weak";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cn(box, "h-10", className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cn(box, "min-h-28 py-2 leading-relaxed", className)} {...props} />;
}

export function Select({ className, ...props }: ComponentProps<"select">) {
  return <select className={cn(box, "h-10", className)} {...props} />;
}

interface FieldProps {
  label: string;
  hint?: ReactNode;
  /** Gets the ids that connect the input with its label and hint. */
  children: (ids: { id: string; "aria-describedby"?: string }) => ReactNode;
}

export function Field({ label, hint, children }: FieldProps) {
  const id = useId();
  const hintId = hint ? `${id}-hint` : undefined;
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      {children({ id, "aria-describedby": hintId })}
      {hint && (
        <p id={hintId} className="text-xs text-muted">
          {hint}
        </p>
      )}
    </div>
  );
}
