import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { getAccessToken } from "@/lib/auth";
import { fakeApi, renderApp, user as person } from "@/test-utils";

test("saves a new name and changes the password", async () => {
  const user = userEvent.setup();
  const calls = fakeApi({
    "PATCH /users/me": () => person({ full_name: "Asha R." }),
    "POST /users/me/password": () => ({ access_token: "new", refresh_token: "new" }),
  });
  renderApp("/app/settings");
  const name = await screen.findByLabelText("Name");
  expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  await user.clear(name);
  await user.type(name, "Asha R.");
  await user.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(calls.at(-1)?.body).toEqual({ full_name: "Asha R." }));

  const current = screen.getByLabelText("Current password");
  await user.type(current, "old password");
  await user.type(screen.getByLabelText(/New password/), "new password");
  await user.click(screen.getByRole("button", { name: "Change password" }));
  await waitFor(() => expect(current).toHaveValue(""));
  expect(calls.at(-1)?.body).toEqual({
    current_password: "old password",
    new_password: "new password",
  });
  expect(getAccessToken()).toBe("new"); // the old session has ended
});

test("deleting the account needs a typed word", async () => {
  const user = userEvent.setup();
  const calls = fakeApi({
    "DELETE /users/me": () => new Response(null, { status: 204 }),
    "POST /auth/logout": () => new Response(null, { status: 204 }),
  });
  const router = renderApp("/app/settings");
  await user.click(await screen.findByRole("button", { name: "Delete my account" }));
  const confirm = screen.getByRole("button", { name: "Delete everything" });
  expect(confirm).toBeDisabled();
  await user.type(screen.getByLabelText(/to confirm/), "Delete");
  await user.click(confirm);
  await waitFor(() => expect(router.state.location.pathname).toBe("/"));
  expect(calls[0]?.route).toBe("DELETE /users/me");
});

test("a demo account has no password to change", async () => {
  fakeApi({ "GET /users/me": () => person({ is_demo: true }) });
  renderApp("/app/settings");
  expect(await screen.findByLabelText("Name")).toBeInTheDocument();
  expect(screen.queryByLabelText("Current password")).not.toBeInTheDocument();
  expect(screen.queryByLabelText("Email")).not.toBeInTheDocument();
});
