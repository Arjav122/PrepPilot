import { useQuery } from "@tanstack/react-query";
import { Check, Plus } from "lucide-react";
import { Badge, Card } from "@/components/ui/card";
import { ScoreRing } from "@/components/ui/score";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { Bullets } from "./bullets";
import { matchQuery } from "./queries";

export function MatchReport({ resumeId, jobId }: { resumeId: string; jobId: string }) {
  const match = useQuery(matchQuery(resumeId, jobId));
  if (match.isPending) {
    return (
      <Loading>
        <Skeleton className="h-52" />
      </Loading>
    );
  }
  if (match.isLoadingError)
    return <ErrorState error={match.error} onRetry={() => void match.refetch()} />;

  const { score, matched_skills, missing_skills, summary } = match.data;
  return (
    <div className="space-y-4">
      <Card className="flex flex-col gap-6 sm:flex-row" aria-labelledby="match">
        <div className="flex flex-col items-center gap-2">
          <ScoreRing score={score} label="Match" />
          <h2 id="match" className="text-sm font-medium">
            Match with this job
          </h2>
        </div>
        <div className="min-w-0 flex-1 space-y-4 text-sm">
          <Skills title="You have" names={matched_skills} tone="good" />
          <Skills title="Missing" names={missing_skills} tone="fair" />
          <ul className="list-disc space-y-1 pl-4 leading-relaxed">
            {summary.split("\n").map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      </Card>
      <Bullets match={match.data} resumeId={resumeId} jobId={jobId} />
    </div>
  );
}

function Skills({ title, names, tone }: { title: string; names: string[]; tone: "good" | "fair" }) {
  if (names.length === 0) return null;
  const Icon = tone === "good" ? Check : Plus;
  return (
    <div>
      <h3 className="font-medium">{title}</h3>
      <ul className="mt-1.5 flex flex-wrap gap-1.5">
        {names.map((name) => (
          <li key={name}>
            <Badge tone={tone}>
              <Icon aria-hidden />
              {name}
            </Badge>
          </li>
        ))}
      </ul>
    </div>
  );
}
