import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { getRefreshToken } from "@/lib/auth";
import { fakeApi, page, renderApp, user as person } from "@/test-utils";

const lists = { "GET /interviews": () => page([]) };

test("only admins see the admin page in the menu", async () => {
  const user = userEvent.setup();
  fakeApi({ ...lists, "GET /users/me": () => person({ role: "admin" }) });
  renderApp("/app/history");
  await user.click(await screen.findByRole("button", { name: "Menu" }));
  expect(await screen.findByRole("menuitem", { name: "Admin" })).toHaveAttribute("href", "/admin");
  expect(screen.getByRole("menuitem", { name: "Settings" })).toBeInTheDocument();
});

test("the demo starts from the landing page and ends at the sign-up form", async () => {
  const user = userEvent.setup();
  fakeApi({
    ...lists,
    "POST /auth/demo": () => ({ access_token: "a", refresh_token: "r" }),
    "POST /auth/logout": () => new Response(null, { status: 204 }),
    "GET /users/me": () => person({ is_demo: true }),
    "GET /dashboard": () => Response.json({ detail: "not needed here" }, { status: 503 }),
  });
  const router = renderApp("/", { signedIn: false });
  await user.click(await screen.findByRole("button", { name: "Try the demo" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/app"));
  expect(getRefreshToken()).toBe("r");

  await user.click(await screen.findByRole("button", { name: "Create your own account" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/register"));
  expect(getRefreshToken()).toBeNull();
});

test("no demo notice in a normal account", async () => {
  const user = userEvent.setup();
  fakeApi(lists);
  renderApp("/app/history");
  await user.click(await screen.findByRole("button", { name: "Menu" }));
  expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
  expect(screen.queryByRole("menuitem", { name: "Admin" })).not.toBeInTheDocument();
  expect(screen.queryByText(/demo with sample data/)).not.toBeInTheDocument();
});

test("a new account sees that it waits for approval", async () => {
  fakeApi({ ...lists, "GET /users/me": () => person({ can_use_ai: false }) });
  renderApp("/app/history");
  expect(await screen.findByText(/waiting for approval/)).toBeInTheDocument();
});

test("an approved account sees no such notice", async () => {
  fakeApi(lists);
  renderApp("/app/history");
  expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
  expect(screen.queryByText(/waiting for approval/)).not.toBeInTheDocument();
});
