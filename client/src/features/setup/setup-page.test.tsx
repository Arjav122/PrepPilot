import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { fakeApi, interview, page, renderApp } from "@/test-utils";

const resume = { id: "r1", file_name: "asha.pdf", created_at: "2026-12-04T10:00:00Z" };
const job = { id: "j1", title: "Backend Engineer", company: null, created_at: resume.created_at };
const preset = {
  key: "sde1-product",
  name: "SDE-1, product company",
  description: "A bit of everything.",
  type: "mixed",
  role: "sde",
  num_questions: 8,
};
const match = {
  id: "m1",
  resume_id: "r1",
  jd_id: "j1",
  score: 72,
  matched_skills: ["Python"],
  missing_skills: ["Kafka"],
  summary: "Lead with Python.\nRead up on Kafka.\nPractise.",
  created_at: resume.created_at,
};
const JOB_TEXT = "We look for a backend engineer who knows Python, SQL and Kafka very well.";

const common = {
  "GET /interviews/presets": () => [preset],
  "POST /interviews": () => interview({ id: "i1" }),
  "GET /interviews/i1": () => interview({ status: "finished" }),
};

test("the newest resume and job are chosen, with their match", async () => {
  const user = userEvent.setup();
  const calls = fakeApi({
    ...common,
    "GET /resumes": () => page([resume]),
    "GET /jobs": () => page([job]),
    "POST /matches": () => match,
  });
  const router = renderApp("/app/setup");
  expect(await screen.findByRole("img", { name: "Match: 72 of 100" })).toBeInTheDocument();
  expect(screen.getByText("Kafka")).toBeInTheDocument();

  await user.click(await screen.findByRole("radio", { name: /Your own mix/ }));
  await user.selectOptions(screen.getByLabelText("Type"), "HR");
  await user.click(screen.getByRole("button", { name: "Start the interview" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/app/interview/i1"));
  expect(calls.find((call) => call.route === "POST /interviews")?.body).toEqual({
    type: "hr",
    role: "sde",
    difficulty: "medium",
    num_questions: 5,
    resume_id: "r1",
    jd_id: "j1",
  });
});

test("a pasted job is used even without pressing its button", async () => {
  const user = userEvent.setup();
  const calls = fakeApi({
    ...common,
    "GET /resumes": () => page([]),
    "GET /jobs": () => page([]),
    "POST /jobs": () => job,
  });
  renderApp("/app/setup");
  await user.type(await screen.findByLabelText("Paste a job description"), JOB_TEXT);
  await user.click(screen.getByRole("button", { name: "Start the interview" }));
  await waitFor(() => {
    const body = calls.find((call) => call.route === "POST /interviews")?.body;
    expect(body).toMatchObject({ preset: "sde1-product", jd_id: "j1", resume_id: null });
  });
});

test("an upload is sent as a file, and problems are shown", async () => {
  const user = userEvent.setup();
  const detail = "We found almost no text. Scanned pages cannot be read";
  const calls = fakeApi({
    ...common,
    "GET /resumes": () => page([]),
    "GET /jobs": () => page([]),
    "POST /resumes": () => Response.json({ detail }, { status: 422 }),
  });
  renderApp("/app/setup");
  const input = await screen.findByLabelText(/Drop a resume here/);
  await user.upload(input, new File(["%PDF-"], "cv.pdf", { type: "application/pdf" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(detail);
  expect(calls.find((call) => call.route === "POST /resumes")?.body).toContain(
    "multipart/form-data",
  );

  const large = new File([new Uint8Array(6 * 1024 * 1024)], "big.pdf", { type: "application/pdf" });
  await user.upload(input, large);
  expect(await screen.findByText("This file is larger than 5 MB")).toBeInTheDocument();
  expect(calls.filter((call) => call.route === "POST /resumes")).toHaveLength(1);
});
