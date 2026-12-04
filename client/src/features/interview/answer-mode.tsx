import { Keyboard, Mic } from "lucide-react";
import { useState } from "react";

export type AnswerMode = "text" | "voice";
const KEY = "preppilot.mode";

/** Remembered on this device, so the choice of the setup page holds in the interview. */
export function useAnswerMode(): [AnswerMode, (mode: AnswerMode) => void] {
  const [mode, setMode] = useState<AnswerMode>(() =>
    localStorage.getItem(KEY) === "voice" ? "voice" : "text",
  );
  return [
    mode,
    (next) => {
      localStorage.setItem(KEY, next);
      setMode(next);
    },
  ];
}

const options = [
  { value: "text", name: "Text", icon: Keyboard },
  { value: "voice", name: "Voice", icon: Mic },
] as const;

interface Props {
  mode: AnswerMode;
  onChange: (mode: AnswerMode) => void;
  disabled?: boolean;
}

export function AnswerModeToggle({ mode, onChange, disabled }: Props) {
  return (
    <fieldset disabled={disabled} className="inline-flex rounded-lg border p-0.5">
      <legend className="sr-only">How to answer</legend>
      {options.map(({ value, name, icon: Icon }) => (
        <label
          key={value}
          className="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md px-3 text-sm font-medium text-muted has-checked:bg-accent-soft has-checked:text-accent has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent"
        >
          <input
            type="radio"
            name="answer-mode"
            className="sr-only"
            checked={mode === value}
            onChange={() => onChange(value)}
          />
          <Icon className="size-4" aria-hidden />
          {name}
        </label>
      ))}
    </fieldset>
  );
}
