import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import type { Schemas } from "@/lib/api";
import { ANSWERED, fakeApi, page, renderApp } from "@/test-utils";

type Question = Schemas["QuestionSummary"];

function question(changes: Partial<Question> = {}): Question {
  return {
    id: "q1",
    topic: "dbms",
    difficulty: "easy",
    importance: "high",
    text: "What is an index?",
    bookmark: null,
    ...changes,
  };
}

const card = (name: string) => screen.findByRole("region", { name });

test("the answer is loaded only when it is asked for", async () => {
  const user = userEvent.setup();
  const calls = fakeApi({
    "GET /questions": () => page([question()]),
    "GET /questions/q1": () => ({
      ...question(),
      model_answer: "A sorted structure.",
      key_points: ["Writes get slower"],
      sources: ANSWERED.sources,
    }),
  });
  renderApp("/app/questions");
  const item = await card("What is an index?");
  expect(within(item).getByText("Very common")).toBeInTheDocument();
  expect(calls.map((call) => call.route)).toEqual(["GET /questions"]);

  await user.click(within(item).getByRole("button", { name: "Reveal answer" }));
  expect(await within(item).findByText("A sorted structure.")).toBeInTheDocument();
  expect(within(item).getByText("Writes get slower")).toBeInTheDocument();
  expect(within(item).getByText(/Databases: Indexes/)).toBeInTheDocument();
  await user.click(within(item).getByRole("button", { name: "Hide answer" }));
  expect(within(item).queryByText("A sorted structure.")).not.toBeInTheDocument();
});

test("marks, notes, and taking a mark away", async () => {
  const user = userEvent.setup();
  const calls = fakeApi({
    "GET /questions": () => page([question()]),
    "PUT /questions/q1/bookmark": (body) => ({ note: null, ...(body as object) }),
    "DELETE /questions/q1/bookmark": () => new Response(null, { status: 204 }),
  });
  renderApp("/app/questions");
  const item = await card("What is an index?");
  const revise = within(item).getByRole("button", { name: "To revise" });
  await user.click(revise);
  await waitFor(() => expect(revise).toHaveAttribute("aria-pressed", "true"));

  await user.click(within(item).getByRole("button", { name: "Add a note" }));
  const field = within(item).getByRole("textbox", { name: "Your note" });
  expect(field).toHaveFocus();
  await user.type(field, "Read about B+ trees");
  await user.click(within(item).getByRole("button", { name: "Save note" }));
  expect(await within(item).findByText("Read about B+ trees")).toBeInTheDocument();

  // Another mark keeps the note.
  const done = within(item).getByRole("button", { name: "Done" });
  await user.click(done);
  await waitFor(() => expect(done).toHaveAttribute("aria-pressed", "true"));
  expect(revise).toHaveAttribute("aria-pressed", "false");
  expect(calls.at(-1)?.body).toEqual({ status: "done", note: "Read about B+ trees" });

  await user.click(done);
  await waitFor(() => expect(done).toHaveAttribute("aria-pressed", "false"));
  expect(calls.at(-1)?.route).toBe("DELETE /questions/q1/bookmark");
});

test("filters and search are part of the address", async () => {
  const user = userEvent.setup();
  fakeApi({ "GET /questions": () => page([question()]) });
  const router = renderApp("/app/questions?page=3");
  await card("What is an index?");
  await user.selectOptions(screen.getByRole("combobox", { name: "Topic" }), "dbms");
  expect(router.state.location.search).toBe("?topic=dbms"); // back on the first page
  await user.type(screen.getByRole("searchbox"), "slow query{Enter}");
  expect(router.state.location.search).toBe("?topic=dbms&q=slow+query");
  expect(await screen.findByText("The best match")).toBeInTheDocument();

  await user.click(screen.getByRole("link", { name: "Revision list" }));
  expect(router.state.location.search).toBe("?status=to_revise");
  expect(screen.getByRole("searchbox")).toHaveValue("");
});

test("says why a list is empty", async () => {
  const user = userEvent.setup();
  fakeApi({ "GET /questions": () => page([]) });
  const router = renderApp("/app/questions?status=done&topic=os");
  expect(await screen.findByText("No question fits")).toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: "Remove the filters" }));
  expect(await screen.findByText("This list is empty")).toBeInTheDocument();
  expect(router.state.location.search).toBe("?status=done");
});

test("a failed search can be repeated", async () => {
  const user = userEvent.setup();
  let broken = true;
  fakeApi({
    "GET /questions": () =>
      broken ? Response.json({ detail: "Search is down" }, { status: 503 }) : page([question()]),
  });
  renderApp("/app/questions?q=index");
  expect(await screen.findByRole("alert")).toHaveTextContent("Search is down");
  broken = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await card("What is an index?")).toBeInTheDocument();
});

test("one question can be practised on its own", async () => {
  const user = userEvent.setup();
  fakeApi({
    "GET /questions": () => page([question()]),
    "POST /practice/q1/answer": () => ({
      answer_text: "It is sorted.",
      scores: ANSWERED.scores,
      feedback: ANSWERED.feedback,
      ideal_answer: ANSWERED.ideal_answer,
      sources: ANSWERED.sources,
    }),
  });
  renderApp("/app/questions");
  const item = await card("What is an index?");
  await user.click(within(item).getByRole("button", { name: "Practise this" }));
  await user.type(within(item).getByRole("textbox", { name: "Your answer" }), "It is sorted.");
  await user.click(within(item).getByRole("button", { name: "Check my answer" }));
  expect(await within(item).findByText("6.4 of 10 points")).toBeInTheDocument();
  await user.click(within(item).getByRole("button", { name: "Try again" }));
  expect(within(item).getByRole("textbox", { name: "Your answer" })).toHaveValue("");
});
