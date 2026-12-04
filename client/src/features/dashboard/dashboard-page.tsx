import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { Link } from "react-router";
import { Badge } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { interviewsQuery } from "@/features/interview/queries";
import type { Schemas } from "@/lib/api";
import { formatDate, ROLE_NAMES, scoreTone, TYPE_NAMES } from "@/lib/format";

export function Component() {
  const interviews = useQuery(interviewsQuery);
  return (
    <>
      <title>Dashboard · PrepPilot</title>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Your interviews</h1>
        <Button asChild>
          <Link to="/app/setup">New interview</Link>
        </Button>
      </div>
      <div className="mt-6">
        {interviews.isPending ? (
          <Loading>
            <div className="space-y-3">
              {[1, 2, 3].map((row) => (
                <Skeleton key={row} className="h-18" />
              ))}
            </div>
          </Loading>
        ) : interviews.isLoadingError ? (
          <ErrorState error={interviews.error} onRetry={() => void interviews.refetch()} />
        ) : interviews.data.items.length === 0 ? (
          <EmptyState
            title="No interviews yet"
            text="Add your resume, choose a round and answer your first question in a few minutes."
            action={
              <Button asChild>
                <Link to="/app/setup">Set up your first interview</Link>
              </Button>
            }
          />
        ) : (
          <ul className="divide-y overflow-hidden rounded-xl border">
            {interviews.data.items.map((interview) => (
              <InterviewRow key={interview.id} interview={interview} />
            ))}
          </ul>
        )}
      </div>
    </>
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
