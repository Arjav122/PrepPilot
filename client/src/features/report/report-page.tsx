import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ScoreBar, ScoreRing } from "@/components/ui/score";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { Feedback } from "@/features/interview/feedback";
import { reportQuery, type Turn } from "@/features/interview/queries";
import { Speaking } from "@/features/interview/speaking";
import type { Schemas } from "@/lib/api";
import {
  formatDate,
  namedRatings,
  ROLE_NAMES,
  scoreTone,
  topicName,
  TYPE_NAMES,
} from "@/lib/format";

export function Component() {
  const { id = "" } = useParams();
  const query = useQuery(reportQuery(id));

  if (query.isPending) {
    return (
      <Loading>
        <Skeleton className="h-8 w-56" />
        <Skeleton className="mt-6 h-48" />
        <Skeleton className="mt-6 h-64" />
      </Loading>
    );
  }
  if (query.isLoadingError) {
    return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  }

  const { interview, report, turns } = query.data;
  return (
    <div className="space-y-6">
      <title>Report · PrepPilot</title>
      <header>
        <h1 className="text-2xl font-semibold">Interview report</h1>
        <p className="mt-1 text-sm text-muted">
          {TYPE_NAMES[interview.type] ?? interview.type} ·{" "}
          {ROLE_NAMES[interview.role] ?? interview.role} · {formatDate(interview.created_at)}
        </p>
      </header>

      <Summary report={report} />

      {report.speaking && (
        <Speaking
          delivery={report.speaking}
          title="How you spoke in your recorded answers"
          heading="h2"
          className="bg-background p-5 sm:p-6"
        />
      )}

      {report.topics.length > 0 && (
        <Card aria-labelledby="topics">
          <h2 id="topics" className="font-semibold">
            Score by topic
          </h2>
          <div className="mt-4 grid gap-x-10 gap-y-4 sm:grid-cols-2">
            {report.topics.map((topic) => (
              <ScoreBar key={topic.topic} label={topic.name} value={topic.score} max={100} />
            ))}
          </div>
        </Card>
      )}

      {turns.length > 0 && (
        <section aria-labelledby="questions">
          <h2 id="questions" className="mb-3 font-semibold">
            Every question
          </h2>
          <div className="divide-y rounded-xl border">
            {turns.map((turn) => (
              <TurnDetails key={turn.id} turn={turn} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function Summary({ report }: { report: Schemas["Report"] }) {
  // Practice asks about every topic except the user's own projects.
  const canPractise = report.topics.some(
    ({ topic, name }) => topic !== "project" && report.weak_topics.includes(name),
  );
  return (
    <Card className="grid gap-8 md:grid-cols-[auto_1fr_1fr]" aria-label="Summary">
      <div className="flex flex-col items-center gap-3">
        {report.overall_score === null ? (
          <p className="text-sm text-muted">No score</p>
        ) : (
          <ScoreRing score={report.overall_score} label="Overall score" />
        )}
        <p className="text-sm text-muted">
          {report.answered_questions} of {report.planned_questions} questions
        </p>
      </div>
      <div className="space-y-4">
        {namedRatings(report.ratings).map(([name, label, value]) => (
          <ScoreBar key={name} label={label} value={value} max={10} />
        ))}
      </div>
      <div className="space-y-4 text-sm">
        <Topics title="Strong" names={report.strengths} tone="good" />
        <Topics title="To practise" names={report.weak_topics} tone="weak" />
        {canPractise && (
          <Button asChild size="sm" variant="secondary">
            <Link to="/app/practice">Practise weak topics</Link>
          </Button>
        )}
        <div>
          <h2 className="font-medium">What to do next</h2>
          <ul className="mt-1.5 list-disc space-y-1 pl-4 text-muted">
            {report.next_steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ul>
        </div>
      </div>
    </Card>
  );
}

function Topics({ title, names, tone }: { title: string; names: string[]; tone: "good" | "weak" }) {
  if (names.length === 0) return null;
  return (
    <div>
      <h2 className="font-medium">{title}</h2>
      <p className="mt-1.5 flex flex-wrap gap-1.5">
        {names.map((name) => (
          <Badge key={name} tone={tone}>
            {name}
          </Badge>
        ))}
      </p>
    </div>
  );
}

function TurnDetails({ turn }: { turn: Turn }) {
  const score = turn.scores ? turn.scores.overall * 10 : null;
  return (
    <details className="group px-4 py-3.5 sm:px-5">
      <summary className="flex cursor-pointer items-start gap-3 text-sm">
        <span className="w-6 shrink-0 text-muted tabular-nums">{turn.number}.</span>
        <span className="min-w-0 flex-1">
          <span className="font-medium">{turn.question}</span>
          <span className="mt-1 flex flex-wrap gap-1.5">
            <Badge>{topicName(turn.topic)}</Badge>
            {turn.is_followup && <Badge tone="accent">Follow-up</Badge>}
            {turn.used_hint && <Badge>Hint used</Badge>}
            {turn.skipped && <Badge>Skipped</Badge>}
          </span>
        </span>
        {score === null ? (
          <Badge>Not answered</Badge>
        ) : (
          <Badge tone={scoreTone(score)} className="text-sm tabular-nums">
            {Math.round(score)}
          </Badge>
        )}
      </summary>
      <div className="mt-4 space-y-4 sm:pl-9">
        {turn.answer_text && (
          <div className="rounded-lg bg-surface p-4 text-sm">
            <h3 className="font-medium">Your answer</h3>
            <p className="mt-1 leading-relaxed whitespace-pre-wrap">{turn.answer_text}</p>
          </div>
        )}
        {turn.scores ? (
          <Feedback turn={turn} />
        ) : (
          <p className="text-sm text-muted">You ended the interview before answering this one.</p>
        )}
      </div>
    </details>
  );
}
