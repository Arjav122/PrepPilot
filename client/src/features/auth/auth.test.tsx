import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { getRefreshToken } from "@/lib/auth";
import { fakeApi, interview, page, renderApp } from "@/test-utils";

const tokens = { access_token: "a", refresh_token: "r", token_type: "bearer" };

test("a protected page asks to log in and is shown afterwards", async () => {
  const user = userEvent.setup();
  fakeApi({
    "POST /auth/login": () => tokens,
    "GET /interviews/i1": () => interview({ status: "finished" }),
  });
  const router = renderApp("/app/interview/i1", { signedIn: false });
  await user.type(await screen.findByLabelText("Email"), "asha@example.com");
  await user.type(screen.getByLabelText("Password"), "correct-horse-1");
  await user.click(screen.getByRole("button", { name: "Log in" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/app/interview/i1"));
});

test("a wrong password is explained", async () => {
  const user = userEvent.setup();
  fakeApi({
    "POST /auth/login": () => Response.json({ detail: "Wrong email or password" }, { status: 401 }),
  });
  renderApp("/login", { signedIn: false });
  await user.type(await screen.findByLabelText("Email"), "asha@example.com");
  await user.type(screen.getByLabelText("Password"), "wrong");
  await user.click(screen.getByRole("button", { name: "Log in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password");
});

test("logging out forgets the session even if the server is down", async () => {
  const user = userEvent.setup();
  fakeApi({
    "GET /interviews": () => page([]),
    "POST /auth/logout": () => Response.error(),
  });
  const router = renderApp("/app/history");
  expect(await screen.findByText("No interviews yet")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Menu" }));
  await user.click(await screen.findByRole("menuitem", { name: "Log out" }));
  expect(await screen.findByRole("link", { name: "Sign up" })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/");
  expect(getRefreshToken()).toBeNull();
});

test("an unknown address shows a 404 page", async () => {
  renderApp("/no-such-page", { signedIn: false });
  expect(await screen.findByText("This page does not exist")).toBeInTheDocument();
});
