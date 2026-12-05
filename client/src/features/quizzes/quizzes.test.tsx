import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { fakeApi, page, quizSummary, renderApp } from "@/test-utils";
import type { Quiz, QuizQuestion } from "./queries";

const RIGHT = 2; // position of the right option in every question

function question(number: number, changes: Partial<QuizQuestion> = {}): QuizQuestion {
  return {
    id: `q${number}`,
    difficulty: "easy",
    text: `Question ${number}?`,
    options: ["Option A", "Option B", "Option C", "Option D"],
    seconds: null,
    generated: false,
    answered: false,
    choice: null,
    result: null,
    ...changes,
  };
}

function quiz(questions: QuizQuestion[], changes: Partial<Quiz> = {}): Quiz {
  return { ...quizSummary({ finished_at: null }), questions, ...changes };
}

/** Behaves like the server: stores answers and decides when results are visible. */
function server(start: Quiz) {
  let state = start;
  return {
    "GET /quizzes/z1": () => state,
    "POST /quizzes/z1/answer": (body: unknown) => {
      const { question_id, choice } = body as { question_id: string; choice: number | null };
      const questions = state.questions.map((q) =>
        q.id === question_id ? { ...q, answered: true, choice } : q,
      );
      const finished = questions.every((q) => q.answered);
      state = {
        ...state,
        finished_at: finished ? "2026-12-04T10:05:00Z" : null,
        time_taken_s: finished ? 75 : null,
        score: finished ? questions.filter((q) => q.choice === RIGHT).length : null,
        questions: questions.map((q) => ({
          ...q,
          result:
            finished || (state.mode === "practice" && q.answered)
              ? { correct_choice: RIGHT, explanation: `Why ${q.id}`, sources: [] }
              : null,
        })),
      };
      return state;
    },
  };
}

test("practice mode, with the keyboard only", async () => {
  const user = userEvent.setup();
  const calls = fakeApi(server(quiz([question(1), question(2, { generated: true })])));
  renderApp("/app/quizzes/z1");
  expect(await screen.findByRole("heading", { name: "Question 1?" })).toHaveFocus();
  expect(screen.getByText("Question 1 of 2")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Check" })).toBeDisabled();

  await user.keyboard("13"); // the second key changes the choice
  expect(screen.getByRole("radio", { name: /Option C/ })).toBeChecked();
  await user.keyboard("{Enter}");
  expect(await screen.findByRole("status")).toHaveTextContent("CorrectWhy q1");
  expect(calls.at(-1)?.body).toEqual({ question_id: "q1", choice: 2 });

  await user.keyboard("{Enter}"); // the button to the next question has the focus
  expect(screen.getByRole("heading", { name: "Question 2?" })).toHaveFocus();
  expect(screen.getByText("AI-generated")).toBeInTheDocument();
  await user.keyboard("1{Enter}");
  expect(await screen.findByRole("status")).toHaveTextContent("Not correctWhy q2");
  await user.click(screen.getByRole("button", { name: "See the results" }));

  expect(screen.getByRole("heading", { name: "1 of 2 correct" })).toBeInTheDocument();
  expect(screen.getByRole("img", { name: "Score: 50 of 100" })).toBeInTheDocument();
  expect(screen.getByText(/1:15 minutes/)).toBeInTheDocument();
});

test("timed mode goes on without showing results", async () => {
  const user = userEvent.setup();
  const questions = [question(1, { seconds: 30 }), question(2, { seconds: 45 })];
  fakeApi(server(quiz(questions, { mode: "timed" })));
  renderApp("/app/quizzes/z1");
  expect(await screen.findByRole("timer")).toHaveTextContent("0:30");
  await user.click(screen.getByRole("radio", { name: /Option C/ }));
  await user.click(screen.getByRole("button", { name: "Next" }));

  expect(await screen.findByRole("heading", { name: "Question 2?" })).toBeInTheDocument();
  expect(screen.queryByText("Why q1")).not.toBeInTheDocument();
  expect(screen.getByRole("timer")).toHaveTextContent("0:45");
});

test("when the time is over, the question counts as not answered", async () => {
  // A reload does not help: the question was first shown a minute ago.
  sessionStorage.setItem("preppilot.started.z1.q1", String(Date.now() - 60_000));
  const calls = fakeApi(server(quiz([question(1, { seconds: 30 })], { mode: "timed" })));
  renderApp("/app/quizzes/z1");
  expect(await screen.findByRole("heading", { name: "0 of 1 correct" })).toBeInTheDocument();
  const answers = calls.filter((call) => call.route.startsWith("POST"));
  expect(answers.map((call) => call.body)).toEqual([{ question_id: "q1", choice: null }]);
  expect(screen.getAllByText("No answer").length).toBeGreaterThan(0);
});

test("a failed answer can be sent again", async () => {
  const user = userEvent.setup();
  const working = server(quiz([question(1)]));
  let broken = true;
  fakeApi({
    ...working,
    "POST /quizzes/z1/answer": (body) =>
      broken
        ? Response.json({ detail: "Out of order" }, { status: 503 })
        : working["POST /quizzes/z1/answer"](body),
  });
  renderApp("/app/quizzes/z1");
  await user.click(await screen.findByRole("radio", { name: /Option C/ }));
  await user.click(screen.getByRole("button", { name: "Check" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Out of order");
  broken = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Why q1")).toBeInTheDocument();
});

test("an answer from another tab is taken over", async () => {
  const user = userEvent.setup();
  const working = server(quiz([question(1), question(2)]));
  fakeApi({
    ...working,
    "POST /quizzes/z1/answer": (body) => {
      working["POST /quizzes/z1/answer"](body);
      return Response.json({ detail: "This question is already answered" }, { status: 409 });
    },
  });
  renderApp("/app/quizzes/z1");
  await user.click(await screen.findByRole("radio", { name: /Option A/ }));
  await user.click(screen.getByRole("button", { name: "Check" }));
  expect(await screen.findByRole("heading", { name: "Question 2?" })).toBeInTheDocument();
});

test("starts a quiz from the chosen topic", async () => {
  const user = userEvent.setup();
  const calls = fakeApi({
    ...server(quiz([question(1)])),
    "GET /quizzes": () => page([]),
    "POST /quizzes": () => quiz([question(1)]),
  });
  const router = renderApp("/app/quizzes?topic=os");
  expect(await screen.findByText("No quizzes yet")).toBeInTheDocument();
  await user.selectOptions(screen.getByRole("combobox", { name: "Questions" }), "30");
  await user.click(screen.getByRole("radio", { name: /Timed/ }));
  await user.click(screen.getByRole("button", { name: "Start the quiz" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/app/quizzes/z1"));
  const sent = calls.find((call) => call.route === "POST /quizzes");
  expect(sent?.body).toEqual({ topic: "os", difficulty: "mixed", count: 30, mode: "timed" });
});

test("repeats the wrong answers in a new quiz", async () => {
  const user = userEvent.setup();
  const result = { correct_choice: RIGHT, explanation: "Why", sources: [] };
  const questions = [
    question(1, { answered: true, choice: RIGHT, result }),
    question(2, { answered: true, choice: 0, result }),
  ];
  fakeApi({
    "GET /quizzes/z1": () => quiz(questions, { score: 1, finished_at: "2026-12-04T10:05:00Z" }),
    "POST /quizzes/z1/retry": () => quiz([question(2)], { id: "z2" }),
    "GET /quizzes/z2": () => quiz([question(2)], { id: "z2" }),
  });
  const router = renderApp("/app/quizzes/z1");
  await user.click(await screen.findByRole("button", { name: "Retry the wrong ones" }));
  expect(await screen.findByText("Question 1 of 1")).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/app/quizzes/z2");
});
