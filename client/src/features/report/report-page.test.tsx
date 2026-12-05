import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Schemas } from "@/lib/api";
import { delivery, fakeApi, interview, renderApp } from "@/test-utils";

function show(topic: Schemas["TopicScore"], changes: Partial<Schemas["Report"]> = {}) {
  const report: Schemas["Report"] = {
    overall_score: topic.score,
    planned_questions: 3,
    answered_questions: 1,
    skipped: 0,
    hints_used: 0,
    ratings: {},
    topics: [topic],
    strengths: [],
    weak_topics: [topic.name],
    next_steps: [],
    ...changes,
  };
  fakeApi({
    "GET /interviews/i1/report": () => ({ interview: interview(), report, turns: [] }),
  });
  renderApp("/app/report/i1");
}

test("weak topics lead to practice", async () => {
  show({ topic: "dbms", name: "Databases", score: 40, questions: 1 });
  const link = await screen.findByRole("link", { name: "Practise weak topics" });
  expect(link).toHaveAttribute("href", "/app/practice");
});

test("no practice is offered for the user's own projects", async () => {
  show({ topic: "project", name: "Your projects", score: 40, questions: 1 });
  expect(await screen.findByText("To practise")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Practise weak topics" })).not.toBeInTheDocument();
});

test("a coding round shows its ratings and how the user spoke", async () => {
  show(
    { topic: "dsa_problems", name: "Coding problems", score: 65, questions: 2 },
    {
      ratings: { approach: 7, complexity: 6, edge_cases: 5, communication: 8 },
      speaking: delivery(),
    },
  );
  expect(await screen.findByText("Time and space")).toBeInTheDocument();
  expect(screen.getByText("Communication")).toBeInTheDocument();
  const speaking = screen.getByRole("heading", { name: "How you spoke in your recorded answers" });
  expect(speaking).toBeInTheDocument();
  expect(screen.getByText("15/min")).toBeInTheDocument();
  expect(screen.getByText(/You spoke fast/)).toBeInTheDocument();
});

test("without recorded answers there is no speaking summary", async () => {
  show({ topic: "dbms", name: "Databases", score: 80, questions: 1 }, { speaking: null });
  expect(await screen.findByRole("heading", { name: "Score by topic" })).toBeInTheDocument();
  expect(screen.queryByText(/How you spoke/)).not.toBeInTheDocument();
});
