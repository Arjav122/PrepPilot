import { useQuery } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useState } from "react";
import { Field, Select } from "@/components/ui/field";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { cn, formatDate } from "@/lib/format";
import { resumesQuery, useUploadResume } from "./queries";

const MAX_BYTES = 5 * 1024 * 1024;

interface Props {
  selected: string | null;
  onSelect: (id: string | null) => void;
}

export function ResumeStep({ selected, onSelect }: Props) {
  const resumes = useQuery(resumesQuery);
  const upload = useUploadResume();
  const [problem, setProblem] = useState<Error | null>(null);
  const [dragging, setDragging] = useState(false);

  function send(file: File | undefined) {
    if (!file || upload.isPending) return;
    upload.reset();
    if (file.size > MAX_BYTES) {
      setProblem(new Error("This file is larger than 5 MB"));
      return;
    }
    setProblem(null);
    upload.mutate(file, { onSuccess: (resume) => onSelect(resume.id) });
  }

  if (resumes.isPending) {
    return (
      <Loading>
        <Skeleton className="h-32" />
      </Loading>
    );
  }
  if (resumes.isLoadingError) {
    return <ErrorState error={resumes.error} onRetry={() => void resumes.refetch()} />;
  }
  const error = problem ?? upload.error;
  return (
    <div className="space-y-4">
      {resumes.data.items.length > 0 && (
        <Field label="Your resume">
          {(ids) => (
            <Select
              {...ids}
              value={selected ?? ""}
              onChange={(event) => onSelect(event.target.value || null)}
            >
              {resumes.data.items.map((resume) => (
                <option key={resume.id} value={resume.id}>
                  {resume.file_name} ({formatDate(resume.created_at)})
                </option>
              ))}
              <option value="">Continue without a resume</option>
            </Select>
          )}
        </Field>
      )}
      <label
        className={cn(
          "flex cursor-pointer flex-col items-center gap-1 rounded-xl border border-dashed border-border-strong px-4 py-7 text-center text-sm focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent hover:bg-surface",
          dragging && "border-accent bg-accent-soft",
        )}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          send(event.dataTransfer.files[0]);
        }}
      >
        <input
          type="file"
          accept=".pdf,.docx"
          className="sr-only"
          disabled={upload.isPending}
          onChange={(event) => {
            send(event.target.files?.[0]);
            event.target.value = ""; // so the same file can be chosen again
          }}
        />
        <Upload
          className={cn("mb-1 size-5 text-accent", upload.isPending && "animate-pulse")}
          aria-hidden
        />
        <span className="font-medium" role="status">
          {upload.isPending ? "Reading your resume…" : "Drop a resume here, or choose a file"}
        </span>
        <span className="text-muted">PDF or DOCX, up to 5 MB. We keep the text, not the file.</span>
      </label>
      {error && <ErrorState error={error} />}
    </div>
  );
}
