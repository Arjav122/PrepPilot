import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { fakeApi, interview, page, renderApp } from "@/test-utils";

test("a failed refresh keeps the list on the screen", async () => {
  const finished = interview({ status: "finished", overall_score: 64 });
  const answers: unknown[] = [page([finished, interview({ id: "i2" })])];
  const failure = () => Response.json({ detail: "Down" }, { status: 503 });
  const calls = fakeApi({ "GET /interviews": () => answers.shift() ?? failure() });
  renderApp("/app");
  const links = await screen.findAllByRole("link", { name: /Technical/ });
  expect(links.map((link) => link.getAttribute("href"))).toEqual([
    "/app/report/i1",
    "/app/interview/i2",
  ]);

  // Coming back to the tab loads the list again.
  document.dispatchEvent(new Event("visibilitychange"));
  window.dispatchEvent(new Event("visibilitychange"));
  await waitFor(() => expect(calls.length).toBeGreaterThan(1));
  await new Promise((resolve) => setTimeout(resolve, 50)); // time to show an error
  expect(screen.getAllByRole("link", { name: /Technical/ })).toHaveLength(2);
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("a failed first load can be repeated", async () => {
  fakeApi({ "GET /interviews": () => Response.json({ detail: "Down" }, { status: 503 }) });
  renderApp("/app");
  expect(await screen.findByRole("alert")).toHaveTextContent("Down");
  expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
});
