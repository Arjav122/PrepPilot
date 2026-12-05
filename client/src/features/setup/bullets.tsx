import { Copy, RefreshCw, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import type { Schemas } from "@/lib/api";
import { useImproveBullets } from "./queries";

interface Props {
  match: Schemas["MatchOut"];
  resumeId: string;
  jobId: string;
}

/** Stronger project bullets for this job, next to the lines they replace. */
export function Bullets({ match, resumeId, jobId }: Props) {
  const improve = useImproveBullets(resumeId, jobId);
  const projects = match.bullet_suggestions;
  return (
    <Card aria-labelledby="bullets" className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-prose">
          <h2 id="bullets" className="font-semibold">
            Improve my resume bullets
          </h2>
          <p className="mt-1 text-sm text-muted">
            Stronger lines for your projects, aimed at this job. They use only facts from your
            resume, so fill in each [placeholder] with your own numbers.
          </p>
        </div>
        <Button
          variant={projects ? "ghost" : "secondary"}
          size="sm"
          loading={improve.isPending}
          onClick={() => improve.mutate({ match_id: match.id, again: projects !== null })}
        >
          {!improve.isPending && (projects ? <RefreshCw aria-hidden /> : <Sparkles aria-hidden />)}
          {projects ? "Write new ones" : "Improve my bullets"}
        </Button>
      </div>
      {improve.error && <ErrorState error={improve.error} />}
      {improve.isPending && !projects && (
        <Loading>
          <Skeleton className="h-36" />
        </Loading>
      )}
      {projects?.map((project) => (
        <div key={project.project}>
          <h3 className="text-sm font-medium">{project.project}</h3>
          <ul className="mt-2 space-y-3">
            {project.bullets.map((bullet) => (
              <BulletRow key={bullet.improved} bullet={bullet} />
            ))}
          </ul>
        </div>
      ))}
    </Card>
  );
}

function BulletRow({ bullet }: { bullet: Schemas["Bullet"] }) {
  function copy() {
    navigator.clipboard.writeText(bullet.improved).then(
      () => toast.success("Copied"),
      () => toast.error("Copying is not allowed here. Select the text instead."),
    );
  }
  return (
    <li className="grid gap-3 rounded-lg border p-3 text-sm md:grid-cols-2 md:gap-5">
      <div>
        <p className="text-xs text-muted">In your resume</p>
        <p className="mt-1 leading-relaxed text-muted">{bullet.original || "A new line"}</p>
      </div>
      <div>
        <p className="text-xs text-muted">Improved</p>
        <p className="mt-1 leading-relaxed font-medium">{bullet.improved}</p>
        <p className="mt-1 text-xs text-muted">{bullet.why}</p>
        <Button variant="ghost" size="sm" className="mt-1 -ml-3" onClick={copy}>
          <Copy aria-hidden />
          Copy
        </Button>
      </div>
    </li>
  );
}
