import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Clock, X } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { NotFoundPage } from "@/app/error-pages";
import { Button } from "@/components/ui/button";
import { Badge, Card } from "@/components/ui/card";
import { ScoreRing } from "@/components/ui/score";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { forgetProgress } from "@/features/dashboard/queries";
import { Sources } from "@/features/interview/feedback";
import { startedAt } from "@/features/interview/timer";
import { api, ApiError, unwrap } from "@/lib/api";
import { cn, formatSeconds, topicName } from "@/lib/format";
import { quizQuery, type Quiz, type QuizQuestion } from "./queries";

export function Component() {
  const { id = "" } = useParams();
  const query = useQuery(quizQuery(id));
  if (query.isPending) {
    return (
      <Loading>
        <Skeleton className="mx-auto h-96 max-w-3xl" />
      </Loading>
    );
  }
  if (query.isLoadingError) {
    const { error } = query;
    if (error instanceof ApiError && [404, 422].includes(error.status)) return <NotFoundPage />;
    return <ErrorState error={error} onRetry={() => void query.refetch()} />;
  }
  return (
    <div className="mx-auto max-w-3xl">
      <title>{`${topicName(query.data.topic)} quiz · PrepPilot`}</title>
      <Player key={id} quiz={query.data} />
    </div>
  );
}

function Player({ quiz }: { quiz: Quiz }) {
  // In practice mode, an answered question stays on the screen until the user goes on.
  const [shownId, setShownId] = useState<string | null>(null);
  const shown = quiz.questions.find((question) => question.id === shownId);
  const question = shown ?? quiz.questions.find((other) => !other.answered);
  if (!question) return <Results quiz={quiz} />;

  const number = quiz.questions.indexOf(question) + 1;
  const last = number === quiz.questions.length;
  return (
    <>
      <div className="flex items-center justify-between gap-4 text-sm">
        <h1 className="font-medium">{topicName(quiz.topic)} quiz</h1>
        <p className="text-muted">
          Question {number} of {quiz.questions.length}
        </p>
      </div>
      <progress
        aria-label="Answered questions"
        className="mt-3 mb-6 block h-1.5 w-full appearance-none overflow-hidden rounded-full bg-border/70 [&::-moz-progress-bar]:bg-accent [&::-webkit-progress-bar]:bg-transparent [&::-webkit-progress-value]:bg-accent"
        max={quiz.questions.length}
        value={quiz.questions.filter((other) => other.answered).length}
      />
      {question.result ? (
        <Answered key={question.id} question={question} onNext={() => setShownId(null)}>
          {last ? "See the results" : "Next question"}
        </Answered>
      ) : (
        <OpenQuestion key={question.id} quiz={quiz} question={question} onAnswered={setShownId} />
      )}
    </>
  );
}

interface AnsweredProps {
  question: QuizQuestion;
  onNext: () => void;
  children: string;
}

function Answered({ question, onNext, children }: AnsweredProps) {
  const next = useRef<HTMLButtonElement>(null);
  useEffect(() => next.current?.focus(), []); // so that Enter goes on
  return (
    <Card>
      <Labels question={question} />
      <h2 className="mt-2 mb-5 text-lg leading-relaxed break-words">{question.text}</h2>
      <Solution question={question} announce />
      <Button ref={next} className="mt-6" onClick={onNext}>
        {children}
      </Button>
    </Card>
  );
}

interface OpenProps {
  quiz: Quiz;
  question: QuizQuestion;
  onAnswered: (questionId: string) => void;
}

function OpenQuestion({ quiz, question, onAnswered }: OpenProps) {
  const [choice, setChoice] = useState<number | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const options = useRef<(HTMLInputElement | null)[]>([]);
  const queryClient = useQueryClient();
  const answer = useMutation({
    mutationFn: (picked: number | null) =>
      unwrap(
        api.POST("/api/v1/quizzes/{quiz_id}/answer", {
          params: { path: { quiz_id: quiz.id } },
          body: { question_id: question.id, choice: picked },
        }),
      ),
    onSuccess: async (next) => {
      if (next.mode === "practice") onAnswered(question.id);
      queryClient.setQueryData(quizQuery(quiz.id).queryKey, next);
      if (next.finished_at) await forgetProgress(queryClient);
    },
    onError: async (error) => {
      // Answered in another tab: load what is stored and go on from there.
      if (error instanceof ApiError && error.status === 409) {
        await queryClient.invalidateQueries({ queryKey: quizQuery(quiz.id).queryKey });
      }
    },
  });

  useEffect(() => heading.current?.focus(), []);
  useEffect(() => {
    // 1 to 4 choose an option. It gets the focus, so Enter sends the form.
    function onKeyDown(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      options.current[Number(event.key) - 1]?.click();
      options.current[Number(event.key) - 1]?.focus();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (choice !== null && !answer.isPending) answer.mutate(choice);
      }}
    >
      <Card>
        <div className="mb-2 flex items-center justify-between gap-4">
          <Labels question={question} />
          {question.seconds !== null && answer.isIdle && (
            <Countdown
              id={`${quiz.id}.${question.id}`}
              seconds={question.seconds}
              onEnd={() => answer.mutate(null)}
            />
          )}
        </div>
        <h2
          ref={heading}
          id="question"
          tabIndex={-1}
          className="text-lg leading-relaxed break-words outline-none"
        >
          {question.text}
        </h2>
        <div role="radiogroup" aria-labelledby="question" className="mt-5 space-y-2">
          {question.options.map((option, index) => (
            <label
              key={option}
              className={cn(
                "flex cursor-pointer items-center gap-3 rounded-lg border px-4 py-3 hover:bg-surface",
                "has-focus-visible:outline-2 has-focus-visible:outline-accent",
                choice === index && "border-accent bg-accent-soft/50 hover:bg-accent-soft/50",
              )}
            >
              <input
                ref={(element) => {
                  options.current[index] = element;
                }}
                type="radio"
                name="option"
                className="accent-accent"
                checked={choice === index}
                disabled={answer.isPending}
                onChange={() => setChoice(index)}
              />
              <span className="min-w-0 flex-1 break-words">{option}</span>
              <kbd aria-hidden className="text-xs text-muted max-sm:hidden">
                {index + 1}
              </kbd>
            </label>
          ))}
        </div>
        {answer.error && (
          <div className="mt-4">
            <ErrorState
              error={answer.error}
              onRetry={() => answer.mutate(answer.variables ?? null)}
            />
          </div>
        )}
        <div className="mt-6 flex items-center gap-4">
          <Button type="submit" loading={answer.isPending} disabled={choice === null}>
            {quiz.mode === "practice" ? "Check" : "Next"}
          </Button>
          <p className="text-xs text-muted max-sm:hidden">Keys: 1 to 4 to choose, Enter to go on</p>
        </div>
      </Card>
    </form>
  );
}

function Countdown({ id, seconds, onEnd }: { id: string; seconds: number; onEnd: () => void }) {
  const [end] = useState(() => startedAt(id) + seconds * 1000);
  const [now, setNow] = useState(() => Date.now());
  const over = now >= end;
  const finish = useRef(onEnd);
  useEffect(() => {
    finish.current = onEnd;
  });
  useEffect(() => {
    if (over) {
      finish.current();
      return;
    }
    const interval = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(interval);
  }, [over]);
  const left = Math.max(0, Math.ceil((end - now) / 1000));
  return (
    <span
      role="timer"
      aria-label="Time left"
      className={cn(
        "inline-flex items-center gap-1.5 text-sm text-muted tabular-nums",
        left <= 10 && "font-medium text-weak",
      )}
    >
      <Clock className="size-4" aria-hidden />
      {formatSeconds(left)}
    </span>
  );
}

function Labels({ question }: { question: QuizQuestion }) {
  return (
    <p className="flex flex-wrap gap-1.5">
      <Badge className="capitalize">{question.difficulty}</Badge>
      {question.generated && <Badge tone="fair">AI-generated</Badge>}
    </p>
  );
}

function verdict(question: QuizQuestion): string {
  if (question.choice === null) return "No answer";
  return question.choice === question.result?.correct_choice ? "Correct" : "Not correct";
}

/** An answered question: which option was right, and why. */
function Solution({ question, announce }: { question: QuizQuestion; announce?: boolean }) {
  const { result } = question;
  if (!result) return null;
  const correct = question.choice === result.correct_choice;
  return (
    <div className="space-y-4">
      <ul className="space-y-2">
        {question.options.map((option, index) => {
          const right = index === result.correct_choice;
          const picked = index === question.choice;
          return (
            <li
              key={option}
              className={cn(
                "flex items-center gap-3 rounded-lg border px-4 py-3",
                right && "border-good/40 bg-good-soft",
                picked && !right && "border-weak/40 bg-weak-soft",
              )}
            >
              <span className="min-w-0 flex-1 break-words">{option}</span>
              {right && (
                <Mark icon={<Check aria-hidden />} text={picked ? "Your answer" : "Correct"} />
              )}
              {picked && !right && <Mark icon={<X aria-hidden />} text="Your answer" />}
            </li>
          );
        })}
      </ul>
      <div role={announce ? "status" : undefined} className="text-sm leading-relaxed">
        <p className={cn("font-medium", correct ? "text-good" : "text-weak")}>
          {verdict(question)}
        </p>
        <p className="mt-1">{result.explanation}</p>
      </div>
      <Sources sources={result.sources} />
    </div>
  );
}

function Mark({ icon, text }: { icon: ReactNode; text: string }) {
  return (
    <span className="inline-flex shrink-0 items-center gap-1 text-xs font-medium [&_svg]:size-4">
      {icon}
      {text}
    </span>
  );
}

function Results({ quiz }: { quiz: Quiz }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const score = quiz.score ?? 0;
  const total = quiz.questions.length;
  const retry = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/quizzes/{quiz_id}/retry", { params: { path: { quiz_id: quiz.id } } }),
      ),
    onSuccess: async (next) => {
      queryClient.setQueryData(quizQuery(next.id).queryKey, next);
      await navigate(`/app/quizzes/${next.id}`);
      await forgetProgress(queryClient);
    },
  });
  return (
    <>
      <Card className="flex flex-wrap items-center gap-6">
        <ScoreRing score={(score / total) * 100} label="Score" />
        <div className="min-w-0 flex-1 basis-60">
          <h1 className="text-xl font-semibold">
            {score} of {total} correct
          </h1>
          <p className="mt-1 text-sm text-muted">
            {topicName(quiz.topic)}
            {quiz.time_taken_s !== null && ` · ${duration(quiz.time_taken_s)}`}
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            {score < total && (
              <Button loading={retry.isPending} onClick={() => retry.mutate()}>
                Retry the wrong ones
              </Button>
            )}
            <Button asChild variant="secondary">
              <Link to={`/app/quizzes?topic=${quiz.topic}`}>New quiz</Link>
            </Button>
          </div>
          {retry.error && (
            <div className="mt-4">
              <ErrorState error={retry.error} />
            </div>
          )}
        </div>
      </Card>
      <h2 className="mt-8 mb-3 font-semibold">All questions</h2>
      <ol className="space-y-3">
        {quiz.questions.map((question, index) => {
          const correct = question.choice === question.result?.correct_choice;
          return (
            <li key={question.id}>
              <details open={!correct} className="group rounded-xl border bg-background">
                <summary className="flex cursor-pointer items-center gap-3 px-4 py-3 sm:px-5">
                  <Badge tone={correct ? "good" : "weak"}>{verdict(question)}</Badge>
                  <span className="min-w-0 flex-1 truncate text-sm group-open:font-medium group-open:break-words group-open:whitespace-normal">
                    {index + 1}. {question.text}
                  </span>
                </summary>
                <div className="border-t p-4 sm:p-5">
                  <div className="mb-3">
                    <Labels question={question} />
                  </div>
                  <Solution question={question} />
                </div>
              </details>
            </li>
          );
        })}
      </ol>
    </>
  );
}

/** Pauses count too, so an old quiz can take days. */
function duration(seconds: number): string {
  if (seconds < 3600) return `${formatSeconds(seconds)} minutes`;
  if (seconds < 86_400) return `${Math.round(seconds / 3600)} h`;
  return "more than a day";
}
