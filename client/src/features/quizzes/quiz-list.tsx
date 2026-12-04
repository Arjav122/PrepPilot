import { ChevronRight } from "lucide-react";
import { Link } from "react-router";
import { Badge } from "@/components/ui/card";
import type { Schemas } from "@/lib/api";
import { formatDate, scoreTone, topicName } from "@/lib/format";

export function QuizList({ quizzes }: { quizzes: Schemas["QuizSummary"][] }) {
  return (
    <ul className="divide-y overflow-hidden rounded-xl border">
      {quizzes.map((quiz) => (
        <li key={quiz.id}>
          <Link
            to={`/app/quizzes/${quiz.id}`}
            className="flex items-center gap-4 px-4 py-3.5 hover:bg-surface"
          >
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium">{topicName(quiz.topic)}</span>
              <span className="block text-sm text-muted">
                {quiz.mode === "timed" ? "Timed" : "Practice"} · {formatDate(quiz.created_at)}
              </span>
            </span>
            {quiz.score === null ? (
              <Badge tone="accent">Continue</Badge>
            ) : (
              <Badge tone={scoreTone((quiz.score / quiz.questions) * 100)}>
                {quiz.score} of {quiz.questions}
              </Badge>
            )}
            <ChevronRight className="size-4 text-muted" aria-hidden />
          </Link>
        </li>
      ))}
    </ul>
  );
}
