import { BookOpen } from "lucide-react";
import Markdown from "react-markdown";
import { ScoreBar } from "@/components/ui/score";
import type { Schemas } from "@/lib/api";
import { namedRatings, sourceName } from "@/lib/format";
import type { Turn } from "./queries";
import { Speaking } from "./speaking";

export const prose =
  "space-y-1 text-sm leading-relaxed [&_li]:pl-1 [&_ol]:list-decimal [&_ol]:pl-5 [&_ul]:list-disc [&_ul]:space-y-1 [&_ul]:pl-5";

type Rated = Pick<Turn, "scores" | "skipped" | "feedback" | "ideal_answer" | "sources"> &
  Partial<Pick<Turn, "delivery">>; // practice answers are typed

/** Scores, feedback, the ideal answer and the notes it cites. */
export function Feedback({ turn }: { turn: Rated }) {
  const { scores } = turn;
  if (scores === null) return null;
  return (
    <div className="space-y-5">
      {!turn.skipped && (
        <div className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
          {namedRatings(scores.ratings).map(([name, label, value]) => (
            <ScoreBar key={name} label={label} value={value} max={10} />
          ))}
        </div>
      )}
      {turn.delivery && <Speaking delivery={turn.delivery} title="How you spoke" />}
      {turn.feedback && (
        <div>
          <h3 className="text-sm font-medium">Feedback</h3>
          <p className="mt-1 text-sm leading-relaxed whitespace-pre-line">{turn.feedback}</p>
        </div>
      )}
      {turn.ideal_answer && (
        <div>
          <h3 className="text-sm font-medium">A strong answer</h3>
          <div className={`mt-1 ${prose}`}>
            <Markdown>{turn.ideal_answer}</Markdown>
          </div>
        </div>
      )}
      <Sources sources={turn.sources} />
    </div>
  );
}

/** The notes behind an answer, folded. */
export function Sources({ sources }: { sources: Schemas["SourceOut"][] }) {
  if (sources.length === 0) return null;
  return (
    <div>
      <h3 className="text-sm font-medium">Notes</h3>
      <ul className="mt-2 space-y-2">
        {sources.map((source) => (
          <li key={source.number}>
            <details className="rounded-lg border bg-background px-3 py-2 text-sm">
              <summary className="cursor-pointer">
                <BookOpen className="mr-1.5 inline size-3.5 text-muted" aria-hidden />[
                {source.number}] {sourceName(source.source)}
              </summary>
              <div className={`mt-2 border-t pt-2 text-muted ${prose}`}>
                <Markdown>{source.content}</Markdown>
              </div>
            </details>
          </li>
        ))}
      </ul>
    </div>
  );
}
