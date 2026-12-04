import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Field, Select, Textarea } from "@/components/ui/field";
import { ErrorState, Loading, Skeleton } from "@/components/ui/states";
import { jobsQuery, useCreateJob } from "./queries";

interface Props {
  selected: string | null;
  onSelect: (id: string | null) => void;
  /** The pasted text lives in the page, so that "Start" can use it without a click here. */
  draft: string;
  onDraft: (text: string) => void;
}

export function JobStep({ selected, onSelect, draft, onDraft }: Props) {
  const jobs = useQuery(jobsQuery);
  const create = useCreateJob();
  const [adding, setAdding] = useState(false);

  if (jobs.isPending) {
    return (
      <Loading>
        <Skeleton className="h-32" />
      </Loading>
    );
  }
  if (jobs.isLoadingError)
    return <ErrorState error={jobs.error} onRetry={() => void jobs.refetch()} />;

  const hasJobs = jobs.data.items.length > 0;
  return (
    <div className="space-y-4">
      {hasJobs && (
        <div className="flex items-end gap-2">
          <div className="min-w-0 flex-1">
            <Field label="Job description">
              {(ids) => (
                <Select
                  {...ids}
                  value={selected ?? ""}
                  onChange={(event) => onSelect(event.target.value || null)}
                >
                  {jobs.data.items.map((job) => (
                    <option key={job.id} value={job.id}>
                      {job.title}
                    </option>
                  ))}
                  <option value="">Continue without a job description</option>
                </Select>
              )}
            </Field>
          </div>
          {!adding && (
            <Button variant="secondary" onClick={() => setAdding(true)}>
              Add another
            </Button>
          )}
        </div>
      )}
      {(adding || !hasJobs) && (
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            create.mutate(
              { raw_text: draft },
              {
                onSuccess: (job) => {
                  onSelect(job.id);
                  onDraft("");
                  setAdding(false);
                },
              },
            );
          }}
        >
          <Field
            label="Paste a job description"
            hint="At least 50 characters. Optional, but it makes the questions fit."
          >
            {(ids) => (
              <Textarea
                {...ids}
                className="min-h-40"
                value={draft}
                minLength={50}
                maxLength={15000}
                required
                onChange={(event) => onDraft(event.target.value)}
              />
            )}
          </Field>
          {create.error && <ErrorState error={create.error} />}
          <div className="flex gap-2">
            <Button type="submit" variant="secondary" loading={create.isPending}>
              {create.isPending ? "Reading the job…" : "Use this job"}
            </Button>
            {hasJobs && (
              <Button
                variant="ghost"
                onClick={() => {
                  onDraft("");
                  setAdding(false);
                }}
              >
                Cancel
              </Button>
            )}
          </div>
        </form>
      )}
    </div>
  );
}
