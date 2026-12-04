import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Schemas } from "@/lib/api";
import { ANSWERED, fakeApi, renderApp } from "@/test-utils";

const result = {
  answer_text: "It is sorted.",
  scores: ANSWERED.scores,
  feedback: ANSWERED.feedback,
  ideal_answer: ANSWERED.ideal_answer,
  sources: ANSWERED.sources,
} as Schemas["PracticeResult"];

function question(id: string, text: string, done = false): Schemas["PracticeQuestion"] {
  return { id, topic: "dbms", difficulty: "easy", text, result: done ? result : null };
}

test("starts at the first open question and goes through the rest", async () => {
  const user = userEvent.setup();
  const calls = fakeApi({
    "GET /practice/today": () => [
      question("q1", "What is a key?", true),
      question("q2", "What is an index?"),
    ],
    "POST /practice/q2/answer": () => result,
  });
  renderApp("/app/practice");
  expect(await screen.findByText("1 of 2 answered")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "What is an index?" })).toBeInTheDocument();
  const send = screen.getByRole("button", { name: "Check my answer" });
  expect(send).toBeDisabled();

  await user.type(screen.getByRole("textbox", { name: "Your answer" }), "It is sorted.");
  await user.click(send);
  expect(await screen.findByRole("heading", { name: "6.4 of 10 points" })).toHaveFocus();
  expect(calls.at(-1)?.body).toEqual({ text: "It is sorted." });
  expect(screen.getByText("2 of 2 answered")).toBeInTheDocument();
  expect(screen.getByText("That was it for today.")).toBeInTheDocument();

  // Earlier answers stay readable.
  await user.click(screen.getByRole("button", { name: "Question 1, answered" }));
  expect(screen.getByRole("heading", { name: "What is a key?" })).toBeInTheDocument();
});

test("a failed check keeps the text", async () => {
  const user = userEvent.setup();
  fakeApi({
    "GET /practice/today": () => [question("q1", "What is a key?")],
    "POST /practice/q1/answer": () => Response.json({ detail: "AI is down" }, { status: 503 }),
  });
  renderApp("/app/practice");
  const field = await screen.findByRole("textbox", { name: "Your answer" });
  await user.type(field, "It identifies a row.");
  await user.keyboard("{Control>}{Enter}{/Control}");
  expect(await screen.findByRole("alert")).toHaveTextContent("AI is down");
  expect(field).toHaveValue("It identifies a row.");
});
