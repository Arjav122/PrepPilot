import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { TrendChart } from "@/components/ui/charts";
import { ScoreBar } from "@/components/ui/score";
import { Stat, Stats } from "@/components/ui/stat";
import { EmptyState, ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { InterviewList } from "@/features/history/interview-list";
import type { Schemas } from "@/lib/api";
import { formatDate, formatDay, TYPE_NAMES } from "@/lib/format";
import { dashboardQuery } from "./queries";

const DAILY_QUESTIONS = 5;

export function Component() {
  const query = useQuery(dashboardQuery);
  return (
    <>
      <title>Dashboard · PrepPilot</title>
      <h1 className="text-2xl font-semibold">Dashboard</h1>
      <div className="mt-6">
        {query.isPending ? (
          <Loading>
            <Skeleton className="h-24" />
            <Skeleton className="mt-6 h-72" />
            <Skeleton className="mt-6 h-48" />
          </Loading>
        ) : query.isLoadingError ? (
          <ErrorState error={query.error} onRetry={() => void query.refetch()} />
        ) : query.data.recent.length === 0 && query.data.mastery.length === 0 ? (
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
          <Overview data={query.data} />
        )}
      </div>
    </>
  );
}

function Overview({ data }: { data: Schemas["Dashboard"] }) {
  const practised = Math.min(data.practised_today, DAILY_QUESTIONS);
  return (
    <div className="space-y-6">
      <Stats>
        <Stat label="Interviews this week" value={String(data.interviews_this_week)} />
        <Stat
          label="Streak"
          value={`${data.streak_days} ${data.streak_days === 1 ? "day" : "days"}`}
        />
        <Stat
          label="Practice today"
          value={`${practised} of ${DAILY_QUESTIONS}`}
          note={
            <Link to="/app/practice" className="text-accent underline">
              {practised === 0 ? "Start" : practised < DAILY_QUESTIONS ? "Continue" : "Look back"}
            </Link>
          }
        />
      </Stats>

      <Card aria-labelledby="trend">
        <h2 id="trend" className="mb-4 font-semibold">
          Interview scores
        </h2>
        {data.trend.length < 2 ? (
          <p className="text-sm text-muted">Finish two interviews to see how your score changes.</p>
        ) : (
          <TrendChart
            name="Interview scores"
            max={100}
            points={data.trend.map((point) => ({
              label: formatDay(point.finished_at),
              title: `${formatDate(point.finished_at)}, ${TYPE_NAMES[point.type] ?? point.type}`,
              value: Math.round(point.overall_score),
            }))}
          />
        )}
      </Card>

      {data.mastery.length > 0 && (
        <Card aria-labelledby="mastery">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="mastery" className="font-semibold">
              Topics, weakest first
            </h2>
            <Button asChild size="sm" variant="secondary">
              <Link to="/app/practice">Practise</Link>
            </Button>
          </div>
          <ul className="mt-4 grid gap-x-10 gap-y-4 sm:grid-cols-2">
            {data.mastery.map((topic) => (
              <li key={topic.topic}>
                <ScoreBar label={topic.name} value={topic.score} max={100} />
                {topic.due && <Badge className="mt-1.5">Time to practise</Badge>}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {data.recent.length > 0 && (
        <section aria-labelledby="recent">
          <div className="mb-3 flex items-center justify-between">
            <h2 id="recent" className="font-semibold">
              Last interviews
            </h2>
            <Link to="/app/history" className="text-sm text-accent underline">
              All interviews
            </Link>
          </div>
          <InterviewList interviews={data.recent} />
        </section>
      )}
    </div>
  );
}
