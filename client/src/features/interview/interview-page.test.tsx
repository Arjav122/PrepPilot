import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { ANSWERED, delivery, events, fakeApi, interview, renderApp, turn } from "@/test-utils";

const PATH = "/app/interview/i1";
const first = turn();
const followUp = turn({ id: "t2", index: 1, is_followup: true, question: "What does it cost?" });

test("from the first question to a follow-up", async () => {
  const user = userEvent.setup();
  const streams = [
    events(["token", "What is "], ["token", "an index?"], ["question", first]),
    events(["question", followUp]),
  ];
  const calls = fakeApi({
    "GET /interviews/i1": () => interview(),
    "GET /interviews/i1/stream": () => streams.shift(),
    "POST /interviews/i1/answer": () => ({ turn: { ...first, ...ANSWERED }, finished: false }),
  });
  renderApp(PATH);

  // The first question comes by itself, and the cursor is already in the answer.
  expect(await screen.findByText("What is an index?")).toBeInTheDocument();
  expect(screen.getByText("Question 1 of 3")).toBeInTheDocument();
  const input = screen.getByRole("textbox", { name: "Your answer" });
  expect(input).toHaveFocus();
  expect(screen.getByRole("button", { name: "Send answer" })).toBeDisabled();

  await user.type(input, "It is sorted.{Control>}{Enter}{/Control}");
  expect(await screen.findByRole("heading", { name: "6.4 of 10 points" })).toHaveFocus();
  expect(screen.getByText("Writes get slower.")).toBeInTheDocument();
  expect(screen.getByText("[1] Databases: Indexes", { exact: false })).toBeInTheDocument();
  expect(calls.find((call) => call.route.endsWith("/answer"))?.body).toEqual({
    turn_id: "t1",
    text: "It is sorted.",
    mode: "text",
  });

  await user.click(screen.getByRole("button", { name: "Next question" }));
  expect(await screen.findByText("What does it cost?")).toBeInTheDocument();
  expect(screen.getByText("Follow-up")).toBeInTheDocument();
  expect(screen.getByText("What is an index?")).toBeInTheDocument(); // still visible above
  expect(screen.getByRole("textbox", { name: "Your answer" })).toHaveValue("");
});

test("an open question is shown after a reload, with the draft", async () => {
  sessionStorage.setItem("preppilot.draft.t1", "Half an ans");
  const calls = fakeApi({
    "GET /interviews/i1": () => interview({ current_turn_id: "t1", turns: [first] }),
  });
  renderApp(PATH);
  expect(await screen.findByRole("textbox", { name: "Your answer" })).toHaveValue("Half an ans");
  expect(calls).toHaveLength(1); // no second question was requested
});

test("a failed stream can be repeated", async () => {
  const user = userEvent.setup();
  const streams = [
    events(["token", "What"], ["error", { detail: "The AI service is unavailable" }]),
    events(["question", first]),
  ];
  fakeApi({
    "GET /interviews/i1": () => interview(),
    "GET /interviews/i1/stream": () => streams.shift(),
  });
  renderApp(PATH);
  expect(await screen.findByRole("alert")).toHaveTextContent("The AI service is unavailable");
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("What is an index?")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("a failed answer keeps the text", async () => {
  const user = userEvent.setup();
  fakeApi({
    "GET /interviews/i1": () => interview({ current_turn_id: "t1", turns: [first] }),
    "POST /interviews/i1/answer": () => Response.json({ detail: "Try again" }, { status: 503 }),
  });
  renderApp(PATH);
  const input = await screen.findByRole("textbox", { name: "Your answer" });
  await user.clear(input);
  await user.type(input, "My long answer");
  await user.click(screen.getByRole("button", { name: "Send answer" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Try again");
  expect(input).toHaveValue("My long answer");
});

test("hint, then skip of the last question", async () => {
  const user = userEvent.setup();
  const hinted = { ...first, hint: "Think of a book.", used_hint: true };
  const skipped = { ...hinted, skipped: true, scores: null, ideal_answer: "- It is sorted." };
  const zero = { correctness: 0, depth: 0, clarity: 0, structure: 0, overall: 0 };
  fakeApi({
    "GET /interviews/i1": () => interview({ current_turn_id: "t1", turns: [first] }),
    "POST /interviews/i1/hint": () => hinted,
    "POST /interviews/i1/skip": () => ({ turn: { ...skipped, scores: zero }, finished: true }),
  });
  renderApp(PATH);
  await user.click(await screen.findByRole("button", { name: /Hint/ }));
  expect(await screen.findByText("Think of a book.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Hint/ })).not.toBeInTheDocument(); // only one

  await user.click(screen.getByRole("button", { name: "Skip" }));
  expect(await screen.findByText("You skipped this one")).toBeInTheDocument();
  expect(screen.getByText("It is sorted.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "See your report" })).toHaveAttribute(
    "href",
    "/app/report/i1",
  );
  expect(screen.queryByRole("button", { name: "End interview" })).not.toBeInTheDocument();
});

test("ending early asks first and opens the report", async () => {
  const user = userEvent.setup();
  const answered = turn(ANSWERED);
  const finished = interview({ status: "finished", overall_score: 64 });
  fakeApi({
    "GET /interviews/i1": () => interview({ turns: [answered] }),
    "POST /interviews/i1/finish": () => ({
      interview: finished,
      turns: [answered],
      report: {
        overall_score: 64,
        planned_questions: 3,
        answered_questions: 1,
        skipped: 0,
        hints_used: 0,
        ratings: { correctness: 8, depth: 4, clarity: 7, structure: 6 },
        topics: [{ topic: "dbms", name: "Databases", score: 64, questions: 1 }],
        strengths: [],
        weak_topics: ["Databases"],
        next_steps: ["Practise this topic next: Databases."],
      },
    }),
  });
  const router = renderApp(PATH);
  await user.click(await screen.findByRole("button", { name: "End interview" }));
  await user.click(screen.getByRole("button", { name: "Cancel" }));
  expect(router.state.location.pathname).toBe(PATH);

  await user.click(screen.getByRole("button", { name: "End interview" }));
  await user.click(screen.getByRole("button", { name: "End interview" })); // now in the dialog
  await waitFor(() => expect(router.state.location.pathname).toBe("/app/report/i1"));
  expect(await screen.findByRole("img", { name: "Overall score: 64 of 100" })).toBeInTheDocument();
  expect(screen.getByText("Practise this topic next: Databases.")).toBeInTheDocument();
});

test("a coding problem has more time, own notes and its own ratings", async () => {
  const user = userEvent.setup();
  const problem = turn({ topic: "dsa_problems", question: "Find two numbers with a given sum." });
  const scores = {
    overall: 7.1,
    ratings: { approach: 8, complexity: 7, edge_cases: 5, communication: 7 },
  };
  fakeApi({
    "GET /interviews/i1": () => interview({ current_turn_id: "t1", turns: [problem] }),
    "POST /interviews/i1/answer": () => ({
      turn: { ...problem, ...ANSWERED, scores, delivery: delivery() },
      finished: false,
    }),
  });
  renderApp(PATH);

  expect(await screen.findByText("Coding problems")).toBeInTheDocument();
  expect(screen.getByText(/Explain your approach in words/)).toBeInTheDocument();
  expect(screen.getByRole("timer")).toHaveTextContent(/^(5:00|4:5\d)$/); // five minutes, not three
  const notes = screen.getByRole("textbox", { name: "Your notes" });
  await user.type(notes, "2 7 11, target 9");
  expect(sessionStorage.getItem("preppilot.notes.t1")).toBe("2 7 11, target 9");

  await user.type(screen.getByRole("textbox", { name: "Your answer" }), "A hash set.");
  await user.click(screen.getByRole("button", { name: "Send answer" }));
  expect(await screen.findByText("Time and space")).toBeInTheDocument();
  expect(screen.getByText("Edge cases")).toBeInTheDocument();
  expect(screen.queryByText("Correctness")).not.toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "How you spoke" })).toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "Your notes" })).toHaveValue("2 7 11, target 9");
});
