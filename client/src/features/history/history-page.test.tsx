import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { fakeApi, interview, renderApp } from "@/test-utils";

test("shows one page at a time and keeps it in the address", async () => {
  const user = userEvent.setup();
  fakeApi({
    "GET /interviews": () => ({ items: [interview()], total: 25, limit: 10, offset: 0 }),
  });
  const router = renderApp("/app/history?page=2");
  expect(await screen.findByText("Page 2 of 3")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Older" }));
  expect(await screen.findByText("Page 3 of 3")).toBeInTheDocument();
  expect(router.state.location.search).toBe("?page=3");
  expect(screen.getByRole("button", { name: "Older" })).toBeDisabled();
});

test("a page after the end leads back to the first one", async () => {
  const user = userEvent.setup();
  fakeApi({ "GET /interviews": () => ({ items: [], total: 4, limit: 10, offset: 80 }) });
  const router = renderApp("/app/history?page=9");
  await user.click(await screen.findByRole("button", { name: "Go to the first page" }));
  expect(router.state.location.search).toBe("");
});
