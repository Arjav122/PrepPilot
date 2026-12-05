import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Volume2, VolumeX } from "lucide-react";
import { useEffect, useEffectEvent, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { toast } from "sonner";
import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Confirm } from "@/components/ui/confirm";
import { Textarea } from "@/components/ui/field";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { topicName } from "@/lib/format";
import { AnswerForm } from "./answer-form";
import { AnswerModeToggle, useAnswerMode } from "./answer-mode";
import { Feedback } from "./feedback";
import { interviewQuery, useInterviewActions, type Interview, type Turn } from "./queries";
import { Timer } from "./timer";
import { useQuestionStream } from "./use-question-stream";
import { useSpeaker } from "./use-speaker";

const SECONDS_PER_QUESTION = 180;
const SECONDS_PER_PROBLEM = 300; // the first answer to a coding problem explains the whole approach
const PROBLEMS = "dsa_problems";

export function Component() {
  const { id = "" } = useParams();
  const query = useQuery(interviewQuery(id));
  return (
    <div className="mx-auto max-w-3xl">
      <title>Interview · PrepPilot</title>
      {query.isPending ? (
        <Loading>
          <Skeleton className="h-6 w-40" />
          <Skeleton className="mt-6 h-32" />
          <Skeleton className="mt-4 h-44" />
        </Loading>
      ) : query.isLoadingError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <Room key={id} interview={query.data} />
      )}
    </div>
  );
}

function Room({ interview }: { interview: Interview }) {
  const { id, turns } = interview;
  const active = interview.status === "active";
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const actions = useInterviewActions(id);
  const stream = useQuestionStream(id, async (result) => {
    if (result.kind === "question") actions.showTurn(result.turn, true);
    else await queryClient.invalidateQueries({ queryKey: interviewQuery(id).queryKey });
  });

  // The first question comes by itself. Later ones wait until the feedback was read.
  const isNew = active && turns.length === 0;
  const askFirst = useEffectEvent(() => void stream.start());
  useEffect(() => {
    if (!isNew) return;
    const timer = setTimeout(() => askFirst(), 0); // StrictMode runs effects twice, this only once
    return () => clearTimeout(timer);
  }, [isNew]);

  const streaming = stream.status === "streaming";
  const open = turns.find((turn) => turn.id === interview.current_turn_id);
  const last = turns.at(-1);
  const [mode, setMode] = useAnswerMode();
  const { available, speaking, speak, stop } = useSpeaker();
  const question = open && !streaming ? open.question : null;
  useEffect(() => {
    if (mode !== "voice" || question === null) return;
    speak(question);
    return stop;
  }, [mode, question, speak, stop]);

  // A question and its follow-ups belong together and stay visible.
  const earlier = turns.filter((turn) => turn.number === last?.number && turn !== last);
  const problem = turns.find((turn) => turn.number === last?.number && !turn.is_followup);
  const done = open ? open.number - 1 : (last?.number ?? 0);

  return (
    <div className="space-y-6">
      <header>
        <div className="flex h-8 items-center gap-4">
          <h1 className="flex-1 text-sm font-medium">
            {last && !streaming
              ? `Question ${last.number} of ${interview.num_questions}`
              : "The interviewer is asking…"}
          </h1>
          {open && (
            <Timer
              key={open.id}
              turnId={open.id}
              seconds={
                open.topic === PROBLEMS && !open.is_followup
                  ? SECONDS_PER_PROBLEM
                  : SECONDS_PER_QUESTION
              }
            />
          )}
          {active && (
            <Confirm
              trigger={
                <Button variant="ghost" size="sm" loading={actions.finish.isPending}>
                  End interview
                </Button>
              }
              title="End the interview now?"
              text="You get a report for the questions you answered. You cannot continue afterwards."
              action="End interview"
              onConfirm={() =>
                actions.finish.mutate(undefined, {
                  onSuccess: () => void navigate(`/app/report/${id}`),
                  onError: (error) => toast.error(error.message),
                })
              }
            />
          )}
        </div>
        <div className="mt-2 h-1 overflow-hidden rounded-full bg-border" aria-hidden>
          <div
            className="h-full rounded-full bg-accent transition-[width] duration-500"
            style={{ width: `${(done / interview.num_questions) * 100}%` }}
          />
        </div>
      </header>

      {!streaming && earlier.map((turn) => <EarlierTurn key={turn.id} turn={turn} />)}

      {/* Screen readers wait until the question is complete. */}
      <div aria-live="polite" aria-busy={streaming}>
        {streaming ? (
          <Question text={stream.text} />
        ) : (
          last && <Question text={last.question} turn={last} />
        )}
      </div>

      {stream.error && <ErrorState error={stream.error} onRetry={() => void stream.start()} />}
      {open && !streaming && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <AnswerModeToggle mode={mode} onChange={setMode} />
            {available && (
              <Button
                variant="ghost"
                size="sm"
                onClick={speaking ? stop : () => speak(open.question)}
              >
                {speaking ? <VolumeX aria-hidden /> : <Volume2 aria-hidden />}
                {speaking ? "Stop reading" : "Read the question"}
              </Button>
            )}
          </div>
          <AnswerForm key={open.id} turn={open} mode={mode} actions={actions} onRecord={stop} />
        </>
      )}
      {active && !streaming && problem?.topic === PROBLEMS && (
        <Scratchpad key={problem.id} problemId={problem.id} />
      )}
      {last && !open && !streaming && (
        <Review key={last.id} turn={last}>
          {!active ? (
            <Button asChild>
              <Link to={`/app/report/${id}`}>See your report</Link>
            </Button>
          ) : (
            !stream.error && <Button onClick={() => void stream.start()}>Next question</Button>
          )}
        </Review>
      )}
    </div>
  );
}

function Question({ text, turn }: { text: string; turn?: Turn }) {
  return (
    <div className="rounded-xl border bg-surface p-5 sm:p-6">
      {turn && (
        <p className="mb-2 flex gap-1.5">
          <Badge className="bg-background">{topicName(turn.topic)}</Badge>
          {turn.is_followup && <Badge tone="accent">Follow-up</Badge>}
        </p>
      )}
      <p className="text-lg leading-relaxed">
        {text}
        {!turn && (
          <span
            aria-hidden
            className="ml-0.5 inline-block h-5 w-2 translate-y-0.5 animate-pulse rounded-sm bg-accent"
          />
        )}
      </p>
      {turn?.topic === PROBLEMS && !turn.is_followup && (
        <p className="mt-3 text-sm text-muted">
          Explain your approach in words, as you would at a whiteboard. No code is needed.
        </p>
      )}
    </div>
  );
}

/** Rough work for a coding problem. It stays in this browser tab and is never sent or graded. */
function Scratchpad({ problemId }: { problemId: string }) {
  const key = `preppilot.notes.${problemId}`;
  const [notes, setNotes] = useState(() => sessionStorage.getItem(key) ?? "");
  useEffect(() => sessionStorage.setItem(key, notes), [key, notes]);
  return (
    <details className="rounded-xl border px-4 py-3 text-sm" open>
      <summary className="cursor-pointer font-medium">Your notes</summary>
      <p id="notes-help" className="mt-1 text-xs text-muted">
        Only for you: they stay in this tab and are not graded.
      </p>
      <Textarea
        aria-label="Your notes"
        aria-describedby="notes-help"
        placeholder="Example inputs, a small trace, the idea in steps…"
        className="mt-2 min-h-28 font-mono text-sm"
        value={notes}
        maxLength={5000}
        onChange={(event) => setNotes(event.target.value)}
      />
    </details>
  );
}

function EarlierTurn({ turn }: { turn: Turn }) {
  return (
    <div className="space-y-2 text-sm leading-relaxed text-muted">
      <p className="rounded-lg bg-surface px-4 py-3">{turn.question}</p>
      <p className="ml-8 rounded-lg bg-accent-soft px-4 py-3 whitespace-pre-wrap">
        <span className="sr-only">Your answer: </span>
        {turn.answer_text ?? "Skipped"}
      </p>
    </div>
  );
}

/** The result of the last answer, and what to do next. */
function Review({ turn, children }: { turn: Turn; children: ReactNode }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  const score = turn.scores?.overall ?? 0;
  return (
    <Card className="space-y-5">
      <h2 ref={heading} tabIndex={-1} className="font-semibold outline-none">
        {turn.skipped ? "You skipped this one" : `${score} of 10 points`}
        {turn.used_hint && !turn.skipped && (
          <span className="font-normal text-muted"> (one less for the hint)</span>
        )}
      </h2>
      {turn.answer_text && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">Your answer</summary>
          <p className="mt-2 rounded-lg bg-accent-soft px-4 py-3 leading-relaxed whitespace-pre-wrap">
            {turn.answer_text}
          </p>
        </details>
      )}
      <Feedback turn={turn} />
      <div className="border-t pt-5">{children}</div>
    </Card>
  );
}
