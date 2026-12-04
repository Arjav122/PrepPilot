import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/field";
import { ErrorState } from "@/components/ui/states";
import { dashboardQuery, todayQuery } from "@/features/dashboard/queries";
import { Feedback } from "@/features/interview/feedback";
import { api, unwrap, type Schemas } from "@/lib/api";

interface Props {
  questionId: string;
  onResult?: (result: Schemas["PracticeResult"]) => void;
}

export function PracticeForm({ questionId, onResult }: Props) {
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const answer = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/v1/practice/{question_id}/answer", {
          params: { path: { question_id: questionId } },
          body: { text },
        }),
      ),
    onSuccess: async (result) => {
      onResult?.(result);
      queryClient.setQueryData(todayQuery.queryKey, (old) =>
        old?.map((other) => (other.id === questionId ? { ...other, result } : other)),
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

interface ResultProps {
  result: Schemas["PracticeResult"];
  children: ReactNode;
}

export function Result({ result, children }: ResultProps) {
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
