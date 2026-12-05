import { useQuery } from "@tanstack/react-query";
import { Field, Select } from "@/components/ui/field";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { AnswerModeToggle, useAnswerMode } from "@/features/interview/answer-mode";
import type { Schemas } from "@/lib/api";
import { ROLE_NAMES, TYPE_NAMES } from "@/lib/format";
import { presetsQuery } from "./queries";

export const CUSTOM = "custom";

/** A coding problem takes longer than a question. */
// Problems for a DSA round; HR is limited by the eight HR questions in the bank.
function counts(type: Choice["type"]): number[] {
  if (type === "dsa_approach") return [1, 2, 3, 5];
  return type === "hr" ? [3, 5, 8] : [3, 5, 10, 20, 30];
}

export interface Choice {
  preset: string; // a key, or CUSTOM
  type: NonNullable<Schemas["InterviewCreate"]["type"]>;
  role: Schemas["InterviewCreate"]["role"];
  difficulty: Schemas["InterviewCreate"]["difficulty"];
  num_questions: number;
}

interface Props {
  choice: Choice;
  onChange: (choice: Choice) => void;
}

export function InterviewStep({ choice, onChange }: Props) {
  const presets = useQuery(presetsQuery);
  const [mode, setMode] = useAnswerMode();
  if (presets.isPending) {
    return (
      <Loading>
        <Skeleton className="h-64" />
      </Loading>
    );
  }
  if (presets.isLoadingError) {
    return <ErrorState error={presets.error} onRetry={() => void presets.refetch()} />;
  }
  const cards = [
    ...presets.data.map((preset) => ({
      ...preset,
      detail: `${TYPE_NAMES[preset.type] ?? preset.type}, ${preset.num_questions} questions`,
    })),
    {
      key: CUSTOM,
      name: "Your own mix",
      description:
        "Choose the type, role, difficulty and length: go deep into your projects, or solve coding problems in words.",
      detail: "You decide",
    },
  ];
  return (
    <div className="space-y-5">
      <fieldset>
        <legend className="sr-only">Kind of interview</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {cards.map((card) => (
            <label
              key={card.key}
              className="cursor-pointer rounded-xl border p-4 hover:bg-surface has-checked:border-accent has-checked:bg-accent-soft has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent sm:last:odd:col-span-2"
            >
              <input
                type="radio"
                name="preset"
                className="sr-only"
                checked={choice.preset === card.key}
                onChange={() => onChange({ ...choice, preset: card.key })}
              />
              <span className="text-sm font-medium">{card.name}</span>
              <span className="mt-1 block text-sm text-muted">{card.description}</span>
              <span className="mt-2 block text-xs text-muted">{card.detail}</span>
            </label>
          ))}
        </div>
      </fieldset>
      {choice.preset === CUSTOM && <CustomOptions choice={choice} onChange={onChange} />}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <AnswerModeToggle mode={mode} onChange={setMode} />
        <p className="text-sm text-muted">
          {mode === "voice"
            ? "The questions are read to you, and you answer with your microphone."
            : "You read the questions and type your answers."}{" "}
          You can switch at any time.
        </p>
      </div>
    </div>
  );
}

function CustomOptions({ choice, onChange }: Props) {
  return (
    <div className="grid gap-4 rounded-xl bg-surface p-4 sm:grid-cols-2">
      <Field label="Type">
        {(ids) => (
          <Select
            {...ids}
            value={choice.type}
            onChange={(event) => {
              const type = event.target.value as Choice["type"];
              const allowed = counts(type);
              const num_questions = allowed.includes(choice.num_questions)
                ? choice.num_questions
                : (allowed[1] ?? 3);
              onChange({ ...choice, type, num_questions });
            }}
          >
            <Options names={TYPE_NAMES} />
          </Select>
        )}
      </Field>
      <Field label="Role">
        {(ids) => (
          <Select
            {...ids}
            value={choice.role}
            onChange={(event) =>
              onChange({ ...choice, role: event.target.value as Choice["role"] })
            }
          >
            <Options names={ROLE_NAMES} />
          </Select>
        )}
      </Field>
      <Field label="Difficulty">
        {(ids) => (
          <Select
            {...ids}
            value={choice.difficulty}
            onChange={(event) =>
              onChange({ ...choice, difficulty: event.target.value as Choice["difficulty"] })
            }
          >
            <Options names={{ easy: "Easy", medium: "Medium", hard: "Hard" }} />
          </Select>
        )}
      </Field>
      <Field
        label={choice.type === "dsa_approach" ? "Problems" : "Questions"}
        hint="Follow-ups are extra"
      >
        {(ids) => (
          <Select
            {...ids}
            value={choice.num_questions}
            onChange={(event) => onChange({ ...choice, num_questions: Number(event.target.value) })}
          >
            {counts(choice.type).map((count) => (
              <option key={count}>{count}</option>
            ))}
          </Select>
        )}
      </Field>
    </div>
  );
}

function Options({ names }: { names: Record<string, string> }) {
  return Object.entries(names).map(([value, name]) => (
    <option key={value} value={value}>
      {name}
    </option>
  ));
}
