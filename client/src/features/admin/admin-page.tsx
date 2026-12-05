import { keepPreviousData, queryOptions, useMutation, useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { NotFoundPage } from "@/app/error-pages";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { DayChart } from "@/components/ui/charts";
import { Select } from "@/components/ui/field";
import { Stat, Stats } from "@/components/ui/stat";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { meQuery } from "@/features/auth/queries";
import { api, unwrap, type Schemas } from "@/lib/api";
import { formatDate, formatDay } from "@/lib/format";
import { Access } from "./access";
import { QuizReview } from "./quiz-review";

type Day = Schemas["UsageDay"];

function usageQuery(days: number) {
  return queryOptions({
    queryKey: ["usage", days],
    queryFn: () => unwrap(api.GET("/api/v1/admin/usage", { params: { query: { days } } })),
  });
}

const numbers = new Intl.NumberFormat("en-IN");
const count = (value: number) => numbers.format(value);
const percent = (value: number) => `${Math.round(value)}%`;
/** Two digits that matter, because one answer costs a fraction of a cent. */
const cents = new Intl.NumberFormat("en-IN", { maximumSignificantDigits: 2 });
const dollars = (value: number) =>
  `$${value === 0 || value >= 1 ? value.toFixed(2) : cents.format(value)}`;

/** The server checks the role on every request. This only decides what to show. */
export function Component() {
  const me = useQuery(meQuery);
  if (me.isPending) {
    return (
      <Loading>
        <Skeleton className="h-64" />
      </Loading>
    );
  }
  if (me.isLoadingError) {
    return <ErrorState error={me.error} onRetry={() => void me.refetch()} />;
  }
  return me.data.role === "admin" ? <Admin /> : <NotFoundPage />;
}

function Admin() {
  const [days, setDays] = useState(14);
  const usage = useQuery({ ...usageQuery(days), placeholderData: keepPreviousData });
  return (
    <div className="space-y-6">
      <title>Admin · PrepPilot</title>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">Usage</h1>
        <Select
          aria-label="Time"
          className="w-auto"
          value={days}
          onChange={(event) => setDays(Number(event.target.value))}
        >
          {[7, 14, 30, 90].map((option) => (
            <option key={option} value={option}>
              Last {option} days
            </option>
          ))}
        </Select>
      </div>
      {usage.isPending ? (
        <Loading>
          <Skeleton className="h-24" />
          <Skeleton className="mt-6 h-64" />
        </Loading>
      ) : usage.isLoadingError ? (
        <ErrorState error={usage.error} onRetry={() => void usage.refetch()} />
      ) : (
        <UsageReport usage={usage.data} />
      )}
      <Access />
      <QuizReview />
      <Knowledge />
    </div>
  );
}

function UsageReport({ usage }: { usage: Schemas["Usage"] }) {
  const sum = (pick: (day: Day) => number) =>
    usage.days.reduce((total, day) => total + pick(day), 0);
  const points = (pick: (day: Day) => number) =>
    usage.days.map((day) => ({
      label: formatDay(day.day),
      title: formatDate(day.day),
      value: pick(day),
    }));
  const hitRate = (hits: number, lookups: number) => (lookups === 0 ? 0 : (hits / lookups) * 100);
  const lookups = sum((day) => day.cache_lookups);
  const hits = sum((day) => day.cache_hits);
  return (
    <>
      <Stats>
        <Stat label="Cost" value={dollars(sum((day) => day.cost_usd))} />
        <Stat label="AI calls" value={count(sum((day) => day.calls))} />
        <Stat label="Cache hits" value={lookups === 0 ? "–" : percent(hitRate(hits, lookups))} />
        <Stat label="Interviews" value={count(usage.interviews)} />
        <Stat label="Users in total" value={count(usage.users)} />
      </Stats>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card aria-labelledby="cost">
          <h2 id="cost" className="mb-4 text-sm font-semibold">
            Cost per day
          </h2>
          <DayChart name="Cost per day" format={dollars} points={points((day) => day.cost_usd)} />
        </Card>
        <Card aria-labelledby="calls">
          <h2 id="calls" className="mb-4 text-sm font-semibold">
            AI calls per day
          </h2>
          <DayChart name="AI calls per day" format={count} points={points((day) => day.calls)} />
        </Card>
        <Card aria-labelledby="cache">
          <h2 id="cache" className="mb-4 text-sm font-semibold">
            Searches answered by the cache
          </h2>
          <DayChart
            name="Searches answered by the cache"
            format={percent}
            max={100}
            points={points((day) => hitRate(day.cache_hits, day.cache_lookups))}
          />
        </Card>
      </div>
      <Features features={usage.features} />
    </>
  );
}

function Features({ features }: { features: Schemas["UsageFeature"][] }) {
  return (
    <Card aria-labelledby="features">
      <h2 id="features" className="font-semibold">
        By feature
      </h2>
      {features.length === 0 ? (
        <p className="mt-2 text-sm text-muted">There were no AI calls in this time.</p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-sm whitespace-nowrap">
            <thead className="text-muted">
              <tr className="border-b [&_th]:py-2 [&_th]:pr-6 [&_th]:font-normal">
                <th className="text-left">Feature</th>
                <th className="text-left">Model</th>
                <th className="text-right">Calls</th>
                <th className="text-right">Tokens in</th>
                <th className="text-right">Tokens out</th>
                <th className="text-right">Avg. time</th>
                <th className="text-right">Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y tabular-nums">
              {features.map((row) => (
                <tr key={row.feature + row.model} className="[&_td]:py-2 [&_td]:pr-6">
                  <td>{row.feature}</td>
                  <td className="text-muted">{row.model}</td>
                  <td className="text-right">{count(row.calls)}</td>
                  <td className="text-right">{count(row.prompt_tokens)}</td>
                  <td className="text-right">{count(row.completion_tokens)}</td>
                  <td className="text-right">{count(row.avg_latency_ms)} ms</td>
                  <td className="text-right">{dollars(row.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function Knowledge() {
  const reingest = useMutation({
    mutationFn: () => unwrap(api.POST("/api/v1/admin/reingest")),
    onSuccess: (result) =>
      toast.success(
        result.rebuilt ? "The search index is new" : "The search index was up to date already",
        {
          description: `${result.chunks} notes, ${result.questions} questions, ${result.quiz_questions} quiz questions`,
        },
      ),
    onError: (error) => toast.error(error.message),
  });
  return (
    <Card aria-labelledby="knowledge">
      <h2 id="knowledge" className="font-semibold">
        Knowledge base
      </h2>
      <p className="mt-1 text-sm text-muted">
        Reads the notes, questions and quizzes again. Only changed texts are sent to the embedding
        model.
      </p>
      <Button
        variant="secondary"
        className="mt-4"
        loading={reingest.isPending}
        onClick={() => reingest.mutate()}
      >
        {!reingest.isPending && <RefreshCw aria-hidden />}
        {reingest.isPending ? "Updating…" : "Update the knowledge base"}
      </Button>
    </Card>
  );
}
