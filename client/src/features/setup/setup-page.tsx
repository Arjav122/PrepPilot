import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/states";
import { CUSTOM, InterviewStep, type Choice } from "./interview-step";
import { JobStep } from "./job-step";
import { MatchReport } from "./match-report";
import { jobsQuery, resumesQuery, useCreateInterview } from "./queries";
import { ResumeStep } from "./resume-step";

const DEFAULT: Choice = {
  preset: "sde1-product",
  type: "project_deep_dive",
  role: "sde",
  difficulty: "medium",
  num_questions: 5,
};

export function Component() {
  const resumes = useQuery(resumesQuery);
  const jobs = useQuery(jobsQuery);
  // undefined: nothing chosen yet, so use the newest one. null: continue without.
  const [chosenResume, setResume] = useState<string | null>();
  const [chosenJob, setJob] = useState<string | null>();
  const [choice, setChoice] = useState(DEFAULT);
  const create = useCreateInterview();

  const resumeId = chosenResume === undefined ? (resumes.data?.items[0]?.id ?? null) : chosenResume;
  const jobId = chosenJob === undefined ? (jobs.data?.items[0]?.id ?? null) : chosenJob;

  function start() {
    const { preset, ...custom } = choice;
    const options = preset === CUSTOM ? custom : { preset };
    create.mutate({
      ...{ role: "sde", difficulty: "medium", num_questions: 6 },
      ...options,
      resume_id: resumeId,
      jd_id: jobId,
    });
  }

  return (
    <div className="mx-auto max-w-3xl space-y-10">
      <title>New interview · PrepPilot</title>
      <h1 className="text-2xl font-semibold">New interview</h1>
      <Step number={1} title="Your resume">
        <ResumeStep selected={resumeId} onSelect={setResume} />
      </Step>
      <Step number={2} title="The job you want">
        <JobStep selected={jobId} onSelect={setJob} />
        {resumeId && jobId && (
          <div className="mt-5">
            <MatchReport resumeId={resumeId} jobId={jobId} />
          </div>
        )}
      </Step>
      <Step number={3} title="The interview">
        <InterviewStep choice={choice} onChange={setChoice} />
      </Step>
      <div className="space-y-3 border-t pt-6">
        {create.error && <ErrorState error={create.error} />}
        <Button size="lg" loading={create.isPending} onClick={start}>
          {create.isPending ? "Preparing your questions…" : "Start the interview"}
        </Button>
      </div>
    </div>
  );
}

function Step({ number, title, children }: { number: number; title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="mb-4 flex items-center gap-2.5 font-semibold">
        <span
          aria-hidden
          className="grid size-6 place-items-center rounded-full bg-accent-soft text-xs text-accent"
        >
          {number}
        </span>
        {title}
      </h2>
      {children}
    </section>
  );
}
