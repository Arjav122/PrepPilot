import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Schemas } from "@/lib/api";
import { fakeApi, interview, quizSummary, renderApp } from "@/test-utils";

function dashboard(changes: Partial<Schemas["Dashboard"]> = {}): Schemas["Dashboard"] {
  return {
    trend: [],
    mastery: [],
    interviews_this_week: 0,
    streak_days: 0,
    practised_today: 0,
    recent: [],
    recent_quizzes: [],
    to_revise: 0,
    ...changes,
  };
}

const finished = interview({ status: "finished", overall_score: 64 });

test("shows progress, topics and the last interviews", async () => {
  const point = { type: "technical", finished_at: "2026-12-01T10:00:00Z", overall_score: 52.4 };
  fakeApi({
    "GET /dashboard": () =>
      dashboard({
        trend: [
          { id: "i0", ...point },
          { id: "i1", ...point, overall_score: 64 },
        ],
        mastery: [
          { topic: "os", name: "Operating systems", score: 41, attempts: 2, due: true },
          { topic: "dbms", name: "Databases", score: 80, attempts: 4, due: false },
        ],
        interviews_this_week: 2,
        streak_days: 1,
        practised_today: 3,
        recent: [finished, interview({ id: "i2" })],
      }),
  });
  renderApp("/app");
  expect(await screen.findByText("1 day")).toBeInTheDocument();
  expect(screen.getByText("3 of 5")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Continue" })).toHaveAttribute("href", "/app/practice");

  // The chart is a picture. Its numbers are also there as a table.
  const table = screen.getByRole("table", { name: "Interview scores", hidden: true });
  const cells = within(table).getAllByRole("cell", { hidden: true });
  expect(cells.map((cell) => cell.textContent)).toEqual(["52", "64"]);

  expect(screen.getAllByText("Time to practise")).toHaveLength(1);
  const links = screen.getAllByRole("link", { name: /Technical/ });
  expect(links.map((link) => link.getAttribute("href"))).toEqual([
    "/app/report/i1",
    "/app/interview/i2",
  ]);
});

test("a new user is sent to the setup", async () => {
  fakeApi({ "GET /dashboard": () => dashboard() });
  renderApp("/app");
  const start = await screen.findByRole("link", { name: "Set up your first interview" });
  expect(start).toHaveAttribute("href", "/app/setup");
  expect(screen.queryByText("Streak")).not.toBeInTheDocument();
});

test("a failed refresh keeps the numbers on the screen", async () => {
  const answers: unknown[] = [dashboard({ recent: [finished] })];
  const failure = () => Response.json({ detail: "Down" }, { status: 503 });
  const calls = fakeApi({ "GET /dashboard": () => answers.shift() ?? failure() });
  renderApp("/app");
  await screen.findByRole("link", { name: /Technical/ });

  // Coming back to the tab loads it again.
  document.dispatchEvent(new Event("visibilitychange"));
  window.dispatchEvent(new Event("visibilitychange"));
  await waitFor(() => expect(calls.length).toBeGreaterThan(1));
  await new Promise((resolve) => setTimeout(resolve, 50)); // time to show an error
  expect(screen.getByRole("link", { name: /Technical/ })).toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("a failed first load can be repeated", async () => {
  fakeApi({ "GET /dashboard": () => Response.json({ detail: "Down" }, { status: 503 }) });
  renderApp("/app");
  expect(await screen.findByRole("alert")).toHaveTextContent("Down");
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});

test("shows the revision list and the last quizzes", async () => {
  fakeApi({
    "GET /dashboard": () =>
      dashboard({
        to_revise: 4,
        recent_quizzes: [
          quizSummary({ id: "z1", score: 3 }),
          quizSummary({ id: "z2", topic: "os", finished_at: null }),
        ],
      }),
  });
  renderApp("/app");
  const list = await screen.findByRole("link", { name: "Open the list" });
  expect(list).toHaveAttribute("href", "/app/questions?status=to_revise");
  expect(screen.getByRole("link", { name: /Databases.*3 of 5/ })).toHaveAttribute(
    "href",
    "/app/quizzes/z1",
  );
  expect(screen.getByRole("link", { name: /Operating systems.*Continue/ })).toBeInTheDocument();
});
