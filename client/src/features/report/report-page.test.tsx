import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Schemas } from "@/lib/api";
import { fakeApi, interview, renderApp } from "@/test-utils";

function show(topic: Schemas["TopicScore"]) {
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
