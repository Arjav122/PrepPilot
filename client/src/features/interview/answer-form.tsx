import { Lightbulb, SkipForward } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { ErrorState } from "@/components/ui/states";
import type { Turn, useInterviewActions } from "./queries";

const MAX_LENGTH = 5000;

interface Props {
  turn: Turn;
  actions: ReturnType<typeof useInterviewActions>;
}

/** Mounted once per question, so it always starts with that question's draft. */
export function AnswerForm({ turn, actions }: Props) {
  const { answer, skip, hint } = actions;
  const draftKey = `preppilot.draft.${turn.id}`;
  const [text, setText] = useState(() => sessionStorage.getItem(draftKey) ?? "");
  const input = useRef<HTMLTextAreaElement>(null);
  const busy = answer.isPending || skip.isPending || hint.isPending;
  const error = answer.error ?? skip.error ?? hint.error;

  useEffect(() => input.current?.focus(), []);
  useEffect(() => sessionStorage.setItem(draftKey, text), [draftKey, text]);

  function submit() {
    if (busy || text.trim() === "") return;
    skip.reset();
    hint.reset();
    answer.mutate({ turn_id: turn.id, text });
  }
  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) submit();
  }

  return (
    <form
      className="space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      {turn.hint && (
        <p className="flex gap-2 rounded-lg bg-fair-soft px-4 py-3 text-sm">
          <Lightbulb className="mt-0.5 size-4 shrink-0 text-fair" aria-hidden />
          {turn.hint}
        </p>
      )}
      <Textarea
        ref={input}
        aria-label="Your answer"
        aria-describedby="answer-help"
        placeholder="Answer as you would say it out loud…"
        className="min-h-44 text-base"
        value={text}
        maxLength={MAX_LENGTH}
        readOnly={answer.isPending}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {error && <ErrorState error={error} />}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" loading={answer.isPending} disabled={busy || text.trim() === ""}>
          {answer.isPending ? "Reading your answer…" : "Send answer"}
        </Button>
        {!turn.used_hint && (
          <Button
            variant="ghost"
            disabled={busy}
            loading={hint.isPending}
            onClick={() => hint.mutate({ turn_id: turn.id })}
          >
            {!hint.isPending && <Lightbulb aria-hidden />}
            Hint (−1 point)
          </Button>
        )}
        <Button
          variant="ghost"
          disabled={busy}
          loading={skip.isPending}
          onClick={() => skip.mutate({ turn_id: turn.id })}
        >
          {!skip.isPending && <SkipForward aria-hidden />}
          Skip
        </Button>
        <p id="answer-help" className="ml-auto text-xs text-muted max-sm:hidden">
          Ctrl + Enter sends
        </p>
      </div>
    </form>
  );
}
