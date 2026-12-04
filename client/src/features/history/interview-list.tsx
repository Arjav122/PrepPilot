import { ChevronRight } from "lucide-react";
import { Link } from "react-router";
import { Badge } from "@/components/ui/card";
import type { Schemas } from "@/lib/api";
import { formatDate, ROLE_NAMES, scoreTone, TYPE_NAMES } from "@/lib/format";

export function InterviewList({ interviews }: { interviews: Schemas["InterviewSummary"][] }) {
  return (
    <ul className="divide-y overflow-hidden rounded-xl border">
      {interviews.map((interview) => (
        <InterviewRow key={interview.id} interview={interview} />
      ))}
    </ul>
  );
}

function InterviewRow({ interview }: { interview: Schemas["InterviewSummary"] }) {
  const { id, status, overall_score: score } = interview;
  return (
    <li>
      <Link
        to={status === "active" ? `/app/interview/${id}` : `/app/report/${id}`}
        className="flex items-center gap-4 px-4 py-3.5 -outline-offset-2 hover:bg-surface sm:px-5"
      >
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">
            {TYPE_NAMES[interview.type] ?? interview.type} ·{" "}
            {ROLE_NAMES[interview.role] ?? interview.role}
          </p>
          <p className="mt-0.5 text-sm text-muted">
            {formatDate(interview.created_at)} · {interview.num_questions} questions
          </p>
        </div>
        {status === "active" ? (
          <Badge tone="accent">Continue</Badge>
        ) : score === null ? (
          <Badge>Not answered</Badge>
        ) : (
          <Badge tone={scoreTone(score)} className="text-sm tabular-nums">
            {Math.round(score)}
            <span className="sr-only"> of 100</span>
          </Badge>
        )}
        <ChevronRight className="size-4 text-muted" aria-hidden />
      </Link>
    </li>
  );
}
