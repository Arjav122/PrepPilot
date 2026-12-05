import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { fakeApi, page, renderApp, user as person } from "@/test-utils";

test("shows cost, calls and the share of the cache", async () => {
  fakeApi({
    "GET /users/me": () => person({ role: "admin" }),
    "GET /admin/usage": () => ({
      days: [
        { day: "2026-12-03", calls: 0, cost_usd: 0, cache_hits: 0, cache_lookups: 0 },
        { day: "2026-12-04", calls: 1200, cost_usd: 0.0148, cache_hits: 3, cache_lookups: 4 },
      ],
      features: [
        {
          feature: "evaluate",
          model: "m",
          calls: 7,
          prompt_tokens: 2100,
          completion_tokens: 900,
          cost_usd: 0.0042,
          avg_latency_ms: 2300,
        },
      ],
      users: 3,
      interviews: 2,
    }),
    "GET /admin/quiz-items": () => page([]),
    "GET /admin/users": () => page([]),
  });
  renderApp("/admin");
  const cache = (await screen.findByText("Cache hits")).parentElement as HTMLElement;
  expect(within(cache).getByText("75%")).toBeInTheDocument();
  const cost = screen.getByText("Cost", { selector: "dt" }).parentElement as HTMLElement;
  expect(within(cost).getByText("$0.015")).toBeInTheDocument();
  const row = screen.getByRole("cell", { name: "evaluate" }).closest("tr") as HTMLElement;
  expect(row).toHaveTextContent("evaluatem72,1009002,300 ms$0.0042");
});

test("does not exist for everyone else", async () => {
  const calls = fakeApi({});
  renderApp("/admin");
  expect(await screen.findByText("This page does not exist")).toBeInTheDocument();
  expect(calls).toEqual([]);
});

test("questions by the AI can be approved and rejected", async () => {
  const user = userEvent.setup();
  let items = ["What is a key?", "What is a view?"].map((stem, index) => ({
    id: `q${index}`,
    topic: "dbms",
    difficulty: "easy",
    stem,
    options: ["First", "Second", "Third", "Fourth"],
    correct_index: 1,
    explanation: "Because of the notes.",
    origin: "generated",
    review_status: "pending",
    sources: [{ number: 1, source: "dbms.md#Indexes", content: "Text" }],
  }));
  const review = (id: string) => () => {
    const item = items.find((other) => other.id === id);
    items = items.filter((other) => other.id !== id);
    return item;
  };
  const calls = fakeApi({
    "GET /users/me": () => person({ role: "admin" }),
    "GET /admin/usage": () => ({ days: [], features: [], users: 0, interviews: 0 }),
    "GET /admin/quiz-items": () => page(items),
    "GET /admin/users": () => page([]),
    "PATCH /admin/quiz-items/q0": review("q0"),
    "PATCH /admin/quiz-items/q1": review("q1"),
  });
  renderApp("/admin");
  const first = await screen.findByRole("listitem", { name: "What is a key?" });
  expect(within(first).getByText("(correct)").closest("li")).toHaveTextContent("Second");
  await user.click(within(first).getByRole("button", { name: "Approve" }));
  await waitFor(() => expect(first).not.toBeInTheDocument());

  const second = screen.getByRole("listitem", { name: "What is a view?" });
  await user.click(within(second).getByRole("button", { name: "Reject" }));
  expect(await screen.findByText("Nothing to review.")).toBeInTheDocument();
  const sent = calls.filter((call) => call.route.startsWith("PATCH"));
  expect(sent.map((call) => call.body)).toEqual([
    { review_status: "approved" },
    { review_status: "rejected" },
  ]);
});

test("a new account gets access to the AI", async () => {
  const user = userEvent.setup();
  const ravi = {
    id: "u2",
    email: "ravi@example.com",
    full_name: "Ravi Kumar",
    role: "user",
    is_approved: false,
    created_at: "2026-12-05T09:00:00Z",
  };
  let waiting = [ravi];
  const calls = fakeApi({
    "GET /users/me": () => person({ role: "admin" }),
    "GET /admin/usage": () => ({ days: [], features: [], users: 0, interviews: 0 }),
    "GET /admin/quiz-items": () => page([]),
    "GET /admin/users": () => page(waiting),
    "PATCH /admin/users/u2": () => {
      waiting = [];
      return { ...ravi, is_approved: true };
    },
  });
  renderApp("/admin");
  const row = await screen.findByRole("listitem", { name: "ravi@example.com" });
  expect(row).toHaveTextContent("Ravi Kumar");
  await user.click(within(row).getByRole("button", { name: "Approve" }));
  expect(await screen.findByText("Nobody is waiting.")).toBeInTheDocument();
  expect(calls.find((call) => call.route === "PATCH /admin/users/u2")?.body).toEqual({
    is_approved: true,
  });
});
