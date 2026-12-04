import { useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Badge } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { todayQuery } from "@/features/dashboard/queries";
import type { Schemas } from "@/lib/api";
import { cn, topicName } from "@/lib/format";
import { PracticeForm, Result } from "./practice-form";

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
        <PracticeForm key={current.id} questionId={current.id} />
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
