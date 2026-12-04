import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Link } from "react-router";
import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { EmptyState, ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { dashboardQuery, todayQuery } from "@/features/dashboard/queries";
import { Feedback } from "@/features/interview/feedback";
import { api, unwrap, type Schemas } from "@/lib/api";
import { cn, topicName } from "@/lib/format";

type Question = Schemas["PracticeQuestion"];

export function Component() {
  const query = useQuery(todayQuery);
  return (
    <div className="mx-auto max-w-3xl">
      <title>Practice · PrepPilot</title>
      <h1 className="text-2xl font-semibold">Today&apos;s practice</h1>
      <p className="mt-1 text-muted">
        Five questions from the topics that need it most. What you know well comes back later.
      </p>
      <div className="mt-6">
        {query.isPending ? (
          <Loading>
            <Skeleton className="h-10 w-64" />
            <Skeleton className="mt-6 h-72" />
          </Loading>
        ) : query.isLoadingError ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.length === 0 ? (
          <EmptyState
            title="No questions available"
            text="The question bank is empty at the moment. Please try again later."
          />
        ) : (
          <Practice questions={query.data} />
        )}
      </div>
    </div>
  );
}

function Practice({ questions }: { questions: Question[] }) {
  const open = questions.filter((question) => question.result === null);
  const [chosen, choose] = useState<string | null>(() => open[0]?.id ?? null);
  // The set changes at midnight and after an interview, so the chosen one may be gone.
  const current = questions.find((question) => question.id === chosen) ?? open[0] ?? questions[0];
  if (!current) return null;
  const next = open.find((question) => question.id !== current.id);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <nav aria-label="Questions" className="flex gap-2">
          {questions.map((question, index) => (
            <button
              key={question.id}
              type="button"
              onClick={() => choose(question.id)}
              aria-current={question.id === current.id ? "step" : undefined}
              aria-label={`Question ${index + 1}${question.result ? ", answered" : ""}`}
              className={cn(
                "grid size-9 place-items-center rounded-full border text-sm font-medium",
                question.result ? "border-transparent bg-good-soft text-good" : "text-muted",
                question.id === current.id && "border-accent ring-1 ring-accent",
              )}
            >
              {question.result ? <Check className="size-4" aria-hidden /> : index + 1}
            </button>
          ))}
        </nav>
        <p className="text-sm text-muted">
          {questions.length - open.length} of {questions.length} answered
        </p>
      </div>

      <div className="rounded-xl border bg-surface p-5 sm:p-6">
        <p className="mb-2 flex gap-1.5">
          <Badge className="bg-background">{topicName(current.topic)}</Badge>
          <Badge className="bg-background capitalize">{current.difficulty}</Badge>
        </p>
        <h2 className="text-lg leading-relaxed">{current.text}</h2>
      </div>

      {current.result === null ? (
        <PracticeForm key={current.id} question={current} />
      ) : (
        <Result key={current.id} result={current.result}>
          {next ? (
            <Button onClick={() => choose(next.id)}>Next question</Button>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-4">
              <p className="text-sm">
                <span className="font-medium">That was it for today.</span> Come back tomorrow for
                the next set.
              </p>
              <Button asChild variant="secondary">
                <Link to="/app">See your progress</Link>
              </Button>
            </div>
          )}
        </Result>
      )}
    </div>
  );
}

function PracticeForm({ question }: { question: Question }) {
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const answer = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/practice/{question_id}/answer", {
          params: { path: { question_id: question.id } },
          body: { text },
        }),
      ),
    onSuccess: async (result) => {
      queryClient.setQueryData(todayQuery.queryKey, (old) =>
        old?.map((other) => (other.id === question.id ? { ...other, result } : other)),
      );
      await queryClient.invalidateQueries({ queryKey: dashboardQuery.queryKey });
    },
  });
  const empty = text.trim() === "";

  function submit() {
    if (!empty && !answer.isPending) answer.mutate();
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
      <Textarea
        aria-label="Your answer"
        placeholder="Answer in your own words…"
        className="min-h-44 text-base"
        value={text}
        maxLength={5000}
        readOnly={answer.isPending}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {answer.error && <ErrorState error={answer.error} />}
      <Button type="submit" loading={answer.isPending} disabled={empty}>
        {answer.isPending ? "Reading your answer…" : "Check my answer"}
      </Button>
    </form>
  );
}

function Result({ result, children }: { result: Schemas["PracticeResult"]; children: ReactNode }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  return (
    <Card className="space-y-5">
      <h2 ref={heading} tabIndex={-1} className="font-semibold outline-none">
        {result.scores.overall} of 10 points
      </h2>
      <details className="text-sm">
        <summary className="cursor-pointer text-muted">Your answer</summary>
        <p className="mt-2 rounded-lg bg-accent-soft px-4 py-3 leading-relaxed whitespace-pre-wrap">
          {result.answer_text}
        </p>
      </details>
      <Feedback turn={{ ...result, skipped: false }} />
      <div className="border-t pt-5">{children}</div>
    </Card>
  );
}
