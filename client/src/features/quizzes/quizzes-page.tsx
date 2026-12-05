import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, Select } from "@/components/ui/field";
import { Pages, usePage } from "@/components/ui/pages";
import { EmptyState, ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { forgetProgress, PAGE_SIZE } from "@/features/dashboard/queries";
import { api, unwrap, type Schemas } from "@/lib/api";
import { topicName, TOPICS } from "@/lib/format";
import { quizQuery, quizzesQuery } from "./queries";
import { QuizList } from "./quiz-list";

type Choice = Required<Schemas["QuizCreate"]>;

const modes = [
  ["practice", "Practice", "Take your time. The explanation comes after each question."],
  ["timed", "Timed", "30 to 45 seconds per question. The results come at the end."],
] as const;

export function Component() {
  return (
    <div className="mx-auto max-w-3xl">
      <title>Quizzes · PrepPilot</title>
      <h1 className="text-2xl font-semibold">Quizzes</h1>
      <p className="mt-1 text-muted">
        Short multiple-choice rounds. Your weak topics come up again in your daily practice.
      </p>
      <NewQuiz />
      <History />
    </div>
  );
}

function NewQuiz() {
  const [params] = useSearchParams();
  const [choice, setChoice] = useState<Choice>(() => ({
    topic: (TOPICS.find((topic) => topic === params.get("topic")) ?? "dsa") as Choice["topic"],
    difficulty: "mixed",
    count: 10,
    mode: "practice",
  }));
  const set = (change: Partial<Choice>) => setChoice({ ...choice, ...change });
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const start = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/quizzes", { body: choice })),
    onSuccess: async (quiz) => {
      queryClient.setQueryData(quizQuery(quiz.id).queryKey, quiz);
      if (quiz.questions.length < choice.count) {
        toast.info(`There are only ${quiz.questions.length} questions for this choice so far.`);
      }
      await navigate(`/app/quizzes/${quiz.id}`);
      await forgetProgress(queryClient);
    },
  });
  return (
    <Card aria-label="New quiz" className="mt-6">
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault();
          start.mutate();
        }}
      >
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Topic">
            {(ids) => (
              <Select
                {...ids}
                value={choice.topic}
                onChange={(event) => set({ topic: event.target.value as Choice["topic"] })}
              >
                {TOPICS.map((topic) => (
                  <option key={topic} value={topic}>
                    {topicName(topic)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Difficulty">
            {(ids) => (
              <Select
                {...ids}
                value={choice.difficulty}
                onChange={(event) =>
                  set({ difficulty: event.target.value as Choice["difficulty"] })
                }
              >
                <option value="mixed">Mixed</option>
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </Select>
            )}
          </Field>
          <Field label="Questions">
            {(ids) => (
              <Select
                {...ids}
                value={choice.count}
                onChange={(event) => set({ count: Number(event.target.value) })}
              >
                {[10, 20, 30].map((count) => (
                  <option key={count}>{count}</option>
                ))}
              </Select>
            )}
          </Field>
        </div>
        <fieldset>
          <legend className="mb-1.5 text-sm font-medium">Mode</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            {modes.map(([mode, name, text]) => (
              <label
                key={mode}
                className="cursor-pointer rounded-xl border p-4 hover:bg-surface has-checked:border-accent has-checked:bg-accent-soft has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-accent"
              >
                <input
                  type="radio"
                  name="mode"
                  className="sr-only"
                  checked={choice.mode === mode}
                  onChange={() => set({ mode })}
                />
                <span className="text-sm font-medium">{name}</span>
                <span className="mt-1 block text-sm text-muted">{text}</span>
              </label>
            ))}
          </div>
        </fieldset>
        {start.error && <ErrorState error={start.error} />}
        <Button type="submit" loading={start.isPending}>
          Start the quiz
        </Button>
      </form>
    </Card>
  );
}

function History() {
  const [page, go] = usePage();
  const query = useQuery({ ...quizzesQuery(page - 1), placeholderData: keepPreviousData });
  return (
    <section aria-labelledby="history" className="mt-8">
      <h2 id="history" className="mb-3 font-semibold">
        Your quizzes
      </h2>
      {query.isPending ? (
        <Loading>
          <div className="space-y-3">
            {[1, 2, 3].map((row) => (
              <Skeleton key={row} className="h-16" />
            ))}
          </div>
        </Loading>
      ) : query.isLoadingError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : query.data.items.length === 0 ? (
        <EmptyState
          title={page === 1 ? "No quizzes yet" : "There is nothing on this page"}
          text="Your quizzes and their results will be listed here."
        />
      ) : (
        <>
          <QuizList quizzes={query.data.items} />
          <Pages
            page={page}
            pages={Math.ceil(query.data.total / PAGE_SIZE)}
            go={go}
            labels={["Newer", "Older"]}
          />
        </>
      )}
    </section>
  );
}
