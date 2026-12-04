import { useQuery } from "@tanstack/react-query";
import { Bookmark, Check, Eye, EyeOff, PenLine } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import { toast } from "sonner";
import { Badge, Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { prose, Sources } from "@/features/interview/feedback";
import { PracticeForm, Result } from "@/features/practice/practice-form";
import type { Schemas } from "@/lib/api";
import { cn, topicName } from "@/lib/format";
import { answerQuery, useBookmark, type Question } from "./queries";

export const IMPORTANCE_NAMES: Record<string, string> = {
  high: "Very common",
  medium: "Common",
  low: "Less common",
};

export function QuestionCard({ question }: { question: Question }) {
  const [open, setOpen] = useState<"answer" | "practice" | null>(null);
  const toggle = (part: "answer" | "practice") => setOpen(open === part ? null : part);
  return (
    <Card aria-label={question.text} className="p-4 sm:p-5">
      <p className="mb-2 flex flex-wrap gap-1.5">
        <Badge tone={question.importance === "high" ? "accent" : "neutral"}>
          {IMPORTANCE_NAMES[question.importance]}
        </Badge>
        <Badge>{topicName(question.topic)}</Badge>
        <Badge className="capitalize">{question.difficulty}</Badge>
      </p>
      <h2 className="leading-relaxed font-medium">{question.text}</h2>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant="secondary"
          aria-expanded={open === "answer"}
          onClick={() => toggle("answer")}
        >
          {open === "answer" ? <EyeOff aria-hidden /> : <Eye aria-hidden />}
          {open === "answer" ? "Hide answer" : "Reveal answer"}
        </Button>
        <Button
          size="sm"
          variant="secondary"
          aria-expanded={open === "practice"}
          onClick={() => toggle("practice")}
        >
          <PenLine aria-hidden />
          Practise this
        </Button>
        <Marks question={question} />
      </div>
      {question.bookmark && <Note question={question} bookmark={question.bookmark} />}
      {open === "answer" && <Answer id={question.id} />}
      {open === "practice" && <Practice id={question.id} />}
    </Card>
  );
}

const marks = [
  ["to_revise", "To revise", Bookmark, "bg-accent-soft text-accent hover:bg-accent-soft"],
  ["done", "Done", Check, "bg-good-soft text-good hover:bg-good-soft"],
] as const;

function Marks({ question }: { question: Question }) {
  const bookmark = useBookmark(question.id);

  function remove(old: Schemas["BookmarkOut"]) {
    bookmark.mutate(null, {
      onSuccess: () => {
        if (old.note === null) return;
        toast("The mark and your note are removed", {
          action: { label: "Undo", onClick: () => bookmark.mutate(old) },
        });
      },
    });
  }
  return (
    <div role="group" aria-label="Your mark" className="flex gap-1 sm:ml-auto">
      {marks.map(([status, name, Icon, colours]) => {
        const active = question.bookmark?.status === status;
        const note = question.bookmark?.note ?? null;
        return (
          <Button
            key={status}
            size="sm"
            variant="ghost"
            aria-pressed={active}
            disabled={bookmark.isPending}
            className={cn("px-2", active && colours)}
            onClick={() => (active ? remove({ status, note }) : bookmark.mutate({ status, note }))}
          >
            <Icon aria-hidden />
            {name}
          </Button>
        );
      })}
    </div>
  );
}

function Note({ question, bookmark }: { question: Question; bookmark: Schemas["BookmarkOut"] }) {
  const [draft, setDraft] = useState<string | null>(null);
  const save = useBookmark(question.id);
  const field = useRef<HTMLTextAreaElement>(null);
  const editing = draft !== null;
  useEffect(() => {
    if (editing) field.current?.focus();
  }, [editing]);
  if (draft === null) {
    return (
      <div className="mt-3 flex items-start gap-2 text-sm">
        {bookmark.note && (
          <p className="min-w-0 flex-1 rounded-lg bg-surface px-3 py-2 break-words whitespace-pre-wrap">
            {bookmark.note}
          </p>
        )}
        <button
          type="button"
          className="py-2 text-accent underline"
          onClick={() => setDraft(bookmark.note ?? "")}
        >
          {bookmark.note ? "Edit note" : "Add a note"}
        </button>
      </div>
    );
  }
  return (
    <form
      className="mt-3 space-y-2"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate(
          { status: bookmark.status, note: draft.trim() || null },
          { onSuccess: () => setDraft(null) },
        );
      }}
    >
      <Textarea
        aria-label="Your note"
        className="min-h-20"
        maxLength={2000}
        ref={field}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
      />
      <div className="flex gap-2">
        <Button type="submit" size="sm" loading={save.isPending}>
          Save note
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Answer({ id }: { id: string }) {
  const query = useQuery(answerQuery(id));
  return (
    <div className="mt-4 border-t pt-4">
      {query.isPending ? (
        <Loading>
          <Skeleton className="h-24" />
        </Loading>
      ) : query.isLoadingError ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} />
      ) : (
        <div className="space-y-4">
          <div className={prose}>
            <Markdown>{query.data.model_answer}</Markdown>
          </div>
          <div>
            <h3 className="text-sm font-medium">Should be in your answer</h3>
            <ul className={cn("mt-1 list-disc pl-5", prose)}>
              {query.data.key_points.map((point) => (
                <li key={point}>{point}</li>
              ))}
            </ul>
          </div>
          <Sources sources={query.data.sources} />
        </div>
      )}
    </div>
  );
}

function Practice({ id }: { id: string }) {
  const [result, setResult] = useState<Schemas["PracticeResult"] | null>(null);
  return (
    <div className="mt-4 border-t pt-4">
      {result ? (
        <Result result={result}>
          <Button variant="secondary" onClick={() => setResult(null)}>
            Try again
          </Button>
        </Result>
      ) : (
        <PracticeForm questionId={id} onResult={setResult} />
      )}
    </div>
  );
}
