import { Lightbulb, SkipForward } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { ErrorState } from "@/components/ui/states";
import type { Schemas } from "@/lib/api";
import type { AnswerMode } from "./answer-mode";
import { Microphone } from "./microphone";
import type { Turn, useInterviewActions } from "./queries";
import { Speaking } from "./speaking";
import { useRecorder } from "./use-recorder";

const MAX_LENGTH = 5000;

interface Props {
  turn: Turn;
  mode: AnswerMode;
  actions: ReturnType<typeof useInterviewActions>;
  /** The question must not be read aloud while the user speaks. */
  onRecord: () => void;
}

/** Mounted once per question, so it always starts with that question's draft. */
export function AnswerForm({ turn, mode, actions, onRecord }: Props) {
  const { answer, skip, hint, transcribe } = actions;
  const draftKey = `preppilot.draft.${turn.id}`;
  const [text, setText] = useState(() => sessionStorage.getItem(draftKey) ?? "");
  const [spoken, setSpoken] = useState(false);
  const [checking, setChecking] = useState(text !== ""); // there was something to check
  const [delivery, setDelivery] = useState<Schemas["Delivery"] | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const adding = useRef(false); // the new recording continues the spoken answer

  const { mutate: sendRecording } = transcribe;
  const onRecording = useCallback(
    (wav: Blob) =>
      sendRecording(
        { wav, more: adding.current },
        {
          onSuccess: (transcript) => {
            setText((old) => `${old.trim()} ${transcript.text}`.trim().slice(0, MAX_LENGTH));
            setSpoken(true);
            setChecking(true);
            setDelivery(transcript.delivery);
          },
        },
      ),
    [sendRecording],
  );
  const recorder = useRecorder(onRecording);

  const speaking = recorder.status !== "idle" || transcribe.isPending;
  const busy = answer.isPending || skip.isPending || hint.isPending || speaking;
  const error = answer.error ?? skip.error ?? hint.error ?? transcribe.error ?? recorder.error;
  // With a microphone, the text appears when there is something to check, or when it fails.
  const typing = mode === "text" || checking || recorder.error !== null;

  useEffect(() => {
    if (typing) input.current?.focus();
  }, [typing]);
  useEffect(() => sessionStorage.setItem(draftKey, text), [draftKey, text]);

  function reset() {
    for (const action of [answer, skip, hint, transcribe]) action.reset();
  }
  function submit() {
    if (busy || text.trim() === "") return;
    reset();
    answer.mutate({ turn_id: turn.id, text, mode: spoken ? "voice" : "text" });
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
      {mode === "voice" && (
        <Microphone
          recorder={recorder}
          transcribing={transcribe.isPending}
          hasText={text !== ""}
          disabled={answer.isPending || skip.isPending || hint.isPending}
          onStart={() => {
            reset();
            onRecord();
            adding.current = spoken && text.trim() !== "";
            void recorder.start();
          }}
        />
      )}
      {typing && (
        <Textarea
          ref={input}
          aria-label="Your answer"
          aria-describedby="answer-help"
          placeholder="Answer as you would say it out loud…"
          className="min-h-44 text-base"
          value={text}
          maxLength={MAX_LENGTH}
          readOnly={answer.isPending}
          onChange={(event) => {
            setText(event.target.value);
            if (event.target.value === "") setSpoken(false);
          }}
          onKeyDown={onKeyDown}
        />
      )}
      {spoken && delivery && <Speaking delivery={delivery} title="How you spoke so far" />}
      {error && <ErrorState error={error} />}
      <div className="flex flex-wrap items-center gap-2">
        {typing && (
          <Button type="submit" loading={answer.isPending} disabled={busy || text.trim() === ""}>
            {answer.isPending ? "Reading your answer…" : "Send answer"}
          </Button>
        )}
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
        {typing && (
          <p id="answer-help" className="ml-auto text-xs text-muted max-sm:hidden">
            Ctrl + Enter sends
          </p>
        )}
      </div>
    </form>
  );
}
